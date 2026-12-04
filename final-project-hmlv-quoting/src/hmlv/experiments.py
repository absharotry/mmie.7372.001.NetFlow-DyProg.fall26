"""E2 (averages vs exact cost) and E3/E4 (due dates) over the core jobs; one CSV row per job (and due date)."""
import csv
import time
import zlib
from pathlib import Path

import numpy as np

from . import m2
from .data import RESULTS, core_paths, rel
from .generator import build_instance, fastest_route, set_due_dates
from .models import route_AP, route_value, solve_m0, solve_m1
from .registry import SCENARIOS, params
from .simulate import simulate

FACTORS = (1.1, 1.3, 1.5)


def _write(rows, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def dominated_share(job):
    n = d = 0
    for L in job.layers:
        for o in L:
            n += 1
            for w in L:
                if w is o:
                    continue
                le = (w.c_visit <= o.c_visit and w.p >= o.p and w.cam_cost <= o.cam_cost
                      and w.time_avg + w.wait_mean <= o.time_avg + o.wait_mean and w.tool_wait <= o.tool_wait)
                lt = (w.c_visit < o.c_visit or w.p > o.p or w.cam_cost < o.cam_cost
                      or w.time_avg + w.wait_mean < o.time_avg + o.wait_mean or w.tool_wait < o.tool_wait)
                if le and lt:
                    d += 1
                    break
    return d / n


def run_e2(scenario="C_default", n_sim=4000, instances=None, out=RESULTS, verbose=True):
    """M0 vs M1 per job: under-quote, VSS, route change, solve time, on-time preview, expert placement."""
    par = params(**SCENARIOS[scenario])
    rows, t0 = [], time.time()
    for path in core_paths(instances):
        inst, jobs, _ = build_instance(path, par)
        set_due_dates(jobs)
        for j in jobs:
            ts = time.perf_counter()
            r0, est0 = solve_m0(j)
            m1 = solve_m1(j)
            t_solve = time.perf_counter() - ts
            r1 = m1["route"]
            true0 = route_value(j, r0)
            fast = fastest_route(j)[0]
            row = dict(instance=inst, job=j.name, steps=j.K, options=sum(len(L) for L in j.layers),
                       log10_routes=round(float(np.log10(j.n_routes())), 2), material=round(j.material, 1),
                       complexity=j.complexity, m0_estimate=est0, m0_true=true0, m1_total=m1["total"],
                       rule5_quote=1.05 * est0,
                       under_m0=(true0 - est0) / true0, err_rule5=(1.05 * est0 - true0) / true0,
                       vss=(true0 - m1["total"]) / m1["total"],
                       steps_changed=sum(a is not b for a, b in zip(r0, r1)),
                       P_m0=route_AP(j, r0)[1], P_m1=route_AP(j, r1)[1],
                       fastest_is_cheapest=all(a is b for a, b in zip(fast, r1)),
                       dominated=dominated_share(j), labels=m1["labels"], solve_s=t_solve, t_fast=j.t_fast)
            for tag, r in (("m0", r0), ("m1", r1)):
                sim = simulate(j, r, r, n=n_sim, seed=zlib.crc32(j.name.encode()))
                row[f"mean_time_{tag}"] = sim["time"].mean()
                for f in FACTORS:
                    row[f"ontime_{tag}_{f}"] = (sim["time"] <= f * j.t_fast).mean()
            third = max(1, j.K // 3)
            for tag, r in (("m0", r0), ("m1", r1)):
                for pos, sl in (("first", slice(0, third)), ("last", slice(j.K - third, j.K))):
                    seg = r[sl]
                    row[f"expert_{pos}_{tag}"] = sum(o.level == "expert" for o in seg) / len(seg)
            rows.append(row)
    path = Path(out) / f"e2_core_{scenario}.csv"
    _write(rows, path)
    if verbose:
        print(f"E2 {scenario}: {len(rows)} jobs in {time.time() - t0:.0f}s -> {rel(path)}")
    return path


def _metrics(sim, due, kappa):
    late = np.maximum(sim["time"] - due, 0)
    return {"cost": sim["cost"].mean(), "total": (sim["cost"] + kappa * late).mean(),
            "ontime": (sim["time"] <= due).mean(), "late_h": late.mean(), "switch": sim["switches"].mean()}


def run_e3(scenario="C_default", delta=0.25, n_sim=4000, instances=None, out=RESULTS, verbose=True):
    """Fixed routes (M0, M1, fastest, mean-sd) vs M2 penalty and M2 service at 1.1/1.3/1.5 x fastest."""
    par = params(**SCENARIOS[scenario])
    kappa, alpha = par["late_penalty"], par["alpha"]
    rows, t0 = [], time.time()
    for path in core_paths(instances):
        inst, jobs, _ = build_instance(path, par)
        set_due_dates(jobs)
        for j in jobs:
            seed = zlib.crc32(j.name.encode())
            net = m2.Net(j, delta)
            routes = {"m0": solve_m0(j)[0], "m1": solve_m1(j)["route"], "fast": fastest_route(j)[0],
                      "msd": m2.mean_std_route(j)}
            fixed = {k: m2.simulate_policy(net, m2.route_policy(net, r), -1, n_sim, seed) for k, r in routes.items()}
            for f in FACTORS:
                due = f * j.t_fast
                row = dict(instance=inst, job=j.name, steps=j.K, options=net.N, factor=f, due=due, t_fast=j.t_fast)
                for k, sim in fixed.items():
                    for key, v in _metrics(sim, due, kappa).items():
                        row[f"{k}_{key}"] = v
                ts = time.perf_counter()
                sp = m2.solve(net, due, "penalty", kappa=kappa)
                row["m2p_solve_s"] = time.perf_counter() - ts
                row["m2p_dp"] = sp["value"]
                for key, v in _metrics(m2.simulate_policy(net, sp["pol"], sp["TG"], n_sim, seed), due, kappa).items():
                    row[f"m2p_{key}"] = v
                ts = time.perf_counter()
                ss = m2.solve_service(net, due, alpha)
                row["m2s_solve_s"] = time.perf_counter() - ts
                row["m2s_lam"], row["m2s_feasible"], row["m2s_dp_ontime"] = ss["lam"], ss["feasible"], 1 - ss["p_late"]
                for key, v in _metrics(m2.simulate_policy(net, ss["pol"], ss["TG"], n_sim, seed), due, kappa).items():
                    row[f"m2s_{key}"] = v
                rows.append(row)
        if verbose:
            print(f"  {inst}: {len(rows)} rows, {time.time() - t0:.0f}s", flush=True)
    path = Path(out) / f"e3_due_{scenario}.csv"
    _write(rows, path)
    if verbose:
        print(f"E3 {scenario}: {len(rows)} rows in {time.time() - t0:.0f}s -> {rel(path)}")
    return path


SWEEP_A = (1.0, 0.75, 0.5)        # share of the skilled hours the standalone quotes use
SWEEP_B = (1.0, 0.75, 0.5, 0.25, 0.1)  # share of the expert hours the jobs use when skilled hours are free
ASSUMED = {"experienced": 20.0, "expert": 60.0}


def _price_or_nan(s, caps, level):
    """Price on a level's hours; undefined (NaN) when its cap is zero, since any price above the gain from one hour fits."""
    if level not in caps:
        return 0.0
    return float(s["prices"][level]) if caps[level] > 1e-9 else float("nan")


def run_e5(scenario="C_default", instances=None, out=RESULTS, verbose=True):
    """Each instance as one week of quotes sharing skilled hours (column generation).
    Sweep A caps experienced and expert hours at a share of what the standalone quotes ($20/$60) use;
    sweep B caps expert hours only, at a share of what the jobs use when skilled hours are free."""
    from . import mcf
    par = mcf.base_params(**SCENARIOS[scenario])
    runs, jobs_rows, t0 = [], [], time.time()
    levels_code = {"novice": "N", "experienced": "X", "expert": "E"}

    def route_of(j, prices):
        jy = mcf.reprice(j, prices)
        return mcf.route_index(jy, solve_m1(jy)["route"])

    for path in core_paths(instances):
        inst, jobs, _ = build_instance(path, par)
        alone = [route_of(j, ASSUMED) for j in jobs]
        free = [route_of(j, {}) for j in jobs]
        hours = lambda routes: {l: sum(mcf.route_hours(j, mcf.route_at(j, r))[l] for j, r in zip(jobs, routes))
                                for l in mcf.SKILLED}
        cash = lambda routes: sum(route_value(j, mcf.route_at(j, r)) for j, r in zip(jobs, routes))
        use_alone, use_free = hours(alone), hours(free)
        cases = [("A", f, {l: f * use_alone[l] for l in mcf.SKILLED}) for f in SWEEP_A]
        cases += [("B", f, {"expert": f * use_free["expert"]}) for f in SWEEP_B]

        def job_rows(sweep, f, routes):
            for j, r in zip(jobs, routes):
                lv = "".join(levels_code[o.level] for o in mcf.route_at(j, r))
                jobs_rows.append(dict(instance=inst, sweep=sweep, share=f, job=j.name, steps=j.K, levels=lv))

        job_rows("alone", None, alone)
        job_rows("free", None, free)
        for sweep, f, caps in cases:
            s = mcf.solve_batch(jobs, caps, seeds=[ASSUMED])
            row = dict(instance=inst, jobs=len(jobs), sweep=sweep, share=f,
                       cap_experienced=caps.get("experienced", np.nan), cap_expert=caps["expert"],
                       alone_experienced=use_alone["experienced"], alone_expert=use_alone["expert"],
                       free_expert=use_free["expert"], alone_cost=cash(alone), free_cost=cash(free),
                       lp=s["lp"], bound=s["bound"], ip=s["ip"], gap=(s["ip"] - s["lp"]) / s["lp"],
                       price_experienced=_price_or_nan(s, caps, "experienced"), price_expert=_price_or_nan(s, caps, "expert"),
                       used_experienced=hours(s["routes"])["experienced"],
                       used_expert=hours(s["routes"])["expert"],
                       overtime=float(max(s["ip_overtime"].max(), s["lp_overtime"].max())),
                       split_jobs=s["split_jobs"], rounds=s["rounds"], exact_rounds=s["exact_rounds"],
                       columns=s["columns"], mip_status=s["mip_status"], seconds=s["seconds"])
            runs.append(row)
            job_rows(sweep, f, s["routes"])
            if verbose:
                print(f"  {inst} {sweep} {f:4.2f}: prices X {row['price_experienced']:7.2f} E {row['price_expert']:7.2f}"
                      f"  gap {row['gap']:.2%}  split {row['split_jobs']}  {s['seconds']:.0f}s", flush=True)
    Path(out).mkdir(parents=True, exist_ok=True)
    p1, p2 = Path(out) / f"e5_batch_{scenario}.csv", Path(out) / f"e5_routes_{scenario}.csv"
    _write(runs, p1)
    _write(jobs_rows, p2)
    if verbose:
        print(f"E5 {scenario}: {len(runs)} runs in {time.time() - t0:.0f}s -> {rel(p1)}, {rel(p2)}")
    return p1
