"""M0 (averages shortest path), ratio core min A/P (Dinkelbach), M1 (exact A/P + CAM), exact checks.
A route is a list of Option objects, one per step."""
import itertools
import numpy as np


def route_AP(job, route, node_cost="c_visit", with_cam=False):
    """A = expected spend per start (incl. material), P = P(start finishes without scrap)."""
    A, reach = job.material, 1.0
    for k, o in enumerate(route):
        A += reach * (getattr(o, node_cost) + (o.cam_cost if with_cam else 0.0))
        reach *= o.p
        if k < job.K - 1:
            A += reach * job.arc_cost(o, route[k + 1])
    return A, reach


def route_value(job, route):
    """True expected cost (P1): A/P + CAM, CAM paid once per step."""
    A, P = route_AP(job, route)
    return A / P + sum(o.cam_cost for o in route)


def m0_estimate(job, route):
    total = job.material
    for k, o in enumerate(route):
        total += o.c_avg + o.cam_cost
        if k < job.K - 1:
            total += job.arc_cost(o, route[k + 1])
    return total


def solve_m0(job):
    K, L = job.K, job.layers
    V = [o.c_avg + o.cam_cost for o in L[K - 1]]
    nxt = [None] * K
    for k in range(K - 2, -1, -1):
        newV, arg = [], []
        for o in L[k]:
            cand = [job.arc_cost(o, w) + V[j] for j, w in enumerate(L[k + 1])]
            j = int(np.argmin(cand))
            arg.append(j)
            newV.append(o.c_avg + o.cam_cost + cand[j])
        V, nxt[k] = newV, arg
    i = int(np.argmin(V))
    idx = [i]
    for k in range(K - 1):
        idx.append(nxt[k][idx[-1]])
    route = [L[k][i] for k, i in enumerate(idx)]
    return route, job.material + V[i]


def _dp_restart(job, lam, extra_cam=False):
    """V_k(o) = c_o + (1 - p_o) lam + p_o min_w [tau + V_{k+1}(w)]."""
    K, L = job.K, job.layers
    cost = lambda o: o.c_visit + (o.cam_cost if extra_cam else 0.0)
    V = [cost(o) + (1 - o.p) * lam for o in L[K - 1]]
    nxt = [None] * K
    for k in range(K - 2, -1, -1):
        newV, arg = [], []
        for o in L[k]:
            cand = [job.arc_cost(o, w) + V[j] for j, w in enumerate(L[k + 1])]
            j = int(np.argmin(cand))
            arg.append(j)
            newV.append(cost(o) + (1 - o.p) * lam + o.p * cand[j])
        V, nxt[k] = newV, arg
    i = int(np.argmin(V))
    idx = [i]
    for k in range(K - 1):
        idx.append(nxt[k][idx[-1]])
    return [L[k][i] for k, i in enumerate(idx)], job.material + V[i]


def solve_ratio(job, lam0=None, tol=1e-10, max_iter=100):
    lam = lam0 if lam0 is not None else solve_m0(job)[1]
    route, it = None, 0
    for it in range(1, max_iter + 1):
        route, _ = _dp_restart(job, lam)
        A, P = route_AP(job, route)
        new = A / P
        if abs(new - lam) <= tol * max(1.0, abs(lam)):
            lam = new
            break
        lam = new
    return route, lam, it


def solve_m1(job):
    """Backward label-setting on suffix labels (A, P, CAM).
    Dominance: lower A, higher P, lower CAM. Prune if (m + A)/P + CAM > best known route."""
    L, K, m = job.layers, job.K, job.material
    r_ratio, lam, it = solve_ratio(job)
    ub = min(route_value(job, r_ratio), route_value(job, solve_m0(job)[0]))
    labels = [None] * K
    labels[K - 1] = [[(o.c_visit, o.p, o.cam_cost, None)] for o in L[K - 1]]
    n_labels = sum(len(x) for x in labels[K - 1])
    for k in range(K - 2, -1, -1):
        layer = []
        for o in L[k]:
            cand = []
            for j, w in enumerate(L[k + 1]):
                tau = job.arc_cost(o, w)
                for li, (A_, P_, C_, _) in enumerate(labels[k + 1][j]):
                    A = o.c_visit + o.p * (tau + A_); P = o.p * P_; C = o.cam_cost + C_
                    if (m + A) / P + C <= ub * (1 + 1e-12):
                        cand.append((A, P, C, (j, li)))
            cand.sort(key=lambda x: (x[0], -x[1], x[2]))
            kept = []
            for c in cand:
                if not any(q[1] >= c[1] and q[2] <= c[2] for q in kept):
                    kept.append(c)
            layer.append(kept)
            n_labels += len(kept)
        labels[k] = layer
    best, arg = float("inf"), None
    for i, lab in enumerate(labels[0]):
        for li, (A, P, C, _) in enumerate(lab):
            v = (m + A) / P + C
            if v < best:
                best, arg = v, (i, li)
    route, (i, li) = [], arg
    for k in range(K):
        route.append(L[k][i])
        nxt = labels[k][i][li][3]
        if nxt is not None:
            i, li = nxt
    return {"route": route, "total": best, "ratio_route": r_ratio, "lam": lam, "iters": it, "labels": n_labels}


