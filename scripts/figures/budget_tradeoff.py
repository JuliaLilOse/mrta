"""Build the main trade-off figure from the matched algorithm sweeps."""
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from matplotlib.offsetbox import AnchoredOffsetbox, HPacker, TextArea, VPacker
from matplotlib.ticker import LogLocator, NullFormatter, StrMethodFormatter
import numpy as np
import pandas as pd

from scripts.data.study_config import ALGORITHM_COLORS, ALGORITHM_NAMES, POLICY_NAMES
from scripts.figures.algorithm_tradeoffs import load_study
from scripts.figures.budget_style import LEFT, RIGHT, WIDTH, save_figure

BUDGETS = (600, 800, 1000, 1250)
FIGURE_NAME = '01_tradeoff'
TABLE_NAME = 'tradeoff_budget_rankings.md'
ARCHIVE_NAME = '01_tradeoff_with_tables'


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
        n=('seed', 'size'), travel=('fleet_travel', 'mean'), completion=('mean_completion_time', 'mean'),
        p90_completion=('p90_completion', 'mean'), travel_sd=('fleet_travel', 'std'),
        completion_sd=('mean_completion_time', 'std'))
    if not points.n.eq(len(settings['seeds'])).all():
        raise ValueError('Travel-budget sweep has incomplete matched scenarios')
    return runs, points, {**settings, 'configuration_count': len(points[configurations].drop_duplicates())}


def draw_frontier(ax, points, service, limits):
    frontier = points.sort_values(['travel', 'completion']).drop_duplicates('travel')
    frontier = frontier[frontier.completion.lt(
        frontier.completion.cummin().shift(fill_value=np.inf))]
    end = limits[1]
    x, y = frontier.travel.to_numpy(), frontier.completion.to_numpy()
    ax.scatter(points.travel, points.completion, s=9, color='#aeb9c3', alpha=.38,
               linewidths=0, zorder=1.5)
    ax.step(np.r_[x, end], np.r_[y, y[-1]], where='post', color='#697580', lw=1.35)
    segments = [[(start, time), (stop, time)]
                for start, stop, time in zip(x, np.r_[x[1:], end], y)]
    ax.add_collection(LineCollection(segments, colors=frontier.algorithm.map(ALGORITHM_COLORS),
                                     linewidths=2.55, zorder=3))
    ax.scatter(x, y, c=frontier.algorithm.map(ALGORITHM_COLORS), s=14,
               edgecolors='white', linewidths=.45, zorder=4)
    for budget in BUDGETS:
        ax.axvline(budget, color='#a2abb4', ls=(0, (2, 3)), lw=1, alpha=.55, zorder=0)
    ax.set(xlim=limits, yscale='log')
    ax.set_title(f'Service time {service}', loc='left', fontsize=12, fontweight='bold', pad=8)
    ax.yaxis.set_major_locator(LogLocator(subs=(1, 2, 3, 5, 7)))
    ax.yaxis.set_major_formatter(StrMethodFormatter('{x:,.0f}'))
    ax.yaxis.set_minor_formatter(NullFormatter())
    ax.xaxis.set_major_formatter(StrMethodFormatter('{x:,.0f}'))
    ax.tick_params(axis='both', labelsize=9)
    ax.grid(axis='y', alpha=.17)
    ax.spines[['top', 'right']].set_visible(False)


def rank_budgets(points):
    rows = []
    for _, panel in points.groupby('service_time'):
        for budget in BUDGETS:
            ranked = (panel[panel.travel.le(budget)].sort_values(['completion', 'travel', 'algorithm'])
                      .drop_duplicates('algorithm').head(2))
            tied = len(ranked) == 2 and ranked.completion.nunique() == 1
            for rank, row in enumerate(ranked.itertuples(), 1):
                rows.append(dict(service_time=row.service_time, budget=budget, rank=1 if tied else rank,
                                 algorithm=row.algorithm, idle=row.idle, predictive=row.predictive,
                                 lam=row.lam, travel=row.travel, completion=row.completion,
                                 p90_completion=row.p90_completion))
    return pd.DataFrame(rows)


def configuration_text(row):
    policy = POLICY_NAMES[row.idle] if row.idle != 'home' else ''
    algorithm = ALGORITHM_NAMES[row.algorithm]
    if row.algorithm == 'greedy_ls':
        algorithm = 'Local Search'
    return ' · '.join(filter(None, (algorithm, policy, 'prediction on' if row.predictive else '')))


