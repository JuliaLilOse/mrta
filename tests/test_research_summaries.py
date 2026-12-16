"""Research summaries, paired comparisons and CSV coverage."""
import json
from itertools import product

import numpy as np
import pandas as pd
import pytest

from scripts.analysis import research_summary
from scripts.analysis.research_summary import analysis_runs, build_summaries


def run_row(seed, *, algorithm='greedy', idle='home', service_time=0, **metrics):
    return dict(seed=seed, robots=3, algorithm=algorithm, idle=idle, lam=.5,
                service_time=service_time, **metrics)


@pytest.fixture
def service_runs():
    rows = []
    for seed, service in product((0, 1), (0, 20, 60)):
        mean = 10 + seed + service
        travel = 40 + 2 * seed
        rows.append(run_row(
            seed, service_time=service, mean_completion_time=mean, p90_completion=mean + 3,
            max_completion=mean + 5, mission_end=mean + 8, fleet_travel=travel,
            objective=.5 * (10 * mean + travel), shared_cluster_rate=.25 + service / 100,
        ))
    return pd.DataFrame(rows)


def test_service_changes_use_native_units_and_sharing_percentage_points(service_runs):
    tables = build_summaries(service_runs)
    assert tables['algorithm_comparisons'].empty
    effects = tables['service_effects']
    assert set(effects.service_time) == {20, 60}
    assert effects.baseline_service_time.eq(0).all()
    assert effects.n.eq(2).all()
    for service, group in effects.groupby('service_time'):
        # With ten tasks and λ = .5, fixed travel gives five times the change in mean time.
        expected = group.metric.map({'fleet_travel': 0, 'objective': 5 * service}).fillna(service)
        for column in ('mean', 'ci_low', 'ci_high'):
            np.testing.assert_allclose(group[column], expected)

    pairs = tables['paired_changes']
    assert set(pairs.comparison) == {'vs_baseline_service'}
    sharing = pairs[pairs.metric.eq('shared_cluster_rate')]
    assert sharing.units.eq('percentage points').all()
    assert pairs.loc[pairs.metric.ne('shared_cluster_rate'), 'units'].eq('native units').all()
    np.testing.assert_allclose(sharing.baseline_value, 25)
    np.testing.assert_allclose(sharing.change, sharing.target_value - sharing.baseline_value)


def test_one_setting_has_empty_comparisons_with_headers(service_runs):
    tables = build_summaries(service_runs[service_runs.service_time.eq(20)])
    assert tables['paired_changes'].empty and 'change' in tables['paired_changes']
    assert tables['service_effects'].empty and 'baseline_service_time' in tables['service_effects']


def test_saved_metrics_take_precedence_and_only_missing_values_are_reconstructed():
    saved = dict(p90_completion=9, max_completion=10, shared_cluster_rate=.5)
    runs = pd.DataFrame([run_row(0, **saved), run_row(1, **saved)])
    tasks = pd.DataFrame([
        run_row(0, task=0, level='H', cluster_id=None, robot=1, completion_time=12),
    ])
    pd.testing.assert_frame_equal(analysis_runs(runs, tasks), runs)

    runs.loc[0, 'max_completion'] = np.nan
    data = analysis_runs(runs, tasks).set_index('seed')
    assert data.loc[0, list(saved)].to_dict() == dict(saved, max_completion=12)
    assert data.loc[1, list(saved)].to_dict() == saved


def test_task_metrics_require_matching_records_and_exclude_single_task_clusters():
    tasks = pd.DataFrame([
        run_row(0, task=0, level='H', cluster_id=None, robot=1, completion_time=1),
        run_row(0, task=1, level='L', cluster_id=0, robot=1, completion_time=2),
        run_row(0, task=2, level='L', cluster_id=0, robot=2, completion_time=3),
        run_row(0, task=3, level='H', cluster_id=None, robot=2, completion_time=4),
        run_row(0, task=4, level='L', cluster_id=3, robot=2, completion_time=10),
    ])
    runs = pd.DataFrame([run_row(0), run_row(0, algorithm='greedy_ls')])
    data = analysis_runs(runs, tasks)
    greedy = data.set_index('algorithm').loc['greedy']
    assert greedy.shared_cluster_rate == 1
    assert greedy.max_completion == 10
    assert greedy.p90_completion == pytest.approx(7.6)

    summary = build_summaries(data)['summary_by_setting']
    missing = summary[summary.algorithm.eq('greedy_ls')].set_index('metric')
    metrics = missing.loc[['shared_cluster_rate', 'max_completion', 'p90_completion']]
    assert metrics.scenarios.eq(1).all() and metrics.n.eq(0).all()
    assert metrics['mean'].isna().all()


@pytest.fixture
def algorithm_runs():
    rows = []
    # Faster with less travel, faster with more travel, tie, slower with less travel.
    for seed, (baseline, completion, travel) in enumerate([
        (10, 8, 8), (20, 16, 24), (30, 30, 30), (40, 48, 32),
    ]):
        rows.append(run_row(seed, mean_completion_time=baseline, fleet_travel=baseline,
                            mission_end=2 * baseline))
        rows.append(run_row(seed, algorithm='greedy_ls', mean_completion_time=completion,
                            fleet_travel=travel, mission_end=1.6 * baseline))
    return pd.DataFrame(rows).sample(frac=1, random_state=3)


