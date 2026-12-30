"""Check the task distribution in the Local Search deployment figure."""
from itertools import product
from types import SimpleNamespace

from matplotlib.figure import Figure
import numpy as np
import pandas as pd

from mrta import LAMBDAS, Task
from scripts.figures import local_search_evidence as evidence


def test_workload_shares_break_ties_by_id_and_credit_pickups_to_finisher():
    a, b, c = [Task(i, (i, 0), 'H') for i in range(3)]
    pickup, own = Task(3, (2, 1), 'L'), Task(4, (0, 1), 'L')
    result = SimpleNamespace(
        tour_lengths=[8, 4, 6, 0], served=5,
        served_by={a: 2, b: 0, c: 1, pickup: 0, own: 2},
        discovered_by={pickup: 1, own: 2},
    )
    # Robot 0 precedes robot 2 in the tie. Its pickup accounts for 1 of 5 tasks.
    np.testing.assert_allclose(evidence.workload_shares(result), [(40, 20), (40, 0), (20, 0), (0, 0)])


def test_deployment_figure_uses_same_missions_as_tables(monkeypatch, tmp_path):
    rows = []
    for service, lam, prediction, seed in product(evidence.SERVICES, LAMBDAS, (False, True), range(2)):
        work = [(80, 20), (20, 0)] if seed == 0 else [(60, 10), (40, 0)]
        rows.append(dict(seed=seed, service_time=service, lam=lam, prediction=prediction,
                         initially_assigned=2 if prediction else 1, robots_serving=2,
                         workload=work + [(0, 0)] * 6, pickup_pct=25, shared_pct=30,
                         mean_task_completion=80, fleet_travel=900))
    monkeypatch.setattr(evidence, 'replay', lambda: pd.DataFrame(rows))
    saved = {}
    monkeypatch.setattr(Figure, 'savefig', lambda fig, path, **kw: saved.update({path.name: fig}))
    evidence.build_local_search_evidence(tmp_path)

    assert set(saved) == {f'02_local_search_deployment.{ext}' for ext in ('png', 'svg', 'pdf')}
    fig = saved['02_local_search_deployment.pdf']
    assert len(fig.axes) == 6
    ylabels = [text.get_text().replace('\n', ' ') for text in fig.texts if text.get_rotation() == 90]
    assert ylabels == ['Mean robots used', 'Task share per robot'] * 3
    assert [len(legend.get_texts()) for legend in fig.legends] == [3, 2]
    for service, robots, tasks in zip(evidence.SERVICES, fig.axes[::2], fig.axes[1::2], strict=True):
        assert robots.get_title().endswith(f'Service time {service}')
        assert robots.get_position().y0 > tasks.get_position().y1
        assert robots.get_xlim() == tasks.get_xlim()
        assert [line.get_ydata()[0] for line in robots.lines] == [1, 2] * len(LAMBDAS)
        assert [p.get_height() for p in robots.patches[::2]] == [2, 2] * len(LAMBDAS)
        assert [p.get_height() for p in tasks.patches if p.get_hatch()] == [15, 15] * len(LAMBDAS)
        assert [line.get_ydata()[0] for line in tasks.lines] == [70, 70] * len(LAMBDAS)
    table = pd.read_csv(tmp_path / 'collaboration_evidence.csv')
    assert 'workload' not in table
    assert table.pickup_pct.tolist() == [25, 25]
    assert {path.name for path in tmp_path.iterdir()} == {
        'collaboration_evidence.csv', 'deployment_values.csv',
    }