def brute_force(job, limit=50_000):
    """Returns (min A/P, min A/P + CAM), or None if more than `limit` routes."""
    if job.n_routes() > limit:
        return None
    best_lam = best_total = float("inf")
    for r in itertools.product(*job.layers):
        A, P = route_AP(job, list(r))
        best_lam = min(best_lam, A / P)
        best_total = min(best_total, A / P + sum(o.cam_cost for o in r))
    return best_lam, best_total


def genflow_lp(job, backend="highs", node_cost="c_visit", gains=True):
    """Generalized min-cost flow delivering one good part; F = starts, gain p at each node.
    gains=False, node_cost='c_avg' gives the M0 unit-flow LP."""
    L, K = job.layers, job.K
    nodes = [(k, i) for k in range(K) for i in range(len(L[k]))]
    var_names, cost = ["F"], [job.material]
    for (k, i) in nodes:
        o = L[k][i]
        var_names.append(("y", k, i))
        cost.append(getattr(o, node_cost) + (o.cam_cost if not gains else 0.0))
    for i in range(len(L[0])):
        var_names.append(("xs", i)); cost.append(0.0)
    for k in range(K - 1):
        for i, o in enumerate(L[k]):
            for j, w in enumerate(L[k + 1]):
                var_names.append(("x", k, i, j)); cost.append(job.arc_cost(o, w))
    for i in range(len(L[K - 1])):
        var_names.append(("xt", i)); cost.append(0.0)
    col = {v: n for n, v in enumerate(var_names)}
    rows, cols, vals, rhs = [], [], [], []
    r = 0

    def add(row_terms, b):
        nonlocal r
        for c_, v_ in row_terms:
            rows.append(r); cols.append(c_); vals.append(v_)
        rhs.append(b); r += 1

    add([(col[("xs", i)], 1.0) for i in range(len(L[0]))] + [(col["F"], -1.0)], 0.0)
    for (k, i) in nodes:
        o = L[k][i]
        p = o.p if gains else 1.0
        inflow = [(col[("xs", i)], -1.0)] if k == 0 else [(col[("x", k - 1, h, i)], -1.0) for h in range(len(L[k - 1]))]
        add([(col[("y", k, i)], 1.0)] + inflow, 0.0)
        out = [(col[("xt", i)], 1.0)] if k == K - 1 else [(col[("x", k, i, j)], 1.0) for j in range(len(L[k + 1]))]
        add(out + [(col[("y", k, i)], -p)], 0.0)
    add([(col[("xt", i)], 1.0) for i in range(len(L[K - 1]))], 1.0)

    n = len(var_names)
    import scipy.sparse as sp
    A = sp.csr_matrix((vals, (rows, cols)), shape=(r, n))
    if backend == "gurobi":
        import gurobipy as gp
        m = gp.Model(); m.setParam("OutputFlag", 0)
        x = m.addMVar(n, lb=0.0, obj=np.array(cost))
        cons = m.addConstr(A @ x == np.array(rhs))
        m.optimize()
        if m.Status != 2:
            return None
        xs, duals, val = x.X, cons.Pi, m.ObjVal
    else:
        from scipy.optimize import linprog
        res = linprog(cost, A_eq=A, b_eq=rhs, bounds=[(0, None)] * n, method="highs")
        if res.status != 0:
            return None
        xs, duals, val = res.x, res.eqlin.marginals, res.fun
    used = [[i for i in range(len(L[k])) if xs[col[("y", k, i)]] > 1e-9] for k in range(K)]
    y = {(k, i): xs[col[("y", k, i)]] for (k, i) in nodes}
    return {"value": val, "used": used, "y": y, "n_vars": n, "n_cons": r, "duals": duals}
