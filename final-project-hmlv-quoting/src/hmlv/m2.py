"""M2: due-date DP on a time-expanded network; retry or switch after a reworkable failure.
Penalty version: kappa $ per late hour. Service version: lam per late job, lam by bisection for P(on time) >= alpha.
State: step k, previous option, frontier j (highest step whose CAM is paid), time bucket t.
Visit: move, operator wait, missing-tool arrival (fixed time after release), setup, run attempts.
Past the due date and the last tool arrival the value is linear in time, so it comes from a time-free DP."""
import math
import numpy as np
from numba import njit

from .generator import visit_ready

INF = 1e300


class Net:
    """Job arrays for the compiled kernels. Options are numbered layer by layer; slot N is the source."""

    def __init__(self, job, delta=0.5, route=None, no_onetime=False):
        L = job.layers if route is None else [[o] for o in route]
        par = job.par
        self.job, self.delta, self.opts = job, delta, [o for lay in L for o in lay]
        self.K, self.N = len(L), len(self.opts)
        self.start = np.cumsum([0] + [len(x) for x in L]).astype(np.int64)
        self.layer = np.array([k for k, lay in enumerate(L) for _ in lay], np.int64)
        f = lambda a: np.array([getattr(o, a) for o in self.opts], float)
        self.mach = np.array([o.machine for o in self.opts], np.int64)
        self.lev = np.array([par["levels"].index(o.level) for o in self.opts], np.int64)
        self.setup_c, self.run_c, self.setup_h, self.run_h = f("setup_cost"), f("run_cost"), f("setup_h"), f("run_h")
        self.cv, self.wait, self.r = f("cv"), f("wait_mean"), f("r")
        self.cam = np.zeros(self.N) if no_onetime else f("cam_cost")
        self.R = np.zeros(self.N) if no_onetime else f("tool_wait")
        self.rho, self.beta, self.mat = par["rho"], par["beta"], job.material
        self.move_c, self.move_h, self.sav = par["move_cost"], par["move_hours"], par["same_machine_setup_saving"]
        self.n_mach = int(self.mach.max())
        pf = [_lognormal_pmf(m, c, delta) for m, c in zip(self.run_h, self.cv)]
        pr = [_lognormal_pmf(self.beta * m, c, delta) for m, c in zip(self.run_h, self.cv)]
        S = max(len(p) for p in pf + pr)
        self.pf, self.pr = np.zeros((self.N, S)), np.zeros((self.N, S))
        for i in range(self.N):
            self.pf[i, :len(pf[i])], self.pr[i, :len(pr[i])] = pf[i], pr[i]
        s = np.arange(S) * delta
        self.Ef, self.Er = self.pf @ s, self.pr @ s
        nz = (self.pf > 0) | (self.pr > 0)
        self.lo = np.argmax(nz, axis=1).astype(np.int64)
        self.hi = (S - 1 - np.argmax(nz[:, ::-1], axis=1)).astype(np.int64)
        self.q = np.where(self.wait > 0, 1.0 / (1.0 + self.wait / delta), 1.0)

    def args(self, zero_cost=False):
        z = np.zeros(self.N)
        sc, rc, cam = (z, z, z) if zero_cost else (self.setup_c, self.run_c, self.cam)
        mat, mc = (0.0, 0.0) if zero_cost else (self.mat, self.move_c)
        return (self.K, self.N, self.start, self.layer, self.mach, self.lev, sc, rc, self.setup_h, cam,
                self.wait, self.r, self.rho, self.beta, mat, mc, self.move_h, self.sav, self.Ef, self.Er)

    def grid(self, due):
        T = int(math.floor(due / self.delta + 1e-9))
        return T, max(T, int(math.ceil(self.R.max() / self.delta)) + 1)


