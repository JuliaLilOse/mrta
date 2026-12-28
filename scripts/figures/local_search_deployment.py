"""Compare Local Search deployment and task shares with and without prediction."""
import matplotlib
from matplotlib.colors import to_rgb
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
import numpy as np
import pandas as pd

from scripts.figures.paper_style import FORMATS, INK, STYLE, paper_panels, save_paper_figure

STEM = '02_local_search_deployment'
KEYS = ['service_time', 'lam', 'prediction']
TITLE = 'Robots used and task distribution for Local Search with and without prediction'
LS = ('#F3A127', '#C3760C')
PREDICTION = ('#B13E13', '#8E2D0E')
TOTAL = ('#E1E6EC', '#8594A2')
HATCH = '//////'
BAR_WIDTH = .36


def draw_robots(ax, x, initial, used, colors):
    left = x - BAR_WIDTH / 2
    for height, (face, edge) in [(used, TOTAL), (initial, colors)]:
        ax.add_patch(Rectangle((left, 0), BAR_WIDTH, height, facecolor=face,
                               edgecolor=edge, lw=.39, clip_on=False))
    ax.plot([left, left + BAR_WIDTH], [initial, initial], lw=1.13, color=INK,
            solid_capstyle='butt', zorder=4, clip_on=False)


def draw_workload(ax, x, shares, colors):
    """Hatch the pickup portion of each robot's share, keeping the stack at 100%."""
    left = x - BAR_WIDTH / 2
    base = np.array(to_rgb(colors[0]))
    bottom = 0
    for rank, (share, pickups) in enumerate(shares):
        if not share:
            continue
        if bottom:
            ax.plot([left, left + BAR_WIDTH], [bottom, bottom], lw=.95,
                    color='white', solid_capstyle='butt')
        face = base + .045 * rank * (1 - base)
        ax.add_patch(Rectangle((left, bottom), BAR_WIDTH, share, facecolor=face,
                               edgecolor='none', lw=0))
        bottom += share
        if pickups:
            ax.add_patch(Rectangle((left, bottom - pickups), BAR_WIDTH, pickups,
                                   facecolor=face + .26 * (1 - face), edgecolor='#282525',
                                   lw=0, hatch=HATCH))
    ax.add_patch(Rectangle((left, 0), BAR_WIDTH, 100, facecolor='none',
                           edgecolor=colors[1], lw=.39, zorder=4, clip_on=False))


def legend_handles():
    def swatch(colors, label):
        return Patch(facecolor=colors[0], edgecolor=colors[1], lw=.4, label=label)

    return [
        swatch(LS, 'LS'), swatch(PREDICTION, 'LS + prediction'),
        Line2D([], [], color=INK, lw=1.25, solid_capstyle='butt', label='Initially deployed'),
        swatch(TOTAL, 'Robots used (full bar)'),
        Patch(facecolor='#F6F6F6', edgecolor='#283747', lw=.4, hatch=HATCH,
              label='Cross-robot pickup'),
    ]


def deployment_values(missions):
    """Average per-mission shares by workload rank, including idle robots."""
    rows = []
    for key, runs in missions.groupby(KEYS):
        initial = runs.initially_assigned.mean()
        used = runs.robots_serving.mean()
        shares = np.mean(runs.workload.tolist(), axis=0)
        for rank, (share, pickups) in enumerate(shares, 1):
            rows.append((*key, len(runs), initial, used, rank, share, pickups))
    return pd.DataFrame(rows, columns=[*KEYS, 'n', 'initially_assigned', 'robots_serving',
                                       'rank', 'task_share_pct', 'pickup_share_pct'])


@matplotlib.rc_context(STYLE)
def draw_deployment(values, out, formats=FORMATS):
    services = sorted(values.service_time.unique())
    weights = sorted(values.lam.unique())
    groups = values.sort_values('rank').groupby(KEYS)
    fig, axes = paper_panels(services, ['Mean robots used', 'Task share per robot'], 'λ')
    for col, service in enumerate(services):
        robots, tasks = axes[:, col]
        robots.tick_params(axis='x', length=0)
        robots.set_yticks([0, 2, 4, 6, 8])
        robots.set_ylim(0, 8)
        tasks.set_yticks([0, 25, 50, 75, 100], ['0%', '25%', '50%', '75%', '100%'])
        tasks.set_ylim(0, 100)
        tasks.set_xticks(range(len(weights)), [f'{v:g}' for v in weights])
        tasks.set_xlim(-.52, len(weights) - .48)
        for j, lam in enumerate(weights):
            for prediction, offset, colors in [(False, -.215, LS), (True, .215, PREDICTION)]:
                bar = groups.get_group((service, lam, prediction))
                counts = bar.iloc[0]
                draw_robots(robots, j + offset, counts.initially_assigned, counts.robots_serving, colors)
                draw_workload(tasks, j + offset, bar[['task_share_pct', 'pickup_share_pct']].to_numpy(), colors)

    save_paper_figure(fig, legend_handles(), out, STEM, TITLE, formats)
