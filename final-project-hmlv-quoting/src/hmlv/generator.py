"""FJSPLib instance -> layered job networks (one node per step, machine, operator level). Seeded per instance."""
import os
import zlib
import statistics as st
import numpy as np

from .fjsp_reader import read_fjsp
from .registry import params as default_params


class Option:
    __slots__ = ("step", "machine", "level", "tier", "t_base", "run_h", "labor_run_h", "setup_h",
                 "w_mach", "w_lab", "attended", "r", "e", "p", "setup_cost", "run_cost",
                 "cam_cost", "tool_wait", "cv", "wait_mean", "c_visit", "c_avg", "time_avg")

    def key(self):
        return (self.step, self.machine, self.level)


class Job:
    def __init__(self, name, layers, material, complexity, par):
        self.name, self.layers, self.material, self.complexity, self.par = name, layers, material, complexity, par
        self.K = len(layers)
        self.due = None

    # u is None for arcs out of the source
    def arc_cost(self, u, v):
        par = self.par
        if u is None:
            return 0.0
        if u.machine == v.machine:
            return -par["same_machine_setup_saving"] * v.setup_cost
        return par["move_cost"]

    def arc_time_mean(self, u, v):
        par = self.par
        if u is None:
            return v.wait_mean
        t = 0.0
        if u.machine == v.machine:
            t -= par["same_machine_setup_saving"] * v.setup_h
        else:
            t += par["move_hours"]
        if (u.machine, u.level) != (v.machine, v.level):
            t += v.wait_mean
        return t

    def n_routes(self):
        n = 1
        for L in self.layers:
            n *= len(L)
        return n


def _seed(name):
    return zlib.crc32(name.encode()) & 0xFFFFFFFF


def build_instance(path, par=None):
    """Returns (instance_name, jobs, machine_tier)."""
    par = par or default_params()
    name = os.path.splitext(os.path.basename(path))[0]
    rng = np.random.default_rng(_seed(name))
    n_jobs, n_mach, jobs_raw = read_fjsp(path)

    times = [t for j in jobs_raw for s in j for _, t in s if t > 0]
    scale = par["median_option_hours"] / st.median(times)

    # tiers: machines ranked by median relative time, split into thirds (fastest = premium)
    ratios = {}
    for j in jobs_raw:
        for s in j:
            mean = sum(t for _, t in s) / len(s)
            for m, t in s:
                ratios.setdefault(m, []).append(t / mean if mean > 0 else 1.0)
    machines = sorted(ratios, key=lambda m: (st.median(ratios[m]), m))
    tier = {}
    for name_t, chunk in zip(par["tiers"], np.array_split(np.array(machines), 3)):
        for m in chunk:
            tier[int(m)] = name_t
    for m in range(1, n_mach + 1):
        tier.setdefault(m, "standard")
    w_mach = {m: float(rng.uniform(*par["machine_rate"][tier[m]])) for m in range(1, n_mach + 1)}

    jobs = []
    for ji, steps in enumerate(jobs_raw):
        complexity = float(rng.choice(par["complexity_factors"]))
        material = float(rng.uniform(*par["material"]))
        layers = []
        for k, step in enumerate(steps):
            layer = []
            for m, t_raw in step:
                cnc = tier[m] in par["cnc_tiers"]
                cam_cost = float(rng.uniform(*par["cam_hours"]) * par["cam_rate"]) if cnc else 0.0
                tool_wait = float(rng.uniform(*par["tool_wait_hours"])) if rng.random() < par["tool_missing_prob"] else 0.0
                t_base = max(t_raw * scale, par["min_option_hours"])
                for lev in par["levels"]:
                    if lev == "novice" and tier[m] in par["no_novice_on"]:
                        continue
                    o = Option()
                    o.step, o.machine, o.level, o.tier = k, m, lev, tier[m]
                    sp, a = par["speed"][lev], par["attended_share"][tier[m]]
                    o.t_base, o.attended = t_base, a
                    o.run_h = t_base * (1 - a) + t_base * a * sp
                    o.labor_run_h = t_base * a * sp
                    o.setup_h = par["setup_hours"][tier[m]] * sp
                    o.w_mach, o.w_lab = w_mach[m], par["wage"][lev] + par["shadow_price"][lev]
                    o.setup_cost = o.setup_h * (o.w_mach + o.w_lab)
                    o.run_cost = o.run_h * o.w_mach + o.labor_run_h * o.w_lab
                    o.r = min(par["r_base"][lev] * complexity, par["r_cap"])
                    o.e = 1 - (1 - o.r) * par["rho"]  # P(visit ends: pass or scrap)
                    o.p = o.r / o.e                   # P(pass | visit ends)
                    beta = par["beta"]
                    o.c_visit = o.setup_cost + o.run_cost * (1 + beta * (1 / o.e - 1))
                    o.c_avg = o.setup_cost + o.run_cost * (1 + beta * (1 / o.r - 1))  # M0: no scrap
                    o.time_avg = o.setup_h + o.run_h * (1 + beta * (1 / o.r - 1))
                    o.cam_cost, o.tool_wait = cam_cost, tool_wait  # tool_wait = arrival time of a missing tool
                    o.cv, o.wait_mean = par["cv"][lev], par["wait_mean"][lev]
                    layer.append(o)
            layers.append(layer)
        jobs.append(Job(f"{name}-j{ji + 1}", layers, material, complexity, par))
    return name, jobs, tier


def visit_ready(job, u, v, t):
    """Mean-value timing of a visit to v after u finished at t: move, operator wait, tool arrival, setup."""
    sav = job.par["same_machine_setup_saving"]
    if u is None:
        t, setup = t + v.wait_mean, v.setup_h
    elif u.machine == v.machine:
        t, setup = t + (v.wait_mean if u.level != v.level else 0.0), (1 - sav) * v.setup_h
    else:
        t, setup = t + job.par["move_hours"] + v.wait_mean, v.setup_h
    return max(t, v.tool_wait) + setup


def fastest_route(job):
    """Earliest expected finish (forward DP; tools ordered at release). Returns (route, time)."""
    L = job.layers
    f = [visit_ready(job, None, o, 0.0) + o.time_avg - o.setup_h for o in L[0]]
    back = []
    for k in range(1, job.K):
        nf, arg = [], []
        for v in L[k]:
            c = [visit_ready(job, u, v, f[i]) for i, u in enumerate(L[k - 1])]
            i = int(np.argmin(c)); arg.append(i); nf.append(c[i] + v.time_avg - v.setup_h)
        f = nf; back.append(arg)
    i = int(np.argmin(f)); t = f[i]
    idx = [i]
    for arg in reversed(back):
        idx.append(arg[idx[-1]])
    return [L[k][i] for k, i in enumerate(reversed(idx))], t


def fastest_time(job):
    return fastest_route(job)[1]


def set_due_dates(jobs, factor=None):
    for j in jobs:
        j.t_fast = fastest_time(j)
        j.due = (factor or j.par["due_factor"]) * j.t_fast