def draw_rankings_box(ax, rankings):
    names = {**ALGORITHM_NAMES, 'greedy_ls': 'Local Search', 'offline_ls': 'Offline LS'}
    policies = {'home': '', 'pseudo_depot': 'pseudo-depot', 'pseudo_depot_used': 'used only'}
    values = [[], [], []]
    for budget in BUDGETS:
        pair = rankings[rankings.budget.eq(budget)].sort_values('rank')
        values[0].append((f'{budget:,}', ''))
        for column, row in enumerate(pair.itertuples(), 1):
            details = ' · '.join(filter(None, (policies[row.idle], 'pred. on' if row.predictive else '',
                                              'joint winner' if column == 2 and row.rank == 1 else '')))
            values[column].append((f'{names[row.algorithm]} · {row.completion:,.1f}', details))
        for column in range(len(pair) + 1, 3):
            values[column].append(('—', ''))

    style = dict(fontsize=7.3, color='#34414d')
    columns = []
    for column, (heading, entries) in enumerate(zip(('Moves', 'Winner', 'Runner-up'), values)):
        align = 'right' if column == 0 else 'left'
        title = TextArea(heading, textprops={**style, 'fontweight': 'bold'})
        rows = [VPacker(children=[TextArea(value, textprops=style),
                                  TextArea(details or ' ', textprops=dict(fontsize=6.8, color='#596672'))],
                        align=align, pad=0, sep=1) for value, details in entries]
        content = VPacker(children=rows, align=align, pad=0, sep=3)
        columns.append(VPacker(children=[title, content], align='center', pad=0, sep=3))
    panel = HPacker(children=columns, align='top', pad=0, sep=7.5)
    box = AnchoredOffsetbox(loc='upper right', child=panel, pad=.4, borderpad=.53, frameon=True)
    box.patch.set(facecolor='white', edgecolor='#dce2e7', linewidth=.7)
    box.patch.set_boxstyle('square,pad=0')
    box.set_zorder(6)
    ax.add_artist(box)


def write_budget_table(rankings, out):
    lines = ['# Winner and runner-up settings by travel budget', '',
             'Defaults are home and prediction off. Rankings use mean completion time.',
             'p90 completion time is the average of the scenario-level 90th percentiles.', '']
    archive = f'{ARCHIVE_NAME}.svg'
    if (out / archive).exists():
        lines.extend([f'[Earlier figure with embedded tables]({archive})', ''])
    for service, panel in rankings.groupby('service_time'):
        lines.extend([f'## Service time {service:g}', '',
                      '| Budget (moves) | Winner | Runner-up |', '| ---: | --- | --- |'])
        for budget in BUDGETS:
            pair = panel[panel.budget.eq(budget)]
            entries = []
            for row in pair.sort_values('rank').itertuples():
                tie = ' (joint winner)' if len(pair) == 2 and pair['rank'].eq(1).all() else ''
                entries.append(f'{configuration_text(row)}{tie} · λ {row.lam:.2f}<br>'
                               f'Mean completion time {row.completion:,.1f} · '
                               f'p90 completion time {row.p90_completion:,.1f}')
            entries.extend(['—'] * (2 - len(entries)))
            lines.append(f"| {budget:,} | {' | '.join(entries)} |")
        lines.append('')
    (out / TABLE_NAME).write_text('\n'.join(lines), encoding='utf-8')


def draw_budget_tradeoff(points, settings, out):
    rankings = rank_budgets(points)
    panels = list(points.groupby('service_time'))
    fig, axes = plt.subplots(1, len(panels), figsize=(WIDTH, 5.2), squeeze=False)
    fig.subplots_adjust(left=LEFT, right=RIGHT, top=.77, bottom=.25, wspace=.25)
    limits = (points.travel.min() - 18, max(max(BUDGETS) + 20, points.travel.max() * 1.012))
    for ax, (service, panel) in zip(axes[0], panels):
        draw_frontier(ax, panel, service, limits)
        draw_rankings_box(ax, rankings[rankings.service_time.eq(service)])

    axes[0, 0].set_ylabel('Mean task completion time (log scale)', fontsize=10)
    fig.supxlabel('Mean fleet travel budget (moves)', y=.153, fontsize=10)
    fig.text(LEFT, .946, 'Fastest completion at each travel budget',
             fontsize=17, fontweight='bold', va='top')
    fig.text(LEFT, .875, 'Gray dots show tested settings. Colored dots start frontier steps. '
             f"Results average {len(settings['seeds'])} matched scenarios.",
             fontsize=10, color='#45515e', va='top')
    handles = [Line2D([], [], color=color, lw=2.5,
                      label='Local Search' if algorithm == 'greedy_ls' else ALGORITHM_NAMES[algorithm])
               for algorithm, color in ALGORITHM_COLORS.items()]
    fig.legend(handles=handles, loc='lower left', bbox_to_anchor=(LEFT, .065),
               ncol=len(handles), frameon=False, fontsize=9.5, borderaxespad=0)
    fig.text(LEFT, .025, 'Values in the boxes are mean completion times. Defaults: home and prediction off. '
             'Pred. on = prediction on. Used only = used-only pseudo-depot.',
             fontsize=9, color='#45515e')
    save_figure(fig, out, FIGURE_NAME)
    plt.close(fig)
    return rankings
