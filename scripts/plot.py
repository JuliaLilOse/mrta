"""Plot the CSVs written by scripts/collect.py.

Reads runs.csv, robots.csv and tasks.csv from the results folder, prints the mean
of each metric per scenario, algorithm and lambda, and writes:

    tradeoff.png       mean energy vs mean wait, one point per lambda, one line per algorithm
    wait_by_level.png  box plots of each served task's wait per lambda, high- vs low-level
    tour_lengths.png   box plots of each robot's tour length per lambda
    handoffs.png       box plots of each run's handoff share per lambda: the % of revealed
                       (low-level) tasks served by a robot other than the one that revealed them
    response.png       box plots of each revealed task's response time per lambda: the time
                       from its reveal to its service

The box plots have one panel per algorithm. If the results hold several sensor
and robot counts (collect --high ... --robots ...), the box plots go in one
subfolder per combination, e.g. sensors10_robots4/, and comparison plots are
added in place of tradeoff.png, with one panel per sensor count and one line per
robot count:

    grid_tradeoff.png     mean energy vs mean wait across lambda
    grid_robots_used.png  mean number of robots that leave the depot, per lambda
    grid_handoffs.png     mean handoff share, per lambda
    grid_response.png     mean response time of revealed tasks, per lambda

    python -m scripts.collect
    python -m scripts.plot
    python -m scripts.plot --results results/grid
"""
import argparse
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from mrta import ALGORITHMS

# One color per algorithm (and per task level); text stays in neutral ink.
SERIES_COLORS = ["#2a78d6", "#eb6834", "#1f9e6e", "#8a5cd1", "#c8a400", "#d6457a"]
# Ordered blues, light to dark, for robot counts (more robots = darker).
RAMP = ["#86b6ef", "#6da7ec", "#5598e7", "#3987e5", "#2a78d6",
        "#256abf", "#1c5cab", "#184f95", "#104281", "#0d366b"]
SURFACE, TEXT, TEXT_2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
LEVELS = {"H": "high-level (sensors)", "L": "low-level (clusters)"}
SCENARIO = ["n_high", "robots"]


def main():
    ap = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    ap.add_argument("--results", default="results", help="folder with the CSVs from scripts.collect")
    ap.add_argument("--out", help="folder for the plots (default: the results folder)")
    args = ap.parse_args()
    out = args.out or args.results

    runs = pd.read_csv(os.path.join(args.results, "runs.csv"))
    # robots.csv and tasks.csv only have the run id: look the rest up from the run.
    keys = runs[["run", "algorithm", "lam", *SCENARIO]]
    robots = pd.read_csv(os.path.join(args.results, "robots.csv")).merge(keys, on="run")
    tasks = pd.read_csv(os.path.join(args.results, "tasks.csv")).merge(keys, on="run")
    if "handoffs" not in runs or "response" not in tasks:
        ap.error(f"{args.results} was collected by an older scripts.collect: re-run it")
    # Handoff share and mean response time of revealed tasks per run; runs with no
    # revealed tasks get NaN and are left out.
    low = tasks[tasks.level == "L"].groupby("run")
    runs["handoff_pct"] = 100 * runs.handoffs / runs.run.map(low.size())
    runs["response"] = runs.run.map(low.response.mean())
    # Keep the algorithm order (and so the colors) fixed, whatever subset was collected.
    algos = [a for a in ALGORITHMS if a in set(runs.algorithm)]
    algos += sorted(set(runs.algorithm) - set(algos))
    lams = sorted(runs.lam.unique())

    summary = runs.groupby([*SCENARIO, "algorithm", "lam"])[
        ["objective", "mean_wait", "energy", "served", "known", "handoffs", "response"]].mean()
    print(f"{'sensors':>7} {'robots':>6} {'algorithm':10} {'lambda':>6} {'J':>10} {'mean wait':>10} "
          f"{'energy':>8} {'served':>11} {'handoffs':>8} {'response':>8}")
    for (n_high, m, algo, lam), s in summary.iterrows():
        print(f"{n_high:7} {m:6} {algo:10} {lam:6g} {s.objective:10.1f} {s.mean_wait:10.2f} "
              f"{s.energy:8.1f} {s.served:5.1f}/{s.known:<5.1f} {s.handoffs:8.1f} {s.response:8.1f}")

    scenarios = sorted(runs.groupby(SCENARIO).groups)
    if len(scenarios) == 1:
        paths = plot_scenario(runs, robots, tasks, algos, lams, out)
        print(f"\nwrote {', '.join(paths)}")
        return
    for n_high, m in scenarios:
        pick = lambda d: d[(d.n_high == n_high) & (d.robots == m)]
        # grid_tradeoff.png covers every combination, so skip the per-combination one
        plot_scenario(pick(runs), pick(robots), pick(tasks), algos, lams,
                      os.path.join(out, f"sensors{n_high}_robots{m}"), tradeoff=False)
    paths = plot_grid(runs, robots, algos, lams, out)
    print(f"\nwrote {', '.join(paths)}, and box plots for each of the "
          f"{len(scenarios)} combinations in {os.path.join(out, 'sensors*_robots*')}/")


