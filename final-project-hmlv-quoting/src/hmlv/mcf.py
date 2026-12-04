"""Many jobs at once: routes per job compete for the week's experienced and expert hours.
Hours are expected operator hours per good part (setup and attended run, rework and restarts included).
Column generation: a master LP picks routes per job within the hours; its prices on the hours become
the skill charge in each job's M1, which proposes better routes. A final integer program picks one route per job."""
import time

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp

from .generator import Job, Option
from .models import route_value, solve_m1, solve_ratio
from .registry import params

SKILLED = ("experienced", "expert")
OVERTIME = 1e4  # $/h for hours beyond capacity; only flags capacity that no set of routes can meet


def base_params(**overrides):
    """Parameters with no assumed charge on skilled hours: the batch model computes it."""
    return params(**{"shadow_price": {"novice": 0.0, "experienced": 0.0, "expert": 0.0}, **overrides})


def visit_hours(o, par):
    """Expected operator hours of one visit: setup plus attended run, rework included."""
    return o.setup_h + o.labor_run_h * (1 + par["beta"] * (1 / o.e - 1))


def arc_hours(job, u, v):
    """Operator hours on an arc: the setup saved when the part stays on the same machine."""
    if u is None or u.machine != v.machine:
        return 0.0
    return -job.par["same_machine_setup_saving"] * v.setup_h


def route_hours(job, route, levels=SKILLED):
    """Expected operator hours per good part, by level: hours of one start / P (Wald, as for cost)."""
    H = dict.fromkeys(levels, 0.0)
    reach = 1.0
    for k, o in enumerate(route):
        if o.level in H:
            H[o.level] += reach * visit_hours(o, job.par)
        reach *= o.p
        if k < job.K - 1:
            w = route[k + 1]
            if w.level in H:
                H[w.level] += reach * arc_hours(job, o, w)
    return {l: h / reach for l, h in H.items()}


def reprice(job, prices):
    """Copy of the job with the charge on operator hours set to `prices` ($/h by level, missing = 0)."""
    par, beta = job.par, job.par["beta"]
    layers = []
    for L in job.layers:
        new = []
        for o in L:
            q = Option()
            for s in Option.__slots__:
                setattr(q, s, getattr(o, s))
            q.w_lab = par["wage"][o.level] + prices.get(o.level, 0.0)
            q.setup_cost = q.setup_h * (q.w_mach + q.w_lab)
            q.run_cost = q.run_h * q.w_mach + q.labor_run_h * q.w_lab
            q.c_visit = q.setup_cost + q.run_cost * (1 + beta * (1 / q.e - 1))
            q.c_avg = q.setup_cost + q.run_cost * (1 + beta * (1 / q.r - 1))
            new.append(q)
        layers.append(new)
    out = Job(job.name, layers, job.material, job.complexity, par)
    out.due = job.due
    return out


def route_index(job, route):
    """Route as a tuple of option positions, so it can be read on any repriced copy of the job."""
    return tuple(next(i for i, q in enumerate(job.layers[k]) if q is o) for k, o in enumerate(route))


def route_at(job, idx):
    return [job.layers[k][i] for k, i in enumerate(idx)]


def _column(job, idx, levels):
    r = route_at(job, idx)
    H = route_hours(job, r, levels)
    return route_value(job, r), np.array([H[l] for l in levels])


def _price(job, prices, exact):
    """Best route at these prices: M1 (exact) or Dinkelbach without CAM (fast). Returns (index, C + y.H)."""
    jy = reprice(job, prices)
    route = solve_m1(jy)["route"] if exact else solve_ratio(jy)[0]
    return route_index(jy, route), route_value(jy, route)


