"""CS3 Mac run: solve one or more datasets with SSP and/or capacity scaling, one result file per run.

  python3 run_dataset.py vision SSP --rep 1 2      # datasets and algorithms in any order; default both algorithms, reps 1 2 3
  python3 run_dataset.py grid5 griden road         # several datasets in one process
  python3 run_dataset.py --ortools                 # OR-Tools reference objectives (all datasets)
  python3 run_dataset.py --status                  # one line per dataset and algorithm
  python3 run_dataset.py --check                   # data files, packages, compile and solve the AMO Fig 9.10 example

Each finished run is saved as <results>/runs_<dataset>_<alg>_rep<k>.csv and is skipped next time.
A run that is stopped part-way restarts from the beginning.
"""
import argparse, datetime, gc, glob, os, platform, re, subprocess, sys, threading, time
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
from mcf_core import (read_dimacs_mcf, build_residual_network, solve, verify_solution,
                      ortools_reference, STAT_NAMES)

HERE = os.path.dirname(os.path.abspath(__file__))
DATASETS = ["grid5", "griden", "netgen3", "road", "goto", "vision"]
ALGORITHMS = ["SSP", "CS"]
TZ = ZoneInfo("America/Chicago")


def now(fmt="%Y-%m-%d %H:%M:%S"):
    return datetime.datetime.now(TZ).strftime(fmt)


def hms(s):
    s = int(s)
    return f"{s // 3600}h{s % 3600 // 60:02d}m" if s >= 3600 else f"{s // 60}m{s % 60:02d}s"


def warm_up():
    toy = dict(name="toy", n=4, m=5, tail=np.array([0, 0, 1, 1, 2]), head=np.array([1, 2, 2, 3, 3]),
               c=np.array([2, 2, 1, 3, 1]), u=np.array([4, 2, 2, 3, 5]), b=np.array([4, 0, 0, -4]),
               low_cost=0)
    net = build_residual_network(toy)
    for alg in ALGORITHMS:
        assert solve(toy, net, alg)[0]["objective"] == 14


def pid_alive(pid):
    out = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
    return "run_dataset" in out


def write_atomic(df, path):
    tmp = path + ".tmp"
    df.to_csv(tmp, index=False)
    os.replace(tmp, path)


def run(args, datasets, algorithms):
    res = args.results
    for sub in ("traces", "progress"):
        os.makedirs(os.path.join(res, sub), exist_ok=True)
    key = lambda name, alg, rep: f"{name}_{alg}_rep{rep}"
    todo = [(name, rep, alg) for name in datasets for rep in args.rep for alg in algorithms
            if not os.path.exists(os.path.join(res, f"runs_{key(name, alg, rep)}.csv"))]
    if not todo:
        print(f"{now()}  nothing to do: {' '.join(datasets)} {' '.join(algorithms)} reps {args.rep} already finished")
        return
    warm_up()
    loaded = None
    for name, rep, alg in todo:
        k = key(name, alg, rep)
        out_csv = os.path.join(res, f"runs_{k}.csv")
        pid_file = os.path.join(res, "progress", k + ".pid")
        if os.path.exists(out_csv):
            continue
        if os.path.exists(pid_file) and pid_alive(int(open(pid_file).read() or 0)):
            print(f"{now()}  skip {k}: already running in another process")
            continue
        with open(pid_file, "w") as f:
            f.write(str(os.getpid()))
        log_path = os.path.join(res, "progress", k + ".csv")
        if os.path.exists(log_path):
            os.remove(log_path)
        if loaded is None or loaded["name"] != name:
            loaded = None; gc.collect()
            t0 = time.perf_counter()
            inst = read_dimacs_mcf(os.path.join(args.data, name + ".txt"))
            t_read = time.perf_counter() - t0
            t0 = time.perf_counter()
            net = build_residual_network(inst)
            loaded = dict(name=name, inst=inst, net=net, t_read=t_read, t_build=time.perf_counter() - t0)
            print(f"{now()}  loaded {name}: n={inst['n']:,} m={inst['m']:,} "
                  f"(read {t_read:.1f} s, build {loaded['t_build']:.1f} s)", flush=True)
        inst, net = loaded["inst"], loaded["net"]
        supply = int(inst["b"][inst["b"] > 0].sum())
        stats = np.zeros(len(STAT_NAMES), dtype=np.int64)
        finished = threading.Event()
        start = time.perf_counter()

        def monitor():
            with open(log_path, "w") as f:
                f.write("time,seconds,augmentations,excess_left,supply,Delta,arcs_examined\n")
                while True:
                    f.write(f"{now()},{time.perf_counter() - start:.0f},{stats[0]},{stats[11]},"
                            f"{supply},{stats[10]},{stats[4]}\n")
                    f.flush()
                    if finished.wait(args.every):
                        break

        th = threading.Thread(target=monitor, daemon=True); th.start()
        print(f"{now()}  start {name} {alg} rep {rep}", flush=True)
        out, x, pi, r = solve(inst, net, alg, stats)
        finished.set(); th.join()
        trace = out.pop("trace")
        if out["status"] == "optimal":
            out.update(verify_solution(inst, net, x, pi, r))
        out.update(rep=rep, read_seconds=loaded["t_read"], build_seconds=loaded["t_build"],
                   finished_at=now(), machine=platform.node())
        if rep == 1:
            write_atomic(trace, os.path.join(res, "traces", f"{name}_{alg}.csv"))
        write_atomic(pd.DataFrame([out]), out_csv)
        os.remove(pid_file)
        ok = all(out.get(c, False) for c in ("capacity_ok", "balance_ok", "reduced_cost_ok"))
        took = f"{out['seconds']:.1f} s" + (f" ({hms(out['seconds'])})" if out["seconds"] >= 60 else "")
        print(f"{now()}  done  {name} {alg} rep {rep}: {out['status']} in {took}, "
              f"{out['augmentations']:,} augmentations, objective {out['objective']:,}, "
              f"checks {'ok' if ok else 'FAILED'}", flush=True)
        del x, pi, r


