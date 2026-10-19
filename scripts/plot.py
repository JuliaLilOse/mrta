"""Plot the CSVs written by scripts/collect.py.

Prints the mean J, wait and energy per scenario, algorithm and lambda, and writes
three figures, each covering every sensor and robot count collected (one set per
algorithm if several were run, named e.g. tradeoff_greedy.png). The figures have
no titles, so they can go into a paper with their own captions:

    tradeoff.png       mean wait vs mean fleet energy as lambda varies: one panel per
                       high-level task count, one line per robot count; lambda rises from
                       right (0) to left
    wait.png           box plots of each served task's wait per lambda, whiskers at
                       1.5 IQR, outliers not drawn: one panel per high-level task count, robot
                       counts side by side
    tour_lengths.png   mean tour length per lambda, one stacked segment per robot ranked
                       busiest first within each run, so each bar is the fleet energy:
                       one panel per high-level task count, robot counts side by side; robots
                       too slight to see are merged into the robot below

The box and bar charts show only the lambdas in SHOWN_LAMBDAS, to stay readable.

    python -m scripts.collect
    python -m scripts.plot
"""
import argparse
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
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
# Ordered blues, light to dark: robot counts (more robots = darker) and robot ranks
# (busiest = darkest).
BLUES = ["#86b6ef", "#6da7ec", "#5598e7", "#3987e5", "#2a78d6",
         "#256abf", "#1c5cab", "#184f95", "#104281", "#0d366b"]
# Wait boxes and tour bars: one fill per robot count, light to mid blue so the dark
# outlines, medians and lines between tour segments stay visible.
ROBOT_BLUES = [BLUES[0], BLUES[4], BLUES[2], BLUES[6]]
# A dash pattern per robot count on top of its color, so lines stay apart in grayscale.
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
    # Panel titles: the high-level task count and the mean number of low-level tasks
    # its instances hide (every one is revealed, since every sensor gets visited).
    low = (runs.known - runs.n_high).groupby(runs.n_high).mean()
    titles = {n_high: f"{n_high} high-level tasks, ~{low[n_high]:.0f} low-level" for n_high in low.index}

    # Keep the algorithm order fixed, whatever subset was collected.
    algos = [a for a in ALGORITHMS if a in set(runs.algorithm)]
    algos += sorted(set(runs.algorithm) - set(algos))
    lams = sorted(runs.lam.unique())
    # The box and bar charts show a few lambdas, so they stay readable; the tradeoff
    # curves use them all.
    shown = [lam for lam in lams if lam in SHOWN_LAMBDAS] or lams
    for algo in algos:
        pick = lambda d: d[d.algorithm == algo]
        path = lambda name: os.path.join(out, f"{name}.png" if len(algos) == 1 else f"{name}_{algo}.png")
        plot_tradeoff(pick(runs), lams, titles, path("tradeoff"))
        plot_wait(pick(tasks), shown, titles, path("wait"))
        plot_tour_lengths(pick(robots), shown, titles, path("tour_lengths"))
        print(f"wrote {path('tradeoff')}, {path('wait')}, {path('tour_lengths')}")


def plot_tradeoff(runs, lams, titles, path):
    highs, ms = sorted(runs.n_high.unique()), sorted(runs.robots.unique())
    means = runs.groupby(["n_high", "robots", "lam"])[["mean_wait", "energy"]].mean()
    fig, axes = plt.subplots(1, len(highs), figsize=(0.6 + 3.2 * len(highs), 2.8), squeeze=False)
    for ax, n_high in zip(axes[0], highs):
        # At high lambda the robot counts converge, so the fewest robots (the shortest
        # line) goes on top. Dark marker outlines keep the light blue visible.
        for i, (m, color, style) in enumerate(zip(ms, ROBOT_BLUES, LINESTYLES)):
            pts = means.loc[(n_high, m)]
            ax.plot(pts.energy, pts.mean_wait, color=color, linewidth=1.5, markersize=4,
                    markeredgecolor=BLUES[-1], markeredgewidth=0.6, label=f"{m} robots",
                    zorder=2 + len(ms) - i, **style)
        ax.set_title(titles[n_high])
    # mark which end of the curves is which lambda, once
    first = means.loc[(highs[0], ms[0])]
    # λ = 0 sits low on the right, so its label goes above; the top-left end would hit
    # the panel title, so its label goes beside it
    for lam, offset, ha in ((lams[0], (0, 6), "right"), (lams[-1], (7, -2), "left")):
        axes[0][0].annotate(f"λ = {lam:g}", (first.energy[lam], first.mean_wait[lam]), xytext=offset,
                            textcoords="offset points", ha=ha, va="center" if ha == "left" else "baseline",
                            fontsize=7, color="#555555")
    axes[0][0].set_ylabel("Mean task wait")
    handles, _ = axes[0][0].get_legend_handles_labels()
    finish_robot_panels(fig, "Fleet energy (moves)", handles, path)


