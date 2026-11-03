"""Plot the CSVs written by scripts/collect.py.

Each algorithm + idle policy pair collected is one series (e.g. "Greedy +
pseudo-depot"; the home policy adds nothing to the name, and α is added only when
several were collected, e.g. "Greedy + pseudo-depot (α = 0.25)"). Prints the
mean J, wait and energy per scenario, series and lambda, and writes five figures
comparing the series, each covering every robot count collected (one set per
high-level task count if several were run, named e.g. tradeoff_30.png). The
figures have no titles, so they can go into a paper with their own captions:

    tradeoff.png       mean wait vs mean fleet energy as lambda varies: one panel per
                       robot count, one line per series; lambda rises from right (0)
                       to left, is written beside each point of the first series'
                       (the reference) curve, and a thin gray line joins the series'
                       points for the same lambda; the legend sits inside the last
                       panel, top right, one series per line
    wait.png           box plots of each served task's wait per lambda, whiskers at
                       1.5 IQR, outliers not drawn: one panel per robot count, series
                       side by side; the legend sits inside the first panel, top
                       left, one series per line
    tour_lengths.png   mean tour length per lambda, one stacked segment per robot ranked
                       busiest first within each run, so each bar is the fleet energy:
                       one panel per robot count, series side by side; robots too
                       slight to see are merged into the robot below
    objective.png      change in J from the first series (the reference) on the same
                       instance, in %, per lambda: one panel per robot count, one line
                       per other series with its 95% confidence band; the reference is
                       the zero line, and below it is better
    frontier.png       extra mean wait over the reference's mean trade-off curve at
                       equal energy, in %, per lambda: one panel per robot count, one
                       line per other series with its 95% band from resampling seeds;
                       above zero, the reference gets the same wait for less energy at
                       another lambda; the legend sits inside the first panel, top left

The box and bar charts show only the lambdas in SHOWN_LAMBDAS, to stay readable.
--algorithm and --idle plot only some of the series.

    python -m scripts.collect
    python -m scripts.plot
    python -m scripts.plot --algorithm greedy        # greedy with each idle policy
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

from mrta import ALGORITHMS, IDLE_POLICIES

plt.rcParams.update({
    "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
    "font.size": 9, "axes.titlesize": 9, "axes.labelsize": 9,
    "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8, "legend.frameon": False,
    "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.8,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": "#e6e6e6", "grid.linewidth": 0.6,
    "axes.axisbelow": True,
})
# One color per series, in series order (algorithms in the order of ALGORITHMS, each
# with its idle policies in the order of IDLE_POLICIES): greedy going home, the
# reference, in gray, then blue, teal, purple, pink and amber.
SERIES_COLORS = ["#9a9a9a", "#2a78d6", "#2a9d8f", "#9b7fd4", "#e87ba4", "#eda100"]
# Legend names; an algorithm or idle policy without one is shown by its key.
ALGO_LABELS = {"greedy": "Greedy", "greedy_reassign": "Reassign", "greedy_ls": "Local search",
               "greedy_ls_extended": "Local search + swaps/pairs"}
IDLE_LABELS = {"pseudo_depot": "pseudo-depot", "pseudo_depot_used": "pseudo-depot (used only)",
               "halfway_home": "halfway home"}
# Dark outlines, medians and lines between tour segments, visible on every fill.
INK = "#333333"
# A dash pattern per algorithm on top of its color, so lines stay apart in grayscale.
LINESTYLES = [dict(linestyle="-", marker="o"), dict(linestyle="--", marker="s"),
              dict(linestyle=":", marker="^"), dict(linestyle="-.", marker="D"),
              dict(linestyle=(0, (5, 1, 1, 1)), marker="v"), dict(linestyle=(0, (1, 1)), marker="P")]
KEYS = ["run", "series", "lam", "n_high", "robots"]
# Lambdas shown in the box and bar charts: no trade-off, a little weight on energy, the
# middle, and where robots go idle and waits climb.
SHOWN_LAMBDAS = [0, 0.25, 0.5, 0.8, 0.9, 0.99]


def main():
    ap = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    ap.add_argument("--results", default="results", help="folder with the CSVs from scripts.collect")
    ap.add_argument("--out", help="folder for the plots (default: the results folder)")
    ap.add_argument("--algorithm", nargs="+", help="plot only these algorithms (default: all collected)")
    ap.add_argument("--idle", nargs="+", help="plot only these idle policies (default: all collected)")
    ap.add_argument("--service-time", type=int, help="select one service duration from a service-time study")
    args = ap.parse_args()
    out = args.out or args.results
    os.makedirs(out, exist_ok=True)

    runs = pd.read_csv(os.path.join(args.results, "runs.csv"))
    if 'service_time' not in runs:
        runs['service_time'] = 0
    if args.service_time is not None:
        runs = runs[runs.service_time == args.service_time]
    if runs.service_time.nunique() > 1:
        ap.error('multiple service durations: select one with --service-time to avoid mixing scenarios')
    if "idle" not in runs:                       # collected before idle policies existed
        runs = runs.assign(idle="home", alpha=float("nan"))
    if args.algorithm:
        runs = runs[runs.algorithm.isin(args.algorithm)]
    if args.idle:
        runs = runs[runs.idle.isin(args.idle)]
    if runs.empty:
        ap.error("no runs match --algorithm / --idle")
    # Series in a fixed order, whatever subset was collected: algorithms as in ALGORITHMS,
    # each with its idle policies as in IDLE_POLICIES, pseudo_depot by alpha.
    rank = lambda order, key: order.index(key) if key in order else len(order)
    combos = sorted(runs[["algorithm", "idle", "alpha"]].drop_duplicates().itertuples(index=False),
                    key=lambda c: (rank(list(ALGORITHMS), c.algorithm), c.algorithm,
                                   rank(list(IDLE_POLICIES), c.idle), c.idle,
                                   -1 if pd.isna(c.alpha) else c.alpha))
    # α only tells series apart when more than one was collected.
    show_alpha = runs.alpha.nunique() > 1
    series = [series_name(*c, show_alpha) for c in combos]
    runs = runs.assign(series=[series_name(*c, show_alpha)
                               for c in zip(runs.algorithm, runs.idle, runs.alpha)])
    # The box and bar charts' legend has one row per algorithm, its idle policies side by side.
    rows = [[name for c, name in zip(combos, series) if c.algorithm == algorithm]
            for algorithm in dict.fromkeys(c.algorithm for c in combos)]
    # robots.csv and tasks.csv only have the run id: look the rest up from the run.
    robots = pd.read_csv(os.path.join(args.results, "robots.csv")).merge(runs[KEYS], on="run")
    tasks = pd.read_csv(os.path.join(args.results, "tasks.csv")).merge(runs[KEYS], on="run")

    # The tables list the series in series order.
    ordered = lambda d: d.assign(series=pd.Categorical(d.series, categories=series))
    summary = ordered(runs).groupby(["n_high", "robots", "series", "lam"], observed=True)[
        ["objective", "mean_wait", "energy"]].mean()
    summary.index.names = ["high-level", "robots", "series", "λ"]
    print(summary.rename(columns={"objective": "J", "mean_wait": "mean wait"}).round(1).to_string(), "\n")
    # How many robots leave the depot per run: the tour bars average this away, and it
    # varies most where greedy switches from spreading work to sending one robot.
    by_run = ordered(robots)
    working = (by_run.tour_length > 0).groupby([by_run.run, by_run.n_high, by_run.robots, by_run.series,
                                                 by_run.lam], observed=True).sum()
    working = working.groupby(level=["n_high", "robots", "series", "lam"], observed=True).describe()[
        ["min", "25%", "50%", "75%", "max"]].astype(int)
    working.index.names = ["high-level", "robots", "series", "λ"]
    print("Robots that leave the depot per run")
    print(working.rename(columns={"50%": "median"}).to_string(), "\n")
    if len(series) > len(SERIES_COLORS):
        ap.error(f"{len(series)} series to plot but only {len(SERIES_COLORS)} colors: "
                 "pick fewer with --algorithm / --idle")
    colors = dict(zip(series, SERIES_COLORS))
    lams = sorted(runs.lam.unique())
    # The box and bar charts show a few lambdas, so they stay readable; the tradeoff
    # curves use them all.
    shown = [lam for lam in lams if lam in SHOWN_LAMBDAS] or lams
    highs = sorted(runs.n_high.unique())
    for n_high in highs:
        pick = lambda d: d[d.n_high == n_high]
        path = lambda name: os.path.join(out, f"{name}.png" if len(highs) == 1 else f"{name}_{n_high}.png")
        plot_tradeoff(pick(runs), series, rows, colors, lams, path("tradeoff"))
        plot_wait(pick(tasks), series, rows, colors, shown, path("wait"))
        plot_tour_lengths(pick(robots), series, rows, colors, shown, path("tour_lengths"))
        plot_objective(pick(runs), series, colors, lams, path("objective"))
        plot_frontier(pick(runs), series, colors, lams, path("frontier"))
        # For the caption: the mean number of low-level tasks the instances hide (every
        # one is revealed, since every sensor gets visited).
        low = (pick(runs).known - n_high).mean()
        print(f"{n_high} high-level tasks, ~{low:.0f} low-level: "
              f"wrote {path('tradeoff')}, {path('wait')}, {path('tour_lengths')}, "
              f"{path('objective')}, {path('frontier')}")


def series_name(algorithm, idle, alpha, show_alpha):
    """Legend name of an algorithm + idle policy pair; going home adds nothing."""
    name = ALGO_LABELS.get(algorithm, algorithm)
    if idle == "home":
        return name
    name = f"{name} + {IDLE_LABELS.get(idle, idle)}"
    return name + (f" (α = {alpha:g})" if show_alpha and not pd.isna(alpha) else "")


def plot_tradeoff(runs, series, rows, colors, lams, path):
    ms = sorted(runs.robots.unique())
    means = runs.groupby(["robots", "series", "lam"])[["mean_wait", "energy"]].mean()
    # Larger than the other figures, so the λ labels along the curves have room.
    fig, axes = plt.subplots(1, len(ms), figsize=(0.6 + 5 * len(ms), 4.4), squeeze=False)
    for ax, m in zip(axes[0], ms):
        for i, (name, style) in enumerate(zip(series, LINESTYLES)):
            pts = means.loc[(m, name)]
            ax.plot(pts.energy, pts.mean_wait, color=colors[name], linewidth=1.5, markersize=4,
                    markeredgecolor=INK, markeredgewidth=0.6, label=name,
                    zorder=2 + len(series) - i, **style)
        # Join each lambda's points across the series, so one lambda can be followed
        # from curve to curve.
        for lam in lams:
            pair = means.loc[[(m, name, lam) for name in series]]
            ax.plot(pair.energy, pair.mean_wait, color="#c8c8c8", linewidth=0.7, zorder=1)
        ax.set_title(f"{m} robots", fontweight="bold")
        ax.margins(x=0.08, y=0.12)      # room for the lambda labels inside the panel
    axes[0][0].set_ylabel("Mean task wait")
    fig.tight_layout()      # the labels are spaced on the final panel sizes
    for ax, m in zip(axes[0], ms):
        label_lambdas(ax, means.loc[(m, series[0])], lams)     # the reference, leftmost
    handles, _ = axes[0][0].get_legend_handles_labels()
    # The curves leave the upper right of each panel empty: the legend goes there, in
    # the last panel, one series per line.
    axes[0][-1].legend(handles=handles, loc="upper right", fontsize=7, handlelength=2.4,
                       handletextpad=0.5, borderaxespad=0.6, markerscale=0.9)
    finish_panels(fig, "Fleet energy (moves)", None, rows, path)


def label_lambdas(ax, pts, lams, pad=2):
    """Write each lambda beside its point on one curve, on the inside of the curve (to
    the left where it is steep, below where it is flat), away from the curves to its
    right; the highest goes above its point as "λ = ...". Both ends are labelled first,
    then the rest from high lambda to low; a label that would come within pad pixels of
    one already written is dropped, so bunched points stay readable."""
    renderer = ax.figure.canvas.get_renderer()
    xy = {lam: ax.transData.transform((pts.energy[lam], pts.mean_wait[lam])) for lam in lams}
    placed = []
    for lam in [lams[-1], lams[0], *reversed(lams[1:-1])]:
        if lam == lams[-1]:
            text, offset, ha, va = f"λ = {lam:g}", (0, 6), "center", "bottom"
        else:
            # normal to the curve through the neighbouring points, turned towards the
            # lower left (the inside of the curve)
            i = lams.index(lam)
            dx, dy = xy[lams[min(i + 1, len(lams) - 1)]] - xy[lams[max(i - 1, 0)]]
            nx, ny = -dy, dx
            if nx + ny > 0:
                nx, ny = -nx, -ny
            nx, ny = np.array([nx, ny]) / np.hypot(nx, ny)
            text, offset = f"{lam:g}", (6 * nx, 6 * ny)
            ha = "right" if nx < -0.4 else "left" if nx > 0.4 else "center"
            va = "top" if ny < -0.4 else "bottom" if ny > 0.4 else "center"
        label = ax.annotate(text, (pts.energy[lam], pts.mean_wait[lam]), xytext=offset,
                            textcoords="offset points", ha=ha, va=va, fontsize=8, color="#555555")
        box = label.get_window_extent(renderer).padded(pad)
        if any(box.overlaps(other) for other in placed):
            label.remove()
        else:
            placed.append(box)


def objective_change(runs, series):
    """Each run's J as a % change from the reference series' (series[0]) J on the same
    instance, robot count and lambda; the reference's own runs are left out."""
    keys = ["seed", "robots", "lam"]
    ref = runs[runs.series == series[0]].set_index(keys).objective.rename("ref")
    others = runs[runs.series != series[0]].join(ref, on=keys)
    return others.assign(change=100 * (others.objective - others.ref) / others.ref)


