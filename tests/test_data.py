"""Recorded metrics, fleet fairness, data validation and verified recovery."""
import numpy as np
import pandas as pd
import pytest
from mrta.problem import Grid, Instance, Task
from scripts.data.collaboration_metrics import enrich
from scripts.data.prepare import validate_records, jains_fairness


def test_sharing_percentile_and_unused_robot():
    a,b,c = [Task(i,(0,0),'L') for i in (2,3,4)]
    inst=Instance(Grid(1,1),(0,0),(Task(0,(0,0),'H',(a,b)),Task(1,(0,0),'H',(c,))))
    tasks=[dict(task=i,level='H' if i<2 else 'L',robot=r,wait=w) for i,r,w in [(0,1,0),(1,1,0),(2,1,10),(3,2,20),(4,2,30)]]
    row={}; robots=[dict(robot=i) for i in (1,2,3)]
    enrich(row,robots,tasks,inst)
    assert row['eligible_clusters']==1
    assert row['shared_cluster_rate']==1
    assert row['p90_completion']==26
    assert row['max_completion']==30
    assert robots[1]['other_discovered_tasks']==2
    assert robots[2]['low_tasks']==0
    tasks.pop()
    enrich(row,robots,tasks,inst)
    assert row['p90_completion'] is None
    assert row['shared_cluster_rate'] is None


def test_mission_energy_and_wait_have_explicit_different_denominators():
    from mrta import run
    from scripts.data.collaboration_metrics import result_metrics
    child=Task(1,(2,0),'L')
    inst=Instance(Grid(4,1),(0,0),(Task(0,(1,0),'H',(child,)),))
    result=run(inst,m=3,lam=1,service_time=5,record=True)
    metrics=result_metrics(result,inst)
    assert metrics['mission_complete']
    assert metrics['energy']==4
    assert metrics['mean_energy']==4/3
    assert metrics['max_energy']==4
    assert metrics['total_wait']==8
    assert metrics['mean_wait']==4
    assert metrics['max_completion']==7
    active=metrics['robot_work'][0]
    assert active['high_tasks']==1 and active['own_discovered_tasks']==1
    assert active['other_discovered_tasks']==0 and active['completion_time']==7
    assert metrics['robot_work'][1]['completion_time'] is None
    assert metrics['robot_work'][1]['tour_length']==0
    assert metrics['shared_cluster_rate'] is None
    incomplete=run(inst,m=3,lam=1,service_time=5,record=True,horizon=3)
    assert not result_metrics(incomplete,inst)['mission_complete']


def records():
    key = dict(seed=0, service_time=20, robots=8, algorithm='greedy', idle='home', lam=.5)
    runs = pd.DataFrame([dict(**key, known=3, n_high=1, total_wait=11, energy=4)])
    tasks = pd.DataFrame([
        dict(**key, task=0, level='H', completion=1, robot=1, cluster_id=None, discovered_by=None),
        dict(**key, task=1, level='L', completion=4, robot=2, cluster_id=0, discovered_by=1),
        dict(**key, task=2, level='L', completion=6, robot=2, cluster_id=0, discovered_by=1)])
    robots = pd.DataFrame([dict(**key, robot=i, travel=2 if i<=2 else 0,
                                solid=1 if i==1 else 0, pickups=2 if i==2 else 0) for i in range(1,9)])
    return runs, tasks, robots


def test_complete_records_include_unused_robots():
    validate_records(*records())


def test_swapping_task_owners_cannot_hide_behind_correct_fleet_totals():
    runs, tasks, robots = records()
    tasks.loc[tasks.level.eq('L'), 'robot'] = 3
    with pytest.raises(ValueError, match='Per-robot'):
        validate_records(runs, tasks, robots)


def test_missing_unused_robot_is_rejected():
    runs, tasks, robots = records()
    with pytest.raises(ValueError):
        validate_records(runs, tasks, robots.iloc[:-1])


def test_incorrect_discoverer_is_rejected_even_when_pickup_counts_match():
    runs, tasks, robots = records()
    tasks.loc[tasks.level.eq('L'), 'discovered_by'] = 3
    with pytest.raises(ValueError, match='discoverers disagree'):
        validate_records(runs, tasks, robots)


def test_wrong_completion_times_or_duplicate_tasks_are_rejected():
    runs, tasks, robots = records()
    with pytest.raises(ValueError):
        validate_records(runs, pd.concat([tasks, tasks.iloc[:1]]), robots)
    tasks.loc[0, 'completion'] += 1
    with pytest.raises(ValueError):
        validate_records(runs, tasks, robots)


def test_recovery_validates_serialized_records_and_resumes_without_replaying(tmp_path, monkeypatch):
    import importlib
    import json
    from mrta import make_instance, run
    module = importlib.import_module('scripts.data.prepare')
    key = dict(seed=0, service_time=60, robots=8, algorithm='greedy', idle='home', lam=.9)
    result = run(make_instance(seed=0, n_high=30), m=8, algorithm='greedy', idle='home',
                 lam=.9, service_time=60, horizon=10000)
    accepted = dict(**key, known=result.known, n_high=30, energy=result.energy,
                    total_wait=result.total_wait, mission_end=result.mission_end)
    monkeypatch.setattr(module, 'OUT', tmp_path)
    (tmp_path/'checkpoints').mkdir()
    path = module.recover_seed((0, [accepted], 'source-v1'))
    record = json.loads(path.read_text())['runs'][0]
    validate_records(pd.DataFrame([accepted]), pd.DataFrame(record['tasks']), pd.DataFrame(record['robots']))
    def unexpected_replay(*args, **kwargs):
        pytest.fail('A completed recovery checkpoint must not replay the mission')
    monkeypatch.setattr(module, 'run', unexpected_replay)
    module.recover_seed((0, [accepted], 'source-v1'))
    assert len(json.loads(path.read_text())['runs']) == 1
    with pytest.raises(ValueError, match='source changed'):
        module.recover_seed((0, [accepted], 'source-v2'))


@pytest.mark.parametrize('allocation, expected', [
    ([3] * 8, 1),
    ([8, 0, 0, 0, 0, 0, 0, 0], 1 / 8),
    ([4, 4, 0, 0, 0, 0, 0, 0], 1 / 4),
    ([1, 2, 3, 4, 0, 0, 0, 0], 5 / 12),
])
def test_known_fleet_allocations(allocation, expected):
    assert jains_fairness(allocation) == pytest.approx(expected)


def test_robot_identity_and_distance_units_do_not_change_fairness():
    allocation = np.array([1, 2, 3, 4, 0, 0, 0, 0])
    assert jains_fairness(allocation[::-1] * 100) == pytest.approx(jains_fairness(allocation))


@pytest.mark.parametrize('allocation', [[0] * 8, [], [1, -1], [1, np.nan], [1, np.inf]])
def test_undefined_or_invalid_allocations_are_rejected(allocation):
    with pytest.raises(ValueError):
        jains_fairness(allocation)