def _master(jobs, cols, cap, integer=False, time_limit=120):
    """Restricted master over the columns found so far, with priced overtime to stay feasible."""
    L = len(cap)
    owner, cost, H = [], [], []
    for j, cj in enumerate(cols):
        for idx, (c, h) in cj.items():
            owner.append((j, idx)); cost.append(c); H.append(h)
    n = len(cost)
    c = np.r_[cost, np.full(L, OVERTIME)]
    A_eq = np.zeros((len(jobs), n + L))
    for k, (j, _) in enumerate(owner):
        A_eq[j, k] = 1.0
    A_ub = np.zeros((L, n + L))
    A_ub[:, :n] = np.array(H).T
    A_ub[:, n:] = -np.eye(L)
    if not integer:
        res = linprog(c, A_ub=A_ub, b_ub=cap, A_eq=A_eq, b_eq=np.ones(len(jobs)), bounds=(0, None), method="highs")
        assert res.status == 0, res.message
        return res.fun, res.x, owner, res.eqlin.marginals, -res.ineqlin.marginals
    res = milp(c, constraints=[LinearConstraint(A_eq, 1, 1), LinearConstraint(A_ub, -np.inf, cap)],
               integrality=np.r_[np.ones(n), np.zeros(L)], bounds=Bounds(np.zeros(n + L), np.r_[np.ones(n), np.full(L, np.inf)]),
               options={"time_limit": time_limit})
    assert res.x is not None, res.message
    return res.fun, res.x, owner, res.mip_gap, res.status


def solve_batch(jobs, caps, tol=1e-7, max_rounds=1000, seeds=(), log=None):
    """Jobs (built with base_params) share skilled hours caps = {level: hours}. Returns the LP optimum,
    its prices on the hours, a Lagrangian lower bound, and one route per job from an integer program."""
    t0 = time.time()
    levels = tuple(caps)
    cap = np.array([float(caps[l]) for l in levels])
    cols = [dict() for _ in jobs]
    start = [{}, {l: 1e3 for l in levels}] + [dict(s) for s in seeds]
    for j, job in enumerate(jobs):
        for y in start:
            idx, _ = _price(job, {l: v for l, v in y.items() if l in levels}, exact=False)
            cols[j].setdefault(idx, _column(job, idx, levels))
    rounds = exact_rounds = 0
    bound = -np.inf
    while rounds < max_rounds:
        rounds += 1
        lp, x, owner, sigma, y = _master(jobs, cols, cap)
        prices = dict(zip(levels, y))
        added = 0
        for exact in (False, True):
            values = []
            for j, job in enumerate(jobs):
                idx, v = _price(job, prices, exact)
                values.append(v)
                if v - sigma[j] < -tol * max(1.0, abs(sigma[j])) and idx not in cols[j]:
                    cols[j][idx] = _column(job, idx, levels)
                    added += 1
            if exact:
                exact_rounds += 1
                bound = max(bound, sum(values) - float(y @ cap))
            if added:
                break
        if log:
            log(f"round {rounds}: LP {lp:,.2f}, prices {np.round(y, 2)}, columns {sum(map(len, cols))}, added {added}")
        if not added:
            break
    lp, x, owner, sigma, y = _master(jobs, cols, cap)
    split = sum(1 for j in range(len(jobs)) if sum(1 for k, (jj, _) in enumerate(owner) if jj == j and x[k] > 1e-6) > 1)
    ip, xi, owner_i, mip_gap, status = _master(jobs, cols, cap, integer=True)
    routes = [None] * len(jobs)
    for k, (j, idx) in enumerate(owner_i):
        if xi[k] > 0.5:
            routes[j] = idx
    used = sum(cols[j][routes[j]][1] for j in range(len(jobs)))
    n = len(owner)
    return {"levels": levels, "cap": cap, "lp": lp, "bound": bound, "prices": dict(zip(levels, y)),
            "lp_overtime": x[n:], "ip": ip, "ip_overtime": xi[len(owner_i):], "routes": routes,
            "hours": dict(zip(levels, used)), "split_jobs": split, "rounds": rounds, "exact_rounds": exact_rounds,
            "columns": sum(map(len, cols)), "mip_gap": mip_gap, "mip_status": status, "seconds": time.time() - t0}
