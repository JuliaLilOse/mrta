"""Shared typography and export settings for the travel-budget figures."""

DPI = 170
LEFT = .078
RIGHT = .985
WIDTH = 16
HEIGHT = 8.5
TEXT_COLOR = '#45515e'


def title_block(fig, title, subtitle):
    fig.text(LEFT, .955, title, fontsize=19, fontweight='bold', va='top')
    fig.text(LEFT, .914, subtitle, fontsize=10.5, color=TEXT_COLOR, va='top')


def save_figure(fig, out, stem):
    for ext in ('png', 'svg'):
        fig.savefig(out / f'{stem}.{ext}', dpi=DPI, facecolor='white')
