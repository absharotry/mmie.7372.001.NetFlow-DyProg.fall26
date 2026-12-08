# CS3 Mac run: SSP vs capacity scaling, per dataset

Runs the full study (six datasets, both algorithms, 3 repetitions, no time limits) on this Mac, as three parallel lanes. Uses the same algorithm code as the notebook and `run_full_study.py`.

## Files

| File | What it does |
|---|---|
| `mcf_core.py` | Reader, residual network, SSP (AMO Fig 9.9), capacity scaling (AMO Fig 10.1), certificate check, OR-Tools check |
| `run_dataset.py` | Runs the datasets, algorithms and repetitions you name; also `--status`, `--check`, `--ortools` |
| `run_on_mac.sh` | Sets up Python and starts the three lanes in the background |

## Commands (Terminal, in this folder)

```bash
cd ~/Claude/NetFlow1/computational-study-3
bash run_on_mac.sh          # first time: creates .venv, installs numpy pandas numba ortools, checks, starts, then watches
bash run_on_mac.sh launch   # same as above, but returns right after starting (for Claude Code or scripts)
bash run_on_mac.sh watch    # status every 60 s; Ctrl-C stops watching only
bash run_on_mac.sh status   # status once
bash run_on_mac.sh stop     # stop the three lanes and their solvers
```

If Python 3.9+ is missing, install it from python.org and run the first command again.

Keep the Mac plugged in with the lid open. `caffeinate` stops it from sleeping while lanes run. Closing Terminal does not stop the run.

## Lanes and estimated times

Hours are from the earlier cloud run (`full_run_results`). The M2 is probably faster.

| Lane | Steps, in order | Est. |
|---|---|---|
| 1 | grid5, griden, netgen3, road (all) → goto SSP rep 1 → goto CS reps 1–3 → vision SSP rep 1 → vision CS rep 1 | ~15 h |
| 2 | goto SSP rep 2 → vision SSP rep 2 → vision CS rep 2 | ~15 h |
| 3 | goto SSP rep 3 → OR-Tools references (all six) → vision SSP rep 3 → vision CS rep 3 | ~15 h |

Per run (cloud): vision SSP ≈ 9.2 h, vision CS ≈ 4.8 h, goto SSP ≈ 55 min, goto CS ≈ 4.4 min, the other four datasets take seconds. Up to three vision runs share memory at once, at about 2–3 GB each.

All three lanes run at the same time, so every time is measured with three solvers in parallel. The operation counts do not depend on this; only the seconds do.

A MacBook Air has no fan. Under three solvers for hours it lowers its clock speed to stay cool, so the times may be longer than the estimates. Keep it on a hard surface. Report the times as measured on this machine under this load.

## Results: `mac_run_results/`

- `runs_<dataset>_<alg>_rep<k>.csv`: one row per finished run (time, counts, objective, certificate checks).
- `ortools_reference.csv`: OR-Tools objectives.
- `traces/`: augmentation trace for rep 1.
- `progress/`: one line per minute for each run.
- `logs/lane1.log` … `lane3.log`: lane output.

Finished runs are kept. After `stop`, a power cut or a crash, `bash run_on_mac.sh` starts again and skips them; a run that was cut off restarts from the beginning.

In `status`, the `checks` column says `ok` when the certificate passed and the objective equals OR-Tools, and `ok*` when OR-Tools has not run yet. For capacity scaling, the excess can exceed 100% of the supply early in a phase, because the saturation step creates new excesses.

## Analysis

When the run is done, run the notebook on these results without solving again:

```bash
CS3_RESULTS_DIR=mac_run_results CS3_ANALYSIS_ONLY=1 .venv/bin/python -m jupyter nbconvert --to notebook --execute --output CS3_MinCostFlow_SSP_vs_CapacityScaling_mac_run.ipynb CS3_MinCostFlow_SSP_vs_CapacityScaling.ipynb
```

This needs `.venv/bin/python -m pip install jupyter matplotlib` first. It writes a new notebook and leaves the cloud-run notebook as it is; figures go to `mac_run_results/figures/`.

To run one piece by hand: `.venv/bin/python run_dataset.py goto SSP --rep 2`.
