"""Single-column trade-off figures with zoomed minima for each service time."""
from dataclasses import dataclass

import matplotlib
from matplotlib import patheffects
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

from scripts.data.study_config import ALGORITHM_COLORS, ALGORITHM_NAMES, PREDICTION_COLORS
from scripts.figures.paper_style import (
    AXIS, FORMATS, STYLE, fit_line_dashes, paper_panels, save_paper_figure,
)


@dataclass(frozen=True)
class Curve:
    label: str
    algorithm: str
    color: str
    width: float
    zoom_width: float
    idle: str = 'home'
    predictive: bool = False
    dashes: tuple[float, float] | None = None
    mark_minimum: bool = True

    def style(self):
        return dict(color=self.color, label=self.label, ls=(0, self.dashes) if self.dashes else '-',
                    dash_capstyle='round' if self.idle == 'pseudo_depot_used' else 'butt')


LS_CURVES = (
    Curve('Offline LS', 'offline_ls', ALGORITHM_COLORS['offline_ls'], 1.35, 1.12, mark_minimum=False),
    Curve('LS (Home)', 'greedy_ls', ALGORITHM_COLORS['greedy_ls'], 1.50, 1.36),
    Curve('LS + prediction', 'greedy_ls', PREDICTION_COLORS['greedy_ls'], 1.38, 1.18,
          predictive=True, dashes=(3.4, 1.95)),
    Curve('Pseudo-depot', 'greedy_ls', '#8646a5', 1.29, 1.10, idle='pseudo_depot', mark_minimum=False),
    Curve('Pseudo-depot (Used Only)', 'greedy_ls', '#00796F', 1.32, 1.15,
          idle='pseudo_depot_used', dashes=(.73, 1.92), mark_minimum=False),
)
PLANNERS = (
    Curve(ALGORITHM_NAMES['greedy'], 'greedy', ALGORITHM_COLORS['greedy'], 1.35, 1.15),
    Curve('Reassign', 'greedy_reassign', ALGORITHM_COLORS['greedy_reassign'], 1.42, 1.22),
    Curve('Online LS', 'greedy_ls', ALGORITHM_COLORS['greedy_ls'], 1.40, 1.15),
)

# Limits and tick locations for the full panel and the low-completion-time region.
TIME_TICKS = {0: range(0, 351, 50), 20: range(0, 1001, 200), 60: range(0, 2501, 500)}
LS_TRAVEL = ((530, 1460), (600, 800, 1000, 1200, 1400))
PLANNER_TRAVEL = {
    0: ((530, 1240), (600, 800, 1000, 1200)),
    20: ((530, 1550), (600, 900, 1200, 1500)),
    60: ((540, 1910), (600, 1000, 1400, 1800)),
}
LS_ZOOM = {
    0: ((900, 1150), (53.25, 62.5), (950, 1100), (55, 58, 61)),
    20: ((955, 1275), (125, 146), (1000, 1200), (130, 135, 140)),
    60: ((1040, 1305), (255, 284), (1100, 1250), (260, 270, 280)),
}
PLANNER_ZOOM = {
    0: ((860, 1200), (52, 67), (950, 1100), (55, 60, 65)),
    20: ((940, 1520), (123, 160), (1050, 1400), (130, 140, 150)),
    60: ((960, 1860), (248, 315), (1100, 1650), (260, 280, 300)),
}


def add_zoom(ax, limits, position):
    x, y, xticks, yticks = limits
    zoom = ax.inset_axes(position, zorder=20)
    zoom.set(xticks=xticks, yticks=yticks, xlim=x, ylim=y)
    zoom.tick_params(labelsize=7.2, length=1.75, pad=2.1, width=.46, colors=AXIS)
    zoom.set_axisbelow(True)
    zoom.grid(axis='y', color='#e1e5e9', lw=.34)
    for tick in zoom.get_xticklabels() + zoom.get_yticklabels():
        tick.set_bbox(dict(fc='white', ec='none', pad=.5))
    for edge in zoom.spines.values():
        edge.set(linewidth=.55, color='#566069', zorder=11)
    ax.add_patch(Rectangle((x[0], y[0]), x[1] - x[0], y[1] - y[0],
                           edgecolor='#7e8992', facecolor='none', lw=.55, zorder=9))
    left, bottom, width, _ = position
    for corner, target in zip(x, (left, left + width)):
        x1, y1 = ax.transData.inverted().transform(ax.transAxes.transform((target, bottom)))
        ax.plot([corner, x1], [y[1], y1], color='#96a0a7', lw=.5, zorder=1.05,
                solid_capstyle='butt')
    return zoom


def draw_panel(ax, panel, service, *, local_search):
    xlim, xticks = LS_TRAVEL if local_search else PLANNER_TRAVEL[service]
    yticks = TIME_TICKS[service]
    ax.set(xticks=xticks, yticks=yticks, xlim=xlim, ylim=(0, yticks[-1]))
    if local_search:
        zoom = add_zoom(ax, LS_ZOOM[service], (.466, .540, .512, .435))
        # Keep the dashed and dotted lines visible where the policies overlap.
        curves = [LS_CURVES[i] for i in (0, 3, 1, 4, 2)]
    else:
        zoom = add_zoom(ax, PLANNER_ZOOM[service], (.414, .512, .562, .462))
        curves = PLANNERS

    dashed = []
    for order, curve in enumerate(curves):
        # Travel can reverse direction as lambda decreases, particularly for Reassign.
        data = panel[(panel.algorithm == curve.algorithm) & (panel.idle == curve.idle)
                     & (panel.predictive == curve.predictive)].sort_values('lam', ascending=False)
        if data.empty:
            raise ValueError(f'Missing {curve.label} data for service time {service}')
        for view, width in [(ax, curve.width), (zoom, curve.zoom_width)]:
            line, = view.plot(data.travel, data.completion, lw=width, zorder=3 + order, **curve.style())
            if curve.predictive:
                line.set_path_effects([patheffects.withStroke(linewidth=width + .45, foreground='white')])
            if curve.dashes:
                dashed.append((line, curve.dashes))
        if curve.mark_minimum:
            best = data.loc[data.completion.idxmin()]
            zoom.plot(best.travel, best.completion, marker='o', ms=3.9 if local_search else 3.3,
                      mfc=curve.color, mec='white', mew=.74 if local_search else .5, ls='none', zorder=9)
    return dashed


def draw_tradeoff_figure(points, out, stem, formats, *, local_search):
    fig, panels = paper_panels(TIME_TICKS, ['Mean completion time (steps)'], 'Mean fleet travel (moves)')
    dashed = []
    for service, (ax,) in zip(TIME_TICKS, panels):
        panel = points[points.service_time == service]
        dashed.extend(draw_panel(ax, panel, service, local_search=local_search))

    curves = LS_CURVES if local_search else PLANNERS
    handles = [Line2D([], [], lw=1.16, **curve.style()) for curve in curves]
    fig.canvas.draw()
    for line, pattern in dashed:
        fit_line_dashes(line, *pattern)
    title = 'Improving Local Search' if local_search else 'Comparison of online planning algorithms'
    save_paper_figure(fig, handles, out, stem, title, formats)


@matplotlib.rc_context(STYLE)
def draw_paper_tradeoffs(points, out, formats=FORMATS):
    out.mkdir(parents=True, exist_ok=True)
    draw_tradeoff_figure(points, out, '01_local_search_tradeoffs', formats, local_search=True)
    draw_tradeoff_figure(points, out, '03_online_planners', formats, local_search=False)
