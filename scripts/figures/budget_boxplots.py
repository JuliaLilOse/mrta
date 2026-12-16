"""Show matched scenario outcomes for the top two planners at each travel budget."""

import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import LogLocator, NullFormatter, StrMethodFormatter

from scripts.data.study_config import ALGORITHM_COLORS, ALGORITHM_NAMES
from scripts.figures.budget_tradeoff import BUDGETS
from scripts.figures.budget_style import HEIGHT, LEFT, RIGHT, WIDTH, save_figure, title_block

FIGURE_NAME = '02_travel_budget_boxplots'
RUN_SETTING = ['service_time', 'algorithm', 'idle', 'predictive', 'lam']
DEFAULT_EDGE = '#89939c'


def draw_box(ax, row, samples, metric, x, rank, seeds):
    key = tuple(row[column] for column in RUN_SETTING)
    records = samples[key]
    if set(records.seed) != set(seeds) or len(records) != len(seeds):
        raise ValueError(f'Incomplete matched boxplot scenarios for {key}')
    color = ALGORITHM_COLORS[row.algorithm]
    default = rank == 0
    edge = DEFAULT_EDGE if default else color
    fill = {0: '#f2f4f6', 1: color, 2: 'white'}[rank]
    return ax.boxplot(
        records[metric], positions=[x], widths=.215 if default else .255,
        patch_artist=True, showmeans=True, meanline=True, showfliers=True,
        manage_ticks=False, zorder=3,
        boxprops=dict(facecolor=fill, edgecolor=edge, linewidth=1.45, hatch='//' if default else ''),
        whiskerprops=dict(color=edge), capprops=dict(color=edge), medianprops=dict(visible=False),
        meanprops=dict(color='white' if rank == 1 else edge, linestyle='-', linewidth=1.45),
        flierprops=dict(marker='o', markersize=2.8, markerfacecolor='none', markeredgecolor=edge,
                        alpha=.5))


def draw_budget_panel(top, bottom, service, rankings, defaults, samples, seeds):
    centers = [index * 1.72 for index in range(len(BUDGETS))]
    top.set_title(f'Service time {service}', loc='left', fontsize=11, fontweight='bold', pad=9)
    top.set_yscale('log')
    top.yaxis.set_major_locator(LogLocator(subs=(1, 2, 3, 5, 7)))
    top.yaxis.set_minor_formatter(NullFormatter())
    for center, budget in zip(centers, BUDGETS):
        group = rankings[rankings.budget.eq(budget)].sort_values('rank')
        bottom.hlines(budget, center-.70, center+.70, color='#303841', linewidth=1.55, zorder=2)
        for (_, row), offset in zip(group.iterrows(), (-.49, .155)):
            x = center + offset
            elements = draw_box(top, row, samples, 'mean_completion_time', x, row['rank'], seeds)
            draw_box(bottom, row, samples, 'fleet_travel', x, row['rank'], seeds)
            policy = {'home': '', 'pseudo_depot': 'D', 'pseudo_depot_used': 'U'}[row.idle]
            tags = ' '.join(filter(None, ('P' if row.predictive else '', policy)))
            if not tags:
                continue
            eligible = defaults[defaults.algorithm.eq(row.algorithm) & defaults.travel.le(budget)]
            if not eligible.empty:
                baseline = eligible.sort_values(['completion', 'travel']).iloc[0]
                draw_box(top, baseline, samples, 'mean_completion_time', x+.275, 0, seeds)
                draw_box(bottom, baseline, samples, 'fleet_travel', x+.275, 0, seeds)
            height = max(max(whisker.get_ydata()) for whisker in elements['whiskers'])
            top.annotate(tags, (x, height), xytext=(0, 5), textcoords='offset points',
                         ha='center', va='bottom', fontsize=9, fontweight='bold',
                         color=ALGORITHM_COLORS[row.algorithm],
                         bbox=dict(facecolor='white', edgecolor='none', alpha=.95, pad=.6))

    lo, hi = top.get_ylim()
    top.set_ylim(lo, hi * 1.12)
    for ax in (top, bottom):
        ax.set_xlim(-.79, centers[-1]+.79)
        ax.set_xticks(centers, [f'{budget:,}' for budget in BUDGETS], fontsize=11)
        ax.yaxis.set_major_formatter(StrMethodFormatter('{x:,.0f}'))
        ax.tick_params(axis='y', labelsize=10)
        ax.grid(axis='y', color='#e1e6ea', linewidth=.7)
        ax.set_axisbelow(True)
        ax.spines[['top', 'right']].set_visible(False)
    top.tick_params(axis='x', bottom=False, labelbottom=False)


def draw_budget_boxplots(runs, points, rankings, settings, out):
    samples = dict(iter(runs.groupby(RUN_SETTING)))
    defaults = points[points.idle.eq('home') & ~points.predictive]
    panels = list(rankings.groupby('service_time'))
    fig, axes = plt.subplots(2, len(panels), figsize=(WIDTH, HEIGHT),
                             sharex='col', squeeze=False)
    fig.subplots_adjust(left=LEFT, right=RIGHT, top=.855, bottom=.235, wspace=.24, hspace=.315)
    for (top, bottom), (service, panel) in zip(axes.T, panels):
        draw_budget_panel(top, bottom, service, panel, defaults[defaults.service_time.eq(service)],
                          samples, settings['seeds'])

    axes[0, 0].set_ylabel('Mean task completion (log scale)', fontsize=11)
    axes[1, 0].set_ylabel('Fleet travel (moves)', fontsize=11)
    title_block(fig, 'Winner and runner-up at each travel budget',
                f"{len(settings['seeds'])} matched scenarios per box")
    fig.supxlabel('Mean fleet travel budget (moves)', y=.177, fontsize=11)
    fig.text(.078, .136, 'Algorithm', fontsize=10, fontweight='bold')
    fig.text(.70, .136, 'Setting tags', fontsize=10, fontweight='bold')
    handles = [Patch(facecolor=color, label=ALGORITHM_NAMES[algorithm])
               for algorithm, color in ALGORITHM_COLORS.items() if algorithm in set(rankings.algorithm)]
    fig.legend(handles=handles, loc='upper left', bbox_to_anchor=(.078, .12), ncol=3,
               frameon=False, fontsize=10.5, columnspacing=1.55, labelspacing=.65,
               handlelength=1.2, handletextpad=.55, borderaxespad=0)
    for y, letter, label in [(.108, 'P', 'Prediction on'), (.080, 'D', 'Pseudo-depot'),
                             (.052, 'U', 'Used-only pseudo-depot')]:
        fig.text(.706, y, letter, fontsize=9.5, fontweight='bold', ha='center', va='center',
                 bbox=dict(boxstyle='square,pad=.22', facecolor='#f3f5f7',
                           edgecolor='#a6afb7', linewidth=.75))
        fig.text(.722, y, label, fontsize=10, va='center', color='#414951')
    fig.text(.078, .023, 'Filled: winner. Outlined: runner-up. Hatched: same algorithm with home '
             'and prediction off. Dark lines mark travel budgets.', fontsize=9.5, color='#414951')
    save_figure(fig, out, FIGURE_NAME)
    plt.close(fig)
