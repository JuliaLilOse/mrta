"""Plot the CSVs written by scripts/collect.py.

Prints the mean J, wait and energy per scenario, algorithm and lambda, and writes
three figures comparing the algorithms, each covering every robot count collected
(one set per high-level task count if several were run, named e.g. tradeoff_30.png).
The figures have no titles, so they can go into a paper with their own captions:

    tradeoff.png       mean wait vs mean fleet energy as lambda varies: one panel per
                       robot count, one line per algorithm; lambda rises from right (0)
                       to left, is written beside each point of the last algorithm's
                       curve, and a thin gray line joins the algorithms' points for
                       the same lambda
    wait.png           box plots of each served task's wait per lambda, whiskers at
                       1.5 IQR, outliers not drawn: one panel per robot count, algorithms
                       side by side
    tour_lengths.png   mean tour length per lambda, one stacked segment per robot ranked
                       busiest first within each run, so each bar is the fleet energy:
                       one panel per robot count, algorithms side by side; robots too
                       slight to see are merged into the robot below

The box and bar charts show only the lambdas in SHOWN_LAMBDAS, to stay readable.

    python -m scripts.collect
    python -m scripts.plot
"""
import argparse
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.patches import Patch

from mrta import ALGORITHMS

plt.rcParams.update({
    "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
    "font.size": 9, "axes.titlesize": 9, "axes.labelsize": 9,
    "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8, "legend.frameon": False,
    "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.8,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": "#e6e6e6", "grid.linewidth": 0.6,
    "axes.axisbelow": True,
})
# One color per algorithm, in the order of ALGORITHMS, so an algorithm keeps its color
# whichever subset was collected: greedy, the reference, in gray, then blue, teal, purple.
ALGO_COLORS = ["#9a9a9a", "#2a78d6", "#2a9d8f", "#6a4c93"]
# Legend names; an algorithm without one is shown by its key.
ALGO_LABELS = {"greedy": "Greedy, keep tours", "greedy_reassign": "Greedy, reassign all"}
# Dark outlines, medians and lines between tour segments, visible on every fill.
INK = "#333333"
# A dash pattern per algorithm on top of its color, so lines stay apart in grayscale.
LINESTYLES = [dict(linestyle="-", marker="o"), dict(linestyle="--", marker="s"),
              dict(linestyle=":", marker="^"), dict(linestyle="-.", marker="D")]
KEYS = ["run", "algorithm", "lam", "n_high", "robots"]
# Lambdas shown in the box and bar charts: no trade-off, a little weight on energy, the
# middle, and where robots go idle and waits climb.
SHOWN_LAMBDAS = [0, 0.25, 0.5, 0.8, 0.9, 0.99]


def main():
    ap = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    ap.add_argument("--results", default="results", help="folder with the CSVs from scripts.collect")
    ap.add_argument("--out", help="folder for the plots (default: the results folder)")
    args = ap.parse_args()
    out = args.out or args.results
    os.makedirs(out, exist_ok=True)

    runs = pd.read_csv(os.path.join(args.results, "runs.csv"))
    # robots.csv and tasks.csv only have the run id: look the rest up from the run.
    robots = pd.read_csv(os.path.join(args.results, "robots.csv")).merge(runs[KEYS], on="run")
    tasks = pd.read_csv(os.path.join(args.results, "tasks.csv")).merge(runs[KEYS], on="run")

    summary = runs.groupby(["n_high", "robots", "algorithm", "lam"])[["objective", "mean_wait", "energy"]].mean()
    summary.index.names = ["high-level", "robots", "algorithm", "λ"]
    print(summary.rename(columns={"objective": "J", "mean_wait": "mean wait"}).round(1).to_string(), "\n")
    # How many robots leave the depot per run: the tour bars average this away, and it
    # varies most where greedy switches from spreading work to sending one robot.
    working = (robots.tour_length > 0).groupby([robots.run, robots.n_high, robots.robots, robots.algorithm,
                                                 robots.lam]).sum()
    working = working.groupby(level=["n_high", "robots", "algorithm", "lam"]).describe()[
        ["min", "25%", "50%", "75%", "max"]].astype(int)
    working.index.names = ["high-level", "robots", "algorithm", "λ"]
    print("Robots that leave the depot per run")
    print(working.rename(columns={"50%": "median"}).to_string(), "\n")
    # Keep the algorithm order fixed, whatever subset was collected.
    algos = [a for a in ALGORITHMS if a in set(runs.algorithm)]
    algos += sorted(set(runs.algorithm) - set(algos))
    colors = dict(zip([*ALGORITHMS, *sorted(set(runs.algorithm) - set(ALGORITHMS))], ALGO_COLORS))
    lams = sorted(runs.lam.unique())
    # The box and bar charts show a few lambdas, so they stay readable; the tradeoff
    # curves use them all.
    shown = [lam for lam in lams if lam in SHOWN_LAMBDAS] or lams
    highs = sorted(runs.n_high.unique())
    for n_high in highs:
        pick = lambda d: d[d.n_high == n_high]
        path = lambda name: os.path.join(out, f"{name}.png" if len(highs) == 1 else f"{name}_{n_high}.png")
        plot_tradeoff(pick(runs), algos, colors, lams, path("tradeoff"))
        plot_wait(pick(tasks), algos, colors, shown, path("wait"))
        plot_tour_lengths(pick(robots), algos, colors, shown, path("tour_lengths"))
        # For the caption: the mean number of low-level tasks the instances hide (every
        # one is revealed, since every sensor gets visited).
        low = (pick(runs).known - n_high).mean()
        print(f"{n_high} high-level tasks, ~{low:.0f} low-level: "
              f"wrote {path('tradeoff')}, {path('wait')}, {path('tour_lengths')}")