def test_algorithm_changes_are_percentages_per_matched_seed(algorithm_runs):
    tables = build_summaries(algorithm_runs)
    pairs = tables['paired_changes']
    units = pairs.loc[pairs.metric.ne('shared_cluster_rate'), 'units']
    assert units.eq('percent change per seed').all()
    targets = pairs.pivot(index='seed', columns='metric', values='target_value')
    np.testing.assert_array_equal(targets.mean_completion_time, [8, 16, 30, 48])
    np.testing.assert_array_equal(targets.fleet_travel, [8, 24, 30, 32])
    changes = pairs.pivot(index='seed', columns='metric', values='change')
    np.testing.assert_allclose(changes.mean_completion_time, [-20, -20, 0, 20])
    np.testing.assert_allclose(changes.fleet_travel, [-20, 20, 0, -20])
    np.testing.assert_allclose(changes.mission_end, -20)

    # Pooling completion times before calculating the percentage would give +2%.
    row = tables['algorithm_comparisons'].set_index('metric').loc['mean_completion_time']
    assert row['mean'] == pytest.approx(-5)
    assert (row.q1, row['median'], row.q3) == pytest.approx((-20, -10, 5))


def test_joint_wins_are_strict_and_repeat_for_each_metric(algorithm_runs):
    summary = build_summaries(algorithm_runs)['algorithm_comparisons']
    assert summary.joint_valid_scenarios.eq(4).all()
    assert summary.faster_scenarios.eq(2).all()
    assert summary.less_travel_scenarios.eq(2).all()
    assert summary.faster_and_less_travel_scenarios.eq(1).all()
    assert summary.faster_and_more_travel_scenarios.eq(1).all()


def test_zero_baseline_excludes_only_the_undefined_percentage(algorithm_runs):
    baseline = algorithm_runs.algorithm.eq('greedy') & algorithm_runs.seed.eq(0)
    algorithm_runs.loc[baseline, 'fleet_travel'] = 0
    tables = build_summaries(algorithm_runs)
    summary = tables['algorithm_comparisons'].set_index('metric')
    assert summary.loc['fleet_travel', 'n'] == 3
    assert summary.loc['mean_completion_time', 'n'] == 4
    assert summary.joint_valid_scenarios.eq(4).all()
    assert summary.faster_and_more_travel_scenarios.eq(2).all()
    pairs = tables['paired_changes'].set_index(['metric', 'seed'])
    assert pd.isna(pairs.loc[('fleet_travel', 0), 'change'])


@pytest.mark.parametrize('target', [dict(service_time=20), dict(algorithm='greedy_ls')],
                         ids=['service', 'algorithm'])
@pytest.mark.parametrize('seeds', [(0,), (0, 2)], ids=['missing', 'different-seed'])
def test_comparisons_require_the_same_seeds(target, seeds):
    rows = [run_row(0), run_row(1)] + [run_row(seed, **target) for seed in seeds]
    with pytest.raises(ValueError, match='matched seeds'):
        build_summaries(pd.DataFrame(rows))


def test_duplicate_scenario_settings_are_rejected():
    with pytest.raises(ValueError, match='Duplicate scenario settings'):
        build_summaries(pd.DataFrame([run_row(0), run_row(0)]))


def test_each_distinct_home_reference_appears_once():
    runs = pd.DataFrame([
        run_row(0, shared_cluster_rate=0),
        run_row(0, idle='pseudo_depot', shared_cluster_rate=.15),
        run_row(0, algorithm='greedy_ls', shared_cluster_rate=.05),
        run_row(0, algorithm='greedy_ls', idle='pseudo_depot', shared_cluster_rate=.20),
    ])
    tables = build_summaries(runs)
    keys = ['algorithm', 'idle', 'comparison', 'baseline_algorithm']
    expected = {
        ('greedy', 'pseudo_depot', 'vs_greedy_home', 'greedy'): 15,
        ('greedy_ls', 'home', 'vs_greedy_home', 'greedy'): 5,
        ('greedy_ls', 'pseudo_depot', 'vs_greedy_home', 'greedy'): 20,
        ('greedy_ls', 'pseudo_depot', 'vs_same_algorithm_home', 'greedy_ls'): 15,
    }
    for table, column in [('algorithm_comparisons', 'mean'), ('paired_changes', 'change')]:
        sharing = tables[table].query("metric == 'shared_cluster_rate'").set_index(keys)
        assert sharing.index.is_unique and sharing.baseline_idle.eq('home').all()
        assert sharing.units.eq('percentage points').all()
        assert sharing[column].to_dict() == pytest.approx(expected)


def test_four_csvs_cover_all_seven_metrics(service_runs, tmp_path, monkeypatch):
    local_search = service_runs.assign(
        algorithm='greedy_ls', fleet_travel=service_runs.fleet_travel + 2,
        objective=service_runs.objective + 1,
    )
    runs = pd.concat([service_runs, local_search], ignore_index=True)
    runs['detailed_records'] = False
    prepared = runs, pd.DataFrame(), pd.DataFrame(), {'prepared_sha256': {}}
    monkeypatch.setattr(research_summary, 'load', lambda *args, **kwargs: prepared)
    research_summary.research_summary(tmp_path, tmp_path)

    out = tmp_path / 'research'
    metrics = {'shared_cluster_rate', 'mean_completion_time', 'p90_completion',
               'max_completion', 'fleet_travel', 'objective', 'mission_end'}
    # Six settings, four service comparisons and three algorithm comparisons.
    counts = {'summary_by_setting': 6, 'service_effects': 4, 'algorithm_comparisons': 3,
              'paired_changes': 2 * (4 + 3)}
    assert {p.stem for p in out.glob('*.csv')} == set(counts)
    for name, count in counts.items():
        table = pd.read_csv(out / f'{name}.csv')
        assert table.metric.value_counts().to_dict() == dict.fromkeys(metrics, count)
        if name != 'paired_changes':
            assert table.n.eq(2).all()
    assert json.loads((out / 'meta.json').read_text())['runs'] == len(runs)
