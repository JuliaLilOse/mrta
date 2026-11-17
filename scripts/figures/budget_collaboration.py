"""Plot task sharing and travel by within-mission robot rank at the reference budgets."""

import hashlib

import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb
from matplotlib.patches import Patch
from matplotlib.ticker import StrMethodFormatter
import numpy as np
import pandas as pd

from scripts.data.study_config import ALGORITHM_COLORS, ALGORITHM_NAMES, POLICY_NAMES, ROOT
from scripts.figures.budget_tradeoff import BUDGETS
from scripts.figures.budget_style import HEIGHT, LEFT, RIGHT, WIDTH, save_figure, title_block

FIGURE_PREFIX = '07_budget_tasks_and_travel_service_'
SETTINGS = ['service_time', 'algorithm', 'idle', 'predictive', 'lam']
BUDGET_GROUP = ['service_time', 'budget', 'rank', 'algorithm']
ROBOT_COLORS = ['#64a5d2', '#edaa62', '#79b894', '#bb91c5',
                '#e58686', '#c6bb68', '#85c4c7', '#a59c90']


def rank_color(rank, fleet):
    """One color per within-mission robot rank, shared by both plots."""
    if fleet <= len(ROBOT_COLORS):
        return to_rgb(ROBOT_COLORS[int(rank) - 1])
    return plt.get_cmap('turbo')((rank - 1) / max(1, fleet - 1))[:3]


def load_ranked_robots(rankings, settings):
    frames, sources = [], []
    for source in settings['sources']:
        runs_path = ROOT / source['runs']
        runs = pd.read_csv(runs_path, usecols=['run', 'seed', 'known', *[k for k in SETTINGS
                                                                        if k != 'predictive']])
        runs['predictive'] = source['predictive']
        selected = rankings.merge(runs, on=SETTINGS)
        if selected.empty:
            continue

        task_path = runs_path.with_name('tasks.csv')
        robot_path = runs_path.with_name('robots.csv')
        run_ids = set(selected.run)
        columns = ['run', 'robot', 'tour_length', 'low_tasks', 'other_discovered_tasks']
        robots = pd.read_csv(robot_path, usecols=columns)
        robots = robots[robots.run.isin(run_ids)].sort_values(['run', 'robot']).copy()
        counts = []
        for tasks in pd.read_csv(task_path, usecols=['run', 'robot', 'level'], chunksize=300_000):
            high = tasks[tasks.run.isin(run_ids) & tasks.level.eq('H')]
            counts.append(high.groupby(['run', 'robot']).size())
        high_counts = pd.concat(counts).groupby(level=[0, 1]).sum().rename('high')
        robots = robots.merge(high_counts, left_on=['run', 'robot'], right_index=True, how='left',
                              validate='one_to_one')
        robots['total'] = robots.low_tasks + robots.high.fillna(0)
        robots['pickups'] = robots.other_discovered_tasks
        robots['other_tasks'] = robots.total - robots.pickups
        robots['robot_rank'] = robots.groupby('run').total.rank(method='first', ascending=False).astype(int)
        per_run = robots.groupby('run').agg(fleet=('robot', 'size'), total=('total', 'sum'))
        if (set(per_run.index) != run_ids or not per_run.fleet.eq(settings['robots']).all()
                or not selected.known.eq(selected.run.map(per_run.total)).all()):
            raise ValueError(f'Incomplete robot or task records in {runs_path.parent}')
        frames.append(selected[[*BUDGET_GROUP, 'run', 'seed']].merge(robots, on='run'))
        for path in (task_path, robot_path):
            with path.open('rb') as file:
                source_path = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
                sources.append(dict(file=str(source_path),
                                    sha256=hashlib.file_digest(file, 'sha256').hexdigest()))

    data = pd.concat(frames, ignore_index=True)
    match_keys = [*BUDGET_GROUP, 'seed', 'robot_rank']
    expected = len(rankings) * len(settings['seeds']) * settings['robots']
    if len(data) != expected or data.duplicated(match_keys).any():
        raise ValueError('Incomplete matched scenarios for the travel-budget collaboration bars')
    return data, sources


