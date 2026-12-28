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
    'font.size': 8, 'text.color': INK, 'axes.titlesize': 8.6, 'axes.titlepad': 6.5,
    'axes.labelsize': 8, 'axes.edgecolor': AXIS, 'axes.linewidth': .5,
    'xtick.color': AXIS, 'ytick.color': AXIS, 'xtick.labelsize': 7.4, 'ytick.labelsize': 7.4,
    'legend.fontsize': 7.25, 'lines.solid_capstyle': 'round', 'hatch.linewidth': .55,
    'pdf.fonttype': 42, 'svg.fonttype': 'none',
}

# Dimensions in points at two-column width. The two-row chart gets extra height.
WIDTH = 7.16 * 72
LEFT, RIGHT, TOP, BOTTOM = 40, 8, 22, 50
COLUMN_GAP, ROW_GAP = 29, 16


def paper_panels(services, row_labels, xlabel):
    rows, columns = len(row_labels), len(services)
    height = 233.28 if rows == 1 else 268
    panel_width = (WIDTH - LEFT - RIGHT - (columns - 1) * COLUMN_GAP) / columns
    panel_height = (height - TOP - BOTTOM - (rows - 1) * ROW_GAP) / rows
    fig, axes = plt.subplots(rows, columns, figsize=(WIDTH / 72, height / 72), dpi=160,
                             squeeze=False, sharex='col', sharey='row' if rows > 1 else False)
    fig.subplots_adjust(left=LEFT / WIDTH, right=1 - RIGHT / WIDTH, top=1 - TOP / height,
                        bottom=BOTTOM / height, wspace=COLUMN_GAP / panel_width,
                        hspace=ROW_GAP / panel_height)
    for ax in axes.flat:
        ax.spines[['top', 'right']].set_visible(False)
        ax.set_axisbelow(True)
        ax.tick_params(length=2, pad=2.5, width=.48)
        ax.grid(axis='y', lw=.42, color='#E3E8EB')
    for col, service in enumerate(services):
        axes[0, col].set_title(f'({chr(97 + col)}) Service time {service:g}')
    for ax, label in zip(axes[:, 0], row_labels):
        bounds = ax.get_position()
        fig.text(8.5 / WIDTH, (bounds.y0 + bounds.y1) / 2, label, rotation=90,
                 ha='center', va='center', fontsize=STYLE['axes.labelsize'])
    fig.text((WIDTH + LEFT - RIGHT) / (2 * WIDTH), 29 / height, xlabel,
             ha='center', va='center', fontsize=STYLE['axes.labelsize'])
    return fig, axes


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
    fig.legend(handles=handles, ncol=len(handles), loc='center', bbox_to_anchor=(.5, 10 / height),
               frameon=False, borderpad=0, borderaxespad=0, columnspacing=1.9,
               handlelength=2, handletextpad=.55, handleheight=.78)
    for ext in formats:
        fig.savefig(out / f'{stem}.{ext}', dpi=600, facecolor='white', metadata={'Title': title})
    plt.close(fig)
