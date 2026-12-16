"""Study selection, data recovery, figure exports and collection checkpoints."""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from scripts import collect
from scripts.data.prepare import load, prepare
from scripts.data.study_config import KEYS, ROOT, study_definition
from scripts.figures.plot import FIGURES, ORIGINAL_BOXPLOTS, plot


def exports(folder, *, fleets=(2,), services=(0, 3), lambdas=(0, .7), probability=1,
            highs=(3,), predictive=False,
            configs=(('greedy', 'home', None), ('greedy_reassign', 'pseudo_depot', .25))):
    """Collect two seeds for each setting in the same format as scripts.collect."""
    folder.mkdir()
    args = SimpleNamespace(
        width=12, height=8, reveal_prob=probability, max_cluster_size=2, cluster_radius=2,
        service_time=list(services), robots=list(fleets), lam=list(lambdas), horizon=600,
        seeds=2, predictive=predictive,
        alpha=sorted({alpha for _, _, alpha in configs if alpha is not None}) or [.25],
        configurations=list(dict.fromkeys(f'{algo}:{idle}' for algo, idle, _ in configs)),
    )
    runs, tasks, robots = [], [], []
    for seed in range(args.seeds):
        for high in highs:
            for row, robot_rows, task_rows in collect.run_scenario((seed, high), args, configs):
                run_id = len(runs)
                runs.append(dict(run=run_id, **row))
                robots.extend(dict(run=run_id, **r) for r in robot_rows)
                tasks.extend(dict(run=run_id, **t) for t in task_rows)
    for name, rows in [('runs', runs), ('tasks', tasks), ('robots', robots)]:
        collect.write_csv(folder / f'{name}.csv', rows)
    hashes = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in (ROOT / 'mrta').rglob('*.py')}
    (folder / 'meta.json').write_text(json.dumps(dict(args=vars(args), code_sha256=hashes)))
    return folder


@pytest.fixture
def native(tmp_path):
    return exports(tmp_path / 'study')


@pytest.fixture
def matched_sweep(tmp_path):
    """Mirror the five collections shared by the main and supplementary figures."""
    source = tmp_path / 'algorithm_tradeoffs'
    source.mkdir()
    online = [(algo, idle, alpha)
              for algo in ('greedy', 'greedy_reassign', 'greedy_ls')
              for idle, alpha in [('home', None), ('pseudo_depot', .25), ('pseudo_depot_used', .25)]]
    offline = [('offline_greedy', 'home', None), ('offline_ls', 'home', None)]
    exports(tmp_path / 'tradeoff_21', configs=online)
    exports(source / 'online_predictive', configs=online, predictive=True)
    exports(tmp_path / 'offline_greedy_baseline', configs=offline[:1])
    exports(source / 'offline_ls', configs=offline[1:])
    exports(source / 'offline_predictive', configs=offline, predictive=True)
    return source


def test_native_exports_infer_settings_and_preserve_sources(native):
    before = {p.name: p.read_bytes() for p in native.iterdir()}
    study = study_definition(native)
    runs, tasks, robots = prepare(study=study)
    settings = json.loads((study.prepared / 'meta.json').read_text())['settings']
    assert len(runs) == 16 and len(robots) == 32 and len(tasks) > 0
    assert settings['services'] == [0, 3] and settings['lambdas'] == [0, .7]
    assert settings['robots'] == 2 and len(settings['configurations']) == 2
    assert runs.detailed_records.all()
    for name, contents in before.items():
        assert (native / name).read_bytes() == contents
    for actual, expected in zip(load(study.prepared), (runs, tasks, robots), strict=True):
        pd.testing.assert_frame_equal(actual, expected.reset_index(drop=True), check_dtype=False)


