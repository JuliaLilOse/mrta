"""Check the paper's two linear trade-off figures and their zoomed regions."""
from itertools import product

from matplotlib.figure import Figure
import pandas as pd

from scripts.figures.__main__ import main
from scripts.figures.paper_tradeoffs import draw_paper_tradeoffs


LS = ('greedy_ls', 'home', False)
PREDICTIVE = ('greedy_ls', 'home', True)
LS_CURVES = {
    'Offline LS': ('offline_ls', 'home', False),
    'LS (Home)': LS,
    'LS + prediction': PREDICTIVE,
    'Pseudo-depot': ('greedy_ls', 'pseudo_depot', False),
    'Pseudo-depot (Used Only)': ('greedy_ls', 'pseudo_depot_used', False),
}
PLANNERS = {
    'Greedy': ('greedy', 'home', False),
    'Reassign': ('greedy_reassign', 'home', False),
    'Online LS': LS,
}


def test_paper_command_redraws_only_the_three_pngs(monkeypatch, tmp_path):
    monkeypatch.setattr(Figure, 'savefig', lambda fig, path, **kw: path.touch())
    main(out=tmp_path)
    assert {path.name for path in tmp_path.iterdir()} == {
        '01_local_search_tradeoffs.png', '02_local_search_deployment.png', '03_online_planners.png',
    }


def test_paper_command_exports_pdfs_without_refresh(monkeypatch, tmp_path):
    monkeypatch.setattr(Figure, 'savefig', lambda fig, path, **kw: path.touch())
    main(out=tmp_path, pdf=True)
    assert {path.name for path in tmp_path.iterdir()} == {
        '01_local_search_tradeoffs.pdf', '02_local_search_deployment.pdf', '03_online_planners.pdf',
    }


def study_points():
    rows = []
    policies = ['home', 'pseudo_depot', 'pseudo_depot_used']
    for service, x, y in [(0, 1050, 55), (20, 1150, 130), (60, 1200, 260)]:
        online = product(['greedy', 'greedy_ls', 'greedy_reassign'], policies, [False, True])
        offline = product(['offline_ls', 'offline_greedy'], ['home'], [False, True])
        for offset, (algo, idle, pred) in enumerate([*online, *offline]):
            # Travel doubles back and the completion-time minimum is an interior point.
            for i in range(21):
                rows.append(dict(service_time=service, algorithm=algo, idle=idle, predictive=pred,
                                 lam=min(i / 20, .99), n=30, travel=x + offset - 20 * abs(i - 1),
                                 completion=y + 3 * abs(i - 2)))
    return pd.DataFrame(rows).sample(frac=1, random_state=7)


def test_paper_curves_and_minima(monkeypatch, tmp_path):
    saved = {}

    def capture(fig, path, **kwargs):
        saved[path.name] = fig

    monkeypatch.setattr(Figure, 'savefig', capture)
    points = study_points()
    draw_paper_tradeoffs(points, tmp_path)
    for stem, configs, marked in [
        ('01_local_search_tradeoffs', LS_CURVES, [LS, PREDICTIVE]),
        ('03_online_planners', PLANNERS, PLANNERS.values()),
    ]:
        fig = saved[f'{stem}.png']
        assert saved[f'{stem}.pdf'] is saved[f'{stem}.svg'] is fig
        assert fig.get_figwidth() < fig.get_figheight()
        labels = [text.get_text() for legend in fig.legends for text in legend.get_texts()]
        assert labels == list(configs)
        assert all(len(legend.get_texts()) <= 3 for legend in fig.legends)
        assert [t.get_text() for t in fig.texts if t.get_rotation() == 90] == ['Mean completion time (steps)']
        for upper, lower in zip(fig.axes, fig.axes[1:]):
            assert upper.get_position().y0 > lower.get_position().y1
        for ax, service in zip(fig.axes, (0, 20, 60), strict=True):
            assert ax.get_title().endswith(f'Service time {service}')
            panel = points[points.service_time == service].sort_values('lam', ascending=False)
            curves = {key: tuple(zip(group.travel, group.completion))
                      for key, group in panel.groupby(['algorithm', 'idle', 'predictive'])}
            inset, = ax.child_axes
            for view in (ax, inset):
                assert view.get_yscale() == 'linear'
                actual = [tuple(zip(line.get_xdata(), line.get_ydata()))
                          for line in view.lines if len(line.get_xdata()) == 21]
                assert sorted(actual) == sorted(curves[key] for key in configs.values())
            circles = [tuple(line.get_xydata()[0]) for line in inset.lines if line.get_marker() == 'o']
            minima = [min(curves[key], key=lambda xy: xy[1]) for key in marked]
            assert sorted(circles) == sorted(minima)
