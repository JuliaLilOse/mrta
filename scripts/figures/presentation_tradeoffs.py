"""Build the nine-panel and five-algorithm presentation trade-offs."""
import json

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.legend_handler import HandlerTuple
from matplotlib.lines import Line2D
from matplotlib.ticker import LogLocator, NullFormatter, StrMethodFormatter

from scripts.data.study_config import ALGORITHM_NAMES, POLICY_NAMES, ROOT
from scripts.figures.algorithm_tradeoffs import (
    DEPOT_COLORS, HOME_COLORS, OFFLINE_COLORS, OUTPUT, REFERENCES,
)
from scripts.figures.budget_style import save_figure
from scripts.figures.budget_tradeoff import summarize_runs

FINAL = ROOT / 'results/final'
NAMES = {**ALGORITHM_NAMES, 'greedy_ls': 'Local Search'}
COLORS = {**HOME_COLORS, **OFFLINE_COLORS}


def line_handle(color, label, style='-'):
    return Line2D([], [], color=color, label=label, linestyle=style, lw=2)


def endpoint_handles():
    return [Line2D([], [], color='#353535', label=label, marker=marker,
                   markerfacecolor='white', linestyle='none', markersize=4)
            for marker, label in [('s', 'Best travel'), ('o', 'Best completion')]]


def format_panel(ax):
    ax.set_yscale('log')
    ax.yaxis.set_major_locator(LogLocator(subs=(1, 2, 3, 5, 7)))
    ax.yaxis.set_major_formatter(StrMethodFormatter('{x:g}'))
    ax.yaxis.set_minor_formatter(NullFormatter())
    ax.grid(alpha=.20)
    ax.set_axisbelow(True)
    ax.spines[['top', 'right']].set_visible(False)


def draw_line(ax, data, color, predictive=False, *, inset=False):
    data = data.sort_values('lam')
    if not inset:
        ax.errorbar(data.travel, data.completion, xerr=data.travel_sd, yerr=data.completion_sd,
                    fmt='none', ecolor=color, alpha=.14, elinewidth=.55, zorder=1)
    ax.plot(data.travel, data.completion, color=color, lw=1.6,
            linestyle='--' if predictive else '-')
    endpoints = [('o', data.sort_values(['completion', 'travel']).iloc[0])]
    if not inset:
        endpoints.append(('s', data.sort_values(['travel', 'completion']).iloc[0]))
    for marker, point in endpoints:
        ax.plot(point.travel, point.completion, color=color, marker=marker, markerfacecolor='white',
                markersize=4, linestyle='none', zorder=4)


def subtitle(settings):
    return f"{settings['robots']} robots · {len(settings['seeds'])} matched scenarios · Mean ± 1 SD"


def draw_nine_panels(points, settings, output):
    fig, axes = plt.subplots(3, 3, figsize=(15.5, 7.8), sharex='col', sharey='col')
    fig.subplots_adjust(left=.095, right=.985, bottom=.145, top=.91, wspace=.145, hspace=.10)
    algorithms = ('greedy', 'greedy_ls', 'greedy_reassign')
    for row, algo in enumerate(algorithms):
        baseline = REFERENCES[algo]
        fig.text(.042, (.795, .53, .27)[row], NAMES[algo], color=COLORS[algo],
                 weight='bold', rotation=90, ha='center', va='center')
        series = [(baseline, 'home', COLORS[baseline]),
                  *((algo, idle, COLORS[algo] if idle == 'home' else DEPOT_COLORS[idle])
                    for idle in POLICY_NAMES)]
        for col, service in enumerate(settings['services']):
            ax = axes[row, col]
            ax.tick_params(labelleft=True)
            panel = points[points.service_time.eq(service)]
            for algorithm, idle, color in series:
                for predictive in (False, True):
                    data = panel[panel.algorithm.eq(algorithm) & panel.idle.eq(idle)
                                 & panel.predictive.eq(predictive)]
                    draw_line(ax, data, color, predictive)
            format_panel(ax)
            if row == 0:
                ax.set_title(f'Service time {service}', weight='bold')

    handles = [line_handle(COLORS[algo], NAMES[algo]) for algo in OFFLINE_COLORS]
    handles += [tuple(line_handle(COLORS[algo], 'Home') for algo in algorithms),
                line_handle(DEPOT_COLORS['pseudo_depot'], 'Pseudo-depot'),
                line_handle(DEPOT_COLORS['pseudo_depot_used'], 'Used only'),
                line_handle('#353535', 'Prediction off'), line_handle('#353535', 'Prediction on', '--'),
                *endpoint_handles()]
    # The Home color follows the algorithm row.
    labels = [handle.get_label() if isinstance(handle, Line2D) else 'Home' for handle in handles]
    fig.legend(handles, labels, handler_map={tuple: HandlerTuple(ndivide=None, pad=0)},
               loc='lower center', ncol=len(handles), frameon=False, bbox_to_anchor=(.5, .02))
    fig.supylabel('Mean completion time (log scale)', x=.011)
    fig.supxlabel('Fleet travel (moves)', y=.075)
    fig.text(.5, .968, subtitle(settings) + ' · Offline baselines use Home',
             ha='center', color='#45515e')
    save_figure(fig, output, '01_tradeoff_offline_baselines_slide')
    plt.close(fig)