@pytest.mark.parametrize('task_column', ['wait', 'completion'])
def test_older_csv_headers_produce_the_same_metrics(native, task_column):
    current = prepare(study=study_definition(native))
    runs = pd.read_csv(native / 'runs.csv')
    tasks = pd.read_csv(native / 'tasks.csv')
    assert {'fleet_travel', 'mean_completion_time', 'total_completion_time', 'mean_service_start_time'} <= set(runs)
    assert 'completion_time' in tasks
    runs.drop(columns='total_completion_time').rename(columns={
        'fleet_travel': 'energy', 'mean_completion_time': 'mean_wait',
        'mean_service_start_time': 'mean_start_wait',
    }).to_csv(native / 'runs.csv', index=False)
    tasks.rename(columns={'completion_time': task_column}).to_csv(native / 'tasks.csv', index=False)
    previous = prepare(study=study_definition(native))
    for actual, expected in zip(previous, current, strict=True):
        pd.testing.assert_frame_equal(actual, expected, check_like=True, check_dtype=False)


def test_multiple_fleets_need_explicit_selection(tmp_path):
    folder = exports(tmp_path / 'multi', fleets=(2, 3))
    with pytest.raises(ValueError, match='select one with --robots'):
        prepare(study=study_definition(folder))
    runs, _, robots = prepare(study=study_definition(folder, robots=3))
    assert runs.robots.eq(3).all()
    assert robots.groupby(KEYS).size().eq(3).all()


def test_multiple_scenario_settings_can_be_selected_in_json(tmp_path):
    exports(tmp_path / 'multi', highs=(3, 4))
    definition = tmp_path / 'study.json'
    definition.write_text(json.dumps(dict(
        runs='multi/runs.csv', tasks='multi/tasks.csv', robot_records='multi/robots.csv',
        metadata='multi/meta.json', output='selected', scenario=dict(n_high=4),
    )))
    runs, tasks, _ = prepare(study=study_definition(definition))
    assert runs.n_high.eq(4).all()
    assert tasks[tasks.level.eq('H')].groupby(KEYS).size().eq(4).all()


def test_multiple_alpha_values_need_explicit_selection(tmp_path):
    configs = [('greedy_reassign', 'pseudo_depot', alpha) for alpha in (.25, .75)]
    folder = exports(tmp_path / 'alpha', configs=configs)
    with pytest.raises(ValueError, match='Incomplete or duplicate'):
        prepare(study=study_definition(folder))
    runs, _, _ = prepare(study=study_definition(folder, alpha=.75))
    assert len(runs) == 8 and runs.alpha.eq(.75).all()


def test_missing_configuration_cell_is_rejected(native):
    path = native / 'runs.csv'
    pd.read_csv(path).iloc[1:].to_csv(path, index=False)
    with pytest.raises(ValueError, match='Incomplete or duplicate'):
        prepare(study=study_definition(native))


def test_filters_and_output_folder(native, tmp_path):
    study = study_definition(native, out=tmp_path / 'alternative', services=[3], lambdas=[.7])
    runs, _, _ = prepare(study=study)
    assert len(runs) == 4 and runs.service_time.eq(3).all() and runs.lam.eq(.7).all()
    assert study.prepared == tmp_path / 'alternative/prepared'


@pytest.mark.parametrize('settings, message', [
    ({'services': [0, 0]}, 'distinct values'),
    ({'lambdas': [1.5]}, 'lambda values'),
])
def test_invalid_filters_are_rejected(tmp_path, settings, message):
    with pytest.raises(ValueError, match=message):
        study_definition(tmp_path, **settings)


@pytest.mark.parametrize('settings, message', [
    (dict(servces=[0]), 'Unknown study settings'),
    (dict(runs='output/prepared/runs.csv'), 'overlap source'),
    (dict(runs='output/final/budget_comparisons/tradeoff_values.csv',
          budget_tradeoff_source='sweep'), 'overlap source'),
])
def test_study_json_rejects_unknown_settings_and_output_collisions(tmp_path, settings, message):
    definition = tmp_path / 'study.json'
    definition.write_text(json.dumps(dict(output='output', **settings)))
    with pytest.raises(ValueError, match=message):
        study_definition(definition)


