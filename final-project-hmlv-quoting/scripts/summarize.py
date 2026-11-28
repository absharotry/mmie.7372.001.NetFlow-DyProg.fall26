"""Print Tables I and II (and the due-date results of every scenario) from results/*.csv.

    python scripts/summarize.py
"""
from hmlv.analysis import SCENARIO_ORDER, table1, table2
from hmlv.data import RESULTS

pct = lambda t: f"{100 * t[0]:5.1f} ({100 * t[1]:.1f}-{100 * t[2]:.1f})"

if __name__ == "__main__":
    print("Table I: averages model (M0) vs exact model (M1)")
    for sc, d in table1().items():
        print(f"  {sc:17s} under-quote {pct(d['under_m0'])}  5% allowance {pct(d['err_rule5'])}  VSS {pct(d['vss'])}"
              f"  route changed {100 * d['route_changed']:.0f}%")
    for sc in SCENARIO_ORDER:
        if not (RESULTS / f"e3_due_{sc}.csv").exists():
            continue
        print(f"\nTable II: due dates, {sc}")
        for f, d in table2(sc).items():
            on = " ".join(f"{p}={100 * d['ontime'][p][0]:.0f}" for p in d["ontime"])
            print(f"  D={f}x  on-time % {on}  |  M2-P vs M1 {pct(d['adaptivity_vs_m1'])}"
                  f"  vs best fixed {pct(d['adaptivity_vs_best_fixed'])}  |  90% reachable {100 * d['target_reachable']:.0f}%")