def plot_scenario(runs, robots, tasks, algos, lams, out, tradeoff=True):
    """The box plots, and the tradeoff plot if `tradeoff`, for one sensor and robot
    count. Returns the file paths."""
    os.makedirs(out, exist_ok=True)
    subtitle = f"{fmt(runs.n_high)} sensors, {fmt(runs.robots)} robots, {runs.seed.nunique()} instances"
    paths = [os.path.join(out, name)
             for name in ("wait_by_level.png", "tour_lengths.png", "handoffs.png", "response.png",
                          "tradeoff.png")]
    if tradeoff:
        summary = runs.groupby(["algorithm", "lam"])[["mean_wait", "energy"]].mean()
        plot_tradeoff(summary, algos, lams, subtitle, paths[4])
    else:
        paths.pop()
    plot_boxes(tasks, "wait", algos, lams, "Wait per served task (time units)",
               f"Task wait by level across λ  ·  {subtitle}", paths[0], hue="level", hue_labels=LEVELS)
    # At high lambda most robots stay at the depot, so the median can sit at 0: say how many.
    idle = robots.groupby(["algorithm", "lam"]).tour_length.apply(lambda s: (s == 0).mean())
    plot_boxes(robots, "tour_length", algos, lams, "Tour length per robot (moves)",
               f"Robot tour lengths across λ  ·  {subtitle}", paths[1],
               notes={key: f"{share:.0%} idle" for key, share in idle.items()})
    plot_boxes(runs, "handoff_pct", algos, lams, "Revealed tasks served by another robot (%)",
               f"Handoffs across λ  ·  {subtitle}", paths[2])
    plot_boxes(tasks[tasks.level == "L"], "response", algos, lams,
               "Time from reveal to service (time units)",
               f"Response to revealed tasks across λ  ·  {subtitle}", paths[3])
    return paths


def fmt(column):
    """The values in a column, joined, e.g. '4' or '4/6'."""
    return "/".join(str(v) for v in sorted(column.unique()))


