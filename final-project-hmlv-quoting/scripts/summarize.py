"""Print Tables I and II (and the due-date results of every scenario) and the add-on batch results from results/*.csv.

    python scripts/summarize.py
"""
from hmlv.analysis import SCENARIO_ORDER, expert_placement, table1, table2, table3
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

    if (RESULTS / "e5_batch_C_default.csv").exists():
        print("\nAdd-on, not in the report: many jobs sharing skilled hours, C_default (means over instances)")
        money = lambda t: f"{t[0]:6.2f} ({t[1]:.2f}-{t[2]:.2f})"
        for (sw, sh), d in table3().items():
            over = f"  alone/cap {d['alone_over_cap'][0]:.2f}" if d["alone_over_cap"] else ""
            print(f"  {sw} {sh:4.2f}  $/h experienced {money(d['price_experienced'])}  expert {money(d['price_expert'])}"
                  f"  cost over free {pct(d['cost_over_free'])}{over}  gap mean {100 * d['gap_mean']:.2f}% max {100 * d['gap_max']:.2f}%"
                  f"  split {d['split_jobs']}/{d['jobs']}  {d['seconds_median']:.0f}s (max {d['seconds_max']:.0f}s)")
        print("  Expert share of steps by fifth of the job; last third by job length")
        for k, d in expert_placement().items():
            f5 = " ".join(f"{100 * x:3.0f}" for x in d["by_fifth"])
            lt = " ".join(f"{g}={100 * v:.0f}" for g, v in sorted(d["last_third_by_length"].items(), key=lambda x: int(x[0].split("-")[0])))
            print(f"    {k[0]:5s} {k[1]:5s}  {f5}  | {lt}")
