"""Build the nine-panel and five-algorithm presentation trade-offs."""
import json
from math import dist

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import patheffects
from matplotlib.lines import Line2D
from matplotlib.ticker import LogLocator, NullFormatter, StrMethodFormatter

from scripts.data.study_config import ALGORITHM_NAMES, ROOT
from scripts.figures.algorithm_tradeoffs import (
    DEPOT_COLORS, HOME_COLORS, OFFLINE_COLORS, OUTPUT, REFERENCES,
)
from scripts.figures.budget_style import save_figure
from scripts.figures.budget_tradeoff import summarize_runs
from scripts.figures.local_search_evidence import build_local_search_evidence
from scripts.figures.reassign_evidence import build_reassign_evidence

FINAL = ROOT / 'results/final'
NAMES = {**ALGORITHM_NAMES, 'greedy_ls': 'Local Search'}
COLORS = {**HOME_COLORS, **OFFLINE_COLORS}
LEGEND_FRAME = dict(frameon=True, fancybox=False, framealpha=1, edgecolor='#555555',
                    facecolor='white', handlelength=2.4, borderpad=.7)


def line_handle(color, label, style='-', width=2):
    return Line2D([], [], color=color, label=label, linestyle=style, lw=width)


def endpoint_handles(markersize=4):
    return [Line2D([], [], color='#353535', label=label, marker=marker,
                   markerfacecolor='white', linestyle='none', markersize=markersize)
            for marker, label in [('s', 'Best travel'), ('o', 'Best completion')]]


def format_panel(ax):
    ax.set_yscale('log')
    ax.yaxis.set_major_locator(LogLocator(subs=(1, 2, 3, 5, 7)))
    ax.yaxis.set_major_formatter(StrMethodFormatter('{x:g}'))
    ax.yaxis.set_minor_formatter(NullFormatter())
    ax.grid(alpha=.20)
    ax.set_axisbelow(True)
    ax.spines[['top', 'right']].set_visible(False)


def draw_line(ax, data, color, predictive=False, *, inset=False, curve_zorder=2,
              defer_completion=False):
    data = data.sort_values('lam')
    if not inset:
        ax.errorbar(data.travel, data.completion, xerr=data.travel_sd, yerr=data.completion_sd,
                    fmt='none', ecolor=color, alpha=.14, elinewidth=.55, zorder=1)
    ax.plot(data.travel, data.completion, color=color, lw=1.6,
            linestyle='--' if predictive else '-', zorder=curve_zorder)
    completion = data.sort_values(['completion', 'travel']).iloc[0]
    endpoints = [] if defer_completion else [('o', completion)]
    if not inset:
        endpoints.append(('s', data.sort_values(['travel', 'completion']).iloc[0]))
    for marker, point in endpoints:
        ax.plot(point.travel, point.completion, color=color, marker=marker, markerfacecolor='white',
                markersize=4, linestyle='none', zorder=4)
    return completion


def draw_completion_rings(ax, endpoints):
    """Use a compact outer ring when completion markers nearly coincide."""
    coordinates = [(point.travel, point.completion) for point, _, _ in endpoints]
    centers = ax.transData.transform(coordinates) * (72 / ax.figure.dpi)
    for i, ((x, y), (_, color, predictive)) in enumerate(zip(coordinates, endpoints)):
        outer = any(dist(centers[i], center) <= 0.85 for center in centers[i + 1:])
        marker, = ax.plot(x, y, marker='o', markeredgecolor=color, markeredgewidth=1.1,
                          markerfacecolor=color if predictive else 'white',
                          markersize=7 if outer else 4, linestyle='none', zorder=5 if outer else 6)
        if predictive:
            marker.set_path_effects([patheffects.withStroke(linewidth=2.7, foreground='white')])


def subtitle(settings):
    return f"{settings['robots']} robots · {len(settings['seeds'])} matched scenarios · Mean ± 1 SD"


def set_service_title(ax, service):
    ax.set_title(f'SERVICE TIME {service}', fontsize=14, weight='normal', pad=8)


def add_travel_footer(fig, handles):
    center = (fig.subplotpars.left + fig.subplotpars.right) / 2
    legend = fig.legend(handles=handles, loc='lower center', ncol=len(handles),
                        bbox_to_anchor=(center, .02), **LEGEND_FRAME)
    legend_top = legend.get_window_extent().y1
    label_gap = 16 * fig.dpi / 72
    fig.supxlabel('Fleet travel (moves)', x=center,
                  y=(legend_top + label_gap) / fig.bbox.height)


