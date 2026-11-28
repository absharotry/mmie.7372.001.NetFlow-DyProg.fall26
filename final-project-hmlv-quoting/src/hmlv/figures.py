"""Paper figures (IEEE single column, 3.5 in wide): Fig. 1 job network, Fig. 2 expert placement."""
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle, FancyArrowPatch

from .data import PROJECT, RESULTS, core_paths
from .generator import build_instance
from .models import solve_m0, solve_m1
from .registry import SCENARIOS, params

FIGS = PROJECT / "docs" / "figures"
STYLE = {"font.family": "serif", "font.serif": ["TeX Gyre Termes", "Liberation Serif", "DejaVu Serif"],
         "font.size": 7, "mathtext.fontset": "stix", "pdf.fonttype": 42}
NAMES = {"A_lower_quality": "A (lower quality)", "C_default": "C (default)", "B_higher_quality": "B (higher quality)"}


def _save(fig, name, out):
    if out is not None:
        Path(out).mkdir(parents=True, exist_ok=True)
        fig.savefig(Path(out) / f"{name}.pdf", bbox_inches="tight", pad_inches=0.02)
        fig.savefig(Path(out) / f"{name}.png", dpi=300, bbox_inches="tight", pad_inches=0.02)
    return fig


def _arrow(ax, a, b, style="-", rad=0.0, color="0.35", lw=0.6, shrink=9.5):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>,head_length=0.5,head_width=0.25",
                                 connectionstyle=f"arc3,rad={rad}", linestyle=style, color=color, lw=lw,
                                 shrinkA=shrink, shrinkB=shrink, mutation_scale=6))


def fig_network(out=FIGS):
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(3.5, 1.95))
        ax.set_xlim(-0.3, 6.9); ax.set_ylim(-1.9, 1.62); ax.axis("off"); ax.set_aspect("equal")
        X = {1: 1.25, 2: 2.6, 3: 3.95, 4: 5.6}
        Ys = {1: [1, 0, -1], 2: [0.5, -0.5], 3: [1, 0, -1], 4: [0.5, -0.5]}
        labs = {1: ["M1\nE", "M3\nX", "M3\nN"], 2: ["M2\nX", "M5\nE"], 3: ["M1\nN", "M1\nX", "M4\nE"], 4: ["M6\nX", "M2\nE"]}
        P = {(k, i): (X[k], y) for k in X for i, y in enumerate(Ys[k])}
        s, t = (0.0, 0.0), (6.65, 0.0)
        for (k, i), p in P.items():
            ax.add_patch(Circle(p, 0.25, fc="0.93", ec="black", lw=0.6, zorder=3))
            ax.text(*p, labs[k][i], fontsize=4.6, ha="center", va="center", zorder=4, linespacing=0.95)
        for p, lab in ((s, "s"), (t, "t")):
            ax.add_patch(Circle(p, 0.2, fc="white", ec="black", lw=0.8, zorder=3))
            ax.text(*p, lab, ha="center", va="center", fontsize=8, zorder=4)
        grey = dict(color="0.75", lw=0.4)
        for i in range(3):
            _arrow(ax, s, P[(1, i)], **grey)
        for k in (1, 2):
            for i in range(len(Ys[k])):
                for j in range(len(Ys[k + 1])):
                    _arrow(ax, P[(k, i)], P[(k + 1, j)], **grey)
        for y in Ys[3]:
            ax.plot([X[3] + 0.27, X[3] + 0.6], [y, y * 0.7], **grey)
        ax.text(4.78, 0.0, r"$\cdots$", ha="center", va="center", fontsize=9)
        for i, y in enumerate(Ys[4]):
            ax.plot([X[4] - 0.6, X[4] - 0.27], [y * 0.7, y], **grey)
            _arrow(ax, P[(4, i)], t, **grey)
        route = [s, P[(1, 0)], P[(2, 1)], P[(3, 2)]]
        for a, b in zip(route[:-1], route[1:]):
            _arrow(ax, a, b, color="black", lw=0.9)
        ax.text(0.5, 0.68, r"pass, $p$", fontsize=5.5, ha="center", va="center", rotation=39)
        x, y = P[(2, 1)]
        ax.add_patch(FancyArrowPatch((x + 0.1, y - 0.23), (x - 0.1, y - 0.23), connectionstyle="arc3,rad=-2.2",
                                     arrowstyle="-|>,head_length=0.4,head_width=0.2", lw=0.6, color="black",
                                     mutation_scale=6, zorder=5))
        ax.text(x, y - 0.66, r"retry, $(1-r)\rho$", ha="center", va="center", fontsize=5.2,
                bbox=dict(fc="white", ec="none", pad=0.15))
        _arrow(ax, P[(2, 1)], P[(2, 0)], style=(0, (2, 1.5)), rad=0.6, color="black", lw=0.6)
        ax.text(x + 0.3, 0.0, "switch", fontsize=5.2, ha="left", va="center", bbox=dict(fc="white", ec="none", pad=0.15))
        ax.add_patch(FancyArrowPatch(P[(3, 2)], s, connectionstyle="arc3,rad=-0.5", linestyle=(0, (4, 2)),
                                     arrowstyle="-|>,head_length=0.5,head_width=0.25", lw=0.7, color="black",
                                     shrinkA=9.5, shrinkB=8, mutation_scale=6))
        ax.text(1.95, -1.72, r"scrap, $(1-r)(1-\rho)$: restart at step 1, new material", ha="center", va="top", fontsize=5.2)
        for k, xx in X.items():
            ax.text(xx, 1.45, f"step {k if k < 4 else 'K'}", ha="center", fontsize=6, color="0.3")
        return _save(fig, "fig1_network", out)


