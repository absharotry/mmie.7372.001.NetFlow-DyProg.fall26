"""Shared code for CS3: reader, residual network, SSP (AMO Fig 9.9), capacity scaling (AMO Fig 10.1), checks.
Same code as the notebook cells and run_full_study.py."""
# === CELL: imports ==========================================================
import os, time, math, platform
import numpy as np
import pandas as pd
import numba
from numba import njit

# === CELL: reader ===========================================================
def read_dimacs_mcf(path, arc_field_order="cap_cost"):
    df = pd.read_csv(path, sep=r"\s+", header=None, comment="c",
                     names=["t", "f1", "f2", "f3", "f4", "f5"], na_values=["min"],
                     dtype={"t": "category", "f1": "float64", "f2": "float64",
                            "f3": "float64", "f4": "float64", "f5": "float64"})
    p = df[df["t"] == "p"]
    n = int(p["f2"].iloc[0])
    nd = df[df["t"] == "n"]
    b = np.zeros(n, dtype=np.int64)
    np.add.at(b, nd["f1"].to_numpy(np.int64) - 1, nd["f2"].to_numpy(np.int64))
    a = df[df["t"] == "a"]
    tail = a["f1"].to_numpy(np.int64) - 1
    head = a["f2"].to_numpy(np.int64) - 1
    low = a["f3"].to_numpy(np.int64)
    f4, f5 = a["f4"].to_numpy(np.int64), a["f5"].to_numpy(np.int64)
    del df, a
    u, c = (f4, f5) if arc_field_order == "cap_cost" else (f5, f4)
    if np.any(low != 0):
        u = u - low
        np.add.at(b, tail, -low)
        np.add.at(b, head, low)
    assert b.sum() == 0, "total supply must equal total demand"
    return dict(name=os.path.splitext(os.path.basename(path))[0], n=n, m=len(tail),
                tail=tail, head=head, u=u, c=c, b=b, low_cost=int((low * c).sum()))


# === CELL: residual network =================================================
def build_residual_network(inst):
    n, m = inst["n"], inst["m"]
    j = np.arange(1, n)
    M = n * int(np.abs(inst["c"]).max()) + 1
    B = int(inst["u"].sum() + inst["b"][inst["b"] > 0].sum())
    tail = np.concatenate([inst["tail"], np.zeros(n - 1, np.int64), j])
    head = np.concatenate([inst["head"], j, np.zeros(n - 1, np.int64)])
    u = np.concatenate([inst["u"], np.full(2 * (n - 1), B, np.int64)])
    c = np.concatenate([inst["c"], np.full(2 * (n - 1), M, np.int64)])
    A = len(tail)

    r_tail = np.concatenate([tail, head])
    order = np.argsort(r_tail, kind="stable")
    pos = np.empty(2 * A, dtype=np.int64)
    pos[order] = np.arange(2 * A)
    mate = np.empty(2 * A, dtype=np.int32)
    mate[pos[:A]] = pos[A:]
    mate[pos[A:]] = pos[:A]
    first = np.zeros(n + 1, dtype=np.int64)
    np.cumsum(np.bincount(r_tail, minlength=n), out=first[1:])
    return dict(first=first,
                head=np.concatenate([head, tail]).astype(np.int32)[order],
                c=np.concatenate([c, -c])[order],
                r0=np.concatenate([u, np.zeros(A, np.int64)])[order],
                mate=mate, rev=pos[A:], m=m, M=M, B=B)


# === CELL: dijkstra =========================================================
INF = np.int64(2**62)

@njit(nogil=True)
def sift_up(H, pos, key, i):
    v = H[i]
    while i > 0 and key[H[(i - 1) >> 1]] > key[v]:
        H[i] = H[(i - 1) >> 1]; pos[H[i]] = i
        i = (i - 1) >> 1
    H[i] = v; pos[v] = i

@njit(nogil=True)
def sift_down(H, pos, key, i, size):
    v = H[i]
    while 2 * i + 1 < size:
        ch = 2 * i + 1
        if ch + 1 < size and key[H[ch + 1]] < key[H[ch]]:
            ch += 1
        if key[H[ch]] >= key[v]:
            break
        H[i] = H[ch]; pos[H[i]] = i
        i = ch
    H[i] = v; pos[v] = i