def plot_tradeoff(runs, algos, colors, lams, path):
    ms = sorted(runs.robots.unique())
    means = runs.groupby(["robots", "algorithm", "lam"])[["mean_wait", "energy"]].mean()
    fig, axes = plt.subplots(1, len(ms), figsize=(0.6 + 3.2 * len(ms), 2.8), squeeze=False)
    for ax, m in zip(axes[0], ms):
        for i, (algo, style) in enumerate(zip(algos, LINESTYLES)):
            pts = means.loc[(m, algo)]
            ax.plot(pts.energy, pts.mean_wait, color=colors[algo], linewidth=1.5, markersize=4,
                    markeredgecolor=INK, markeredgewidth=0.6, label=ALGO_LABELS.get(algo, algo),
                    zorder=2 + len(algos) - i, **style)
        # Join each lambda's points across the algorithms, so one lambda can be followed
        # from curve to curve.
        for lam in lams:
            pair = means.loc[[(m, algo, lam) for algo in algos]]
            ax.plot(pair.energy, pair.mean_wait, color="#c8c8c8", linewidth=0.7, zorder=1)
        ax.set_title(f"{m} robots", fontweight="bold")
        ax.margins(x=0.08, y=0.12)      # room for the lambda labels inside the panel
    axes[0][0].set_ylabel("Mean task wait")
    fig.tight_layout()      # the labels are spaced on the final panel sizes
    for ax, m in zip(axes[0], ms):
        label_lambdas(ax, means.loc[(m, algos[-1])], lams)
    handles, _ = axes[0][0].get_legend_handles_labels()
    finish_panels(fig, "Fleet energy (moves)", handles, path)


def label_lambdas(ax, pts, lams, pad=2):
    """Write each lambda beside its point on one curve, on the outside of the curve (to
    the right where it is steep, above where it is flat); the highest goes above and
    right of its point as "λ = ...". Both ends are labelled first, then the rest from high
    lambda to low; a label that would come within pad pixels of one already written is
    dropped, so the bunched low-lambda points stay readable."""
    renderer = ax.figure.canvas.get_renderer()
    xy = {lam: ax.transData.transform((pts.energy[lam], pts.mean_wait[lam])) for lam in lams}
    placed = []
    for lam in [lams[-1], lams[0], *reversed(lams[1:-1])]:
        if lam == lams[-1]:
            text, offset, ha, va = f"λ = {lam:g}", (-3, 5), "left", "bottom"
        else:
            # normal to the curve through the neighbouring points, turned towards the
            # upper right (the outside of the curve)
            i = lams.index(lam)
            dx, dy = xy[lams[min(i + 1, len(lams) - 1)]] - xy[lams[max(i - 1, 0)]]
            nx, ny = -dy, dx
            if nx + ny < 0:
                nx, ny = -nx, -ny
            nx, ny = np.array([nx, ny]) / np.hypot(nx, ny)
            text, offset = f"{lam:g}", (6 * nx, 6 * ny)
            ha = "right" if nx < -0.4 else "left" if nx > 0.4 else "center"
            va = "top" if ny < -0.4 else "bottom" if ny > 0.4 else "center"
        label = ax.annotate(text, (pts.energy[lam], pts.mean_wait[lam]), xytext=offset,
                            textcoords="offset points", ha=ha, va=va, fontsize=7, color="#555555")
        box = label.get_window_extent(renderer).padded(pad)
        if any(box.overlaps(other) for other in placed):
            label.remove()
        else:
            placed.append(box)