def expert_profile(scenarios=tuple(NAMES), bins=5, instances=None, results=RESULTS):
    """Share of steps run by experts, by relative position on the M0 and M1 routes (jobs with K >= 4)."""
    prof = {}
    for sc in scenarios:
        par = params(**SCENARIOS[sc])
        acc = {"m0": np.zeros(bins), "m1": np.zeros(bins)}
        cnt = np.zeros(bins)
        for path in core_paths(instances):
            _, jobs, _ = build_instance(path, par)
            for j in jobs:
                if j.K < 4:
                    continue
                routes = {"m0": solve_m0(j)[0], "m1": solve_m1(j)["route"]}
                for k in range(j.K):
                    b = min(int(bins * k / j.K), bins - 1)
                    cnt[b] += 1
                    for tag, r in routes.items():
                        acc[tag][b] += r[k].level == "expert"
        prof[sc] = {tag: (v / cnt).tolist() for tag, v in acc.items()}
    if results is not None:
        json.dump(prof, open(Path(results) / "fig2_expert_profile.json", "w"), indent=1)
    return prof


def fig_expert(prof=None, out=FIGS):
    prof = prof or json.load(open(RESULTS / "fig2_expert_profile.json"))
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(3.5, 1.75))
        x = (np.arange(5) + 0.5) * 20
        shades = {"A_lower_quality": "0.0", "C_default": "0.35", "B_higher_quality": "0.65"}
        for sc, p in prof.items():
            ax.plot(x, 100 * np.array(p["m1"]), "-o", color=shades[sc], ms=2.5, lw=1, label=f"M1, {NAMES[sc]}")
        ax.plot(x, 100 * np.array(prof["C_default"]["m0"]), "--", color="0.35", lw=1, label="M0 (averages), C")
        ax.set_xlabel("Position of the step along the route (%)")
        ax.set_ylabel("Steps run by experts (%)")
        ax.set_xticks([0, 20, 40, 60, 80, 100]); ax.set_xlim(0, 100); ax.set_ylim(0, None)
        ax.spines[["top", "right"]].set_visible(False)
        ax.legend(frameon=False, fontsize=5.5, loc="upper left")
        return _save(fig, "fig2_expert", out)
