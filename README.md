# mmie.7372.001.NetFlow-DyProg.fall26

Network Flows and Dynamic Programming (MMIE 7372.001, Fall 2026), Texas State University: course
projects by Abhimanyu Sharotry.

| Project | Topic | Report |
|---|---|---|
| [Computational Study 1](computational-study-1-apsp/) | All-pairs shortest paths: running Dijkstra from every node vs Floyd-Warshall, on five real networks | [report](computational-study-1-apsp/docs/comparison_report.md) |
| [Computational Study 2](computational-study-2/) | Maximum flow: shortest augmenting path vs preflow-push, on 14 network datasets | [report notebook](computational-study-2/computational_study_2.ipynb) |
| [Computational Study 3](computational-study-3/) | Minimum-cost flow: successive shortest path vs capacity scaling, on six DIMACS datasets | [analysis notebook (Mac run)](computational-study-3/CS3_MinCostFlow_SSP_vs_CapacityScaling_mac_run.ipynb) |
| [Final project](final-project-hmlv-quoting/) | Quoting high-mix, low-volume jobs under rework, scrap and due dates: generalized network flow and a time-expanded DP, on 344 benchmark jobs | [Colab notebook](final-project-hmlv-quoting/hmlv_quoting.ipynb) |

## Key findings

- **Computational Study 1:** n x Dijkstra beat Floyd-Warshall on all five networks; Floyd-Warshall
  cannot run on the two largest (its n x n table needs 36.5 and 101.7 GiB).
- **Computational Study 2:** as taught, shortest augmenting path was faster on 10 of the 13 cases that
  carry flow; with each algorithm's standard speed-ups, preflow-push was faster on 9 of 13.
- **Computational Study 3:** capacity scaling beat successive shortest path on five of six instances,
  by up to 11.7× on `goto`, through shorter Dijkstra searches rather than fewer augmentations. On
  `road` (unit capacities, U = 5) the artificial arcs of Assumption 9.4 made it 5.3× slower.
- **Final project:** quoting from averages under-quotes a job by 15.6% because a late scrap wastes all
  upstream work; the exact quote is a generalized min-cost flow solved in milliseconds. With a due
  date, adapting each step to the time left lowers cost plus lateness by 17% against the cheapest
  fixed route.

## Run on Colab

| Notebook | Data |
|---|---|
| Computational Study 2 [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/absharotry/mmie.7372.001.NetFlow-DyProg.fall26/blob/main/computational-study-2/computational_study_2.ipynb) | Reads the 14 `elist` files from your Google Drive; set the folder in its setup cell |
| Computational Study 3 [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/absharotry/mmie.7372.001.NetFlow-DyProg.fall26/blob/main/computational-study-3/CS3_MinCostFlow_SSP_vs_CapacityScaling.ipynb) | Reads the six DIMACS files from `MyDrive/NetFlow1/computational-study-3/Data/` on your Google Drive; runs every instance except `vision`, about 3 hours |
| Final project [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/absharotry/mmie.7372.001.NetFlow-DyProg.fall26/blob/main/final-project-hmlv-quoting/hmlv_quoting.ipynb) | Clones this repository and downloads the benchmark files itself; Runtime > Run all, about 6 minutes |

## Setup (one environment for all projects)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r computational-study-1-apsp/requirements.txt && pip install -e computational-study-1-apsp
pip install -r computational-study-2/requirements.txt && pip install -e computational-study-2
pip install -r final-project-hmlv-quoting/requirements.txt && pip install -e final-project-hmlv-quoting
```

Install only the projects you need. Each project's README explains how to get its data and run it,
and its `requirements-lock.txt` lists the exact versions used for the reported results.

## Layout

Every project folder is self-contained: its own package under `src/`, `tests/` (pytest), `scripts/`,
`docs/` (assignment, decisions, report) and `results/`. Raw data is never committed; each project's
`data/SOURCES.md` records download URLs and SHA-256 checksums.
