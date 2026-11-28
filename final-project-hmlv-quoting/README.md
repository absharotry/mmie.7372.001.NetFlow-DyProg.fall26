# Final project: quoting high-mix, low-volume jobs under rework, scrap and due dates

A job shop quotes a one-off part from its route: the machine and operator for each step. Every
attempt at a step passes, is reworked, or scraps the part and restarts the job. This project prices
that route exactly with network flows and adds a due date.

**Notebook:** [hmlv_quoting.ipynb](hmlv_quoting.ipynb), runs end to end on Colab
([open in Colab](https://colab.research.google.com/github/absharotry/mmie.7372.001.NetFlow-DyProg.fall26/blob/main/final-project-hmlv-quoting/hmlv_quoting.ipynb)).

| Model | What it assumes | Network form and method |
|---|---|---|
| M0, averages | Every failure is reworked; no scrap | Shortest path; its LP is totally unimodular |
| M1, exact cost | Rework and scrap at random | Generalized min-cost flow (AMO Ch. 15) whose optimum is one route; Dinkelbach and label-setting |
| M2, due date | Also random times; retry or switch after a failure | DP on a time-expanded network; Lagrangian bisection for an on-time target (AMO Ch. 16) |

## Results (344 jobs, default shop)

- The averages quote is 15.6% below the true expected cost of its own route (95% CI 14.9-16.2);
  a 5% scrap allowance still leaves it 11.4% short. The gap grows with job length (9% to 23%).
- The best route moves experts to the end of the job: 5% of the first fifth of steps, 62% of the last.
- With a due date at 1.3 x the fastest route, M2 lowers cost plus lateness by 17% against the cheapest
  fixed route and by 5% against the best fixed route picked per job afterwards.

Details: [docs/decisions.md](docs/decisions.md); figures in [docs/figures](docs/figures); per-job
results in [results/](results).

## Data

19 FJSPLib instances (Brandimarte mk01-mk15, Kacem 1-4), downloaded at run time and checked
against SHA-256; see [data/SOURCES.md](data/SOURCES.md). Everything else is generated with a seed
per instance from `src/hmlv/registry.py`.

## Setup and runs

From the repository root:

```bash
source .venv/bin/activate
pip install -r final-project-hmlv-quoting/requirements.txt
pip install -e final-project-hmlv-quoting
cd final-project-hmlv-quoting
python scripts/fetch_data.py                 # 19 files into data/raw/fjsp
python -m pytest                             # about 5 min
python scripts/run_experiments.py e2         # Table I, about 2 min per scenario
python scripts/run_experiments.py e3         # Table II, about 20 min per scenario
python scripts/summarize.py
python scripts/make_figures.py
```

| Path | Contents |
|---|---|
| `src/hmlv/registry.py` | Generated parameters; scenarios A (lower quality), C (default), B (higher quality) |
| `src/hmlv/generator.py` | FJSPLib instance to job networks; fastest route and due dates |
| `src/hmlv/models.py` | M0, Dinkelbach for min A/P, M1 label-setting, brute force, generalized-flow LP |
| `src/hmlv/m2.py` | M2 penalty and service versions, policy simulator, mean-SD reliable route |
| `src/hmlv/simulate.py` | Monte Carlo simulator for fixed routes |
| `src/hmlv/experiments.py` | E2 and E3/E4 runners |
| `src/hmlv/analysis.py`, `figures.py` | Tables with bootstrap intervals; Fig. 1 and Fig. 2 |
| `tests/` | Exact agreement checks (brute force, LP, simulator, M2 reductions) |