def draw_service_bars(service, rankings, bars, rates, settings, limits, out):
    fleet = settings['robots']
    fig = plt.figure(figsize=(WIDTH, HEIGHT), facecolor='white')
    grid = fig.add_gridspec(3, 1, height_ratios=[1, 1.24, .53], left=LEFT, right=RIGHT,
                           top=.855, bottom=.145, hspace=.28)
    tasks = fig.add_subplot(grid[0])
    travel = fig.add_subplot(grid[1], sharex=tasks)
    labels = fig.add_subplot(grid[2], sharex=tasks)
    labels.set_axis_off()
    for index, budget in enumerate(BUDGETS):
        if index % 2 == 0:
            for ax in (tasks, travel):
                ax.axvspan(index-.46, index+.46, color='#f5f7f9', zorder=0)
        if index:
            labels.plot([index-.5] * 2, [.05, .98], color='#e0e5e9', lw=.8,
                        transform=labels.get_xaxis_transform())
        labels.text(index, .95, f'{budget:,} moves', ha='center', va='top', fontsize=11,
                    fontweight='bold', transform=labels.get_xaxis_transform())
        travel.hlines(budget, index-.45, index+.45, color='#303841', lw=1.3, zorder=2)

        pair = rankings[rankings.budget.eq(budget)].sort_values('rank')
        for setting, offset in zip(pair.itertuples(), (-.235, .235)):
            x = index + offset
            color = ALGORITHM_COLORS[setting.algorithm]
            task_total, travel_total = 0, 0
            key = (budget, setting.rank, setting.algorithm)
            for robot, row in bars.loc[key].iterrows():
                base = rank_color(robot, fleet)
                light = tuple(.43 + .57 * channel for channel in base)
                for value, fill, hatch in [(row.other_tasks, base, ''), (row.pickups, light, '///')]:
                    if value:
                        tasks.bar(x, value, bottom=task_total, width=.30, color=fill,
                                  edgecolor='#44515b', lw=.55, hatch=hatch, zorder=3)
                    task_total += value
                if row.tour_length:
                    travel.bar(x, row.tour_length, bottom=travel_total, width=.30, color=base,
                               edgecolor='#44515b', lw=.55, zorder=3)
                travel_total += row.tour_length

            if not np.isclose(travel_total, setting.travel):
                raise ValueError(f'Robot travel does not match fleet travel for {setting.algorithm}')
            rate = rates.loc[key]
            percent = f'{rate:.1f}%' if pd.notna(rate) else 'N/A'
            tasks.annotate(percent, (x, task_total), xytext=(0, 5), textcoords='offset points',
                           ha='center', fontsize=10, color=color, fontweight='bold')
            travel.annotate(f'{travel_total:,.0f}', (x, max(travel_total, budget)), xytext=(0, 5),
                            textcoords='offset points', ha='center', fontsize=9.5, color=color,
                            fontweight='bold')
            name = ALGORITHM_NAMES[setting.algorithm].replace('Offline Local Search', 'Offline LS')
            policy = POLICY_NAMES[setting.idle].capitalize().replace(
                'Pseudo-depot (used only)', 'Used-only pseudo-depot')
            mode = 'on' if setting.predictive else 'off'
            labels.text(x, .65, name, transform=labels.get_xaxis_transform(), ha='center', va='top',
                        fontsize=9.3, color=color, fontweight='bold')
            for y, label in [(.42, policy), (.20, f'Pred. {mode} · λ {setting.lam:.2f}')]:
                labels.text(x, y, label, transform=labels.get_xaxis_transform(), ha='center',
                            va='top', fontsize=8.7, color='#34404b')

    tasks.set_ylim(0, limits[0])
    travel.set_ylim(0, limits[1])
    tasks.set_ylabel('Mean tasks completed', fontsize=11)
    travel.set_ylabel('Mean fleet travel (moves)', fontsize=11)
    travel.yaxis.set_major_formatter(StrMethodFormatter('{x:,.0f}'))
    for ax in (tasks, travel):
        ax.set_xlim(-.5, len(BUDGETS)-.5)
        ax.set_xticks([])
        ax.grid(axis='y', color='#dce2e7', lw=.7)
        ax.set_axisbelow(True)
        ax.spines[['top', 'right']].set_visible(False)

    title_block(fig, f'Tasks and travel by robot · service time {service:g}',
                f"Winner on the left of each pair · {len(settings['seeds'])} matched "
                "scenarios · Percentages show cross-robot pickups among low-level tasks")
    handles = [Patch(facecolor=rank_color(rank, fleet), edgecolor='#48545e', label=str(rank))
               for rank in range(1, fleet+1)]
    fig.legend(handles=handles, title='Robot rank by tasks completed within each run',
               loc='lower left', bbox_to_anchor=(.08, .055), ncol=min(fleet, 8), frameon=False,
               fontsize=9, handlelength=1.15, columnspacing=1.15)
    fig.legend(handles=[Patch(facecolor='#d5dde3', edgecolor='#27313a', hatch='///',
                              label='Cross-robot pickup')], loc='lower right',
               bbox_to_anchor=(.987, .072), frameon=False, fontsize=9.5)
    fig.text(.082, .027, 'The same ranks are used in both rows. Dark lines mark mean fleet travel budgets.',
             fontsize=9.5, color='#45515e')
    stem = f'{FIGURE_PREFIX}{service:g}'
    save_figure(fig, out, stem)
    plt.close(fig)
    return stem


def draw_budget_collaboration(rankings, settings, out):
    robots, sources = load_ranked_robots(rankings, settings)
    bars = robots.groupby([*BUDGET_GROUP, 'robot_rank'])[
        ['other_tasks', 'pickups', 'tour_length']].mean()
    fleet = robots.groupby([*BUDGET_GROUP, 'seed'])[['low_tasks', 'pickups']].sum()
    rates = (100 * fleet.pickups / fleet.low_tasks.replace(0, np.nan)).groupby(BUDGET_GROUP).mean()
    max_tasks = bars[['other_tasks', 'pickups']].sum(axis=1).groupby(BUDGET_GROUP).sum().max()
    limits = (max(112, 1.18 * max_tasks), max(1480, 1.15 * max(BUDGETS)))
    names = [draw_service_bars(service, panel, bars.loc[service], rates.loc[service],
                               settings, limits, out)
             for service, panel in rankings.groupby('service_time')]
    return names, sources