@njit(nogil=True)
def dijkstra(k, Delta, first, head, r, c, pi, e, d, label, pred, H, pos, seen, stats):
    # heap-Dijkstra (AMO Fig. 4.10) on reduced costs over arcs with r >= Delta;
    # stops when the first node l with e(l) <= -Delta becomes permanent (AMO p. 322)
    d[k] = 0; label[k] = 1; pred[k] = -1
    H[0] = k; pos[k] = 0; size = 1
    seen[0] = k; ns = 1
    while size > 0:
        i = H[0]
        size -= 1
        if size > 0:
            H[0] = H[size]; pos[H[0]] = 0
            sift_down(H, pos, d, 0, size)
        label[i] = 2
        stats[3] += 1
        if e[i] <= -Delta:
            return i, ns
        stats[4] += first[i + 1] - first[i]
        for a in range(first[i], first[i + 1]):
            if r[a] < Delta:
                continue
            j = head[a]
            if label[j] == 2:
                continue
            value = d[i] + c[a] - pi[i] + pi[j]
            if label[j] == 0:
                d[j] = value; pred[j] = a; label[j] = 1
                H[size] = j; pos[j] = size; size += 1
                sift_up(H, pos, d, size - 1)
                seen[ns] = j; ns += 1
            elif value < d[j]:
                d[j] = value; pred[j] = a
                sift_up(H, pos, d, pos[j])
    return -1, ns

@njit(nogil=True)
def update_potentials(l, ns, seen, label, d, pi):
    # AMO p. 323: pi(i) := pi(i) - d(i) + d(l) if i is permanent, pi(i) otherwise
    dl = d[l] if l >= 0 else 0
    for t in range(ns):
        i = seen[t]
        if l >= 0 and label[i] == 2:
            pi[i] += dl - d[i]
        label[i] = 0; d[i] = INF

@njit(nogil=True)
def augment(k, l, delta, pred, head, r, mate, e, stats):
    j = l
    while j != k:
        a = pred[j]
        r[a] -= delta
        r[mate[a]] += delta
        stats[5] += 1
        j = head[mate[a]]
    e[k] -= delta
    e[l] += delta
    stats[0] += 1
    stats[6] += delta
    stats[11] -= delta

@njit(nogil=True)
def record(trace, stats):
    t = int(trace[0, 0]) + 1
    if t < trace.shape[0]:
        trace[t, 0] = stats[4]; trace[t, 1] = stats[0]; trace[t, 2] = stats[11]
        trace[0, 0] = t


# === CELL: ssp ==============================================================
@njit(nogil=True)
def successive_shortest_path(first, head, r, c, mate, e, pi, stats, trace):
    n = first.shape[0] - 1
    d = np.full(n, INF, np.int64); label = np.zeros(n, np.int8)
    pred = np.empty(n, np.int64); H = np.empty(n, np.int64)
    pos = np.empty(n, np.int64); seen = np.empty(n, np.int64)
    stats[11] = e[e > 0].sum()
    for k in range(n):
        while e[k] > 0:
            stats[1] += 1
            l, ns = dijkstra(k, 1, first, head, r, c, pi, e, d, label, pred, H, pos, seen, stats)
            if l < 0:
                return 1
            delta = min(e[k], -e[l])
            j = l
            while j != k:
                delta = min(delta, r[pred[j]])
                j = head[mate[pred[j]]]
            update_potentials(l, ns, seen, label, d, pi)
            augment(k, l, delta, pred, head, r, mate, e, stats)
            if stats[0] % 64 == 0:
                record(trace, stats)
    record(trace, stats)
    return 0