def _lognormal_pmf(mean, cv, delta):
    """Bucket s = round(x / delta); mass at 0 moved to 1 so every attempt advances time."""
    s2 = math.log1p(cv * cv); mu = math.log(mean) - s2 / 2; sd = math.sqrt(s2)
    S = int(math.exp(mu + 6 * sd) / delta) + 2
    edges = (np.arange(S + 1) - 0.5) * delta
    cdf = np.zeros(S + 1)
    pos = edges > 0
    cdf[pos] = 0.5 * (1 + np.vectorize(math.erf)((np.log(edges[pos]) - mu) / (sd * math.sqrt(2))))
    p = np.diff(cdf)
    p[-1] += 1 - cdf[-1]
    p[1] += p[0]; p[0] = 0.0
    p[p < 1e-12] = 0.0
    return p / p.sum()


@njit(cache=True)
def _entry(u, w, k, j, N, mach, lev, setup_c, run_c, cam, wait, move_c, move_h, sav):
    """Returns (expected cost, move hours, half setup?, operator wait?)."""
    if u == N:
        c = 0.0; mv = 0.0; half = False; wt = wait[w] > 0
    elif mach[u] == mach[w]:
        c = -sav * setup_c[w]; mv = 0.0; half = True; wt = lev[u] != lev[w] and wait[w] > 0
    else:
        c = move_c; mv = move_h; half = False; wt = wait[w] > 0
    c += setup_c[w] + run_c[w]
    if k > j:
        c += cam[w]
    return c, mv, half, wt


@njit(cache=True)
def _switch(w, w2, mach, lev, setup_c, run_c, cam, wait, move_c, move_h, sav, beta):
    if mach[w] == mach[w2]:
        c = -sav * setup_c[w2]; mv = 0.0; half = True; wt = lev[w] != lev[w2] and wait[w2] > 0
    else:
        c = move_c + cam[w2]; mv = move_h; half = False; wt = wait[w2] > 0
    return c + setup_c[w2] + beta * run_c[w2], mv, half, wt


@njit(cache=True)
def _timefree(K, N, start, layer, mach, lev, setup_c, run_c, setup_h, cam, wait, r, rho, beta, mat,
              move_c, move_h, sav, Ef, Er, kh, switch):
    """Expected cost + kh x hours with every tool on hand. WPost[w, j'], WEnt[slot, j+1] exclude the first material."""
    WPost = np.zeros((N, K)); WFailCh = np.full((N, K), -1, np.int16)
    WEnt = np.zeros((N + 1, K + 1)); WEntCh = np.full((N + 1, K + 1), -1, np.int16)
    WScrap = np.zeros(K); base = np.zeros(N)
    for it in range(100000):
        for k in range(K - 1, -1, -1):
            a, b = start[k], start[k + 1]
            for jp in range(k, K):
                for w in range(a, b):
                    nxt = WEnt[w, jp + 1] if k < K - 1 else 0.0
                    base[w] = r[w] * nxt + (1 - r[w]) * (1 - rho) * WScrap[jp]
                    cre = beta * run_c[w] + kh * Er[w]
                    WPost[w, jp] = (base[w] + (1 - r[w]) * rho * cre) / (1 - (1 - r[w]) * rho)
                    WFailCh[w, jp] = -1
                if switch and b - a > 1:
                    for sweep in range(10000):
                        ch = 0.0
                        for w in range(a, b):
                            best = beta * run_c[w] + kh * Er[w] + WPost[w, jp]; arg = -1
                            for w2 in range(a, b):
                                if w2 == w:
                                    continue
                                c, mv, half, wt = _switch(w, w2, mach, lev, setup_c, run_c, cam, wait, move_c,
                                                          move_h, sav, beta)
                                hrs = mv + (wait[w2] if wt else 0.0) + setup_h[w2] * ((1 - sav) if half else 1.0) + Er[w2]
                                v = c + kh * hrs + WPost[w2, jp]
                                if v < best - 1e-12:
                                    best = v; arg = w2
                            new = base[w] + (1 - r[w]) * rho * best
                            ch = max(ch, abs(new - WPost[w, jp]))
                            WPost[w, jp] = new; WFailCh[w, jp] = arg
                        if ch < 1e-12:
                            break
            ua, ub = (N, N + 1) if k == 0 else (start[k - 1], start[k])
            for u in range(ua, ub):
                for j in range(k - 1, K):
                    jp = max(j, k); best = INF; arg = -1
                    for w in range(a, b):
                        c, mv, half, wt = _entry(u, w, k, j, N, mach, lev, setup_c, run_c, cam, wait, move_c,
                                                 move_h, sav)
                        hrs = mv + (wait[w] if wt else 0.0) + setup_h[w] * ((1 - sav) if half else 1.0) + Ef[w]
                        v = c + kh * hrs + WPost[w, jp]
                        if v < best:
                            best = v; arg = w
                    WEnt[u, j + 1] = best; WEntCh[u, j + 1] = arg
        d = 0.0
        for jp in range(K):
            new = mat + WEnt[N, jp + 1]
            d = max(d, abs(new - WScrap[jp])); WScrap[jp] = new
        if d < 1e-11 * max(1.0, WScrap[0]):
            break
    return WPost, WFailCh, WEnt, WEntCh