def plot_objective(runs, series, colors, lams, path):
    """Change in J from the reference series on the same instance, in %, per lambda:
    one panel per robot count, one line per other series with its 95% confidence band
    (the runs are paired by instance, so the band is on the per-instance changes)."""
    change = objective_change(runs, series)
    stats = change.groupby(["robots", "series", "lam"]).change.agg(["mean", "sem"])
    print("Change in J from", series[0], "on the same instance (%)")
    table = stats["mean"].unstack("lam").round(1)
    table.columns.name, table.index.names = "λ", ["robots", "series"]
    print(table.to_string(), "\n")
    ms = sorted(runs.robots.unique())
    x = range(len(lams))
    fig, axes = plt.subplots(1, len(ms), figsize=(0.6 + 3.2 * len(ms), 2.8), squeeze=False,
                             sharey=True)
    for ax, m in zip(axes[0], ms):
        ax.axhline(0, color=colors[series[0]], linewidth=1.5, zorder=2, label=series[0])
        for i, (name, style) in enumerate(zip(series, LINESTYLES)):
            if i == 0:
                continue
            pts = stats.loc[(m, name)].reindex(lams)
            ax.fill_between(x, pts["mean"] - 1.96 * pts["sem"], pts["mean"] + 1.96 * pts["sem"],
                            color=colors[name], alpha=0.18, linewidth=0, zorder=1)
            ax.plot(x, pts["mean"], color=colors[name], linewidth=1.5, markersize=4,
                    markeredgecolor=INK, markeredgewidth=0.6, label=name,
                    zorder=3 + len(series) - i, **style)
        ax.set_title(f"{m} robots", fontweight="bold")
        lambda_axis(ax, lams)
    axes[0][0].set_ylabel(f"Change in J from {series[0]} (%)")
    # Low lambdas change J little, leaving the lower left of the first panel empty: the
    # legend goes there, one series per line.
    handles, _ = axes[0][0].get_legend_handles_labels()
    axes[0][0].legend(handles=handles, loc="lower left", fontsize=7, handlelength=2.4,
                      handletextpad=0.5, borderaxespad=0.6, markerscale=0.9)
    finish_panels(fig, "λ (weight on energy)", None, None, path)


