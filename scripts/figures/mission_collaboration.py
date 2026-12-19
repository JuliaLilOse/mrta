"""Build the three main mission collaboration figures from the online sweep."""
import math

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np
import pandas as pd

from scripts.data.prepare import choose_runs, normalize_records, source_metadata, validate_records
from scripts.data.study_config import KEYS, ROOT, study_definition
from scripts.figures.budget_collaboration import rank_color
from scripts.figures.plot import SETTING, ranked_task_values

PLANNERS = {'greedy_ls': 'Local Search', 'greedy': 'Greedy', 'greedy_reassign': 'Reassign'}
EDGE = '#46515b'


def collaboration_values(runs, robots):
    """Keep each mission's task ranks for travel and weight each pickup rate equally."""
    ranked = ranked_task_values(robots)
    totals = robots.groupby(KEYS).pickups.sum()
    missions = runs.set_index(KEYS)
    low = missions.known - missions.n_high
    rates = (100 * totals / low.replace(0, np.nan)).groupby(SETTING).mean()
    labels = ranked.groupby(SETTING).used_fraction.sum().rename('mean_robots_used')
    return ranked.join(rates.rename('pickup_rate_pct'), on=SETTING).join(labels, on=SETTING)


def load_values():
    study = study_definition()
    study.configurations = [(name, 'home') for name in PLANNERS]
    study.detailed_configurations = study.configurations
    raw = pd.read_csv(study.runs)
    metadata = source_metadata(study)
    runs = choose_runs(raw, study, metadata)
    if metadata.get('args', {}).get('predictive') or ('predictive' in runs and runs.predictive.any()):
        raise ValueError('Mission collaboration requires prediction off')
    tasks, robots = normalize_records(pd.read_csv(study.tasks), pd.read_csv(study.robot_records),
                                     raw, runs, study)
    validate_records(runs, tasks, robots)
    return collaboration_values(runs, robots)


def draw_column(tasks, travel, panel, colors):
    weights = sorted(panel.lam.unique())
    x = np.arange(len(weights))
    work = np.zeros(len(weights))
    moves = np.zeros(len(weights))
    for rank, color in enumerate(colors, 1):
        rows = panel[panel['rank'].eq(rank)].set_index('lam').loc[weights]
        lighter = tuple(.45 + .55 * c for c in color)
        for axis, base, heights, fill, hatch in (
            (tasks, work, rows.solid, color, None),
            (tasks, work, rows.pickups, lighter, '///'),
            (travel, moves, rows.travel, color, None),
        ):
            heights = heights.to_numpy()
            positive = heights > 0
            axis.bar(x[positive], heights[positive], bottom=base[positive], width=.78,
                     color=fill, edgecolor=EDGE, linewidth=.45, hatch=hatch)
            base += heights

    labels = panel.drop_duplicates('lam').set_index('lam').loc[weights]
    for i, row in enumerate(labels.itertuples()):
        rate = f'{row.pickup_rate_pct:.0f}%' if pd.notna(row.pickup_rate_pct) else 'N/A'
        for ax, height, text in ((tasks, work[i], rate),
                                 (travel, moves[i], f'{row.mean_robots_used:.1f}')):
            ax.annotate(text, (i, height), xytext=(0, 4), textcoords='offset points',
                        ha='center', va='bottom', fontsize=12, color='#20272b',
                        bbox=dict(facecolor='white', edgecolor='none', pad=.5))
    travel.set_xticks(x, [f'{v:g}' for v in weights])
    for ax in (tasks, travel):
        ax.set_axisbelow(True)
        ax.grid(axis='y', color='#dce0e3', linewidth=.65)
        ax.spines[['top', 'right']].set_visible(False)
        ax.tick_params(labelsize=12)


def draw_planner(values, planner, limits, out):
    services = sorted(values.service_time.unique())
    fleet = int(values['rank'].max())
    colors = [rank_color(i, fleet) for i in range(1, fleet + 1)]
    fig, axes = plt.subplots(2, len(services), figsize=(16, 8.7), sharex='col', sharey='row',
                             squeeze=False)
    fig.subplots_adjust(left=.068, right=.982, top=.88, bottom=.195, wspace=.14, hspace=.19)
    center = (fig.subplotpars.left + fig.subplotpars.right) / 2
    title = f'{planner} Mission Collaboration'
    fig.suptitle(title, x=center, y=.98, fontsize=20, weight='bold')
    for col, service in enumerate(services):
        tasks, travel = axes[:, col]
        tasks.set_title(f'SERVICE TIME {service:g}', fontsize=14, pad=12)
        draw_column(tasks, travel, values[values.service_time.eq(service)], colors)

    for ax, limit, ylabel, label in zip(axes[:, 0], limits,
                                       ('Mean tasks completed', 'Mean fleet travel (moves)'),
                                       ('pickup rate', 'mean robots used')):
        ax.set_ylabel(ylabel, fontsize=14)
        ax.set_yticks(np.linspace(0, limit, 5))
        ax.set_ylim(0, limit * 1.14)
        ax.text(.047, 1.01, label, transform=ax.transAxes, va='top', fontsize=12, color=EDGE)
    fig.supxlabel('λ (travel weight)', x=center, y=.134, fontsize=13)
    handles = [Patch(facecolor=color, label=f'Rank {i}') for i, color in enumerate(colors, 1)]
    handles.append(Patch(facecolor='white', edgecolor=EDGE, hatch='///', label='Cross-robot pickup'))
    fig.legend(handles=handles, ncol=len(handles), loc='lower center', bbox_to_anchor=(center, .064),
               fontsize=12, columnspacing=1.25, fancybox=False, framealpha=1, edgecolor='#383838',
               borderpad=.65, borderaxespad=0)
    fig.text(center, .025, 'Both rows rank robots by tasks completed in each mission. '
             'Pickup rate is the share of low-level tasks completed by a robot other than the discoverer.',
             ha='center', fontsize=11.5, color=EDGE)

    stem = '02_mission_collaboration_' + planner.lower().replace(' ', '_')
    for ext in ('png', 'svg', 'pdf'):
        fig.savefig(out / f'{stem}.{ext}', dpi=200, facecolor='white', metadata={'Title': title})
    plt.close(fig)


def build_mission_collaboration(out):
    values = load_values()
    out.mkdir(parents=True, exist_ok=True)
    # One pair of scales across all three planners, including the longest Greedy tours.
    totals = values.groupby(SETTING)[['solid', 'pickups', 'travel']].sum()
    limits = (100 * math.ceil((totals.solid + totals.pickups).max() / 100),
              200 * math.ceil(totals.travel.max() / 200))
    with plt.rc_context({'pdf.fonttype': 42, 'svg.fonttype': 'none', 'hatch.linewidth': .9}):
        for algorithm, name in PLANNERS.items():
            draw_planner(values[values.algorithm.eq(algorithm)], name, limits, out)
    values.to_csv(out / 'mission_collaboration_values.csv', index=False)


if __name__ == '__main__':
    build_mission_collaboration(ROOT / 'results/final')