def test_prepared_records_are_checked_before_plotting(native):
    study = study_definition(native)
    prepare(study=study)
    with (study.prepared / 'robots.csv').open('a') as file:
        file.write('\n')
    with pytest.raises(ValueError, match='Prepared data changed'):
        load(study.prepared)


def test_recovery_reproduces_tasks_without_overwriting_partial_export(native, monkeypatch):
    task_path = native / 'tasks.csv'
    expected = pd.read_csv(task_path)
    expected.iloc[:1].to_csv(task_path, index=False)
    partial = task_path.read_bytes()
    with pytest.raises(ValueError, match='task counts'):
        prepare(study=study_definition(native))

    # Run recovery with one worker in this process.
    monkeypatch.setattr('scripts.data.prepare.ProcessPoolExecutor', ThreadPoolExecutor)
    runs, tasks, robots = prepare(study=study_definition(native), recover=True, jobs=1)
    assert len(runs) == 16 and len(robots) == 32
    run_keys = pd.read_csv(native / 'runs.csv')[['run', *KEYS]]
    source = expected.merge(run_keys, on='run', validate='many_to_one')
    key = [*KEYS, 'task']
    columns = ['completion_time', 'robot']
    recovered = tasks.set_index(key)[columns].sort_index()
    recorded = source.set_index(key)[columns].sort_index()
    assert recovered.index.is_unique and recorded.index.is_unique
    pd.testing.assert_frame_equal(recovered, recorded, check_dtype=False)
    assert task_path.read_bytes() == partial


def test_main_and_supplementary_figures_share_a_sweep_and_write_separately():
    from scripts.figures.presentation_tradeoffs import FINAL, OUTPUT

    study = study_definition()
    assert study.budget_tradeoff_source == OUTPUT
    assert study.final == ROOT / 'results/supplementary/final'
    assert study.final != FINAL


def test_budget_study_refreshes_existing_figures_and_writes_each_csv_once(matched_sweep, monkeypatch):
    from matplotlib.figure import Figure

    study = study_definition(matched_sweep.parent / 'tradeoff_21')
    study.offline_baseline_source = matched_sweep.parent / 'offline_greedy_baseline'
    study.detailed_configurations = [('greedy', 'home'), ('greedy_reassign', 'pseudo_depot')]
    prepare(study=study)
    monkeypatch.setattr(Figure, 'savefig', lambda fig, path, **kwargs: path.write_bytes(b'new'))
    study.final.mkdir()
    aligned = [f'07_aligned_tasks_and_travel_service_{s}_original' for s in study.services]
    files = [study.final / f'{stem}.{ext}' for stem in [*ORIGINAL_BOXPLOTS, *aligned]
             for ext in ('png', 'svg')]
    for file in files:
        file.write_bytes(b'old')

    plot(study.prepared, study.final, budget_tradeoff_source=matched_sweep)
    assert all(file.read_bytes() == b'new' for file in files)
    for name in ('tradeoff_values.csv', 'tradeoff_budget_rankings.csv'):
        assert list(study.final.rglob(name)) == [study.final / 'budget_comparisons' / name]
    assert (study.final / 'ranked_robot_task_values.csv').is_file()
    assert not (study.final / 'aligned_task_travel_values.csv').exists()

    manifest = json.loads((study.final / 'manifest.json').read_text())
    figure = next(row for row in manifest if row['file'] == 'budget_comparisons/01_tradeoff.png')
    assert len(figure['sources']) == 5
    raw = pd.concat(pd.read_csv(source['runs']) for source in figure['sources'])
    keys = ['service_time', 'algorithm', 'idle', 'predictive', 'lam']
    values = pd.read_csv(study.final / 'budget_comparisons/tradeoff_values.csv').set_index(keys)
    assert len(values) == 22 * len(study.services) * len(study.lambdas)
    assert values.n.eq(2).all()
    expected_p90 = raw.groupby(keys).p90_completion.mean()
    pd.testing.assert_series_equal(values.p90_completion.sort_index(), expected_p90)


