"""Shared typography, panel alignment and export settings for the three main figures."""
from math import dist

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

INK = '#19232B'
AXIS = '#38444D'
FORMATS = ('png', 'svg', 'pdf')
STYLE = {
    'font.family': 'sans-serif', 'font.sans-serif': ['Arial', 'Liberation Sans', 'DejaVu Sans'],
    'font.size': 8, 'text.color': INK, 'axes.titlesize': 9, 'axes.titlepad': 4.5,
    'axes.labelsize': 8.1, 'axes.edgecolor': AXIS, 'axes.linewidth': .5,
    'xtick.color': AXIS, 'ytick.color': AXIS, 'xtick.labelsize': 7.65, 'ytick.labelsize': 7.65,
    'legend.fontsize': 6.55, 'lines.solid_capstyle': 'round', 'hatch.linewidth': .55,
    'pdf.fonttype': 42, 'svg.fonttype': 'none',
}

# IEEEtran uses 252 TeX points per column. Matplotlib uses 72 points per inch.
WIDTH = 252 * 72 / 72.27
LEFT, RIGHT, TOP, BOTTOM = 39.75, 7.5, 15, 55
PANEL_HEIGHT, PANEL_GAP = 106, 31
ROBOT_HEIGHT, TASK_HEIGHT = 44, 52


def paper_panels(services, row_labels, xlabel):
    """Stack service times vertically, keeping each pair of deployment plots together."""
    height = TOP + len(services) * PANEL_HEIGHT + (len(services) - 1) * PANEL_GAP + BOTTOM
    width = WIDTH - LEFT - RIGHT
    fig = plt.figure(figsize=(WIDTH / 72, height / 72), dpi=180)

    def add_axes(top, size):
        ax = fig.add_axes([LEFT / WIDTH, 1 - (top + size) / height, width / WIDTH, size / height])
        ax.spines[['top', 'right']].set_visible(False)
        ax.set_axisbelow(True)
        ax.tick_params(length=2, pad=2.7, width=.48)
        ax.grid(axis='y', lw=.44, color='#E3E8EB')
        return ax

    def label(x, y, text, **kwargs):
        fig.text(x / WIDTH, 1 - y / height, text, ha='center', va='center',
                 fontsize=STYLE['axes.labelsize'], **kwargs)

    panels = []
    for i, service in enumerate(services):
        top = TOP + i * (PANEL_HEIGHT + PANEL_GAP)
        if len(row_labels) == 1:
            axes = (add_axes(top, PANEL_HEIGHT),)
        else:
            bottom = top + PANEL_HEIGHT
            axes = (add_axes(top, ROBOT_HEIGHT), add_axes(bottom - TASK_HEIGHT, TASK_HEIGHT))
            label(10.8, top + ROBOT_HEIGHT / 2, row_labels[0], rotation=90, linespacing=1.07)
            label(10.8, bottom - TASK_HEIGHT / 2, row_labels[1], rotation=90, linespacing=1.07)
        axes[0].set_title(f'({chr(97 + i)}) Service time {service:g}')
        panels.append(axes)
    if len(row_labels) == 1:
        label(8.9, (TOP + height - BOTTOM) / 2, row_labels[0], rotation=90)
    label(LEFT + width / 2, height - BOTTOM + 21, xlabel)
    return fig, panels


def fit_line_dashes(line, dash=3.4, gap=2.1):
    """End the unmarked curve with a full dash at the last travel weight."""
    points = line.get_transform().transform(line.get_xydata())
    pixels = sum(dist(a, b) for a, b in zip(points, points[1:]))
    if not pixels:
        return
    length = pixels * 72 / (line.figure.dpi * line.get_linewidth())
    repeats = max(1, round((length - dash) / (dash + gap)))
    scale = length / (repeats * (dash + gap) + dash)
    line.set_dashes((dash * scale, gap * scale))


def save_paper_figure(fig, handles, out, stem, title, formats):
    height = fig.get_figheight() * 72
    # Centre each row independently so a shorter second row stays balanced.
    for row, start in enumerate(range(0, len(handles), 3)):
        items = handles[start:start + 3]
        fig.legend(handles=items, ncol=len(items), loc='center',
                   bbox_to_anchor=(.5, (19.5 - 10 * row) / height),
                   frameon=False, borderpad=0, borderaxespad=0, columnspacing=1.05,
                   handlelength=1.62, handletextpad=.48, handleheight=.69)
    for ext in formats:
        fig.savefig(out / f'{stem}.{ext}', dpi=600, facecolor='white', metadata={'Title': title})
    plt.close(fig)
