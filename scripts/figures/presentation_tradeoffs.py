"""Build the main trade-off and mission collaboration figures."""
import json
from math import dist

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import patheffects
from matplotlib.lines import Line2D
from matplotlib.ticker import LogLocator, NullFormatter, StrMethodFormatter

from scripts.data.study_config import ALGORITHM_COLORS, ALGORITHM_NAMES, ROOT
from scripts.figures.algorithm_tradeoffs import (
    DEPOT_COLORS, OUTPUT, PAIRED_LINES, REFERENCES, planner_handles, tradeoff_color, tradeoff_subtitle,
)
from scripts.figures.budget_style import save_figure
from scripts.figures.budget_tradeoff import summarize_runs
from scripts.figures.local_search_evidence import build_local_search_evidence
from scripts.figures.mission_collaboration import build_mission_collaboration
from scripts.figures.reassign_evidence import build_reassign_evidence

FINAL = ROOT / 'results/final'
NAMES = {**ALGORITHM_NAMES, 'greedy_ls': 'Local Search'}
SIX_CONFIGURATIONS = (
    ('greedy_ls', False), ('greedy_ls', True), ('offline_ls', False),
    ('greedy', True), ('greedy_reassign', False), ('greedy_reassign', True),
)
LEGEND_FRAME = dict(frameon=True, fancybox=False, framealpha=1, edgecolor='#555555',
                    facecolor='white', handlelength=2.4, borderpad=.7)


def line_handle(color, label, style='-', width=2):
    return Line2D([], [], color=color, label=label, linestyle=style, lw=width)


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
            linestyle='--' if predictive else '-', zorder=2)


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
    for row, algo in enumerate(algorithms):
        baseline = REFERENCES[algo]
        series = [(baseline, 'home'), (algo, 'pseudo_depot'), (algo, 'home')]
        for col, service in enumerate(settings['services']):
            ax = axes[row, col]
            ax.tick_params(labelleft=True)
            panel = points[points.service_time.eq(service)]
            for algorithm, idle in series:
                for predictive in (False, True):
                    color = tradeoff_color(algorithm, idle, predictive)
                    data = panel[panel.algorithm.eq(algorithm) & panel.idle.eq(idle)
                                 & panel.predictive.eq(predictive)]
                    draw_line(ax, data, color, predictive)
            format_panel(ax)
            if row == 0:
                set_service_title(ax, service)
        axes[row, -1].legend(
            [planner_handles(algo), planner_handles(baseline)], [NAMES[algo], NAMES[baseline]],
            handler_map=PAIRED_LINES, loc='center left', bbox_to_anchor=(1.03, .5),
            borderaxespad=0, **dict(LEGEND_FRAME, handlelength=3.6))

    handles = [line_handle(DEPOT_COLORS['pseudo_depot'], 'Pseudo-depot'),
               line_handle('#353535', 'Prediction off', width=1.4),
               line_handle('#353535', 'Prediction on', '--', width=1.4)]
    add_travel_footer(fig, handles)
    fig.supylabel('Mean completion time (log scale)', x=.011)
    fig.text(.5, .968, tradeoff_subtitle(settings, 'Mean ± 1 SD', 'Offline baselines use Home'),
             ha='center', color='#45515e')
    fit_prediction_dashes(fig)
    save_figure(fig, output, '01_tradeoff_offline_baselines_slide')
    plt.close(fig)


def tradeoff_row(settings, detail):
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 5.15))
    fig.subplots_adjust(left=.049, right=.985, top=.79, bottom=.255, wspace=.14)
    axes[0].set_ylabel('Mean completion time (log scale)')
    fig.suptitle('Completion time vs travel', weight='bold', fontsize=17)
    fig.text(.5, .898, tradeoff_subtitle(settings, detail, 'Panel scales differ'),
             ha='center', color='#45515e')
    return fig, axes