def frontier_excess(runs, series, lams, resamples=1000):
    """Each other series' mean wait, per robot count and lambda, as a % above the
    reference series' (series[0]) mean trade-off curve at the series' mean energy. The
    curve is the best mean wait the reference reaches with at most that much energy
    over its lambdas, linear between them; below the reference's lowest energy there
    is no comparison (NaN). Comparing mean curves, not each instance's, keeps the
    reference from picking its luckiest lambda per instance. The 95% band comes from
    resampling the seeds (all series together, so they stay paired by instance)."""
    rng = np.random.default_rng(0)
    out = []
    for m, group in runs.groupby("robots"):
        names = [name for name in series if name in set(group.series)]
        cols = pd.MultiIndex.from_product([names, lams])
        table = group.pivot_table(index="seed", columns=["series", "lam"],
                                  values=["energy", "mean_wait"])
        table = pd.concat([table["energy"].reindex(columns=cols),
                           table["mean_wait"].reindex(columns=cols)], axis=1).dropna()
        n = len(table)
        energy = table.iloc[:, :len(cols)].to_numpy().reshape(n, len(names), len(lams))
        wait = table.iloc[:, len(cols):].to_numpy().reshape(n, len(names), len(lams))

        def excess(seeds):
            e, w = energy[seeds].mean(axis=0), wait[seeds].mean(axis=0)
            order = np.argsort(e[0])
            curve = np.interp(e[1:], e[0][order], np.minimum.accumulate(w[0][order]), left=np.nan)
            return 100 * (w[1:] / curve - 1)

        point = excess(np.arange(n))
        boots = np.stack([excess(rng.integers(0, n, n)) for _ in range(resamples)])
        lo, hi = np.nanpercentile(boots, [2.5, 97.5], axis=0)
        for i, name in enumerate(names[1:]):
            for j, lam in enumerate(lams):
                out.append(dict(robots=m, series=name, lam=lam, mean=point[i, j], lo=lo[i, j], hi=hi[i, j]))
    return pd.DataFrame(out).set_index(["robots", "series", "lam"])


