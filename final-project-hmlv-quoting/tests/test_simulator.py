"""Closed form A/P + CAM inside the Monte Carlo simulator's 99% interval (M1 and M0 routes)."""
import numpy as np

from hmlv.models import route_value, solve_m0, solve_m1
from hmlv.simulate import simulate, summarize


def _inside(jobs, n):
    inside = total = 0
    for i, j in enumerate(jobs):
        for route in (solve_m1(j)["route"], solve_m0(j)[0]):
            cf = route_value(j, route)
            s = summarize(simulate(j, route, route, n=n, seed=31 * i + 7))
            inside += abs(s["mean_cost"] - cf) <= 2.576 * s["ci_cost"] / 1.96
            total += 1
    return inside, total


def test_simulator_tiny(tiny_jobs):
    inside, total = _inside(tiny_jobs, 20_000)
    assert inside >= total - 1


def test_simulator_core(core_jobs):
    pick = np.random.default_rng(7).choice(len(core_jobs), size=40, replace=False)
    inside, total = _inside([core_jobs[i] for i in pick], 20_000)
    assert inside >= 0.97 * total