@njit(cache=True)
def _late(W, tt, extra, delta, D, mode, kappa, lam):
    if mode == 0:
        return W + kappa * (tt * delta + extra - D)
    return W + lam


@njit(cache=True)
def _at(X, w, jp, x, TG, W, extra, delta, D, mode, kappa, lam):
    """X at a continuous bucket position x; past TG the closed form (tools on hand, late)."""
    i0 = int(x); ph = x - i0
    v0 = X[w, jp, i0] if i0 <= TG else _late(W, i0, extra, delta, D, mode, kappa, lam)
    if ph == 0.0:
        return v0
    v1 = X[w, jp, i0 + 1] if i0 + 1 <= TG else _late(W, i0 + 1, extra, delta, D, mode, kappa, lam)
    return (1 - ph) * v0 + ph * v1


@njit(cache=True)
def _g(Z, w, jp, y, Rb, sb, TG, W, E, delta, D, mode, kappa, lam):
    """Wait for the tool (bucket Rb), then setup (sb buckets), then the run whose start value is Z."""
    return _at(Z, w, jp, max(y, Rb) + sb, TG, W, E, delta, D, mode, kappa, lam)


@njit(cache=True)
def _timed(K, N, start, layer, mach, lev, setup_c, run_c, setup_h, cam, wait, r, rho, beta, mat,
           move_c, move_h, sav, Ef, Er, q, R, pf, pr, lo, hi, switch, T, TG, delta, D, mode, kappa, lam,
           WPost, fixed, EntF, FailF):
    sh = np.empty((N, 2))
    for w in range(N):
        sh[w, 0] = setup_h[w] / delta; sh[w, 1] = (1 - sav) * setup_h[w] / delta
    Rb = R / delta
    Post = np.zeros((N, K, TG + 1)); Z = np.zeros((N, K, TG + 1)); Zr = np.zeros((N, K, TG + 1))
    Yf = np.zeros((N, K, TG + 1)); Yh = np.zeros((N, K, TG + 1))
    Yrf = np.zeros((N, K, TG + 1)); Yrh = np.zeros((N, K, TG + 1))
    EntCh = np.full((N + 1, K + 1, TG + 1), -1, np.int16); FailCh = np.full((N, K, TG + 1), -1, np.int16)
    EntCur = np.zeros((N + 1, K + 1)); FailCur = np.zeros((N, K))
    for t in range(TG, -1, -1):
        for w in range(N):
            for jp in range(layer[w], K):
                W = WPost[w, jp]
                z = 0.0; zr = 0.0
                for s in range(lo[w], hi[w] + 1):
                    a1 = pf[w, s]; a2 = pr[w, s]
                    tt = t + s
                    v = Post[w, jp, tt] if tt <= TG else _late(W, tt, 0.0, delta, D, mode, kappa, lam)
                    z += a1 * v; zr += a2 * v
                Z[w, jp, t] = z; Zr[w, jp, t] = zr
                for hv in range(2):
                    ex_s = sh[w, hv] * delta
                    gf = _g(Z, w, jp, float(t), Rb[w], sh[w, hv], TG, W, Ef[w], delta, D, mode, kappa, lam)
                    gr = _g(Zr, w, jp, float(t), Rb[w], sh[w, hv], TG, W, Er[w], delta, D, mode, kappa, lam)
                    if wait[w] > 0:
                        if t < TG:
                            y1 = Yf[w, jp, t + 1] if hv == 0 else Yh[w, jp, t + 1]
                            yr1 = Yrf[w, jp, t + 1] if hv == 0 else Yrh[w, jp, t + 1]
                        else:
                            y1 = _late(W, t + 1, wait[w] + ex_s + Ef[w], delta, D, mode, kappa, lam)
                            yr1 = _late(W, t + 1, wait[w] + ex_s + Er[w], delta, D, mode, kappa, lam)
                        gf = q[w] * gf + (1 - q[w]) * y1; gr = q[w] * gr + (1 - q[w]) * yr1
                    if hv == 0:
                        Yf[w, jp, t] = gf; Yrf[w, jp, t] = gr
                    else:
                        Yh[w, jp, t] = gf; Yrh[w, jp, t] = gr
        for k in range(K):
            a, b = start[k], start[k + 1]
            ua, ub = (N, N + 1) if k == 0 else (start[k - 1], start[k])
            for u in range(ua, ub):
                for j in range(k - 1, K):
                    jp = max(j, k); best = INF; arg = -1
                    for w in range(a, b):
                        if fixed and w != EntF[u, j + 1, t]:
                            continue
                        c, mv, half, wt = _entry(u, w, k, j, N, mach, lev, setup_c, run_c, cam, wait, move_c,
                                                 move_h, sav)
                        hv = 1 if half else 0
                        y = t + mv / delta
                        W = WPost[w, jp]
                        if wt:
                            ex = wait[w] + sh[w, hv] * delta + Ef[w]
                            v = _at(Yh if half else Yf, w, jp, y, TG, W, ex, delta, D, mode, kappa, lam)
                        else:
                            v = _g(Z, w, jp, y, Rb[w], sh[w, hv], TG, W, Ef[w], delta, D, mode, kappa, lam)
                        v += c
                        if v < best:
                            best = v; arg = w
                    EntCur[u, j + 1] = best; EntCh[u, j + 1, t] = arg
        for w in range(N):
            k = layer[w]; a, b = start[k], start[k + 1]
            for jp in range(k, K):
                best = beta * run_c[w] + Zr[w, jp, t]; arg = -1
                if fixed and FailF[w, jp, t] >= 0:
                    best = INF
                if switch:
                    for w2 in range(a, b):
                        if w2 == w or (fixed and w2 != FailF[w, jp, t]):
                            continue
                        c, mv, half, wt = _switch(w, w2, mach, lev, setup_c, run_c, cam, wait, move_c, move_h,
                                                  sav, beta)
                        hv = 1 if half else 0
                        y = t + mv / delta
                        W = WPost[w2, jp]
                        if wt:
                            ex = wait[w2] + sh[w2, hv] * delta + Er[w2]
                            v = _at(Yrh if half else Yrf, w2, jp, y, TG, W, ex, delta, D, mode, kappa, lam)
                        else:
                            v = _g(Zr, w2, jp, y, Rb[w2], sh[w2, hv], TG, W, Er[w2], delta, D, mode, kappa, lam)
                        v += c
                        if v < best:
                            best = v; arg = w2
                FailCur[w, jp] = best; FailCh[w, jp, t] = arg
        term = 0.0 if t <= T else _late(0.0, t, 0.0, delta, D, mode, kappa, lam)
        for w in range(N):
            k = layer[w]
            for jp in range(k, K):
                nxt = EntCur[w, jp + 1] if k < K - 1 else term
                Post[w, jp, t] = (r[w] * nxt + (1 - r[w]) * rho * FailCur[w, jp]
                                  + (1 - r[w]) * (1 - rho) * (mat + EntCur[N, jp + 1]))
    return mat + EntCur[N, 0], EntCh, FailCh