def draw_five_algorithms(points, settings, output):
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 5.15))
    fig.subplots_adjust(left=.049, right=.985, top=.79, bottom=.155, wspace=.14)
    algorithms = ('offline_greedy', 'offline_ls', 'greedy', 'greedy_ls', 'greedy_reassign')
    source = points[points.idle.eq('home') & ~points.predictive]
    for ax, service in zip(axes, settings['services']):
        panel = source[source.service_time.eq(service)]
        ax.set_title(f'Service time {service}', weight='bold')
        inset = ax.inset_axes([.57, .55, .40, .41])
        inset.set_title('Low completion times', fontsize=8, pad=2)
        inset.tick_params(labelsize=7)
        inset.grid(alpha=.2)
        endpoints = []
        for algo in algorithms:
            data = panel[panel.algorithm.eq(algo)]
            draw_line(ax, data, COLORS[algo])
            draw_line(inset, data, COLORS[algo], inset=True)
            endpoints.append(data.sort_values(['completion', 'travel']).iloc[0])
        format_panel(ax)
        y0 = min(point.completion for point in endpoints)
        low = panel[panel.completion.le(y0 * 1.25)]
        x0, x1 = low.travel.min(), low.travel.max()
        pad = max(10, .04 * (x1 - x0))
        inset.set(xlim=(x0 - pad, x1 + pad), ylim=(y0 * .96, y0 * 1.25))
        ax.indicate_inset_zoom(inset, edgecolor='#626262', alpha=.5)
        ax.set_xlabel('Fleet travel (moves)', labelpad=2)
    axes[0].set_ylabel('Mean completion time (log scale)')
    fig.suptitle('Completion time vs travel', weight='bold', fontsize=17)
    fig.text(.5, .898, subtitle(settings) + ' · Panel scales differ', ha='center', color='#45515e')
    handles = [line_handle(COLORS[algo], NAMES[algo]) for algo in algorithms] + endpoint_handles()
    fig.legend(handles=handles, loc='lower center', ncol=len(handles),
               frameon=False, bbox_to_anchor=(.5, .018))
    save_figure(fig, output, '01_tradeoff_five_algorithms')
    plt.close(fig)


def main():
    runs, points, settings = summarize_runs(OUTPUT)
    FINAL.mkdir(parents=True, exist_ok=True)
    draw_nine_panels(points, settings, FINAL)
    draw_five_algorithms(points, settings, FINAL)
    points.to_csv(FINAL / 'tradeoff_values.csv', index=False)
    runs.drop(columns='p90_completion').to_csv(OUTPUT / 'matched_runs.csv', index=False)
    (OUTPUT / 'study.json').write_text(json.dumps(settings, indent=2) + '\n')


if __name__ == '__main__':
    main()
