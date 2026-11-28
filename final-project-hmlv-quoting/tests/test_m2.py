"""M2: reduces to M1 without a due date; time-bucket and simulator agreement with one."""
import numpy as np

from hmlv import m2
from hmlv.models import solve_m1


def _timefree_checks(jobs):
    gains = []
    for j in jobs:
        m1 = solve_m1(j)
        nr = m2.Net(j, route=m1["route"])
        assert abs(m2.timefree(nr, 0.0, False)[2][nr.N, 0] + j.material - m1["total"]) / m1["total"] < 1e-9
        n0 = m2.Net(j, no_onetime=True)
        with_sw = m2.timefree(n0, 0.0, True)[2][n0.N, 0] + j.material
        without = m2.timefree(n0, 0.0, False)[2][n0.N, 0] + j.material
        assert abs(with_sw - m1["lam"]) / m1["lam"] < 1e-9
        assert (without - with_sw) / without < 1e-9
        n1 = m2.Net(j)
        gains.append((m1["total"] - (m2.timefree(n1, 0.0, True)[2][n1.N, 0] + j.material)) / m1["total"])
    assert min(gains) > -1e-9


def test_timefree_tiny(tiny_jobs):
    _timefree_checks(tiny_jobs)


def test_timefree_core(core_jobs):
    _timefree_checks(core_jobs)


def _timed_checks(jobs, n=20_000):
    inside = 0
    for i, j in enumerate(jobs):
        coarse = m2.solve(m2.Net(j, 0.5), j.due)
        net = m2.Net(j, 0.25)
        fine = m2.solve(net, j.due)
        assert abs(coarse["value"] - fine["value"]) / fine["value"] < 0.01
        sim = m2.simulate_policy(net, fine["pol"], fine["TG"], n=n, seed=i)
        tot = sim["cost"] + j.par["late_penalty"] * np.maximum(sim["time"] - j.due, 0)
        inside += abs(tot.mean() - fine["value"]) <= 2.576 * tot.std(ddof=1) / np.sqrt(n)
        assert abs((1 - m2.p_late(net, j.due, fine["pol"])) - (sim["time"] <= j.due).mean()) < 0.05
    return inside


def test_timed_tiny(tiny_jobs):
    assert _timed_checks(tiny_jobs) >= len(tiny_jobs) - 1


def test_timed_core(core_jobs):
    pick = np.random.default_rng(11).choice(len(core_jobs), size=40, replace=False)
    assert _timed_checks([core_jobs[i] for i in pick]) >= 36