def plot_tradeoff(summary, algos, lams, subtitle, path):
    fig, ax = plt.subplots(figsize=(7, 4.5), facecolor=SURFACE)
    for algo in algos:
        xs = [summary.loc[algo, lam].energy for lam in lams]
        ys = [summary.loc[algo, lam].mean_wait for lam in lams]
        color = SERIES_COLORS[algos.index(algo) % len(SERIES_COLORS)]
        ax.plot(xs, ys, color=color, linewidth=2, label=algo, zorder=2)
        ax.scatter(xs, ys, s=64, color=color, edgecolors=SURFACE, linewidths=2, zorder=3)
        # direct label at the low-lambda end of each line
        ax.annotate(algo, (xs[0], ys[0]), xytext=(6, 4), textcoords="offset points",
                    color=TEXT, fontsize=9)
    # label each lambda value once, on the first line (avoids collisions); the
    # largest lambdas often land close together, so the last label goes above
    for lam in lams:
        s = summary.loc[algos[0], lam]
        ax.annotate(f"λ={lam:g}", (s.energy, s.mean_wait), xytext=(6, 6 if lam == lams[-1] else -12),
                    textcoords="offset points", color=TEXT_2, fontsize=8)

    ax.set_xlabel("Fleet energy per instance (moves, mean)", color=TEXT_2)
    ax.set_ylabel("Mean task wait (time units, mean)", color=TEXT_2)
    ax.set_title(f"Wait vs energy across λ  ·  {subtitle}", color=TEXT, loc="left", fontsize=11)
    style(ax)
    ax.legend(frameon=False, loc="upper right", labelcolor=TEXT)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_boxes(data, y, algos, lams, ylabel, title, path, hue=None, hue_labels=None, notes=None):
    """Box plots of column `y` per lambda, one panel per algorithm, split by column `hue` if given.

    hue_labels maps each hue value to its legend label, in plotting order. notes maps
    (algorithm, lambda) to a line of text shown under that lambda's tick label.
    """
    fig, axes = plt.subplots(1, len(algos), figsize=(1 + 6 * len(algos), 4.5),
                             facecolor=SURFACE, sharey=True, squeeze=False)
    if hue:
        colors = dict(hue=hue, hue_order=list(hue_labels), palette=dict(zip(hue_labels, SERIES_COLORS)))
    else:
        colors = dict(color=SERIES_COLORS[0])
    for ax, algo in zip(axes[0], algos):
        sns.boxplot(data=data[data.algorithm == algo], x="lam", y=y, order=lams, ax=ax, **colors,
                    saturation=1, gap=0.15, linewidth=1, linecolor=TEXT_2, fliersize=2,
                    medianprops=dict(color=TEXT, linewidth=2))
        # lambda values are unevenly spaced; boxes sit at even positions labelled by value
        ax.set_xticks(range(len(lams)), [f"{lam:g}" + (f"\n{notes[algo, lam]}" if notes else "")
                                         for lam in lams])
        ax.set_xlabel("λ (weight on energy)", color=TEXT_2)
        ax.set_ylabel("")
        ax.set_title(algo, color=TEXT, loc="left", fontsize=10)
        if ax.get_legend():
            ax.get_legend().remove()
        style(ax)
    axes[0][0].set_ylabel(ylabel, color=TEXT_2)
    if hue:
        handles, _ = axes[0][0].get_legend_handles_labels()
        axes[0][0].legend(handles, list(hue_labels.values()), frameon=False, loc="upper left",
                          labelcolor=TEXT)
    fig.suptitle(title, color=TEXT, x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_grid(runs, robots, algos, lams, out):
    """Compare sensor and robot counts: one panel per sensor count (and row per
    algorithm), one line per robot count. Returns the file paths."""
    os.makedirs(out, exist_ok=True)
    highs, ms = sorted(runs.n_high.unique()), sorted(runs.robots.unique())
    colors = {m: RAMP[round(i * (len(RAMP) - 1) / max(len(ms) - 1, 1))] for i, m in enumerate(ms)}
    keys = ["algorithm", "n_high", "robots", "lam"]
    means = runs.groupby(keys)[["mean_wait", "energy", "handoff_pct", "response"]].mean()
    # robots used = share of robots that leave the depot x robot count
    used = robots.groupby(keys).tour_length.apply(lambda s: (s > 0).mean())
    used = used * used.index.get_level_values("robots")
    subtitle = f"{runs.seed.nunique()} instances per point"
    paths = [os.path.join(out, name)
             for name in ("grid_tradeoff.png", "grid_robots_used.png", "grid_handoffs.png",
                          "grid_response.png")]

    def panels(draw, xlabel, ylabel, title, path, sharex, xticks=None):
        fig, axes = plt.subplots(len(algos), len(highs), figsize=(1 + 3.6 * len(highs), 0.8 + 3.4 * len(algos)),
                                 facecolor=SURFACE, sharex=sharex, sharey=True, squeeze=False)
        for row, algo in zip(axes, algos):
            for ax, n_high in zip(row, highs):
                for m in ms:
                    xs, ys = draw(algo, n_high, m)
                    ax.plot(xs, ys, color=colors[m], linewidth=2, label=f"{m} robots", zorder=2)
                    ax.scatter(xs, ys, s=36, color=colors[m], edgecolors=SURFACE, linewidths=1.5, zorder=3)
                name = f"{n_high} sensors" + (f"  ·  {algo}" if len(algos) > 1 else "")
                ax.set_title(name, color=TEXT, loc="left", fontsize=10)
                if xticks:
                    ax.set_xticks(range(len(xticks)), xticks)
                style(ax)
            row[0].set_ylabel(ylabel, color=TEXT_2)
        for ax in axes[-1]:
            ax.set_xlabel(xlabel, color=TEXT_2)
        axes[0][0].legend(frameon=False, labelcolor=TEXT, fontsize=8)
        fig.suptitle(f"{title}  ·  {subtitle}", color=TEXT, x=0.01, ha="left", fontsize=11)
        fig.tight_layout()
        fig.savefig(path, dpi=150)
        plt.close(fig)

    panels(lambda algo, n_high, m: ([means.loc[algo, n_high, m, lam].energy for lam in lams],
                                    [means.loc[algo, n_high, m, lam].mean_wait for lam in lams]),
           "Fleet energy (moves, mean)", "Mean task wait (mean)",
           f"Wait vs energy  ·  each line runs λ={lams[0]:g} (right) to λ={lams[-1]:g} (left)",
           paths[0], sharex=False)

    # lambda values are unevenly spaced, so place them evenly and label the ticks
    panels(lambda algo, n_high, m: (range(len(lams)), [used[algo, n_high, m, lam] for lam in lams]),
           "λ (weight on energy)", "Robots used (mean)", "Robots that leave the depot across λ",
           paths[1], sharex=True, xticks=[f"{lam:g}" for lam in lams])
    panels(lambda algo, n_high, m: (range(len(lams)),
                                    [means.loc[algo, n_high, m, lam].handoff_pct for lam in lams]),
           "λ (weight on energy)", "Handoffs (% of revealed tasks, mean)",
           "Revealed tasks served by a robot other than the one that revealed them",
           paths[2], sharex=True, xticks=[f"{lam:g}" for lam in lams])
    panels(lambda algo, n_high, m: (range(len(lams)),
                                    [means.loc[algo, n_high, m, lam].response for lam in lams]),
           "λ (weight on energy)", "Response time (mean)",
           "Time from a task's reveal to its service", paths[3], sharex=True,
           xticks=[f"{lam:g}" for lam in lams])
    return paths


def style(ax):
    """Recessive grid and axes on the chart surface."""
    ax.set_facecolor(SURFACE)
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT_2, labelsize=8)


if __name__ == "__main__":
    main()