@njit(cache=True)
def _sim(K, N, start, layer, mach, lev, setup_c, run_c, setup_h, cam, wait, r, rho, beta, mat,
         move_c, move_h, sav, Ef, Er, R, run_h, cv, n_mach, TG, delta, EntCh, FailCh, WEntCh, WFailCh, n, seed):
    np.random.seed(seed)
    cost = np.empty(n); time = np.empty(n); starts = np.empty(n, np.int64); sw = np.zeros(n, np.int64)
    s2 = np.log1p(cv ** 2); mu = np.log(run_h) - s2 / 2; sd = np.sqrt(s2)
    prog = np.zeros((K, n_mach + 1), np.bool_)
    for i in range(n):
        prog[:, :] = False
        k = 0; u = N; j = -1; jp = -1; w = -1; t = 0.0; c = mat; st = 1; phase = 0
        while True:
            tb = int(t / delta + 0.5)
            length = 1.0; new = False; mc = 0.0; mv = 0.0; half = False; wt = False
            if phase == 0:
                w = EntCh[u, j + 1, tb] if tb <= TG else WEntCh[u, j + 1]
                jp = max(j, k); new = True
                if u == N:
                    wt = wait[w] > 0
                elif mach[u] == mach[w]:
                    half = True; wt = lev[u] != lev[w] and wait[w] > 0
                else:
                    mc = move_c; mv = move_h; wt = wait[w] > 0
            else:
                length = beta
                ch = FailCh[w, jp, tb] if tb <= TG else WFailCh[w, jp]
                if ch >= 0:
                    sw[i] += 1; new = True
                    if mach[ch] == mach[w]:
                        half = True; wt = lev[ch] != lev[w] and wait[ch] > 0
                    else:
                        mc = move_c; mv = move_h; wt = wait[ch] > 0
                    w = ch
            if new:
                t += mv
                if wt:
                    t += np.random.exponential(wait[w])
                if t < R[w]:
                    t = R[w]
                f = (1 - sav) if half else 1.0
                t += f * setup_h[w]; c += mc + f * setup_c[w]
                if not prog[k, mach[w]]:
                    c += cam[w]; prog[k, mach[w]] = True
            dur = length * np.exp(mu[w] + sd[w] * np.random.standard_normal())
            c += dur * run_c[w] / run_h[w]; t += dur
            if np.random.random() < r[w]:
                if k == K - 1:
                    break
                u = w; k += 1; j = jp; phase = 0
            elif np.random.random() < rho:
                phase = 1
            else:
                c += mat; st += 1; k = 0; u = N; j = jp; phase = 0
        cost[i] = c; time[i] = t; starts[i] = st
    return cost, time, starts, sw


