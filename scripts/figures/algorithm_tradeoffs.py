"""Build the separate algorithm trade-off study from matched collector exports."""
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import LogLocator, MaxNLocator, NullFormatter, StrMethodFormatter
import pandas as pd

from scripts.data.prepare import choose_runs, source_metadata
from scripts.data.study_config import ALGORITHM_COLORS, ALGORITHM_NAMES, KEYS, POLICY_NAMES, ROOT, study_definition

OUTPUT = ROOT / 'results/algorithm_tradeoffs'
REFERENCES = {'greedy_ls': 'offline_ls', 'greedy': 'offline_greedy',
              'greedy_reassign': 'offline_greedy'}
DEPOT_COLORS = {'home': '#1761D5', 'pseudo_depot': '#00836E', 'pseudo_depot_used': '#D02B73'}
def load_study(output, *, include_p90=False):
    sources = [
        (ROOT / 'results/tradeoff_21', False),
        (output / 'online_predictive', True),
        (ROOT / 'results/offline_greedy_baseline', False),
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
        columns = [*KEYS, 'mean_wait', 'energy']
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
    show_inset = algo != 'greedy_reassign'
    fig, axes = plt.subplots(1, len(services), figsize=(14, 4.7), squeeze=False)
    baseline_label = f'{ALGORITHM_NAMES[baseline]} + home'
    series = [(baseline, 'home', predictive) for predictive in (False, True)]
    series.extend((algo, idle, predictive)
                  for idle in POLICY_NAMES for predictive in (False, True))

    for ax, service in zip(axes[0], services):
        panel = stats[stats.service_time.eq(service)]
        targets = [ax]
        if show_inset:
            zoom = ax.inset_axes([.57, .57, .40, .39] if service == 0 else [.51, .51, .46, .45])
            if panel.completion.min() > 0:
                zoom.set_yscale('log')
            targets.append(zoom)
        for algorithm, idle, predictive in series:
            q = panel[panel.algorithm.eq(algorithm) & panel.idle.eq(idle)
                      & panel.predictive.eq(predictive)].sort_values('lam')
            color = ALGORITHM_COLORS[baseline] if algorithm == baseline else DEPOT_COLORS[idle]
            width = 2.3 if algorithm == baseline else 1.65
            best_travel = q.sort_values(['travel', 'completion']).iloc[0]
            best_completion = q.sort_values(['completion', 'travel']).iloc[0]
            for target in targets:
                target.plot(q.travel, q.completion, color=color,
                            linestyle='--' if predictive else '-', lw=width)
                for marker, point in [('s', best_travel), ('o', best_completion)]:
                    home_completion = (algo == 'greedy_reassign' and algorithm == algo
                                       and idle == 'home' and not predictive and marker == 'o')
                    target.plot(point.travel, point.completion, color=color, marker=marker,
                                markerfacecolor='none' if home_completion else 'white',
                                markersize=8 if home_completion else 4.5,
                                linestyle='none', zorder=6 if home_completion else 4)
        if show_inset:
            fastest = panel.completion.min()
            ceiling = fastest + max(fastest * .25, (panel.completion.max() - fastest) * .03, 1)
            low = panel[panel.completion.le(ceiling)]
            margin = max((low.travel.max() - low.travel.min()) * .06, 1)
            zoom.set_xlim(max(0, low.travel.min() - margin), low.travel.max() + margin)
            zoom.set_ylim(max(0, fastest * .96), ceiling)
            zoom.set_title('Low completion times', fontsize=7, pad=3)
            zoom.yaxis.set_major_locator(MaxNLocator(4))
            zoom.yaxis.set_major_formatter(StrMethodFormatter('{x:g}'))
            zoom.yaxis.set_minor_formatter(NullFormatter())
            zoom.xaxis.set_major_locator(MaxNLocator(4, integer=True))
            zoom.tick_params(labelsize=6, length=2, pad=2)
            zoom.grid(alpha=.14)
            ax.indicate_inset_zoom(zoom, edgecolor='#666666', alpha=.55, linewidth=.7)
        ax.set_title(f'Service time {service}', fontweight='bold')
        ax.set_xlabel('Fleet travel (moves)')
        if panel.completion.min() > 0:
            ax.set_yscale('log')
            ax.yaxis.set_major_locator(LogLocator(subs=(1, 2, 3, 5, 7)))
            ax.yaxis.set_major_formatter(StrMethodFormatter('{x:g}'))
            ax.yaxis.set_minor_formatter(NullFormatter())
        ax.set_xlim(panel.travel.min() * .95, panel.travel.max() * 1.05)
        ax.set_ylim(panel.completion.min() * .9, panel.completion.max() * 1.1)
        ax.grid(alpha=.2)
        ax.spines[['right', 'top']].set_visible(False)
    ylabel = 'Mean task completion time'
    if all(ax.get_yscale() == 'log' for ax in axes[0]):
        ylabel += ' (log scale)'
    axes[0, 0].set_ylabel(ylabel)
    fig.suptitle(f'{ALGORITHM_NAMES[algo]} trade-off', fontsize=16, fontweight='bold')
    fig.text(.5, .9, f"{settings['robots']} robots · {len(settings['seeds'])} matched scenarios"
             f" · {len(settings['lambdas'])} travel weights", ha='center', color='#515963')
    handles = [Line2D([], [], color=ALGORITHM_COLORS[baseline], lw=2, label=baseline_label)]
    handles.extend(Line2D([], [], color=DEPOT_COLORS[idle], lw=1.65,
                          label=label.capitalize()) for idle, label in POLICY_NAMES.items())
    handles.extend(Line2D([], [], color='#606670', linestyle=style, lw=1.65, label=label)
                   for style, label in [('-', 'Prediction off'), ('--', 'Prediction on')])
    handles.extend(Line2D([], [], color='#606670', marker=marker, markerfacecolor='white',
                          linestyle='none', label=label)
                   for marker, label in [('s', 'Best travel'), ('o', 'Best completion')])
    fig.legend(handles=handles, loc='lower center', ncol=4, frameon=False, fontsize=10)
    fig.tight_layout(rect=(.015, .15, .99, .89))
    for suffix in ('png', 'svg'):
        fig.savefig(output / f'{algo}_tradeoff.{suffix}', dpi=170, facecolor='white')
    plt.close(fig)


def main():
    runs, settings = load_study(OUTPUT)
    stats = runs.groupby(['service_time', 'algorithm', 'idle', 'predictive', 'lam']).agg(
        scenarios=('seed', 'size'), travel=('energy', 'mean'), completion=('mean_wait', 'mean'),
        travel_sd=('energy', 'std'), completion_sd=('mean_wait', 'std')).reset_index()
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
             'Greedy and Local Search use insets '
             'to show low completion times. Axis limits match across graphs.', '',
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