def plot_frontier(runs, series, colors, lams, path):
    """Extra mean wait over the reference series' mean trade-off curve at equal energy,
    in %, per lambda: one panel per robot count, one line per other series with its 95%
    confidence band. Above zero, the reference reaches the same wait with less energy
    by running at another lambda."""
    stats = frontier_excess(runs, series, lams)
    print("Extra wait over", series[0], "at equal energy (%)")
    table = stats["mean"].unstack("lam").round(1)
    table.columns.name, table.index.names = "λ", ["robots", "series"]
    print(table.to_string(), "\n")
    ms = sorted(runs.robots.unique())
    x = range(len(lams))
    fig, axes = plt.subplots(1, len(ms), figsize=(0.6 + 3.2 * len(ms), 2.8), squeeze=False,
                             sharey=True)
    for ax, m in zip(axes[0], ms):
        ax.axhline(0, color=colors[series[0]], linewidth=1.5, zorder=2, label=series[0])
        for i, (name, style) in enumerate(zip(series, LINESTYLES)):
            if i == 0:
                continue
            pts = stats.loc[(m, name)].reindex(lams)
            ax.fill_between(x, pts["lo"], pts["hi"], color=colors[name], alpha=0.18,
                            linewidth=0, zorder=1)
            ax.plot(x, pts["mean"], color=colors[name], linewidth=1.5, markersize=4,
                    markeredgecolor=INK, markeredgewidth=0.6, label=name,
                    zorder=3 + len(series) - i, **style)
        ax.set_title(f"{m} robots", fontweight="bold")
        lambda_axis(ax, lams)
    axes[0][0].set_ylabel(f"Extra wait over {series[0]}\nat equal energy (%)")
    # The gaps grow with lambda, leaving the upper left of the first panel empty: the
    # legend goes there, one series per line.
    handles, _ = axes[0][0].get_legend_handles_labels()
    axes[0][0].legend(handles=handles, loc="upper left", fontsize=7, handlelength=2.4,
                      handletextpad=0.5, borderaxespad=0.6, markerscale=0.9)
    finish_panels(fig, "λ (weight on energy)", None, None, path)


