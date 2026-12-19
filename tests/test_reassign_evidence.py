"""Check the travel split and the table published alongside the figures."""
from types import SimpleNamespace

import pandas as pd
import pytest

from mrta import Task
from scripts.figures import reassign_evidence as evidence


def test_final_returns_start_at_each_robots_own_last_completion():
    depot, a, b = (0, 0), (1, 0), (2, 0)
    high, low, other = Task(0, a, 'H'), Task(1, b, 'L'), Task(2, a, 'H')
    result = SimpleNamespace(
        served=3, known=3, fleet_travel=6, mean_completion_time=2,
        done_at={high: 1, low: 4, other: 1},
        served_by={high: 0, low: 0, other: 1}, revealed_at={low: 1},
        trajectories=[[depot, a, b, b, b, a, depot],
                      [depot, a, depot, depot, depot, depot, depot],
                      [depot] * 7],
    )
    assert evidence.mission_measures(result, depot) == dict(
        other_moves=3, final_return_moves=3, fleet_travel=6,
        mean_low_discovery=1, mean_discovery_to_completion=3,
        mean_low_completion=4, mean_task_completion=2,
    )
    result.trajectories[0][-1] = a
    with pytest.raises(ValueError, match='return to the depot'):
        evidence.mission_measures(result, depot)


def test_table_averages_missions_and_rounds_only_the_latex(monkeypatch, tmp_path):
    def records():
        for seed, discovery in enumerate([2, 3, 5]):
            for weight in evidence.WEIGHTS:
                yield dict(seed=seed, service_time=60, lam=weight,
                           other_moves=10, final_return_moves=2, fleet_travel=12,
                           mean_low_discovery=discovery, mean_discovery_to_completion=61,
                           mean_low_completion=discovery + 61, mean_task_completion=40)

    monkeypatch.setattr(evidence, 'replay_missions', records)
    evidence.build_reassign_evidence(tmp_path)
    values = pd.read_csv(tmp_path / '03_reassign_evidence.csv')
    assert values.lam.tolist() == [.80, .50, .20]
    assert values.n.tolist() == [3, 3, 3]
    assert values.mean_low_discovery.tolist() == pytest.approx([10 / 3] * 3)
    table = (tmp_path / '03_reassign_evidence.tex').read_text()
    assert r'Travel weight $\lambda$ & $0.80$ & $0.50$ & $0.20$ \\' in table
    assert r'Low-level task discovery & 3.3 & 3.3 & 3.3 \\' in table
    assert r'\label{tab:reassign-evidence}' in table