def plot_wait(tasks, lams, titles, path):
    """Box plots of each served task's wait per lambda: one panel per high-level task count,
    robot counts side by side."""
    highs, ms = sorted(tasks.n_high.unique()), sorted(tasks.robots.unique())
    fig, axes = plt.subplots(1, len(highs), figsize=(0.6 + 3.2 * len(highs), 2.8), squeeze=False)
    for ax, n_high in zip(axes[0], highs):
        sns.boxplot(data=tasks[tasks.n_high == n_high], x="lam", y="wait", hue="robots", order=lams,
                    hue_order=ms, palette=dict(zip(ms, ROBOT_BLUES)), saturation=1, showfliers=False,
                    gap=0.1, linewidth=0.8, linecolor=BLUES[-1], legend=False, ax=ax)
        ax.set_title(titles[n_high])
        ax.set_ylabel("")
        lambda_axis(ax, lams)
    axes[0][0].set_ylabel("Task wait (time units)")
    finish_robot_panels(fig, "λ (weight on energy)", robot_patches(ms), path)


def plot_tour_lengths(robots, lams, titles, path):
    """Stacked bars of mean tour length, one segment per robot ranked busiest first
    within each run (busiest at the bottom), so each bar's height is the mean fleet
    energy and the number of visible segments is the number of robots that work.

    Ranking within a run (rather than by robot id) shows how the work is split: at
    high lambda one robot does nearly everything and the rest stay at the depot.
    """
    highs, ms = sorted(robots.n_high.unique()), sorted(robots.robots.unique())
    rank = robots.groupby("run").tour_length.rank(ascending=False, method="first").astype(int)
    means = robots.assign(rank=rank).groupby(["robots", "n_high", "lam", "rank"]).tour_length.mean().unstack(
        "rank", fill_value=0)
    totals = means.sum(axis=1)
    # One panel per high-level task count; at each lambda, one bar per robot count side by side,
    # 0.8 / len(ms) apart as in seaborn's dodged boxes.
    fig, axes = plt.subplots(1, len(highs), figsize=(0.6 + 3.2 * len(highs), 2.8), squeeze=False)
    step = 0.8 / len(ms)
    for ax, n_high in zip(axes[0], highs):
        # a segment thinner than its own outline would read as a line, not a robot
        min_height = 0.015 * totals.xs(n_high, level="n_high").max()
        for j, (m, color) in enumerate(zip(ms, ROBOT_BLUES)):
            for i, lam in enumerate(lams):
                heights = fold_slivers(means.loc[(m, n_high, lam)].iloc[:m], min_height)
                bottoms = [sum(heights[:k]) for k in range(len(heights))]
                ax.bar([i + (j - (len(ms) - 1) / 2) * step] * len(heights), heights, bottom=bottoms,
                       width=step * 0.9, color=color, edgecolor=BLUES[-1], linewidth=1)
        ax.set_title(titles[n_high])
        lambda_axis(ax, lams)
    axes[0][0].set_ylabel("Mean tour length (moves)")
    finish_robot_panels(fig, "λ (weight on energy)", robot_patches(ms), path)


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


def robot_patches(ms):
    """Legend swatches for the robot counts, as filled in the box and bar charts."""
    return [Patch(facecolor=color, edgecolor=BLUES[-1], linewidth=0.8, label=f"{m} robots")
            for m, color in zip(ms, ROBOT_BLUES)]


def finish_robot_panels(fig, xlabel, handles, path):
    """One x label under all the panels and one robot-count legend above them, then save."""
    fig.supxlabel(xlabel, fontsize=9)
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 1), ncol=len(handles))
    save(fig, path)



def save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
