"""Diagnosis 4 (PREDICTIONS.md): when and where do OLSR's lost path-existed packets die, relative to
device deaths? Kerala-anchored runs, acute phase (60-180 s).

    python3 experiments/analyze_olsr_stale.py [EXPERIMENT] [PROTOCOL]    (default: kerala100 olsr)

Writes results/analysis/tables/stale_routes_<EXPERIMENT>_<PROTOCOL>.csv, one row per lost packet.
"""
import glob, json, sys, os
import numpy as np, pandas as pd
sys.path.insert(0, "experiments")
import metrics
from metrics import DROP_NAMES
exp = sys.argv[1] if len(sys.argv) > 1 else "kerala100"
proto = sys.argv[2] if len(sys.argv) > 2 else "olsr"
rows, win = [], []
for d in sorted(glob.glob(f"results/{exp}/runs/{proto}*")):
    cfg = json.load(open(d + "/run_config.json"))
    if cfg["severity"] is None:
        continue
    pk = pd.read_csv(d + "/packets.csv.gz")
    ev = pd.read_csv(d + "/events.csv")
    pk = pk.assign(connected=metrics.connectivity(pk, cfg, ev))
    a = pk[(pk.tx_s >= 60) & (pk.tx_s < 180) & pk.connected]
    deaths = np.sort(ev[(ev.action == "fail") & (ev.kind == "node")].time_s.values)
    g = metrics.topology_graph(cfg)
    dead_at = dict(zip(ev[(ev.action == "fail") & (ev.kind == "node")].a, ev[(ev.action == "fail") & (ev.kind == "node")].time_s))
    lost = a[a.rx_s.isna()]
    for _, p in lost.iterrows():
        i = np.searchsorted(deaths, p.tx_s, side="right") - 1
        since = p.tx_s - deaths[i] if i >= 0 else np.nan
        # was the dropping node a neighbour of a device that had died within the previous 10 s?
        dn = int(p.drop_node) if not pd.isna(p.drop_node) and p.drop_node >= 0 else None
        nb_dead = None
        if dn is not None and dn in g:
            ages = [p.drop_s - dead_at[v] for v in g.neighbors(dn) if v in dead_at and dead_at[v] <= p.drop_s]
            nb_dead = min(ages) if ages else np.nan
        rows.append(dict(run=cfg["run_id"], model=cfg["scenario"] + str(round(100 * cfg["severity"])),
                         since_death=since, code=DROP_NAMES.get(int(p.drop_code), p.drop_code),
                         nb_dead_age=nb_dead))
    # share of acute sending time that lies within x s after a death (baseline for a random packet)
    t = a.tx_s.values
    i = np.searchsorted(deaths, t, side="right") - 1
    win += list(np.where(i >= 0, t - deaths[np.maximum(i, 0)], np.nan))
r = pd.DataFrame(rows); w = np.array(win)
print(exp, proto, "lost path-existed packets:", len(r), "in", r.run.nunique(), "runs; sent path-existed:", len(w))
print(r.code.value_counts().to_string())
for x in (2, 4, 6, 8, 12):
    print(f"within {x:2d} s after a death: lost {100*(r.since_death<=x).mean():5.1f}%   all sent {100*np.nanmean(w<=x):5.1f}%")
m = r[r.code == "mac_retry_limit"]
print("MAC retry-limit drops whose dropping node had a neighbour die within 6 s:", f"{100*(m.nb_dead_age<=6).mean():.0f}%", "(n =", len(m), ")")
print("median gap between deaths (s):", round(float(np.median(np.diff(sorted(set(r.since_death.dropna()))))) if len(r) else 0, 2))
r.to_csv(f"results/analysis/tables/stale_routes_{exp}_{proto}.csv", index=False)