# ---------------------------------------------------------------- Python API
def timefree(net, kh=0.0, switch=True):
    return _timefree(*net.args(), float(kh), switch)


def _run_timed(net, due, mode, kappa, lam, switch, WPost, zero_cost=False, pol=None):
    T, TG = net.grid(due)
    fixed = pol is not None
    e = np.zeros((1, 1, 1), np.int16)
    return _timed(*net.args(zero_cost), net.q, net.R, net.pf, net.pr, net.lo, net.hi, switch, T, TG, net.delta,
                  float(due), mode, float(kappa), float(lam), WPost, fixed,
                  pol[0] if fixed else e, pol[1] if fixed else e), TG


def solve(net, due, mode="penalty", kappa=50.0, lam=0.0, switch=True):
    """Optimal policy for one due date: value at release (incl. material) and the policy tables."""
    m = 0 if mode == "penalty" else 1
    WPost, WFailCh, WEnt, WEntCh = timefree(net, kappa if m == 0 else 0.0, switch)
    (v, EntCh, FailCh), TG = _run_timed(net, due, m, kappa, lam, switch, WPost)
    return {"value": v, "TG": TG, "pol": (EntCh, FailCh, WEntCh, WFailCh)}


def p_late(net, due, pol, switch=True):
    """P(late) of a policy: the same recursion with zero costs and 1 per late job."""
    (v, _, _), _ = _run_timed(net, due, 1, 0.0, 1.0, switch, np.zeros((net.N, net.K)), True, pol)
    return v


