"""Run E2 (averages vs exact), E3-E4 (due dates) or E5 (many jobs sharing skilled hours); write results/*.csv.

    python scripts/run_experiments.py e2                      # all three scenarios, about 2 min each
    python scripts/run_experiments.py e3 --scenario C_default # about 20 min per scenario
    python scripts/run_experiments.py e3 --instances mk01 mk02 --out /tmp/quick
    python scripts/run_experiments.py e5 --scenario C_default # many jobs at once
"""
import argparse
from pathlib import Path

from hmlv.data import RESULTS
from hmlv.experiments import run_e2, run_e3, run_e5
from hmlv.registry import SCENARIOS

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("experiment", choices=["e2", "e3", "e5"])
    ap.add_argument("--scenario", nargs="+", default=list(SCENARIOS), choices=list(SCENARIOS))
    ap.add_argument("--instances", nargs="+", help="subset, e.g. mk01 kacem1 (default: all 19)")
    ap.add_argument("--n-sim", type=int, default=4000)
    ap.add_argument("--delta", type=float, default=0.25, help="M2 time bucket in hours (e3)")
    ap.add_argument("--out", type=Path, default=RESULTS)
    a = ap.parse_args()
    for sc in a.scenario:
        if a.experiment == "e2":
            run_e2(sc, a.n_sim, a.instances, a.out)
        elif a.experiment == "e5":
            run_e5(sc, a.instances, a.out)
        else:
            run_e3(sc, a.delta, a.n_sim, a.instances, a.out)
