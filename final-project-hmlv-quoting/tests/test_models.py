"""M0 and M1: special cases, exact agreement with brute force and the generalized-flow LP,
and the rate in Proposition 3 against finite differences."""
import copy

import numpy as np
import pytest

from conftest import TINY, jobs_of
from hmlv.models import brute_force, genflow_lp, route_AP, solve_m0, solve_m1, solve_ratio
from hmlv.registry import params

close = lambda a, b, tol=1e-6: abs(a - b) <= tol * max(1.0, abs(b))

SPECIAL = {
    "r=1": params(r_base={"novice": 1.0, "experienced": 1.0, "expert": 1.0}, r_cap=1.0,
                  complexity_factors=(1.0, 1.0, 1.0)),
    "rho=1": params(rho=1.0),
}


@pytest.mark.parametrize("case", list(SPECIAL))
def test_no_scrap_collapses_to_averages(case):
    for j in jobs_of([TINY], SPECIAL[case]):
        assert close(solve_m1(j)["total"], solve_m0(j)[1])


def _exact_checks(jobs, limit):
    for j in jobs:
        m1 = solve_m1(j)
        bf = brute_force(j, limit=limit)
        if bf:
            assert abs(bf[0] - m1["lam"]) / bf[0] < 1e-9
            assert abs(bf[1] - m1["total"]) / bf[1] < 1e-9
        lp = genflow_lp(j)
        assert abs(lp["value"] - m1["lam"]) / m1["lam"] < 1e-7
        assert all(len(u) == 1 for u in lp["used"])
        y = np.array(list(genflow_lp(j, node_cost="c_avg", gains=False)["y"].values()))
        assert not np.any((y > 1e-7) & (y < 1 - 1e-7))


def test_exact_tiny(tiny_jobs):
    _exact_checks(tiny_jobs, limit=50_000)


def test_exact_core(core_jobs):
    _exact_checks(core_jobs, limit=20_000)



def _late_rates(job, route, lam):
    """Proposition 3: d lambda*/d p_k = -(R_k/P)(lambda* - a_k - V_{k+1}), V from the sweep along the route."""
    K = job.K
    arc = lambda k: job.arc_cost(route[k], route[k + 1]) if k < K - 1 else 0.0
    V = [0.0] * (K + 1)
    for k in range(K - 1, -1, -1):
        o = route[k]
        V[k] = o.c_visit + (1 - o.p) * lam + o.p * (arc(k) + V[k + 1])
    P, R, out = np.prod([o.p for o in route]), 1.0, []
    for k, o in enumerate(route):
        out.append(-(R / P) * (lam - arc(k) - V[k + 1]))
        R *= o.p
    return out


def test_late_reliability_rate(core_jobs):
    h = 1e-6
    for job in core_jobs:
        route, lam, _ = solve_ratio(job)
        rates = _late_rates(job, route, lam)
        for k in range(job.K):
            vals = []
            for s in (h, -h):
                r2 = [copy.copy(o) for o in route]
                r2[k].p = route[k].p + s
                A, P = route_AP(job, r2)
                vals.append(A / P)
            assert close((vals[0] - vals[1]) / (2 * h), rates[k], tol=1e-6)
        assert abs(rates[-1]) > abs(rates[0])
