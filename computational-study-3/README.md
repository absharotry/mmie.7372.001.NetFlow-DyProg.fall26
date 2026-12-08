# Computational Study 3: minimum-cost flow

Compares **successive shortest path** (SSP; Ahuja, Magnanti and Orlin, *Network Flows*, Section 9.7,
Figure 9.9) and **capacity scaling** (CS; Section 10.2, Figure 10.1) on six DIMACS minimum-cost flow
instances. Every run goes to optimality with no time limit, and every result is checked with the
reduced-cost optimality conditions and against Google OR-Tools.

**Analysis:** [CS3_MinCostFlow_SSP_vs_CapacityScaling_mac_run.ipynb](CS3_MinCostFlow_SSP_vs_CapacityScaling_mac_run.ipynb),
the notebook run on the final (Mac) results, with the discussion. The written report is added here when final.

## Results

Mac run, 7–8 December 2026: Apple M2 MacBook Air, three solvers in parallel, median of 3 repetitions,
solver time only.

| Instance | Nodes | Arcs | SSP | CS | SSP ÷ CS |
|---|---:|---:|---:|---:|---:|
| grid5 | 2,027 | 4,050 | 0.123 s | 0.046 s | 2.7 |
| griden | 1,025 | 8,200 | 0.075 s | 0.051 s | 1.5 |
| netgen3 | 2,048 | 16,384 | 0.026 s | 0.010 s | 2.5 |
| road | 519,157 | 1,266,876 | 0.462 s | 2.446 s | 0.19 |
| goto | 32,768 | 262,144 | 2,248 s (37 min) | 191 s (3.2 min) | 11.7 |
| vision | 1,949,698 | 11,520,153 | 26,651 s (7.4 h) | 13,781 s (3.8 h) | 1.9 |

- CS was faster on five of six instances. Its Dijkstra searches are much shorter, even where it makes
  about three times as many augmentations (`grid5`, `griden`, `vision`).
- SSP was 5.3× faster on `road`. Every capacity there is 1 but U = 5, so the first CS phases can only
  use the artificial arcs, and that flow must later be undone.
- All 36 runs are optimal and match OR-Tools. An earlier run on a 2-vCPU cloud machine
  (`full_run_results/`) gave identical operation counts; its times were 1.2–1.5× longer.

## Files

| File | Contents |
|---|---|
| `CS3_MinCostFlow_SSP_vs_CapacityScaling.ipynb` | Colab notebook: method, book-style code, experiments and analysis ([open in Colab](https://colab.research.google.com/github/absharotry/mmie.7372.001.NetFlow-DyProg.fall26/blob/main/computational-study-3/CS3_MinCostFlow_SSP_vs_CapacityScaling.ipynb)) |
| `CS3_MinCostFlow_SSP_vs_CapacityScaling_mac_run.ipynb` | the same notebook, run in analysis-only mode on `mac_run_results/` |
| `mcf_core.py` | algorithm code shared by the scripts: reader, residual network, SSP, CS, checks |
| `run_dataset.py`, `run_on_mac.sh` | per-dataset runner and three-lane launcher used for the Mac run ([guide](README_mac_run.md)) |
| `run_full_study.py` | single-driver runner used for the cloud run ([guide](README_full_run.md)) |
| `mac_run_results/` | reported results: one CSV per run, OR-Tools objectives, traces, progress and lane logs, figures |
| `full_run_results/` | the earlier cloud run, kept as a cross-check |
| `Data/SOURCES.md` | the six datasets, their headers and SHA-256 checksums |

## Data

The six DIMACS files (`grid5`, `griden`, `netgen3`, `road`, `goto`, `vision`) go in `Data/` and are not
committed; `vision.txt` alone is 286 MB. Arc lines are read as `a tail head lower capacity cost`, as the
file headers state.

## Run

Python 3.9 or newer with NumPy, pandas, Numba and OR-Tools (`pip install numpy pandas numba ortools`;
add `matplotlib jupyter` for the notebook). The reported run used Python 3.12, NumPy 2.5, pandas 3.1,
Numba 0.68 and OR-Tools 9.15.

- **Colab:** put `Data/` on Google Drive at `MyDrive/NetFlow1/computational-study-3/Data/`, open the
  notebook in Colab and choose Runtime → Run all. Colab runs every instance except `vision`, about
  3 hours on a free runtime.
- **Full study:** from this folder, `bash run_on_mac.sh` sets up a virtual environment and runs all six
  instances in three parallel lanes; it took 12 hours on the M2. [README_mac_run.md](README_mac_run.md)
  covers `status`, `stop` and resuming.
- **Analysis only:** rerun the notebook on saved results without solving again:

  ```bash
  CS3_RESULTS_DIR=mac_run_results CS3_ANALYSIS_ONLY=1 python3 -m jupyter nbconvert --to notebook --execute \
    --output CS3_MinCostFlow_SSP_vs_CapacityScaling_mac_run.ipynb CS3_MinCostFlow_SSP_vs_CapacityScaling.ipynb
  ```
