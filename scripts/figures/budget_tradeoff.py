"""Build the main trade-off figure from the matched algorithm sweeps."""
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from matplotlib.ticker import LogLocator, NullFormatter, StrMethodFormatter
import numpy as np
import pandas as pd

from scripts.data.study_config import ALGORITHM_COLORS, ALGORITHM_NAMES, POLICY_NAMES
from scripts.figures.algorithm_tradeoffs import load_study
from scripts.figures.budget_style import HEIGHT, LEFT, RIGHT, WIDTH, save_figure, title_block

BUDGETS = (600, 800, 1000, 1250)
FIGURE_NAME = '01_tradeoff'


def summarize_runs(source, study_settings=None):
    runs, settings = load_study(source, include_p90=True)
    services = settings['services']
    if study_settings is not None:
        for key in ('robots', 'seeds', 'horizon', 'scenario'):
            if settings[key] != study_settings[key]:
                raise ValueError(f'Travel-budget sweep does not match the study {key}')
        services = study_settings['services']
        if not set(services).issubset(settings['services']):
            raise ValueError('Travel-budget sweep does not cover the selected service times')
        if set(study_settings['alphas'].values()) - {None, *settings['alpha']}:
            raise ValueError('Travel-budget sweep does not match the selected depot alpha')

    configurations = ['algorithm', 'idle', 'predictive']
    points = runs[runs.service_time.isin(services)].groupby(
        ['service_time', *configurations, 'lam'], as_index=False).agg(
        n=('seed', 'size'), travel=('energy', 'mean'), completion=('mean_wait', 'mean'),
        p90_completion=('p90_completion', 'mean'), travel_sd=('energy', 'std'),
        completion_sd=('mean_wait', 'std'))
    if not points.n.eq(len(settings['seeds'])).all():
        raise ValueError('Travel-budget sweep has incomplete matched scenarios')
    return runs, points, {**settings, 'configuration_count': len(points[configurations].drop_duplicates())}


def draw_frontier(ax, points, service, limits):
    frontier = points.sort_values(['travel', 'completion']).drop_duplicates('travel')
    frontier = frontier[frontier.completion.lt(
        frontier.completion.cummin().shift(fill_value=np.inf))]
    end = limits[1]
    x, y = frontier.travel.to_numpy(), frontier.completion.to_numpy()
    ax.step(np.r_[x, end], np.r_[y, y[-1]], where='post', color='#b1b8bd', lw=1.1)
    segments = [[(start, time), (stop, time)]
                for start, stop, time in zip(x, np.r_[x[1:], end], y)]
    ax.add_collection(LineCollection(segments, colors=frontier.algorithm.map(ALGORITHM_COLORS),
                                     linewidths=2.5, zorder=3))
    for budget in BUDGETS:
        ax.axvline(budget, color='#a2abb4', ls=(0, (2, 3)), lw=1, zorder=0)
    ax.set(xlim=limits, yscale='log', xlabel='Mean fleet travel budget (moves)')
    ax.set_title(f'Service time {service}', loc='left', fontweight='bold')
    ax.yaxis.set_major_locator(LogLocator(subs=(1, 2, 3, 5, 7)))
    ax.yaxis.set_major_formatter(StrMethodFormatter('{x:,.0f}'))
    ax.yaxis.set_minor_formatter(NullFormatter())
    ax.xaxis.set_major_formatter(StrMethodFormatter('{x:,.0f}'))
    ax.grid(axis='y', alpha=.17)
    ax.spines[['top', 'right']].set_visible(False)


def draw_budget_table(ax, points):
    ax.set_axis_off()
    for x, label in zip((0, .16, .59), ('Moves', 'Winner', 'Runner-up')):
        ax.text(x, .97, label, fontsize=9, fontweight='bold', va='top', transform=ax.transAxes)
    rows = []
    row_height = .84 / len(BUDGETS)
    for index, budget in enumerate(BUDGETS):
        ranked = (points[points.travel.le(budget)].sort_values(['completion', 'travel', 'algorithm'])
                  .drop_duplicates('algorithm').head(2))
        if len(ranked) < 2:
            raise ValueError(f'Fewer than two algorithms reach the {budget:,}-move budget')
        tied = ranked.completion.nunique() == 1
        y = .87 - index * row_height
        ax.plot([0, 1], [y + .036] * 2, color='#dce1e5', lw=.7, transform=ax.transAxes)
        ax.text(0, y, f'{budget:,}', fontsize=9, va='top', fontweight='bold', transform=ax.transAxes)
        for rank, (x, row) in enumerate(zip((.16, .59), ranked.itertuples()), 1):
            title = ALGORITHM_NAMES[row.algorithm]
            if tied:
                title += ' (tie)'
            ax.text(x, y, title, fontsize=9, color=ALGORITHM_COLORS[row.algorithm], fontweight='bold',
                    va='top', transform=ax.transAxes)
            prediction = 'Prediction on' if row.predictive else 'Prediction off'
            labels = (POLICY_NAMES[row.idle].capitalize(), f'{prediction} · λ {row.lam:.2f}',
                      f'Mean {row.completion:,.1f} · p90 {row.p90_completion:,.1f}')
            for line, label in enumerate(labels, 1):
                ax.text(x, y - line * .23 * row_height, label, fontsize=8,
                        va='top', transform=ax.transAxes)
            rows.append(dict(service_time=row.service_time, budget=budget, rank=1 if tied else rank,
                             algorithm=row.algorithm, idle=row.idle, predictive=row.predictive,
                             lam=row.lam, travel=row.travel, completion=row.completion,
                             p90_completion=row.p90_completion))
    return rows


def draw_budget_tradeoff(points, settings, out):
    panels = list(points.groupby('service_time'))
    fig = plt.figure(figsize=(WIDTH, HEIGHT), facecolor='white')
    grid = fig.add_gridspec(2, len(panels), height_ratios=[2, 2.25], left=LEFT, right=RIGHT,
                           top=.855, bottom=.115, hspace=.29, wspace=.24)
    table_rows = []
    limits = (min(485, points.travel.min() - 15), max(1350, points.loc[
        points.groupby('service_time').completion.idxmin(), 'travel'].max()))
    for col, (service, panel) in enumerate(panels):
        ax = fig.add_subplot(grid[0, col])
        draw_frontier(ax, panel, service, limits)
        if col == 0:
            ax.set_ylabel('Mean task completion time (log scale)')
        table_rows.extend(draw_budget_table(fig.add_subplot(grid[1, col]), panel))

    title_block(fig, 'Fastest completion at each travel budget',
                f"All {settings['configuration_count']} tested configurations · "
                f"{len(settings['seeds'])} matched scenarios · Ranked by mean completion")
    handles = [Line2D([], [], color=color, lw=2.5, label=ALGORITHM_NAMES[algorithm])
               for algorithm, color in ALGORITHM_COLORS.items()]
    fig.legend(handles=handles, loc='lower left', bbox_to_anchor=(LEFT, .055),
               ncol=len(handles), frameon=False, fontsize=10, borderaxespad=0)
    fig.text(LEFT, .025, 'p90 is the average of each scenario’s 90th-percentile task completion time.',
             fontsize=9, color='#505a63')
    save_figure(fig, out, FIGURE_NAME)
    plt.close(fig)
    return pd.DataFrame(table_rows)
