"""Monte Carlo reference for a policy (first-start route, restart route): pass/rework/scrap,
lognormal run times, operator waits, moves, setup savings, CAM on first use,
missing tools arriving at a fixed time after release, material per start."""
import numpy as np


def _lognormal(rng, mean, cv, size):
    s2 = np.log1p(cv ** 2)
    return rng.lognormal(np.log(mean) - s2 / 2, np.sqrt(s2), size)


def simulate(job, first, restart, n=10_000, seed=0):
    par, K = job.par, job.K
    rho, beta = par["rho"], par["beta"]
    rng = np.random.default_rng(seed)
    U = []
    for o in list(first) + list(restart):
        if all(o is not q for q in U):
            U.append(o)
    uid = lambda o: next(i for i, q in enumerate(U) if q is o)
    r1 = np.array([uid(o) for o in first]); r2 = np.array([uid(o) for o in restart])
    f = lambda attr: np.array([getattr(o, attr) for o in U], dtype=float)
    setup_h, setup_c, run_h, run_c = f("setup_h"), f("setup_cost"), f("run_h"), f("run_cost")
    cv, wait_mean, tool, cam, r = f("cv"), f("wait_mean"), f("tool_wait"), f("cam_cost"), f("r")
    mach = np.array([o.machine for o in U]); lev = np.array([par["levels"].index(o.level) for o in U])
    rate = run_c / run_h
    lab_share = f("labor_run_h") / run_h

    cost = np.full(n, job.material); time = np.zeros(n)
    hours = np.zeros((len(par["levels"]), n))  # operator hours by level
    k = np.zeros(n, int); start = np.ones(n, int); prev = np.full(n, -1)
    done = np.zeros(n, bool)
    programmed = np.zeros((len(U), n), bool)
    idx_all = np.arange(n)
    while not done.all():
        a = idx_all[~done]
        kk = k[a]
        opt = np.where(start[a] == 1, r1[kk], r2[kk])
        pv = prev[a]
        has_prev = pv >= 0
        pvs = np.where(has_prev, pv, 0)
        same_m = has_prev & (mach[pvs] == mach[opt])
        same_ml = same_m & (lev[pvs] == lev[opt])
        cost[a] += np.where(has_prev & ~same_m, par["move_cost"], 0.0)
        time[a] += np.where(has_prev & ~same_m, par["move_hours"], 0.0)
        need_wait = ~same_ml & (wait_mean[opt] > 0)
        w = np.zeros(len(a))
        if need_wait.any():
            w[need_wait] = rng.exponential(wait_mean[opt[need_wait]])
        time[a] += w
        time[a] = np.maximum(time[a], tool[opt])
        new_cam = (cam[opt] > 0) & ~programmed[opt, a]
        cost[a] += np.where(new_cam, cam[opt], 0.0); programmed[opt[new_cam], a[new_cam]] = True
        sf =np.where(same_m, 1 - par["same_machine_setup_saving"], 1.0)
        time[a] += sf * setup_h[opt]; cost[a] += sf * setup_c[opt]
        hours[lev[opt], a] += sf * setup_h[opt]
        in_visit = np.ones(len(a), bool); first_attempt = np.ones(len(a), bool)
        passed = np.zeros(len(a), bool); scrapped = np.zeros(len(a), bool)
        while in_visit.any():
            b = np.flatnonzero(in_visit)
            ob = opt[b]
            length = np.where(first_attempt[b], 1.0, beta)
            dur = length * _lognormal(rng, run_h[ob], cv[ob], len(b))
            time[a[b]] += dur; cost[a[b]] += dur * rate[ob]
            hours[lev[ob], a[b]] += dur * lab_share[ob]
            u = rng.random(len(b))
            ok = u < r[ob]
            rework = ~ok & (rng.random(len(b)) < rho)
            passed[b[ok]] = True
            scrapped[b[~ok & ~rework]] = True
            in_visit[b[ok | ~rework]] = False
            first_attempt[b] = False
        pa, sa = a[passed], a[scrapped]
        k[pa] += 1; prev[pa] = opt[passed]
        done[pa[k[pa] == job.K]] = True
        k[sa] = 0; prev[sa] = -1; start[sa] += 1; cost[sa] += job.material
    return {"cost": cost, "time": time, "starts": start,
            "hours": {l: hours[i] for i, l in enumerate(par["levels"])}}


def summarize(sim, due=None):
    c, t = sim["cost"], sim["time"]
    out = {"mean_cost": c.mean(), "ci_cost": 1.96 * c.std(ddof=1) / np.sqrt(len(c)),
           "mean_time": t.mean(), "p_scrap": (sim["starts"] > 1).mean()}
    if due is not None:
        out["on_time"] = (t <= due).mean()
        out["late_hours"] = np.maximum(t - due, 0).mean()
    return out
