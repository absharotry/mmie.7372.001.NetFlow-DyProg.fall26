# Final project: quoting high-mix, low-volume jobs under rework, scrap and due dates

A job shop quotes a one-off part from its route: the machine and operator for each step. Every
attempt at a step passes, is reworked, or scraps the part and restarts the job. This project prices
that route exactly with network flows and adds a due date.

**Notebook:** [hmlv_quoting.ipynb](hmlv_quoting.ipynb), runs end to end on Colab
([open in Colab](https://colab.research.google.com/github/absharotry/mmie.7372.001.NetFlow-DyProg.fall26/blob/main/final-project-hmlv-quoting/hmlv_quoting.ipynb)).

| Model | What it assumes | Network form and method |
|---|---|---|
| M0, averages | Every failure is reworked; no scrap | Shortest path; its LP is totally unimodular |
| M1, exact cost | Rework and scrap at random | Generalized min-cost flow whose optimum is one route; Dinkelbach and label-setting |
| M2, due date | Also random times; retry or switch after a failure | DP on a time-expanded network; Lagrangian bisection for an on-time target |

## Results (344 jobs, default shop)

- The averages quote is 15.6% below the true expected cost of its own route (95% CI 14.9-16.2);
  a 5% scrap allowance still leaves it 11.4% short. The gap grows with job length (9% to 23%).
- The best route moves experts to the end of the job: 5% of the first fifth of steps, 62% of the last.
- With a due date at 1.3 x the fastest route, M2 lowers cost plus lateness by 17% against the cheapest
  fixed route and by 5% against the best fixed route picked per job afterwards.

Details: [docs/decisions.md](docs/decisions.md); figures in [docs/figures](docs/figures); per-job
results in [results/](results).

## Add-on: many jobs sharing skilled hours (not used in the final report)

This extension was built after the study and is not part of the final report or its results. It quotes
all jobs of an instance together, as one week of requests, so their routes compete for the week's
experienced and expert hours: a multicommodity flow with shared-capacity rows, solved by column generation
with M1 as the pricing problem (`src/hmlv/mcf.py`, `tests/test_mcf.py`, experiment E5).

- With exactly the skilled hours the standalone quotes use, the computed prices are $19.6 and $59.3 per hour,
  matching the assumed $20 and $60; with half those hours they rise to $34 and $92.
- If experienced hours are plentiful, the expert price stays at $13-36 per hour even with 10% of the expert
  hours the jobs would use for free, so $60 fits only a shop short of both levels.
- Scarce experts go to the last steps of the longest jobs; one route per job costs at most 0.61% over the LP
  bound. Choices and limits are in [docs/decisions.md](docs/decisions.md).

## Data

19 FJSPLib instances (Brandimarte mk01-mk15, Kacem 1-4), downloaded at run time and checked
against SHA-256; see [data/SOURCES.md](data/SOURCES.md). Everything else is generated with a seed
per instance from `src/hmlv/registry.py`.

## Shops: machines and operators

Each instance gives the machines (4-15 in use, 164 in all) and the machines eligible for each step.
Machines are ranked by speed and split into thirds; each machine's rate is drawn from its tier's range.

| Tier | Machines in use | Rate ($/h) | Setup (h) | Operator attends | CAM |
|---|---|---|---|---|---|
| Premium CNC | 62 | 90-130 | 1.5 | 30% of run | yes |
| Standard CNC | 54 | 45-70 | 1.0 | 30% of run | yes |
| Manual | 48 | 25-40 | 0.5 | whole run | no |

| Operator level | Wage ($/h) | Charge on skilled hours ($/h) | First-pass success (A / C / B) | Speed | Mean wait (h) |
|---|---|---|---|---|---|
| Novice | 30 | 0 | 0.85 / 0.88 / 0.90 | 1.2 | 0 |
| Experienced | 38 | 20 | 0.92 / 0.94 / 0.95 | 1.0 | 1 |
| Expert | 50 | 60 | 0.97 / 0.98 / 0.98 | 0.8 | 4 |

Speed scales setup and attended time. Novices do not run premium machines, so a step has 3 options
per standard or manual machine and 2 per premium machine (8.1 per step on average).

Operators are skill levels, not a headcount. Each job is quoted alone, so an operator of the chosen
level is assumed available after a random wait, and the charge on skilled hours stands in for other
jobs competing for the same people. Quoting many jobs against a fixed crew is the next step.

<details>
<summary>Machines per instance</summary>

| Instance | Jobs | Machines (declared / in use) | Premium | Standard | Manual |
|---|---|---|---|---|---|
| mk01 | 10 | 6 / 6 | 2 | 2 | 2 |
| mk02 | 10 | 6 / 6 | 2 | 2 | 2 |
| mk03 | 15 | 8 / 8 | 3 | 3 | 2 |
| mk04 | 15 | 8 / 8 | 3 | 3 | 2 |
| mk05 | 15 | 4 / 4 | 2 | 1 | 1 |
| mk06 | 10 | 15 / 10 | 4 | 3 | 3 |
| mk07 | 20 | 5 / 5 | 2 | 2 | 1 |
| mk08 | 20 | 10 / 9 | 3 | 3 | 3 |
| mk09 | 20 | 10 / 10 | 4 | 3 | 3 |
| mk10 | 20 | 15 / 11 | 4 | 4 | 3 |
| mk11 | 30 | 5 / 5 | 2 | 2 | 1 |
| mk12 | 30 | 10 / 10 | 4 | 3 | 3 |
| mk13 | 30 | 10 / 10 | 4 | 3 | 3 |
| mk14 | 30 | 15 / 15 | 5 | 5 | 5 |
| mk15 | 30 | 15 / 15 | 5 | 5 | 5 |
| kacem1 | 4 | 5 / 5 | 2 | 2 | 1 |
| kacem2 | 10 | 7 / 7 | 3 | 2 | 2 |
| kacem3 | 10 | 10 / 10 | 4 | 3 | 3 |
| kacem4 | 15 | 10 / 10 | 4 | 3 | 3 |
| **Total** | **344** | **174 / 164** | **62** | **54** | **48** |

</details>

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
python scripts/run_experiments.py e5 --scenario C_default   # add-on, many jobs at once
python scripts/summarize.py
python scripts/make_figures.py
```

| Path | Contents |
|---|---|
| `src/hmlv/registry.py` | Generated parameters; scenarios A (lower quality), C (default), B (higher quality) |
| `src/hmlv/generator.py` | FJSPLib instance to job networks; fastest route and due dates |
| `src/hmlv/models.py` | M0, Dinkelbach for min A/P, M1 label-setting, brute force, generalized-flow LP |
| `src/hmlv/m2.py` | M2 penalty and service versions, policy simulator, mean-SD reliable route |
| `src/hmlv/simulate.py` | Monte Carlo simulator for fixed routes (cost, time, operator hours) |
| `src/hmlv/mcf.py` | Add-on: many jobs sharing skilled hours (expected hours, repricing, column generation) |
| `src/hmlv/experiments.py` | E2 and E3/E4 runners |
| `src/hmlv/analysis.py`, `figures.py` | Tables with bootstrap intervals; Fig. 1 and Fig. 2 |
| `tests/` | Exact agreement checks (brute force, LP, simulator, Proposition 3 rate, M2 reductions, add-on) |
