"""CS3 full run (no time limits): successive shortest path vs capacity scaling.
Usage:  python3 run_full_study.py --data <folder with the six .txt files> --results <output folder>
Needs:  numpy, pandas, numba (and ortools for --ortools)."""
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


# === runner: full study without time limits ================================
import argparse, json, threading, datetime, gc, sys
from zoneinfo import ZoneInfo

def now():
    return datetime.datetime.now(ZoneInfo("America/Chicago")).strftime("%Y-%m-%d %H:%M:%S")

def warm_up():
    toy = dict(name="toy", n=4, m=5, tail=np.array([0, 0, 1, 1, 2]), head=np.array([1, 2, 2, 3, 3]),
               c=np.array([2, 2, 1, 3, 1]), u=np.array([4, 2, 2, 3, 5]), b=np.array([4, 0, 0, -4]),
               low_cost=0)
    net = build_residual_network(toy)
    for alg in ("SSP", "CS"):
        assert solve(toy, net, alg)[0]["objective"] == 14

def run(args):
    os.makedirs(os.path.join(args.results, "traces"), exist_ok=True)
    os.makedirs(os.path.join(args.results, "progress"), exist_ok=True)
    runs_csv = os.path.join(args.results, f"runs_{'_'.join(args.algorithms)}.csv")
    done = set()
    if os.path.exists(runs_csv):
        old = pd.read_csv(runs_csv)
        done = set(zip(old.instance, old.algorithm, old.rep))
    records = pd.read_csv(runs_csv).to_dict("records") if done else []
    warm_up()
    long = [n for n in args.long if n in args.instances]
    plan = [(rep, name) for name in args.instances if name not in long for rep in range(1, args.reps + 1)]
    plan += [(rep, name) for rep in range(1, args.reps + 1) for name in long]
    cache = {}
    for rep, name in plan:
        for alg in args.algorithms:
            if (name, alg, rep) in done:
                continue
            if cache.get("name") != name:
                cache.clear(); gc.collect()
                t0 = time.perf_counter()
                inst = read_dimacs_mcf(os.path.join(args.data, name + ".txt"))
                t_read = time.perf_counter() - t0
                t0 = time.perf_counter()
                net = build_residual_network(inst)
                cache.update(name=name, inst=inst, net=net, t_read=t_read, t_build=time.perf_counter() - t0)
            inst, net = cache["inst"], cache["net"]
            stats = np.zeros(len(STAT_NAMES), dtype=np.int64)
            log_path = os.path.join(args.results, "progress", f"{name}_{alg}_rep{rep}.csv")
            finished = threading.Event()
            start = time.perf_counter()

            def monitor():
                with open(log_path, "w") as f:
                    f.write("time,seconds,augmentations,excess_left,Delta,arcs_examined\n")
                    while not finished.wait(args.every):
                        f.write(f"{now()},{time.perf_counter() - start:.0f},{stats[0]},{stats[11]},"
                                f"{stats[10]},{stats[4]}\n")
                        f.flush()

            th = threading.Thread(target=monitor, daemon=True); th.start()
            print(f"{now()}  start {name} {alg} rep {rep}", flush=True)
            out, x, pi, r = solve(inst, net, alg, stats)
            finished.set(); th.join()
            trace = out.pop("trace")
            if out["status"] == "optimal":
                out.update(verify_solution(inst, net, x, pi, r))
            out.update(rep=rep, read_seconds=cache["t_read"], build_seconds=cache["t_build"],
                       finished_at=now(), machine=platform.node())
            if rep == 1:
                trace.to_csv(os.path.join(args.results, "traces", f"{name}_{alg}.csv"), index=False)
            records.append(out)
            pd.DataFrame(records).to_csv(runs_csv, index=False)
            print(f"{now()}  done  {name} {alg} rep {rep}: {out['status']} {out['seconds']:.1f} s, "
                  f"{out['augmentations']:,} augmentations, objective {out['objective']:,}", flush=True)
            del x, pi, r

def references(args):
    path = os.path.join(args.results, "ortools_reference.csv")
    ref = pd.read_csv(path).set_index("instance")["ortools_objective"].to_dict() if os.path.exists(path) else {}
    for name in args.instances:
        if name in ref:
            continue
        inst = read_dimacs_mcf(os.path.join(args.data, name + ".txt"))
        obj, sec = ortools_reference(inst)
        ref[name] = obj
        pd.Series(ref, name="ortools_objective").rename_axis("instance").to_csv(path)
        print(f"{now()}  OR-Tools {name}: {obj:,} ({sec:.1f} s)", flush=True)
        del inst; gc.collect()

if __name__ == "__main__":
    p = argparse.ArgumentParser(description="CS3 full run: SSP vs capacity scaling, no time limits")
    p.add_argument("--data", default="Data")
    p.add_argument("--results", default="full_run_results")
    p.add_argument("--algorithms", nargs="+", default=["SSP", "CS"])
    p.add_argument("--instances", nargs="+",
                   default=["grid5", "griden", "netgen3", "road", "goto", "vision"])
    p.add_argument("--long", nargs="*", default=["vision"],
                   help="instances whose repetitions run last (after rep 1 of everything else)")
    p.add_argument("--reps", type=int, default=3)
    p.add_argument("--every", type=float, default=60, help="seconds between progress lines")
    p.add_argument("--ortools", action="store_true", help="only compute OR-Tools reference objectives")
    a = p.parse_args()
    references(a) if a.ortools else run(a)