def plot_wait(tasks, algos, colors, lams, path):
    """Box plots of each served task's wait per lambda: one panel per robot count,
    algorithms side by side."""
    ms = sorted(tasks.robots.unique())
    fig, axes = plt.subplots(1, len(ms), figsize=(0.6 + 3.2 * len(ms), 2.8), squeeze=False)
    for ax, m in zip(axes[0], ms):
        sns.boxplot(data=tasks[tasks.robots == m], x="lam", y="wait", hue="algorithm", order=lams,
                    hue_order=algos, palette=colors, saturation=1, showfliers=False,
                    gap=0.1, linewidth=0.8, linecolor=INK, legend=False, ax=ax)
        ax.set_title(f"{m} robots", fontweight="bold")
        ax.set_ylabel("")
        lambda_axis(ax, lams)
    axes[0][0].set_ylabel("Task wait (time units)")
    finish_panels(fig, "λ (weight on energy)", algo_patches(algos, colors), path)


def plot_tour_lengths(robots, algos, colors, lams, path):
    """Stacked bars of mean tour length, one segment per robot ranked busiest first
    within each run (busiest at the bottom), so each bar's height is the mean fleet
    energy and the number of visible segments is the number of robots that work.

    Ranking within a run (rather than by robot id) shows how the work is split: at
    high lambda one robot does nearly everything and the rest stay at the depot.
    """
    ms = sorted(robots.robots.unique())
    rank = robots.groupby("run").tour_length.rank(ascending=False, method="first").astype(int)
    means = robots.assign(rank=rank).groupby(["robots", "algorithm", "lam", "rank"]).tour_length.mean().unstack(
        "rank", fill_value=0)
    totals = means.sum(axis=1)
    # One panel per robot count; at each lambda, one bar per algorithm side by side,
    # 0.8 / len(algos) apart as in seaborn's dodged boxes.
    fig, axes = plt.subplots(1, len(ms), figsize=(0.6 + 3.2 * len(ms), 2.8), squeeze=False)
    step = 0.8 / len(algos)
    for ax, m in zip(axes[0], ms):
        # a segment thinner than its own outline would read as a line, not a robot
        min_height = 0.015 * totals.xs(m, level="robots").max()
        for j, algo in enumerate(algos):
            for i, lam in enumerate(lams):
                heights = fold_slivers(means.loc[(m, algo, lam)].iloc[:m], min_height)
                bottoms = [sum(heights[:k]) for k in range(len(heights))]
                ax.bar([i + (j - (len(algos) - 1) / 2) * step] * len(heights), heights, bottom=bottoms,
                       width=step * 0.9, color=colors[algo], edgecolor=INK, linewidth=1)
        ax.set_title(f"{m} robots", fontweight="bold")
        lambda_axis(ax, lams)
    axes[0][0].set_ylabel("Mean tour length (moves)")
    finish_panels(fig, "λ (weight on energy)", algo_patches(algos, colors), path)


def fold_slivers(heights, min_height):
    """A bar's segment heights, busiest robot first, with each segment under min_height
    added to the one below it (robots that never left the depot add 0), so every line
    drawn marks a robot you can see and the bar keeps its total height."""
    folded = []
    for height in heights:
        if height >= min_height or not folded:
            folded.append(height)
        else:
            folded[-1] += height
    return folded


def lambda_axis(ax, lams):
    """λ values are unevenly spaced: place them evenly and label each tick by value."""
    ax.set_xticks(range(len(lams)), [f"{lam:g}" for lam in lams])
    ax.set_xlabel("")
    ax.tick_params(axis="x", length=0)
    ax.grid(axis="x", visible=False)


def algo_patches(algos, colors):
    """Legend swatches for the algorithms, as filled in the box and bar charts."""
    return [Patch(facecolor=colors[algo], edgecolor=INK, linewidth=0.8,
                  label=ALGO_LABELS.get(algo, algo)) for algo in algos]


def finish_panels(fig, xlabel, handles, path):
    """One x label under all the panels and a small algorithm legend in one line above
    the panel titles, both centered on the panels; then save."""
    label = fig.supxlabel(xlabel, fontsize=9)
    fig.tight_layout()      # the label and legend are placed on the final panel positions
    panels = fig.axes
    center = (panels[0].get_position().x0 + panels[-1].get_position().x1) / 2
    renderer = fig.canvas.get_renderer()
    pt = fig.dpi / 72 / fig.bbox.height         # one point, in figure coordinates
    # the x label 4 points under the lowest tick labels
    ticks_bottom = min(ax.xaxis.get_tightbbox(renderer).y0 for ax in panels) / fig.bbox.height
    label.set_position((center, ticks_bottom - 4 * pt))
    label.set_verticalalignment("top")
    # the legend 14 points above the panel titles, smaller than the rest of the text
    titles_top = max(ax.title.get_window_extent(renderer).y1 for ax in panels) / fig.bbox.height
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(center, titles_top + 14 * pt),
               ncol=len(handles), fontsize=7, borderaxespad=0, borderpad=0, handlelength=1.8,
               handleheight=0.6, handletextpad=0.4, columnspacing=1.2, markerscale=0.8)
    save(fig, path)


def save(fig, path):
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