def plot_wait(tasks, series, rows, colors, lams, path):
    """Box plots of each served task's wait per lambda: one panel per robot count,
    series side by side."""
    ms = sorted(tasks.robots.unique())
    fig, axes = plt.subplots(1, len(ms), figsize=(0.6 + 3.2 * len(ms), 2.8), squeeze=False)
    for ax, m in zip(axes[0], ms):
        sns.boxplot(data=tasks[tasks.robots == m], x="lam", y="wait", hue="series", order=lams,
                    hue_order=series, palette=colors, saturation=1, showfliers=False,
                    gap=0.1, linewidth=0.8, linecolor=INK, legend=False, ax=ax)
        ax.set_title(f"{m} robots", fontweight="bold")
        ax.set_ylabel("")
        lambda_axis(ax, lams)
    axes[0][0].set_ylabel("Task wait (time units)")
    # Waits are short at low lambda, leaving the upper left of each panel empty: the
    # legend goes there, in the first panel, one series per line.
    axes[0][0].legend(handles=series_patches(series, colors), loc="upper left", fontsize=7,
                      handlelength=1.8, handleheight=0.6, handletextpad=0.5, borderaxespad=0.6)
    finish_panels(fig, "λ (weight on energy)", None, rows, path)


def plot_tour_lengths(robots, series, rows, colors, lams, path):
    """Stacked bars of mean tour length, one segment per robot ranked busiest first
    within each run (busiest at the bottom), so each bar's height is the mean fleet
    energy and the number of visible segments is the number of robots that work.

    Ranking within a run (rather than by robot id) shows how the work is split: at
    high lambda one robot does nearly everything and the rest stay at the depot.
    """
    ms = sorted(robots.robots.unique())
    rank = robots.groupby("run").tour_length.rank(ascending=False, method="first").astype(int)
    means = robots.assign(rank=rank).groupby(["robots", "series", "lam", "rank"]).tour_length.mean().unstack(
        "rank", fill_value=0)
    totals = means.sum(axis=1)
    # One panel per robot count; at each lambda, one bar per series side by side,
    # 0.8 / len(series) apart as in seaborn's dodged boxes.
    fig, axes = plt.subplots(1, len(ms), figsize=(0.6 + 3.2 * len(ms), 2.8), squeeze=False)
    step = 0.8 / len(series)
    for ax, m in zip(axes[0], ms):
        # a segment thinner than its own outline would read as a line, not a robot
        min_height = 0.015 * totals.xs(m, level="robots").max()
        for j, name in enumerate(series):
            for i, lam in enumerate(lams):
                heights = fold_slivers(means.loc[(m, name, lam)].iloc[:m], min_height)
                bottoms = [sum(heights[:k]) for k in range(len(heights))]
                ax.bar([i + (j - (len(series) - 1) / 2) * step] * len(heights), heights, bottom=bottoms,
                       width=step * 0.9, color=colors[name], edgecolor=INK, linewidth=1)
        ax.set_title(f"{m} robots", fontweight="bold")
        lambda_axis(ax, lams)
    axes[0][0].set_ylabel("Mean tour length (moves)")
    finish_panels(fig, "λ (weight on energy)", series_patches(series, colors), rows, path)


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