def test_no_low_level_tasks_have_undefined_rates_and_dynamic_single_panel(tmp_path):
    folder = exports(tmp_path / 'empty_clusters', fleets=(1,), services=(7,), lambdas=(.4,),
                     probability=0, configs=(('greedy', 'home', None),))
    study = study_definition(folder)
    runs, _, _ = prepare(study=study)
    assert runs.cross_robot_pickup_rate.isna().all()

    plot(study.prepared, study.final)
    for name in FIGURES:
        for ext in ('png', 'svg'):
            assert (study.final / f'{name}.{ext}').is_file()
    summary = pd.read_csv(study.final / 'collaboration_values.csv').set_index('metric')
    assert summary.loc['collaboration', 'valid_scenarios'] == 0
    assert (study.final / '07_aligned_tasks_and_travel_service_7.png').is_file()
    manifest = json.loads((study.final / 'manifest.json').read_text())
    assert any(row['file'] == '07_aligned_tasks_and_travel_service_7.svg' for row in manifest)


def test_tradeoff_statistics_and_ranked_travel_match_the_runs(native):
    study = study_definition(native)
    runs, _, _ = prepare(study=study)
    plot(study.prepared, study.final)

    keys = ['service_time', 'algorithm', 'idle', 'lam']
    actual = pd.read_csv(study.final / 'tradeoff_values.csv').set_index(keys).sort_index()
    expected = runs.groupby(keys).agg(
        n=('seed', 'nunique'),
        travel=('fleet_travel', 'mean'),
        completion=('mean_completion_time', 'mean'),
        travel_sd=('fleet_travel', 'std'),
        completion_sd=('mean_completion_time', 'std'),
    )
    pd.testing.assert_frame_equal(actual[expected.columns], expected, check_dtype=False)

    ranked = pd.read_csv(study.final / 'ranked_robot_travel_values.csv')
    totals = ranked.groupby(keys)['mean'].sum()
    pd.testing.assert_series_equal(totals, expected.travel, check_names=False, check_dtype=False)
    assert ranked.groupby(keys)['rank'].apply(list).map(lambda ranks: ranks == [1, 2]).all()


def test_resume_reuses_completed_scenarios_and_retries_interrupted_one(tmp_path, monkeypatch):
    calls = []

    def simulate(scenario, args, configs):
        calls.append(scenario)
        if len(calls) == 2:
            raise RuntimeError('interrupted')
        return [[{'seed': scenario[0]}, [{'robot': 1}], [{'task': 1}]]]

    def checkpoint(seed, resume=False):
        return collect.checkpointed_scenario((seed, 3), SimpleNamespace(), [], tmp_path, resume)

    monkeypatch.setattr(collect, 'run_scenario', simulate)
    completed = checkpoint(0)
    with pytest.raises(RuntimeError, match='interrupted'):
        checkpoint(1)
    assert not (tmp_path / 'seed_1_high_3.json').exists()
    assert checkpoint(0, resume=True) == completed
    checkpoint(1, resume=True)
    assert calls == [(0, 3), (1, 3), (1, 3)]

    path = tmp_path / 'seed_0_high_3.json'
    saved = json.loads(path.read_text())
    saved['records'][0][0]['seed'] = 99
    path.write_text(json.dumps(saved))
    with pytest.raises(ValueError, match='content changed'):
        checkpoint(0, resume=True)


def test_resume_signature_tracks_settings_and_code_but_allows_worker_changes(monkeypatch):
    args = SimpleNamespace(seeds=2, jobs=1, out='first', resume=False)
    signature = collect.collection_signature(args, [])
    other = SimpleNamespace(seeds=2, jobs=4, out='other', resume=True)
    assert collect.collection_signature(other, []) == signature
    other.seeds = 3
    assert collect.collection_signature(other, []) != signature

    original = Path.read_bytes

    def changed_source(path):
        contents = original(path)
        return contents + b'changed' if path.name == 'sim.py' else contents

    monkeypatch.setattr(Path, 'read_bytes', changed_source)
    assert collect.collection_signature(args, []) != signature
