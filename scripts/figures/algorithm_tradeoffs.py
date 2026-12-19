"""Build the separate algorithm trade-off study from matched collector exports."""
import hashlib
import json

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.legend_handler import HandlerTuple
from matplotlib.lines import Line2D
from matplotlib.ticker import LogLocator, MaxNLocator, NullFormatter, StrMethodFormatter
import pandas as pd

from scripts.data.prepare import choose_runs, source_metadata
from scripts.data.study_config import (
    ALGORITHM_COLORS, ALGORITHM_NAMES, KEYS, POLICY_NAMES, PREDICTION_COLORS, ROOT, study_definition,
)

OUTPUT = ROOT / 'results/algorithm_tradeoffs'
REFERENCES = {'greedy_ls': 'offline_ls', 'greedy': 'offline_greedy',
              'greedy_reassign': 'offline_greedy'}
DEPOT_COLORS = {'pseudo_depot': '#828282', 'pseudo_depot_used': '#181818'}
PAIRED_LINES = {tuple: HandlerTuple(ndivide=None, pad=.35)}


def tradeoff_subtitle(settings, *details):
    robots = f"{settings['robots']} robots"
    scenarios = f"{len(settings['seeds'])} matched scenarios"
    return '      '.join((robots, scenarios, *details))


def tradeoff_color(algorithm, idle, predictive):
    if idle != 'home':
        return DEPOT_COLORS[idle]
    return (PREDICTION_COLORS if predictive else ALGORITHM_COLORS)[algorithm]


def planner_handles(algorithm):
    """Show both prediction settings beside one planner name."""
    return (Line2D([], [], color=ALGORITHM_COLORS[algorithm], lw=2),
            Line2D([], [], color=PREDICTION_COLORS[algorithm], lw=2, linestyle='--'))


def load_study(output, *, include_p90=False):
    sources = [
        (output.parent / 'tradeoff_21', False),
        (output / 'online_predictive', True),
        (output.parent / 'offline_greedy_baseline', False),
        (output / 'offline_ls', False),
        (output / 'offline_predictive', True),
    ]
    grid = None
    task_counts = None
    frames, provenance = [], []
    for directory, predictive in sources:
        study = study_definition(directory)
        metadata = source_metadata(study)
        args = metadata['args']
        if args.get('predictive', False) != predictive:
            raise ValueError(f'Unexpected prediction mode in {directory}')
        runs = choose_runs(pd.read_csv(study.runs), study, metadata)
        selection = (study.robots, study.services, study.lambdas, study.seeds, study.horizon,
                     study.scenario, args['alpha'])
        known = runs.groupby('seed').known.first()
        if grid is None:
            grid, task_counts = selection, known
        elif selection != grid or not known.equals(task_counts):
            raise ValueError(f'Scenario settings or task counts differ in {directory}')
        columns = [*KEYS, 'mean_completion_time', 'fleet_travel']
        if include_p90:
            if 'p90_completion' not in runs or runs.p90_completion.isna().any():
                raise ValueError(f'Missing p90 completion records in {directory}')
            columns.append('p90_completion')
        frames.append(runs[columns].assign(predictive=predictive))
        source_path = study.runs.relative_to(ROOT) if study.runs.is_relative_to(ROOT) else study.runs
        provenance.append(dict(runs=str(source_path), predictive=predictive,
                               sha256=hashlib.sha256(study.runs.read_bytes()).hexdigest()))
    runs = pd.concat(frames, ignore_index=True)
    online = [(algo, idle, predictive) for algo in REFERENCES for idle in POLICY_NAMES
              for predictive in (False, True)]
    offline = [(algo, 'home', predictive) for algo in set(REFERENCES.values())
               for predictive in (False, True)]
    configurations = ['algorithm', 'idle', 'predictive']
    if (set(runs[configurations].itertuples(index=False, name=None)) != set(online + offline)
            or runs.duplicated([*KEYS, 'predictive']).any()):
        raise ValueError('Unexpected or duplicate algorithm, depot, or prediction combinations')
    robots, services, lambdas, seeds, horizon, scenario, alpha = grid
    settings = dict(robots=robots, services=services, lambdas=lambdas, seeds=seeds, horizon=horizon,
                    scenario=scenario, alpha=alpha, sources=provenance)
    return runs, settings