# === CELL: capacity scaling =================================================
@njit(nogil=True)
def capacity_scaling(first, head, r, c, mate, e, pi, U, stats, trace):
    n = first.shape[0] - 1
    d = np.full(n, INF, np.int64); label = np.zeros(n, np.int8)
    pred = np.empty(n, np.int64); H = np.empty(n, np.int64)
    pos = np.empty(n, np.int64); seen = np.empty(n, np.int64)
    stats[11] = e[e > 0].sum()
    Delta = 1
    while 2 * Delta <= U:
        Delta *= 2
    while Delta >= 1:
        stats[7] += 1; stats[10] = Delta
        for i in range(n):
            for a in range(first[i], first[i + 1]):
                j = head[a]
                if r[a] >= Delta and c[a] - pi[i] + pi[j] < 0:
                    stats[11] -= max(e[i], 0) + max(e[j], 0)
                    e[i] -= r[a]; e[j] += r[a]
                    stats[11] += max(e[i], 0) + max(e[j], 0)
                    r[mate[a]] += r[a]; r[a] = 0
                    stats[8] += 1
        T = 0
        for i in range(n):
            if e[i] <= -Delta:
                T += 1
        for k in range(n):
            while e[k] >= Delta and T > 0:
                stats[1] += 1
                l, ns = dijkstra(k, Delta, first, head, r, c, pi, e, d, label, pred, H, pos, seen, stats)
                update_potentials(l, ns, seen, label, d, pi)
                if l < 0:
                    stats[2] += 1
                    break
                augment(k, l, Delta, pred, head, r, mate, e, stats)
                if e[l] > -Delta:
                    T -= 1
                if stats[0] % 64 == 0:
                    record(trace, stats)
        record(trace, stats)
        Delta //= 2
    return 0 if stats[11] == 0 else 1


# === CELL: driver ===========================================================
STAT_NAMES = ["augmentations", "sp_calls", "sp_failed", "nodes_permanent", "arcs_examined",
              "path_arcs", "flow_augmented", "phases", "saturations", "unused", "last_Delta",
              "excess_left"]

def solve(inst, net, algorithm, stats=None):
    r = net["r0"].copy()
    e = inst["b"].copy()
    pi = np.zeros(inst["n"], dtype=np.int64)
    stats = np.zeros(len(STAT_NAMES), dtype=np.int64) if stats is None else stats
    trace = np.zeros((200001, 3), dtype=np.float64)
    args = (net["first"], net["head"], r, net["c"], net["mate"], e, pi)
    t0 = time.perf_counter()
    if algorithm == "SSP":
        code = successive_shortest_path(*args, stats, trace)
    else:
        U = int(max(np.abs(inst["b"]).max(), inst["u"].max()))
        code = capacity_scaling(*args, U, stats, trace)
    seconds = time.perf_counter() - t0
    x = r[net["rev"]]
    m = net["m"]
    out = dict(instance=inst["name"], algorithm=algorithm,
               status="optimal" if code == 0 else "infeasible", seconds=seconds,
               objective=int((x[:m] * inst["c"]).sum()) + inst["low_cost"],
               artificial_flow=int(x[m:].sum()))
    out.update({s: int(v) for s, v in zip(STAT_NAMES, stats) if s != "unused"})
    tr = trace[1:int(trace[0, 0]) + 1]
    out["trace"] = pd.DataFrame(tr, columns=["arcs_examined", "augmentations", "excess"])
    return out, x, pi, r


# === CELL: verify ===========================================================
def verify_solution(inst, net, x, pi, r):
    n, m = inst["n"], net["m"]
    xr = x[:m]
    capacity_ok = bool(np.all(xr >= 0) and np.all(xr <= inst["u"]))
    balance = (np.bincount(inst["tail"], weights=xr, minlength=n)
               - np.bincount(inst["head"], weights=xr, minlength=n))
    balance_ok = bool(np.array_equal(balance.astype(np.int64), inst["b"]) and x[m:].sum() == 0)
    tail = np.repeat(np.arange(n), np.diff(net["first"]))
    reduced = net["c"] - pi[tail] + pi[net["head"]]
    reduced_cost_ok = bool(np.all(reduced[r > 0] >= 0))
    return dict(capacity_ok=capacity_ok, balance_ok=balance_ok, reduced_cost_ok=reduced_cost_ok)


def ortools_reference(inst):
    from ortools.graph.python import min_cost_flow
    smcf = min_cost_flow.SimpleMinCostFlow()
    smcf.add_arcs_with_capacity_and_unit_cost(inst["tail"], inst["head"], inst["u"], inst["c"])
    smcf.set_nodes_supplies(np.arange(inst["n"]), inst["b"])
    t0 = time.perf_counter()
    status = smcf.solve()
    seconds = time.perf_counter() - t0
    if status != smcf.OPTIMAL:
        return None, seconds
    return int(smcf.optimal_cost()) + inst["low_cost"], seconds
