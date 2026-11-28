"""Tables I and II from the result files: means over jobs with bootstrap 95% intervals."""
import csv
from pathlib import Path

import numpy as np

from .data import RESULTS

SCENARIO_ORDER = ("A_lower_quality", "C_default", "B_higher_quality")
POLICIES = ("m0", "m1", "fast", "msd", "m2p", "m2s")


def load(path):
    rows = list(csv.DictReader(open(path)))
    num = lambda v: float(v == "True") if v in ("True", "False") else float(v)
    return {k: (np.array([num(r[k]) for r in rows]) if k not in ("instance", "job") else [r[k] for r in rows])
            for k in rows[0]}


def ci(x, stat=np.mean, B=4000, seed=2026):
    rng = np.random.default_rng(seed)
    x = np.asarray(x, float)
    b = [stat(x[rng.integers(0, len(x), len(x))]) for _ in range(B)]
    return float(stat(x)), float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))


def table1(results=RESULTS):
    """E2 by scenario: under-quote, 5% allowance error, VSS, route changes, by job length."""
    out = {}
    for sc in SCENARIO_ORDER:
        p = Path(results) / f"e2_core_{sc}.csv"
        if not p.exists():
            continue
        d = load(p)
        K = d["steps"]
        out[sc] = {"jobs": len(K), "under_m0": ci(d["under_m0"]), "err_rule5": ci(d["err_rule5"]), "vss": ci(d["vss"]),
                   "route_changed": float(np.mean(d["steps_changed"] > 0)), "P_m1_median": float(np.median(d["P_m1"])),
                   "under_by_len": {f"{a}-{b}": ci(d["under_m0"][(K >= a) & (K <= b)]) for a, b in ((2, 5), (6, 10), (11, 15))},
                   "solve_s_median": float(np.median(d["solve_s"])), "solve_s_max": float(d["solve_s"].max())}
    return out


def table2(scenario="C_default", results=RESULTS):
    """E3/E4 by due-date factor: on-time, cost vs M1, cost + lateness vs M2 penalty, value of adaptivity."""
    d = load(Path(results) / f"e3_due_{scenario}.csv")
    out = {}
    for f in sorted(set(d["factor"])):
        s = d["factor"] == f
        best_fixed = np.min(np.vstack([d[f"{p}_total"][s] for p in ("m0", "m1", "fast", "msd")]), axis=0)
        m2p = d["m2p_total"][s]
        feas = d["m2s_feasible"][s] > 0.5
        out[float(f)] = {"jobs": int(s.sum()),
                         "ontime": {p: ci(d[f"{p}_ontime"][s]) for p in POLICIES},
                         "cost_vs_m1": {p: ci(d[f"{p}_cost"][s] / d["m1_cost"][s] - 1) for p in POLICIES},
                         "total_vs_m2p": {p: ci(d[f"{p}_total"][s] / m2p - 1) for p in POLICIES},
                         "adaptivity_vs_best_fixed": ci((best_fixed - m2p) / best_fixed),
                         "adaptivity_vs_m1": ci((d["m1_total"][s] - m2p) / d["m1_total"][s]),
                         "target_reachable": float(feas.mean()),
                         "switch_per_run": (float(d["m2p_switch"][s].mean()), float(d["m2s_switch"][s].mean())),
                         "solve_s": (float(np.median(d["m2p_solve_s"][s])), float(d["m2p_solve_s"][s].max()),
                                     float(np.median(d["m2s_solve_s"][s])), float(d["m2s_solve_s"][s].max()))}
    return out