def references(args, datasets):
    path = os.path.join(args.results, "ortools_reference.csv")
    os.makedirs(args.results, exist_ok=True)
    ref = pd.read_csv(path).set_index("instance")["ortools_objective"].to_dict() if os.path.exists(path) else {}
    for name in datasets:
        if name in ref:
            continue
        print(f"{now()}  OR-Tools {name} ...", flush=True)
        inst = read_dimacs_mcf(os.path.join(args.data, name + ".txt"))
        obj, sec = ortools_reference(inst)
        ref[name] = obj
        write_atomic(pd.Series(ref, name="ortools_objective").rename_axis("instance").reset_index(), path)
        print(f"{now()}  OR-Tools {name}: {obj:,} ({sec:.1f} s)", flush=True)
        del inst; gc.collect()


def status(args):
    res = args.results
    files = sorted(glob.glob(os.path.join(res, "runs_*_rep*.csv")))
    runs = pd.concat([pd.read_csv(f) for f in files]) if files else pd.DataFrame(
        columns=["instance", "algorithm", "rep", "seconds", "objective"])
    ref_path = os.path.join(res, "ortools_reference.csv")
    ref = pd.read_csv(ref_path).set_index("instance")["ortools_objective"].to_dict() if os.path.exists(ref_path) else {}
    cloud = {}
    cloud_files = glob.glob(os.path.join(args.compare, "runs_*.csv")) if args.compare else []
    if cloud_files:
        c = pd.concat([pd.read_csv(f) for f in cloud_files])
        cloud = c.groupby(["instance", "algorithm"]).seconds.median().to_dict()
    ps = subprocess.run(["ps", "-axo", "command="], capture_output=True, text=True).stdout
    lanes = sorted(set(re.findall(r"bash \S*run_on_mac\.sh (lane\d)", ps)))

    print(f"CS3 Mac run - {now()} (US Central)   results: {os.path.relpath(res)}")
    print(f"{'dataset':8} {'alg':4} {'done':5} {'median':>9} {'cloud':>9}  {'checks':7} now")
    total_done = 0
    for name in DATASETS:
        for alg in ALGORITHMS:
            d = runs[(runs.instance == name) & (runs.algorithm == alg)]
            total_done += len(d)
            med = hms(d.seconds.median()) if len(d) and d.seconds.median() >= 60 else (
                f"{d.seconds.median():.1f}s" if len(d) else "")
            cm = cloud.get((name, alg))
            cm = "" if cm is None else (hms(cm) if cm >= 60 else f"{cm:.1f}s")
            checks = ""
            if len(d):
                flag = lambda col: d[col].fillna(False).astype(bool)
                good = (d.status.eq("optimal") & flag("capacity_ok") & flag("balance_ok")
                        & flag("reduced_cost_ok") & d.artificial_flow.eq(0))
                if name in ref:
                    good &= d.objective.eq(ref[name])
                checks = ("ok" if name in ref else "ok*") if good.all() else "FAILED"
            notes = []
            for pid_file in sorted(glob.glob(os.path.join(res, "progress", f"{name}_{alg}_rep*.pid"))):
                rep = re.search(r"rep(\d+)\.pid$", pid_file).group(1)
                prog = os.path.join(res, "progress", f"{name}_{alg}_rep{rep}.csv")
                p = pd.read_csv(prog).iloc[-1] if os.path.exists(prog) else None
                alive = pid_alive(int(open(pid_file).read() or 0))
                if p is None:
                    notes.append(f"rep {rep} loading" if alive else f"rep {rep} interrupted")
                    continue
                left = 100 * p.excess_left / p.supply if p.supply else 0
                delta = f", Delta {int(p.Delta):,}" if alg == "CS" else ""
                if alive:
                    notes.append(f"rep {rep} running {hms(p.seconds)}: {int(p.augmentations):,} augmentations, "
                                 f"excess {left:.1f}% of supply{delta} (at {p.time[11:16]})")
                else:
                    notes.append(f"rep {rep} interrupted after {hms(p.seconds)} (restarts from the beginning)")
            print(f"{name:8} {alg:4} {len(d)}/3   {med:>9} {cm:>9}  "
                  f"{checks:7} {'; '.join(notes)}")
    print(f"\nfinished runs: {total_done}/36   OR-Tools references: {len(ref)}/6   "
          f"lanes running: {' '.join(lanes) if lanes else 'none'}")
    if len(ref) < len(DATASETS) and total_done:
        print("checks: ok = certificate passed and objective equals OR-Tools; ok* = certificate passed, OR-Tools not yet run")
    for log in sorted(glob.glob(os.path.join(res, "logs", "*.log"))):
        text = open(log, errors="replace").read()
        if "Traceback" in text or "Killed" in text:
            print(f"!! an error was logged in {os.path.relpath(log)} - open it to see what happened")


