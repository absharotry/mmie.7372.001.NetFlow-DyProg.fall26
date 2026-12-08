# Full run of Computational Study 3 (no time limits)

`run_full_study.py` contains exactly the same algorithm code as the notebook and `mcf_core.py`, plus a
command-line driver that runs the whole study in one process per algorithm.

Install once:

    python3 -m pip install numpy pandas numba ortools

Run, from the `computational-study-3` folder (keep the Mac awake with `caffeinate -i`):

    caffeinate -i python3 run_full_study.py --data Data --results full_run_results --algorithms SSP
    caffeinate -i python3 run_full_study.py --data Data --results full_run_results --algorithms CS
    python3 run_full_study.py --data Data --results full_run_results --ortools

The first two can run at the same time in two terminals (one core each; `vision` needs about 3 GB of RAM per process).
The order is: every instance except vision with all 3 repetitions, then vision rep 1, then vision reps 2 and 3
(`--long goto vision` moves goto's repetitions 2-3 behind vision's first run).

- `full_run_results/runs_<algorithm>.csv`: one row per finished run (written after every run)
- `full_run_results/progress/<instance>_<algorithm>_rep<k>.csv`: a line every 60 s with augmentations and imbalance left
- `full_run_results/traces/`: data for Figure 3

If the program stops, start it again with the same command: finished runs are skipped.
To analyse the results, set the notebook's results folder to `full_run_results` (environment variable
`CS3_RESULTS_DIR`, or edit `RESULTS_DIR`) and run all; it loads every `runs*.csv` it finds.

## The full run included here
`full_run_results/` holds the earlier cloud run (2-vCPU Linux machine, Intel Xeon @ 2.1 GHz, 8 GB RAM,
the SSP and CS processes in parallel), kept as a cross-check of the Mac run in `mac_run_results/`. Every instance has 3 repetitions per algorithm, except SSP on `vision`,
which has one run of 9.2 h. Running the command again with `--results full_run_results --algorithms SSP`
adds SSP repetitions 2 and 3 on `vision` (about 9 h each).
