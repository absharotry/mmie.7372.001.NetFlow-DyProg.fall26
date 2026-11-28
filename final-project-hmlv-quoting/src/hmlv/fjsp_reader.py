"""FJSPLib reader: returns (n_jobs, n_machines, jobs), each job a list of steps of (machine, time)."""


def read_fjsp(path):
    it = iter(open(path).read().split())
    n, m = int(next(it)), int(next(it)); next(it)
    jobs = []
    for _ in range(n):
        k = int(next(it)); steps = []
        for _ in range(k):
            c = int(next(it))
            steps.append([(int(next(it)), float(next(it))) for _ in range(c)])
        jobs.append(steps)
    return n, m, jobs
