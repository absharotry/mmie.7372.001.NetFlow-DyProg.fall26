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


def table3(scenario="C_default", results=RESULTS):
    """E5 by sweep and capacity share: computed prices, cost over unlimited hours, overbooking by the
    standalone quotes, gap of one route per job, split jobs and run time. Means over instances."""
    rows = list(csv.DictReader(open(Path(results) / f"e5_batch_{scenario}.csv")))
    out = {}
    for sweep in ("A", "B"):
        for share in sorted({float(r["share"]) for r in rows if r["sweep"] == sweep}, reverse=True):
            g = [r for r in rows if r["sweep"] == sweep and float(r["share"]) == share]
            col = lambda k: np.array([float(r[k]) for r in g])
            px, pe = col("price_experienced"), col("price_expert")
            out[(sweep, share)] = {
                "instances": len(g),
                "price_experienced": ci(px[~np.isnan(px)]), "price_expert": ci(pe[~np.isnan(pe)]),
                "price_expert_range": (float(np.nanmin(pe)), float(np.nanmax(pe))),
                "cost_over_free": ci(col("ip") / col("free_cost") - 1),
                "alone_over_cap": ci(col("alone_expert") / col("cap_expert")) if sweep == "B" else None,
                "gap_mean": float(col("gap").mean()), "gap_max": float(col("gap").max()),
                "split_jobs": int(col("split_jobs").sum()), "jobs": int(col("jobs").sum()),
                "overtime_max": float(col("overtime").max()),
                "seconds_median": float(np.median(col("seconds"))), "seconds_max": float(col("seconds").max())}
    return out


def expert_placement(scenario="C_default", results=RESULTS):
    """Share of steps run by experts, by position in the job (fifths) and, in the last third, by job length."""
    rows = list(csv.DictReader(open(Path(results) / f"e5_routes_{scenario}.csv")))
    out = {}
    for key in sorted({(r["sweep"], r["share"]) for r in rows}):
        g = [r for r in rows if (r["sweep"], r["share"]) == key]
        n, e = np.zeros(5), np.zeros(5)
        last = {}
        for r in g:
            K, lv = int(r["steps"]), r["levels"]
            for k, c in enumerate(lv):
                q = min(4, 5 * k // K)
                n[q] += 1
                e[q] += c == "E"
            grp = "2-5" if K <= 5 else ("6-10" if K <= 10 else "11-15")
            t = max(1, K // 3)
            a, b = last.get(grp, (0, 0))
            last[grp] = (a + lv[-t:].count("E"), b + t)
        out[key] = {"by_fifth": (e / n).tolist(), "last_third_by_length": {k: a / b for k, (a, b) in last.items()}}
    return out
