"""M0 and M1: special cases, exact agreement with brute force and the generalized-flow LP."""
import numpy as np
import pytest

from conftest import TINY, jobs_of
from hmlv.models import brute_force, genflow_lp, solve_m0, solve_m1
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
        lp = genflow_lp(j, "highs")
        assert abs(lp["value"] - m1["lam"]) / m1["lam"] < 1e-7
        assert all(len(u) == 1 for u in lp["used"])
        y = np.array(list(genflow_lp(j, "highs", node_cost="c_avg", gains=False)["y"].values()))
        assert not np.any((y > 1e-7) & (y < 1 - 1e-7))


def test_exact_tiny(tiny_jobs):
    _exact_checks(tiny_jobs, limit=50_000)


def test_exact_core(core_jobs):
    _exact_checks(core_jobs, limit=20_000)


def test_gurobi_lp(tiny_jobs):
    pytest.importorskip("gurobipy")
    for j in tiny_jobs:
        g = genflow_lp(j, "gurobi")
        assert abs(g["value"] - solve_m1(j)["lam"]) / g["value"] < 1e-7
