"""Redraw Fig. 1 and Fig. 2 into docs/figures (Fig. 2 from results/fig2_expert_profile.json; --recompute
solves M0 and M1 again for every job, about 4 min).

    python scripts/make_figures.py [--recompute]
"""
import argparse

from hmlv.figures import expert_profile, fig_expert, fig_network

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--recompute", action="store_true")
    a = ap.parse_args()
    fig_network()
    fig_expert(expert_profile() if a.recompute else None)