def draw_five_algorithms(points, settings, output):
    fig, axes = tradeoff_row(settings, 'Mean ± 1 SD')
    algorithms = ('offline_greedy', 'offline_ls', 'greedy', 'greedy_ls', 'greedy_reassign')
    source = points[points.idle.eq('home') & ~points.predictive]
    for ax, service in zip(axes, settings['services']):
        panel = source[source.service_time.eq(service)]
        set_service_title(ax, service)
        inset = ax.inset_axes([.57, .55, .40, .41])
        inset.set_title('Low completion times', fontsize=8, pad=2)
        inset.tick_params(labelsize=7)
        inset.grid(alpha=.2)
        for algo in algorithms:
            data = panel[panel.algorithm.eq(algo)]
            draw_line(ax, data, ALGORITHM_COLORS[algo])
            draw_line(inset, data, ALGORITHM_COLORS[algo], inset=True)
        format_panel(ax)
        y0 = panel.completion.min()
        low = panel[panel.completion.le(y0 * 1.25)]
        x0, x1 = low.travel.min(), low.travel.max()
        pad = max(10, .04 * (x1 - x0))
        inset.set(xlim=(x0 - pad, x1 + pad), ylim=(y0 * .96, y0 * 1.25))
        ax.indicate_inset_zoom(inset, edgecolor='#626262', alpha=.5)
    handles = [line_handle(ALGORITHM_COLORS[algo], NAMES[algo]) for algo in algorithms]
    add_travel_footer(fig, handles)
    save_figure(fig, output, '01_tradeoff_five_algorithms')
    plt.close(fig)


def fit_prediction_dashes(fig):
    fig.canvas.draw()
    for ax in fig.axes:
        for line in ax.lines:
            if line.is_dashed():
                fit_line_dashes(line)


def fit_line_dashes(line):
    """End the unmarked curve with a full dash at the last travel weight."""
    points = line.get_transform().transform(line.get_xydata())
    pixels = sum(dist(a, b) for a, b in zip(points, points[1:]))
    if not pixels:
        return
    length = pixels * 72 / (line.figure.dpi * line.get_linewidth())
    dash, gap = 3.4, 2.1
    repeats = max(1, round((length - dash) / (dash + gap)))
    scale = length / (repeats * (dash + gap) + dash)
    line.set_dashes((dash * scale, gap * scale))


def draw_six_configurations(points, settings, output):
    fig, axes = tradeoff_row(settings, 'Home policy')
    home = points[points.idle.eq('home')]
    for ax, service in zip(axes, settings['services']):
        panel = home[home.service_time.eq(service)]
        set_service_title(ax, service)
        for algo, predictive in SIX_CONFIGURATIONS:
            curve = panel[panel.algorithm.eq(algo) & panel.predictive.eq(predictive)].sort_values('lam')
            label = NAMES[algo] + (' + prediction' if predictive else '')
            line, = ax.plot(curve.travel, curve.completion, label=label, lw=2,
                            color=tradeoff_color(algo, 'home', predictive),
                            linestyle='--' if predictive else '-', zorder=3 if predictive else 2)
            if predictive:
                line.set_path_effects([patheffects.withStroke(linewidth=3.4, foreground='white')])
        format_panel(ax)
    fit_prediction_dashes(fig)
    add_travel_footer(fig, axes[0].lines)
    save_figure(fig, output, '01_tradeoff_six_configurations')
    plt.close(fig)


def main():
    runs, points, settings = summarize_runs(OUTPUT)
    FINAL.mkdir(parents=True, exist_ok=True)
    draw_nine_panels(points, settings, FINAL)
    draw_five_algorithms(points, settings, FINAL)
    draw_six_configurations(points, settings, FINAL)
    build_mission_collaboration(FINAL)
    build_reassign_evidence(FINAL)
    build_local_search_evidence(FINAL)
    points.to_csv(FINAL / 'tradeoff_values.csv', index=False)
    runs.drop(columns='p90_completion').to_csv(OUTPUT / 'matched_runs.csv', index=False)
    (OUTPUT / 'study.json').write_text(json.dumps(settings, indent=2) + '\n')


if __name__ == '__main__':
    main()