def draw(stats, algo, baseline, settings, output):
    services = settings['services']
    fig, axes = plt.subplots(1, len(services), figsize=(13.33, 3.5), squeeze=False)
    baseline_label = f'{ALGORITHM_NAMES[baseline]} + home'
    series = [(baseline, 'home', predictive) for predictive in (False, True)]
    series.extend((algo, idle, predictive)
                  for idle in POLICY_NAMES for predictive in (False, True))

    for ax, service in zip(axes[0], services):
        panel = stats[stats.service_time.eq(service)]
        for algorithm, idle, predictive in series:
            q = panel[panel.algorithm.eq(algorithm) & panel.idle.eq(idle)
                      & panel.predictive.eq(predictive)].sort_values('lam')
            color = tradeoff_color(algorithm, idle, predictive)
            ax.errorbar(q.travel, q.completion, xerr=q.travel_sd, yerr=q.completion_sd,
                        fmt='none', ecolor=color, alpha=.10, elinewidth=.45, zorder=1)
            ax.plot(q.travel, q.completion, color=color,
                    linestyle='--' if predictive else '-', lw=1.35)
            best_travel = q.sort_values(['travel', 'completion']).iloc[0]
            best_completion = q.sort_values(['completion', 'travel']).iloc[0]
            for marker, point in [('s', best_travel), ('o', best_completion)]:
                ax.plot(point.travel, point.completion, color=color, marker=marker,
                        markerfacecolor='white', markersize=3, linestyle='none', zorder=4)
        ax.set_title(f'Service time {service}', fontweight='bold')
        ax.xaxis.set_major_locator(MaxNLocator(5, integer=True))
        if panel.completion.min() > 0:
            ax.set_yscale('log')
            ax.yaxis.set_major_locator(LogLocator(subs=(1, 2, 3, 5, 7)))
            ax.yaxis.set_major_formatter(StrMethodFormatter('{x:g}'))
            ax.yaxis.set_minor_formatter(NullFormatter())
        ax.set_xlim((panel.travel - panel.travel_sd).min() / 1.04,
                    (panel.travel + panel.travel_sd).max() * 1.04)
        ax.set_ylim((panel.completion - panel.completion_sd).min() / 1.04,
                    (panel.completion + panel.completion_sd).max() * 1.04)
        ax.grid(alpha=.2)
        ax.spines[['right', 'top']].set_visible(False)
    ylabel = 'Mean task completion time'
    if all(ax.get_yscale() == 'log' for ax in axes[0]):
        ylabel += ' (log scale)'
    axes[0, 0].set_ylabel(ylabel)
    fig.suptitle(f'{ALGORITHM_NAMES[algo]} trade-off', fontsize=16, fontweight='bold')
    fig.text(.5, .9, tradeoff_subtitle(settings, 'Mean ± 1 SD'), ha='center', color='#515963')
    handles = [planner_handles(baseline), planner_handles(algo)]
    handles.extend(Line2D([], [], color=color, lw=1.65, label=POLICY_NAMES[idle].capitalize())
                   for idle, color in DEPOT_COLORS.items())
    handles.extend(Line2D([], [], color='#606670', linestyle=style, lw=1.65, label=label)
                   for style, label in [('-', 'Prediction off'), ('--', 'Prediction on')])
    handles.extend(Line2D([], [], color='#606670', marker=marker, markerfacecolor='white',
                          linestyle='none', label=label)
                   for marker, label in [('s', 'Best travel'), ('o', 'Best completion')])
    labels = [baseline_label, 'Home', *(line.get_label() for line in handles[2:])]
    fig.legend(handles, labels, handler_map=PAIRED_LINES, handlelength=3.6, columnspacing=1.1,
               loc='lower center', ncol=8, frameon=False, fontsize=9)
    fig.supxlabel('Fleet travel (moves)', y=.105, fontsize=10)
    fig.tight_layout(rect=(.015, .13, .99, .87))
    for suffix in ('png', 'svg'):
        fig.savefig(output / f'{algo}_tradeoff.{suffix}', dpi=170, facecolor='white')
    plt.close(fig)


def main():
    runs, settings = load_study(OUTPUT)
    stats = runs.groupby(['service_time', 'algorithm', 'idle', 'predictive', 'lam']).agg(
        scenarios=('seed', 'size'), travel=('fleet_travel', 'mean'), completion=('mean_completion_time', 'mean'),
        travel_sd=('fleet_travel', 'std'), completion_sd=('mean_completion_time', 'std')).reset_index()
    if not stats.scenarios.eq(len(settings['seeds'])).all():
        raise ValueError('Incomplete matched scenarios')
    runs.to_csv(OUTPUT / 'matched_runs.csv', index=False)
    stats.to_csv(OUTPUT / 'tradeoff_values.csv', index=False)
    (OUTPUT / 'study.json').write_text(json.dumps(settings, indent=2) + '\n')
    for algo, baseline in REFERENCES.items():
        draw(stats, algo, baseline, settings, OUTPUT)
    lines = ['# Algorithm trade-offs', '',
             f"{settings['robots']} robots · {len(settings['seeds'])} matched scenarios · "
             f"{len(settings['lambdas'])} λ values · service times {settings['services']}", '',
             'Color identifies each online depot policy and the offline home reference. '
             'Solid lines show prediction off, and dashed lines show prediction on. '
             'Each curve connects scenario means across '
             'λ values. Squares mark least travel and circles mark fastest completion on each curve. '
             'Whiskers show one scenario standard deviation. Axis limits match across graphs.', '',
             '| Algorithm | Offline reference | Graphs |', '| --- | --- | --- |']
    for algo, baseline in REFERENCES.items():
        lines.append(f'| {ALGORITHM_NAMES[algo]} | {ALGORITHM_NAMES[baseline]} | '
                     f'[PNG]({algo}_tradeoff.png) · [SVG]({algo}_tradeoff.svg) |')
    lines += ['', 'Rebuild with `python -m scripts.figures.algorithm_tradeoffs`.', '',
              '[Matched runs](matched_runs.csv) · [Plotted values](tradeoff_values.csv) · '
              '[Study settings and sources](study.json)', '']
    (OUTPUT / 'README.md').write_text('\n'.join(lines))
    print(f'Wrote three trade-off charts to {OUTPUT}')


if __name__ == '__main__':
    main()