def series_patches(series, colors):
    """Legend swatches for the series, as filled in the box and bar charts."""
    return [Patch(facecolor=colors[name], edgecolor=INK, linewidth=0.8, label=name) for name in series]


def finish_panels(fig, xlabel, handles, rows, path):
    """One x label under all the panels and a small series legend above the panel
    titles, one row per algorithm (rows lists the series names in each), both centered
    on the panels; then save. With handles None the legend is left out (the figure
    has its own)."""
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
    if handles is None:
        save(fig, path)
        return
    # the legend 14 points above the panel titles, smaller than the rest of the text
    titles_top = max(ax.title.get_window_extent(renderer).y1 for ax in panels) / fig.bbox.height
    # matplotlib fills a legend column by column: lay the rows out as a grid, padding
    # short rows with blank entries, and hand it over column by column.
    by_label = {handle.get_label(): handle for handle in handles}
    ncol = max(len(row) for row in rows)
    blank = Patch(facecolor="none", edgecolor="none", label="")
    grid = [[by_label[name] for name in row] + [blank] * (ncol - len(row)) for row in rows]
    fig.legend(handles=[row[c] for c in range(ncol) for row in grid], loc="lower center",
               bbox_to_anchor=(center, titles_top + 14 * pt), ncol=ncol, fontsize=7, borderaxespad=0, borderpad=0, handlelength=1.8,
               handleheight=0.6, handletextpad=0.4, columnspacing=1.2, markerscale=0.8)
    save(fig, path)


def save(fig, path):
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
