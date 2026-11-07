from types import SimpleNamespace
import numpy as np
import pandas as pd
import pytest
from mrta import make_instance,run,PseudoDepot
from scripts.analysis.depot_usage import TripLog,summarize_trips,RUN_KEYS,TRIP_FIELDS


@pytest.mark.parametrize('service',[0,20,60])
@pytest.mark.parametrize('algorithm',['greedy','greedy_reassign','greedy_ls'])
def test_service_trip_logging_preserves_policy_behavior(service,algorithm):
    instance=make_instance(seed=2,n_high=5,width=20,height=12,max_cluster_size=2,cluster_radius=2,reveal_prob=1)
    options=dict(m=4,algorithm=algorithm,lam=.9,service_time=service,horizon=2000,record=True)
    expected=run(instance,idle=PseudoDepot(.5),**options)
    policy=TripLog(.5)
    actual=run(instance,idle=policy,**options)
    policy.finish([p[-1] for p in actual.trajectories],True)
    assert actual.energy==expected.energy and actual.total_wait==expected.total_wait
    assert actual.done_at==expected.done_at and actual.served_by==expected.served_by
    assert actual.trajectories==expected.trajectories
    assert all(t['moves']>=0 and t['waiting_steps']>=0 and t['duration']>=t['moves'] for t in policy.trips)
    assert all(t['outcome'] in {'called','unused'} for t in policy.trips)


def test_cutoff_counts_last_parking_move_and_marks_trip_censored():
    instance=make_instance(seed=0,n_high=5,width=20,height=12)
    policy=TripLog(1);policy.start(instance)
    goals=policy.goals([instance.depot],[[]],list(instance.high_tasks))
    assert goals[0]!=instance.depot
    final=instance.grid.next_step(instance.depot,goals[0])
    policy.finish([final],False)
    assert len(policy.trips)==1
    trip=policy.trips[0]
    assert trip['moves']==1 and trip['duration']==1
    assert trip['outcome']=='censored' and trip['extra_moves'] is None


def test_zero_trip_and_incomplete_missions_do_not_bias_service_comparisons():
    trips=pd.DataFrame(columns=RUN_KEYS+TRIP_FIELDS)
    missions=[]
    for seed in [0,1]:
        for service in [0,20]:
            missions.append(dict(seed=seed,algorithm='greedy',alpha=.5,robots=2,lam=.5,service_time=service,
                complete=not(seed==1 and service==20),served=2,total_tasks=2,energy=0,
                mean_completion=1,mission_duration=2,robots_used=1))
    tables=summarize_trips(trips,pd.DataFrame(missions))
    summary=tables['summary']
    count=summary[summary.service_time.eq(20)&summary.metric.eq('trips')].iloc[0]
    assert count.scenarios==2 and count.valid_scenarios==1 and count['mean']==0
    rate=summary[summary.metric.eq('unused_trips_pct')]
    assert rate.valid_scenarios.eq(0).all()
    pairs=tables['paired_service_summary']
    count=pairs[pairs.metric.eq('trips')].iloc[0]
    assert count.valid_pairs==1 and count['mean']==0
    single=summarize_trips(trips,pd.DataFrame(missions).query('service_time == 0'))
    assert single['paired_service_changes'].empty