def draw_nine_panels(points, settings, output):
    fig, axes = plt.subplots(3, 3, figsize=(15.5, 7.8), sharex='col', sharey='col')
    fig.subplots_adjust(left=.075, right=.825, bottom=.19, top=.91, wspace=.145, hspace=.10)
    algorithms = ('greedy', 'greedy_ls', 'greedy_reassign')
    completion_by_panel = []
    for row, algo in enumerate(algorithms):
        baseline = REFERENCES[algo]
        series = [(algo, 'pseudo_depot_used', DEPOT_COLORS['pseudo_depot_used']),
                  (baseline, 'home', COLORS[baseline]),
                  (algo, 'pseudo_depot', DEPOT_COLORS['pseudo_depot']),
                  (algo, 'home', COLORS[algo])]
        for col, service in enumerate(settings['services']):
            ax = axes[row, col]
            ax.tick_params(labelleft=True)
            panel = points[points.service_time.eq(service)]
            endpoints = []
            for algorithm, idle, color in series:
                for predictive in (False, True):
                    data = panel[panel.algorithm.eq(algorithm) & panel.idle.eq(idle)
                                 & panel.predictive.eq(predictive)]
                    completion = draw_line(ax, data, color, predictive, defer_completion=True,
                                           curve_zorder=1.8 if idle == 'pseudo_depot_used' else 2)
                    endpoints.append((completion, color, predictive))
            format_panel(ax)
            completion_by_panel.append((ax, endpoints))
            if row == 0:
                set_service_title(ax, service)
        axes[row, -1].legend(
            handles=[line_handle(COLORS[name], NAMES[name]) for name in (algo, baseline)],
            loc='center left', bbox_to_anchor=(1.03, .5), borderaxespad=0, **LEGEND_FRAME)

    handles = [line_handle(DEPOT_COLORS['pseudo_depot'], 'Pseudo-depot'),
               line_handle(DEPOT_COLORS['pseudo_depot_used'], 'Used only'),
               line_handle('#353535', 'Prediction off', width=1.4),
               line_handle('#353535', 'Prediction on', '--', width=1.4),
               *endpoint_handles(markersize=7),
               Line2D([], [], color='#353535', label='With prediction', marker='o',
                      linestyle='none', markersize=7)]
    add_travel_footer(fig, handles)
    fig.supylabel('Mean completion time (log scale)', x=.011)
    fig.text(.5, .968, subtitle(settings) + ' · Offline baselines use Home',
             ha='center', color='#45515e')
    fig.canvas.draw()
    for ax, endpoints in completion_by_panel:
        draw_completion_rings(ax, endpoints)
    save_figure(fig, output, '01_tradeoff_offline_baselines_slide')
    plt.close(fig)


def draw_five_algorithms(points, settings, output):
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 5.15))
    fig.subplots_adjust(left=.049, right=.985, top=.79, bottom=.255, wspace=.14)
    algorithms = ('offline_greedy', 'offline_ls', 'greedy', 'greedy_ls', 'greedy_reassign')
    source = points[points.idle.eq('home') & ~points.predictive]
    for ax, service in zip(axes, settings['services']):
        panel = source[source.service_time.eq(service)]
        set_service_title(ax, service)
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
    axes[0].set_ylabel('Mean completion time (log scale)')
    fig.suptitle('Completion time vs travel', weight='bold', fontsize=17)
    fig.text(.5, .898, subtitle(settings) + ' · Panel scales differ', ha='center', color='#45515e')
    handles = [line_handle(COLORS[algo], NAMES[algo]) for algo in algorithms] + endpoint_handles()
    add_travel_footer(fig, handles)
    save_figure(fig, output, '01_tradeoff_five_algorithms')
    plt.close(fig)


def main():
    runs, points, settings = summarize_runs(OUTPUT)
    FINAL.mkdir(parents=True, exist_ok=True)
    draw_nine_panels(points, settings, FINAL)
    draw_five_algorithms(points, settings, FINAL)
    build_reassign_evidence(FINAL)
    build_local_search_evidence(FINAL)
    points.to_csv(FINAL / 'tradeoff_values.csv', index=False)
    runs.drop(columns='p90_completion').to_csv(OUTPUT / 'matched_runs.csv', index=False)
    (OUTPUT / 'study.json').write_text(json.dumps(settings, indent=2) + '\n')


if __name__ == '__main__':
    main()

