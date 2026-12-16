"""Mission metrics, record validation and recovery checkpoints."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest

from mrta import run
from mrta.problem import Grid, Instance, Task
from scripts.collect import run_scenario
from scripts.data.collaboration_metrics import enrich, result_metrics
from scripts.data.prepare import recover_seed, validate_records


def test_enrich_interpolates_p90_and_excludes_single_task_clusters_from_sharing():
    pair = (Task(2, (2, 0), 'L'), Task(3, (0, 1), 'L'))
    single = (Task(4, (0, 2), 'L'),)
    instance = Instance(Grid(3, 3), (0, 0), (
        Task(0, (1, 0), 'H', pair), Task(1, (1, 1), 'H', single),
    ))
    tasks = [
        dict(task=0, level='H', robot=1, completion_time=1),
        dict(task=1, level='H', robot=1, completion_time=2),
        dict(task=2, level='L', robot=1, completion_time=6),
        dict(task=3, level='L', robot=2, completion_time=4),
        dict(task=4, level='L', robot=2, completion_time=7),
    ]
    robots = [dict(robot=i) for i in (1, 2, 3)]
    row = {}
    enrich(row, robots, tasks, instance)
    assert row['eligible_clusters'] == row['shared_clusters'] == 1
    assert row['shared_cluster_rate'] == 1
    assert row['p90_completion'] == pytest.approx(6.6)
    assert row['max_completion'] == 7
    assert robots[1]['other_discovered_tasks'] == 2
    assert robots[2]['low_tasks'] == 0

    # Partial records must clear statistics that require the entire task set.
    enrich(row, robots, tasks[:-1], instance)
    assert not row['metrics_complete']
    assert row['p90_completion'] is None
    assert row['max_completion'] is None
    assert row['shared_cluster_rate'] is None


@pytest.fixture
def service_mission():
    child = Task(1, (2, 0), 'L')
    return Instance(Grid(4, 1), (0, 0), (Task(0, (1, 0), 'H', (child,)),))


def test_mean_tour_length_per_robot_and_mean_completion_time_per_task(service_mission):
    result = run(service_mission, m=3, lam=1, service_time=5, record=True)
    metrics = result_metrics(result, service_mission)
    assert metrics['metrics_complete'] and metrics['mission_complete']
    assert metrics['fleet_travel'] == result.fleet_travel == 4
    assert metrics['mean_tour_length'] == 4 / 3
    assert metrics['max_tour_length'] == 4
    assert metrics['total_completion_time'] == 8
    assert metrics['mean_completion_time'] == 4
    assert metrics['max_completion'] == result.makespan == 7
    assert result.mission_end == 9
    assert metrics['shared_cluster_rate'] is None

    active, idle_a, idle_b = metrics['robot_work']
    assert active['high_tasks'] == active['own_discovered_tasks'] == 1
    assert active['other_discovered_tasks'] == 0
    assert active['completion_time'] == 7
    for idle in (idle_a, idle_b):
        assert idle['completion_time'] is None
        assert idle['tour_length'] == 0


@pytest.mark.parametrize('horizon, tasks_done', [(3, False), (7, True)], ids=['servicing', 'returning'])
def test_recorded_mission_is_incomplete_until_depot_return(service_mission, horizon, tasks_done):
    result = run(service_mission, m=3, lam=1, service_time=5, record=True, horizon=horizon)
    metrics = result_metrics(result, service_mission)
    assert metrics['metrics_complete'] == tasks_done
    assert not metrics['mission_complete']


def test_handoff_rate_counts_only_low_level_tasks():
    cluster = (Task(1, (0, 1), 'L'), Task(2, (3, 1), 'L'))
    instance = Instance(Grid(4, 2), (0, 0), (Task(0, (3, 0), 'H', cluster),))
    result = run(instance, m=3, lam=.5, service_time=20)
    metrics = result_metrics(result, instance)
    work = metrics['robot_work']
    assert sum(r['low_tasks'] for r in work) == len(result.discovered_by) == 2
    assert sum(r['other_discovered_tasks'] for r in work) == result.handoffs == 1
    assert metrics['handoff_rate'] == .5


@pytest.fixture
def records():
    # In the handoff above, both robots arrive one step after discovery at 3
    # and finish 20 steps of service at 24. Robot 3 stays at the depot.
    key = dict(seed=0, service_time=20, robots=3, algorithm='greedy', idle='home', lam=.5)
    runs = pd.DataFrame([dict(**key, known=3, n_high=1, total_completion_time=51, fleet_travel=10)])
    tasks = pd.DataFrame([
        dict(task=0, level='H', completion_time=3, robot=1, cluster_id=None, discovered_by=None),
        dict(task=1, level='L', completion_time=24, robot=2, cluster_id=0, discovered_by=1),
        dict(task=2, level='L', completion_time=24, robot=1, cluster_id=0, discovered_by=1),
    ]).assign(**key)
    robots = pd.DataFrame([
        dict(robot=1, travel=8, solid=2, pickups=0),
        dict(robot=2, travel=2, solid=0, pickups=1),
        dict(robot=3, travel=0, solid=0, pickups=0),
    ]).assign(**key)
    return runs, tasks, robots


def test_complete_records_include_unused_robots(records):
    validate_records(*records)


@pytest.mark.parametrize('column, value, error', [
    ('robot', 3, 'Per-robot tasks'),
    ('discovered_by', 3, 'discoverers disagree'),
    ('cluster_id', 99, 'discoverers disagree'),
    ('completion_time', 25, 'mission totals'),
    ('task', 2, 'Duplicate task'),
])
def test_invalid_low_level_task_is_rejected(records, column, value, error):
    runs, tasks, robots = records
    tasks.loc[tasks.task.eq(1), column] = value
    with pytest.raises(ValueError, match=error):
        validate_records(runs, tasks, robots)


def test_wrong_pickup_count_is_rejected_even_when_robot_task_totals_match(records):
    runs, tasks, robots = records
    robots.loc[robots.robot.eq(2), ['solid', 'pickups']] = [1, 0]
    with pytest.raises(ValueError, match='cross-robot pickups'):
        validate_records(runs, tasks, robots)


def test_missing_unused_robot_is_rejected(records):
    runs, tasks, robots = records
    with pytest.raises(ValueError, match='mission totals'):
        validate_records(runs, tasks, robots[robots.robot.ne(3)])


def test_recovery_resumes_only_missing_runs_and_rejects_changed_sources(tmp_path, monkeypatch):
    settings = SimpleNamespace(width=12, height=8, reveal_prob=1, max_cluster_size=2,
                               cluster_radius=2, robots=[3], service_time=[20], lam=[0, .9], horizon=600)
    collected = run_scenario((0, 3), settings, [('greedy', 'home', None)])
    runs = [row for row, _, _ in collected]

    def recover(rows, source='source-v1'):
        return recover_seed((0, rows, source, tmp_path, {}, settings.horizon))

    recover(runs[:1])
    replay = Mock(wraps=run)
    monkeypatch.setattr('scripts.data.prepare.run', replay)
    path = recover(runs)
    replay.assert_called_once()
    assert replay.call_args.kwargs['lam'] == .9

    saved = json.loads(path.read_text())['runs']
    tasks = pd.DataFrame(task for record in saved for task in record['tasks'])
    robots = pd.DataFrame(robot for record in saved for robot in record['robots'])
    validate_records(pd.DataFrame(runs), tasks, robots)

    replay.reset_mock()
    recover(runs)
    assert json.loads(path.read_text())['runs'] == saved
    with pytest.raises(ValueError, match='source changed'):
        recover(runs, source='source-v2')
    replay.assert_not_called()
