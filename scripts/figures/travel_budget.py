"""Plot the best tested completion time within a mean fleet travel budget."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import LogLocator, NullFormatter, StrMethodFormatter

from scripts.figures.algorithm_tradeoffs import OUTPUT, REFERENCES, load_study
from scripts.data.study_config import ALGORITHM_NAMES

OFFLINE = '#333b44'
ONLINE = '#7d858d'
ADVANTAGE = '#e1e5e8'


def budget_frontiers(runs):
    """Find each family's best completion time at every observed travel budget."""
    settings = ['algorithm', 'idle', 'predictive', 'lam']
    points = runs.groupby(['service_time', *settings], as_index=False).agg(
        travel=('energy', 'mean'), completion=('mean_wait', 'mean'))
    points['family'] = points.algorithm.isin(REFERENCES.values()).map(
        {True: 'Offline', False: 'Online'})
    for service, panel in points.groupby('service_time'):
        by_budget = panel.pivot_table(index='travel', columns='family', values='completion',
                                     aggfunc='min').sort_index()
        frontier = by_budget.cummin().ffill()
        offline = panel[panel.family.eq('Offline')].sort_values(['travel', 'completion'])
        offline = offline.drop_duplicates('travel').set_index('travel')
        improved = offline.completion.lt(offline.completion.cummin().shift(fill_value=float('inf')))
        frontier['offline_winner'] = offline.algorithm[improved].reindex(frontier.index).ffill()
        yield service, frontier


def shade_offline_wins(ax, frontier):
    offline, online = frontier['Offline'], frontier['Online']
    wins = online.notna() & offline.lt(online)
    starts = frontier.index[wins & ~wins.shift(fill_value=False)]
    ends = frontier.index[~wins & wins.shift(fill_value=False)]
    for start, end in zip(starts, [*ends, ax.get_xlim()[1]]):
        ax.axvspan(start, end, color=ADVANTAGE, linewidth=0, zorder=0)
    if not wins.any():
        return
    # Track changes in the winning algorithm within a shaded band as well.
    winner = frontier.offline_winner.where(wins, '')
    changes = winner[winner.ne(winner.shift(fill_value=''))]
    ranges = {}
    for (start, algorithm), end in zip(changes.items(), [*changes.index[1:], ax.get_xlim()[1]]):
        if algorithm:
            ranges.setdefault(algorithm, []).append(f'{start:,.0f}–{end:,.0f}')
    lines = [f'{ALGORITHM_NAMES[algorithm]}\n{", ".join(bands)} moves'
             for algorithm, bands in ranges.items()]
    ax.text(.97, .96, '\n\n'.join(lines), transform=ax.transAxes, ha='right', va='top',
            color=OFFLINE, fontsize=8.5, linespacing=1.25,
            bbox=dict(facecolor='white', edgecolor=ADVANTAGE, boxstyle='round,pad=.4'))


def main():
    runs, settings = load_study(OUTPUT)
    frontiers = list(budget_frontiers(runs))
    fig, axes = plt.subplots(1, len(frontiers), figsize=(13.5, 4.5), squeeze=False)
    for ax, (service, frontier) in zip(axes[0], frontiers):
        low, high = frontier.index[[0, -1]]
        margin = (high - low) * .035
        ax.set_xlim(low - margin, high)
        shade_offline_wins(ax, frontier)
        for family, color in [('Offline', OFFLINE), ('Online', ONLINE)]:
            ax.step(frontier.index, frontier[family], where='post', color=color,
                    linewidth=2.1, linestyle='-' if family == 'Offline' else '--',
                    label=f'Best {family.lower()}')
        ax.set_yscale('log')
        ax.yaxis.set_major_locator(LogLocator(subs=(1, 2, 3, 5, 7)))
        ax.yaxis.set_major_formatter(StrMethodFormatter('{x:,.0f}'))
        ax.yaxis.set_minor_formatter(NullFormatter())
        ax.xaxis.set_major_formatter(StrMethodFormatter('{x:,.0f}'))
        ax.set_title(f'Service time {service}', loc='left', fontweight='bold')
        ax.spines[['top', 'right']].set_visible(False)
        ax.grid(axis='y', alpha=.2)
        ax.set_axisbelow(True)

    handles, labels = axes[0, 0].get_legend_handles_labels()
    handles.append(Patch(facecolor=ADVANTAGE))
    labels.append('Offline finishes sooner')
    axes[0, 0].set_ylabel('Mean task completion time (log scale)')
    fig.supxlabel('Budget in mean fleet moves', y=.16)
    fig.suptitle('Fastest completion within a travel budget', fontsize=17, fontweight='bold')
    fig.text(.5, .89, f"Five algorithms · {settings['robots']} robots · "
             f"{len(settings['seeds'])} matched scenarios", ha='center', color='#515963')
    fig.legend(handles, labels, loc='lower center', bbox_to_anchor=(.5, .035),
               ncol=3, frameon=False)
    fig.tight_layout(rect=(.015, .19, .99, .86))
    for suffix in ('png', 'svg'):
        fig.savefig(OUTPUT / f'travel_budget.{suffix}', dpi=180, facecolor='white')
    plt.close(fig)


if __name__ == '__main__':
    main()