def solve_service(net, due, alpha=0.90, switch=True, rel=0.01):
    """Smallest lam whose policy is on time with probability >= alpha (Lagrangian bisection)."""
    def at(lam):
        s = solve(net, due, "service", lam=lam, switch=switch)
        s["p_late"], s["lam"] = p_late(net, due, s["pol"], switch), lam
        return s
    s = at(0.0)
    if 1 - s["p_late"] >= alpha:
        s["feasible"] = True
        return s
    lo, hi_lam = 0.0, 100.0
    hi = at(hi_lam)
    while 1 - hi["p_late"] < alpha and hi_lam < 1e7:
        lo, hi_lam = hi_lam, hi_lam * 4
        hi = at(hi_lam)
    if 1 - hi["p_late"] < alpha:
        hi["feasible"] = False
        return hi
    while hi_lam - lo > rel * hi_lam:
        mid = 0.5 * (lo + hi_lam)
        s = at(mid)
        if 1 - s["p_late"] >= alpha:
            hi_lam, hi = mid, s
        else:
            lo = mid
    hi["feasible"] = True
    return hi


def route_policy(net, route):
    """Tables that follow one fixed route on every start, no switching (use TG = -1)."""
    idx = {id(o): i for i, o in enumerate(net.opts)}
    K, N = net.K, net.N
    went = np.full((N + 1, K + 1), -1, np.int16)
    went[N, :] = idx[id(route[0])]
    for u in range(N):
        k = net.layer[u]
        if k < K - 1:
            went[u, :] = idx[id(route[k + 1])]
    e = np.zeros((1, 1, 1), np.int16)
    return e, e, went, np.full((N, K), -1, np.int16)


def simulate_policy(net, pol, TG=-1, n=4000, seed=0):
    cost, time, starts, sw = _sim(*net.args(), net.R, net.run_h, net.cv, net.n_mach, TG, net.delta,
                                  pol[0], pol[1], pol[2], pol[3], n, seed)
    return {"cost": cost, "time": time, "starts": starts, "switches": sw}


# ---------------------------------------------------------------- literature baseline
def mean_std_route(job, z=1.2816):
    """Reliable shortest path on time: min mean + z sd, averages world (every failure reworked).
    Candidates from a parametric sweep of mean + theta var (Nikolova et al. 2006), scored with tool arrivals."""
    par, L, K = job.par, job.layers, job.K
    beta, sav = par["beta"], par["same_machine_setup_saving"]

    def node(o):
        var = (o.cv * o.run_h) ** 2 * (1 + beta ** 2 * (1 / o.r - 1)) + beta ** 2 * o.run_h ** 2 * (1 - o.r) / o.r ** 2
        return o.time_avg, var

    def arc(u, v):
        if u is None:
            return v.wait_mean, v.wait_mean ** 2
        m = -sav * v.setup_h if u.machine == v.machine else par["move_hours"]
        w = v.wait_mean if (u.machine, u.level) != (v.machine, v.level) else 0.0
        return m + w, w ** 2

    def score(route):
        t, var = 0.0, 0.0
        for a, b in zip([None] + route[:-1], route):
            t = visit_ready(job, a, b, t) + b.time_avg - b.setup_h
            var += node(b)[1] + arc(a, b)[1]
        return t + z * math.sqrt(var)

    nv = {id(o): node(o) for lay in L for o in lay}
    best, best_route = INF, None
    for with_tool in (False, True):
        for th in [0.0] + list(np.geomspace(1e-3, 1e2, 30)):
            cost = lambda o: nv[id(o)][0] + th * nv[id(o)][1] + (o.tool_wait if with_tool else 0.0)
            V = [cost(o) for o in L[K - 1]]
            nxt = [None] * K
            for k in range(K - 2, -1, -1):
                newV, arg = [], []
                for o in L[k]:
                    cand = [arc(o, w)[0] + th * arc(o, w)[1] + V[i] for i, w in enumerate(L[k + 1])]
                    i = int(np.argmin(cand)); arg.append(i); newV.append(cost(o) + cand[i])
                V, nxt[k] = newV, arg
            i = int(np.argmin([arc(None, o)[0] + th * arc(None, o)[1] + V[i] for i, o in enumerate(L[0])]))
            idx = [i]
            for k in range(K - 1):
                idx.append(nxt[k][idx[-1]])
            route = [L[k][i] for k, i in enumerate(idx)]
            s = score(route)
            if s < best:
                best, best_route = s, route
    return best_route