def check(args):
    missing = [n for n in DATASETS if not os.path.exists(os.path.join(args.data, n + ".txt"))]
    if missing:
        sys.exit(f"missing data files in {args.data}: {', '.join(m + '.txt' for m in missing)}")
    import numba, ortools
    warm_up()
    print(f"ok: Python {platform.python_version()}, numpy {np.__version__}, pandas {pd.__version__}, "
          f"numba {numba.__version__}, ortools {ortools.__version__}, {platform.platform()}; "
          f"data in {os.path.relpath(args.data)}; AMO Fig 9.10 example solved (cost 14)")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="CS3 Mac run: SSP vs capacity scaling, one dataset at a time")
    p.add_argument("names", nargs="*", help=f"datasets ({' '.join(DATASETS)}) and algorithms (SSP CS)")
    p.add_argument("--rep", type=int, nargs="+", default=[1, 2, 3])
    p.add_argument("--data", default=os.path.join(HERE, "Data"))
    p.add_argument("--results", default=os.path.join(HERE, "mac_run_results"))
    p.add_argument("--compare", default=os.path.join(HERE, "full_run_results"),
                   help="earlier results whose median times --status shows in the 'cloud' column")
    p.add_argument("--every", type=float, default=60, help="seconds between progress lines")
    p.add_argument("--ortools", action="store_true")
    p.add_argument("--status", action="store_true")
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    bad = [n for n in a.names if n not in DATASETS + ALGORITHMS]
    if bad:
        p.error(f"unknown name(s): {', '.join(bad)}")
    ds = [n for n in a.names if n in DATASETS]
    algs = [n for n in a.names if n in ALGORITHMS] or ALGORITHMS
    if a.status:
        status(a)
    elif a.check:
        check(a)
    elif a.ortools:
        references(a, ds or DATASETS)
    elif ds:
        run(a, ds, algs)
    else:
        p.error("name at least one dataset, or use --status, --check or --ortools")
