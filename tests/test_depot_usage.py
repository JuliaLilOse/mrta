"""Pseudo-depot trip logging and matched service-time comparisons."""
from statistics import mean
from types import SimpleNamespace

import pandas as pd
import pytest

from mrta import Grid, Instance, PseudoDepot, Task, make_instance, run
from scripts.analysis.depot_usage import RUN_KEYS, TRIP_FIELDS, TripLog, run_seed, summarize_trips

SCENARIO = dict(width=20, height=12, reveal_prob=1, max_cluster_size=2, cluster_radius=2)


def test_depot_usage_exports_completion_time_and_fleet_travel():
    args = SimpleNamespace(**SCENARIO, high=5, service_time=[20], robots=[4], algorithm=['greedy'],
                           alpha=[.5], lam=[.9], horizon=2000)
    _, missions = run_seed(2, args)
    mission, = missions
    instance = make_instance(seed=2, n_high=5, **SCENARIO)
    expected = run(instance, m=4, algorithm='greedy', idle=PseudoDepot(.5),
                   lam=.9, service_time=20, horizon=2000)
    assert mission['fleet_travel'] == sum(expected.tour_lengths)
    assert mission['mean_completion_time'] == mean(expected.done_at.values())
    assert mission['mission_duration'] == expected.mission_end


def logged_run(instance, **options):
    policy = TripLog(.5)
    result = run(instance, idle=policy, record=True, **options)
    final = [path[-1] for path in result.trajectories]
    complete = result.served == len(instance.all_tasks) and all(p == instance.depot for p in final)
    policy.finish(final, complete)
    return result, policy.trips


@pytest.mark.parametrize('service', [0, 20, 60])
@pytest.mark.parametrize('algorithm', ['greedy', 'greedy_reassign', 'greedy_ls'])
def test_logging_preserves_pseudo_depot_behavior(service, algorithm):
    instance = make_instance(seed=2, n_high=5, **SCENARIO)
    options = dict(m=4, algorithm=algorithm, lam=.9, service_time=service, horizon=2000)
    expected = run(instance, idle=PseudoDepot(.5), record=True, **options)
    actual, trips = logged_run(instance, **options)

    assert actual.fleet_travel == expected.fleet_travel
    assert actual.total_completion_time == expected.total_completion_time
    assert actual.done_at == expected.done_at
    assert actual.served_by == expected.served_by
    assert actual.trajectories == expected.trajectories
    assert trips
    for trip in trips:
        assert trip['outcome'] in {'called', 'unused'}
        assert trip['moves'] >= 0 and trip['waiting_steps'] >= 0
        assert trip['duration'] == trip['moves'] + trip['waiting_steps']


def parking_trip(*, reveal=False, horizon=30):
    # The helper reaches cell 3 at step 3. The first robot reaches cell 6 at step 6.
    cluster = (Task(1, (4, 0), 'L'),) if reveal else ()
    instance = Instance(Grid(7, 1), (0, 0), (Task(0, (6, 0), 'H', cluster),))
    _, trips = logged_run(instance, m=2, lam=0, horizon=horizon)
    trip, = trips
    return trip


@pytest.mark.parametrize('reveal, outcome, head_start, extra_moves', [
    (True, 'called', 3, None),
    (False, 'unused', None, 6),
])
def test_parking_ends_with_a_task_or_an_unused_round_trip(reveal, outcome, head_start, extra_moves):
    trip = parking_trip(reveal=reveal)
    assert trip['outcome'] == outcome
    assert trip['reached']
    assert trip['moves'] == trip['waiting_steps'] == 3
    assert trip['duration'] == 6
    assert trip['head_start'] == head_start
    assert trip['extra_moves'] == extra_moves


@pytest.mark.parametrize('horizon, moves, waiting, reached', [
    (1, 1, 0, False),
    (4, 3, 1, True),
], ids=['moving', 'waiting'])
def test_cutoff_records_the_last_step_and_censors_the_trip(horizon, moves, waiting, reached):
    trip = parking_trip(horizon=horizon)
    assert trip['outcome'] == 'censored'
    assert trip['moves'] == moves and trip['waiting_steps'] == waiting
    assert trip['duration'] == horizon
    assert trip['reached'] == reached
    assert trip['head_start'] is None and trip['extra_moves'] is None


@pytest.fixture
def no_parking():
    # A single robot serves the only cluster. Cut off one run during service.
    settings = SimpleNamespace(width=3, height=1, high=1, max_cluster_size=1, cluster_radius=2,
                               reveal_prob=1, robots=[1], algorithm=['greedy'], alpha=[.5], lam=[.5],
                               service_time=[0, 20], horizon=100)
    trips, missions = run_seed(0, settings)
    settings.horizon = 20
    other_trips, other_missions = run_seed(1, settings)
    assert not trips and not other_trips
    return pd.DataFrame(columns=RUN_KEYS + TRIP_FIELDS), pd.DataFrame(missions + other_missions)


def test_zero_trips_count_but_unused_trip_rates_are_undefined(no_parking):
    trips, missions = no_parking
    tables = summarize_trips(trips, missions[missions.service_time.eq(0)])
    summary = tables['summary'].set_index('metric')
    assert summary.loc['trips', 'valid_scenarios'] == 2
    assert summary.loc['trips', 'mean'] == 0
    assert summary.loc['unused_trips_pct', 'valid_scenarios'] == 0
    assert pd.isna(summary.loc['unused_trips_pct', 'mean'])
    assert summary.loc['unused_extra_moves_pct_fleet_travel', 'mean'] == 0
    assert tables['paired_service_changes'].empty
    assert tables['paired_service_summary'].empty


def test_zero_fleet_travel_has_no_defined_extra_move_percentage():
    trips = pd.DataFrame(columns=RUN_KEYS + TRIP_FIELDS)
    # The only task is at the depot.
    missions = pd.DataFrame([
        dict(seed=0, algorithm='greedy', alpha=.5, robots=1, lam=.5, service_time=service,
             complete=True, served=1, total_tasks=1, fleet_travel=0, mean_completion_time=0,
             mission_duration=0, robots_used=1)
        for service in (0, 20)
    ])
    summary = summarize_trips(trips, missions)['summary']
    rate = summary[summary.metric.eq('unused_extra_moves_pct_fleet_travel')]
    assert set(rate.service_time) == {0, 20}
    assert rate.valid_scenarios.eq(0).all() and rate['mean'].isna().all()


def test_incomplete_missions_are_excluded_from_service_comparisons(no_parking):
    tables = summarize_trips(*no_parking)
    summary = tables['summary'].set_index(['service_time', 'metric'])
    count = summary.loc[(20, 'trips')]
    assert count.scenarios == 2 and count.valid_scenarios == 1 and count['mean'] == 0
    assert summary.loc[(20, 'unused_trips_pct'), 'valid_scenarios'] == 0
    changes = tables['paired_service_changes'].set_index('seed')
    assert changes.loc[0, 'trips'] == 0
    assert changes.loc[0, 'mission_duration'] == 20
    assert pd.isna(changes.loc[1, 'trips'])
    pairs = tables['paired_service_summary'].set_index('metric')
    assert pairs.loc['trips', 'valid_pairs'] == 1
    assert pairs.loc['trips', 'mean'] == 0


def test_service_comparisons_reject_different_seeds_even_when_counts_match(no_parking):
    trips, missions = no_parking
    missions.loc[missions.service_time.eq(20) & missions.seed.eq(1), 'seed'] = 2
    with pytest.raises(ValueError, match='matching scenario seeds'):
        summarize_trips(trips, missions)
