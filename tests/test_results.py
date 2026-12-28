"""Check workload ranks and paired service-time changes in the supplementary CSVs."""
import numpy as np
import pandas as pd
import pytest

from scripts.results import paired_service_comparisons, ranked_task_values, ranked_travel_values


def robot_work(*missions):
    return pd.DataFrame([
        dict(seed=seed, service_time=service, robots=len(work), algorithm='greedy',
             idle='home', lam=.5, robot=robot, solid=solid, pickups=pickups, travel=travel)
        for seed, service, work in missions
        for robot, solid, pickups, travel in work
    ])


@pytest.fixture
def ranked_work():
    # In seed 0, robots 1 and 2 tie on task count and arrive in reverse ID order.
    return robot_work(
        (0, 20, [(2, 1, 2, 90), (1, 3, 0, 10), (3, 0, 0, 0)]),
        (1, 20, [(3, 0, 0, 0), (2, 2, 0, 40), (1, 0, 4, 60)]),
    )


def test_ranked_task_counts_keep_idle_robots_ties_and_pickups(ranked_work):
    values = ranked_task_values(ranked_work.drop(columns='travel')).sort_values('rank')
    np.testing.assert_allclose(values.solid, [1.5, 1.5, 0])
    np.testing.assert_allclose(values.pickups, [2, 1, 0])
    assert values.scenarios.eq(2).all()
    assert (values.solid + values.pickups).sum() == 6


def test_aligned_travel_follows_task_identity(ranked_work):
    values = ranked_task_values(ranked_work).sort_values('rank')
    # Robot 1 wins the tie in seed 0 despite travelling less.
    np.testing.assert_allclose(values.travel, [35, 65, 0])
    assert values.travel.sum() == 100


@pytest.mark.parametrize('rank', [ranked_task_values, ranked_travel_values])
def test_participation_averages_active_robots_across_scenarios(rank):
    data = robot_work(
        (0, 20, [(1, 0, 1, 10), (2, 0, 0, 10), (3, 0, 0, 10)]),
        (1, 20, [(1, 0, 1, 10), (2, 0, 1, 10), (3, 0, 1, 10)]),
    )
    values = rank(data).sort_values('rank')
    np.testing.assert_allclose(values.used_fraction, [1, .5, .5])
    assert values.used_fraction.sum() == 2


@pytest.fixture
def service_records():
    return robot_work(
        (0, 0,  [(1, 4, 0, 1), (2, 3, 0, 1), (3, 1, 2, 8)]),
        (0, 20, [(1, 6, 0, 2), (2, 2, 0, 2), (3, 0, 2, 6)]),
        (1, 0,  [(1, 5, 1, 6), (2, 3, 0, 3), (3, 1, 0, 1)]),
        (1, 20, [(1, 1, 2, 1), (2, 1, 2, 2), (3, 4, 0, 7)]),
    ).sample(frac=1, random_state=4)


def test_service_changes_pair_by_seed_and_follow_the_two_busiest_robots(service_records):
    _, pairs, summary = paired_service_comparisons(service_records, {'services': [0, 20]})
    metrics = ['work_concentration', 'travel_concentration', 'pickup_share']
    # The busiest robots' share of travel rises from 20% to 40% in seed 0
    # and falls from 90% to 80% in seed 1.
    changes = pairs.set_index('seed').sort_index()
    assert changes.index.tolist() == [0, 1]
    assert changes.baseline_service_time.eq(0).all()
    np.testing.assert_allclose(changes[metrics], [[10, 20, 0], [-20, -10, 30]])
    assert summary.valid_pairs.eq(2).all()
    np.testing.assert_allclose(summary.set_index('metric').loc[metrics, 'mean'], [-5, 5, 15])


@pytest.mark.parametrize('mismatch', ['missing', 'different_seed'])
def test_service_comparison_rejects_unmatched_scenarios(service_records, mismatch):
    scenario = service_records.service_time.eq(20) & service_records.seed.eq(1)
    if mismatch == 'missing':
        service_records = service_records[~scenario]
    else:
        service_records.loc[scenario, 'seed'] = 2
    with pytest.raises(ValueError, match='paired service'):
        paired_service_comparisons(service_records, {'services': [0, 20]})


def test_zero_travel_only_excludes_pairs_from_travel_concentration(service_records):
    data = service_records.assign(travel=0)
    _, _, summary = paired_service_comparisons(data, {'services': [0, 20]})
    assert summary.set_index('metric').valid_pairs.to_dict() == {
        'travel_concentration': 0, 'work_concentration': 2, 'pickup_share': 2,
    }


def test_single_service_has_empty_comparisons_with_headers(service_records):
    data = service_records[service_records.service_time.eq(20)]
    _, pairs, summary = paired_service_comparisons(data, {'services': [20]})
    assert pairs.empty and 'baseline_service_time' in pairs
    assert summary.empty and 'valid_pairs' in summary
