"""Batch model: hours of a route, the price identity, and column generation against full enumeration."""
import itertools

import numpy as np
import pytest

from hmlv.generator import build_instance
from hmlv.models import route_value, solve_m1
from hmlv.simulate import simulate
from hmlv.mcf import (SKILLED, _master, base_params, reprice, route_at, route_hours, route_index,
                      solve_batch)
from conftest import TINY

ASSUMED = {"experienced": 20.0, "expert": 60.0}


@pytest.fixture(scope="module")
def tiny0():
    return build_instance(TINY, base_params())[1]


def _m1(job, prices):
    jy = reprice(job, prices)
    return route_at(job, route_index(jy, solve_m1(jy)["route"]))


def test_price_identity(tiny0):
    rng = np.random.default_rng(1)
    for j in tiny0:
        for _ in range(20):
            y = {"experienced": rng.uniform(0, 100), "expert": rng.uniform(0, 200)}
            idx = tuple(int(rng.integers(len(L))) for L in j.layers)
            H = route_hours(j, route_at(j, idx))
            lhs = route_value(reprice(j, y), route_at(reprice(j, y), idx)) - route_value(j, route_at(j, idx))
            assert lhs == pytest.approx(sum(y[l] * H[l] for l in SKILLED), rel=1e-12, abs=1e-9)


def test_hours_match_simulator(tiny0):
    inside = total = 0
    for i, j in enumerate(tiny0):
        for y in ({}, ASSUMED, {"experienced": 1e3, "expert": 1e3}):
            r = _m1(j, y)
            H = route_hours(j, r)
            s = simulate(j, r, r, n=20_000, seed=5 * i + 3)
            for l in SKILLED:
                h = s["hours"][l]
                if H[l] == 0:
                    assert h.max() == 0
                    continue
                inside += abs(h.mean() - H[l]) <= 2.576 * h.std(ddof=1) / np.sqrt(len(h))
                total += 1
    assert total and inside >= total - 1


def test_unlimited_hours_give_m1(tiny0):
    s = solve_batch(tiny0, {l: 1e9 for l in SKILLED})
    assert all(v == pytest.approx(0.0, abs=1e-9) for v in s["prices"].values())
    assert s["lp"] == pytest.approx(sum(solve_m1(j)["total"] for j in tiny0), rel=1e-9)
    assert s["ip"] == pytest.approx(s["lp"], rel=1e-9)


def test_standalone_hours_return_standalone_cost(tiny0):
    alone = [_m1(j, ASSUMED) for j in tiny0]
    caps = {l: sum(route_hours(j, r)[l] for j, r in zip(tiny0, alone)) for l in SKILLED}
    s = solve_batch(tiny0, caps, seeds=[ASSUMED])
    assert s["lp"] == pytest.approx(sum(route_value(j, r) for j, r in zip(tiny0, alone)), rel=1e-9)


@pytest.mark.parametrize("caps, close", [({"experienced": 8.0, "expert": 5.0}, True), ({"expert": 10.0}, True),
                                         ({"expert": 2.0}, True), ({"experienced": 2.0, "expert": 1.0}, False)])
def test_column_generation_matches_full_enumeration(tiny0, caps, close):
    """The LP and its bound are exact; one route per job is within 1% of the true optimum at realistic caps.
    At extreme caps (a fifth of normal use) the best integer routes are not optimal at any prices, and the
    routes found may need overtime to fit one per job, so only the ordering LP <= optimum <= heuristic is checked."""
    levels = tuple(caps)
    cap = np.array([caps[l] for l in levels])
    full = [{} for _ in tiny0]
    for j, job in enumerate(tiny0):
        for idx in itertools.product(*(range(len(L)) for L in job.layers)):
            r = route_at(job, idx)
            H = route_hours(job, r, levels)
            full[j][idx] = (route_value(job, r), np.array([H[l] for l in levels]))
    lp_full = _master(tiny0, full, cap)[0]
    ip_full = _master(tiny0, full, cap, integer=True)[0]
    s = solve_batch(tiny0, caps)
    assert s["lp"] == pytest.approx(lp_full, rel=1e-9)
    assert s["bound"] == pytest.approx(lp_full, rel=1e-7)
    assert lp_full - 1e-6 <= ip_full <= s["ip"] + 1e-6
    if close:
        assert max(s["ip_overtime"]) < 1e-9
        assert s["ip"] <= 1.01 * ip_full
