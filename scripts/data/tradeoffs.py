"""Validate and combine the five experiment collections for the paper and summaries."""
import hashlib
import json

import pandas as pd

from scripts.data.prepare import choose_runs, source_metadata
from scripts.data.study_config import KEYS, POLICY_NAMES, ROOT, study_definition

SWEEP = ROOT / 'results/algorithm_tradeoffs'
FINAL = ROOT / 'results/final'


def load_study(source):
    """Match scenario seeds, settings and task counts across collections."""
    sources = [
        (source.parent / 'tradeoff_21', False),
        (source / 'online_predictive', True),
        (source.parent / 'offline_greedy_baseline', False),
        (source / 'offline_ls', False),
        (source / 'offline_predictive', True),
    ]
    grid = None
    task_counts = None
    frames, provenance = [], []
    for directory, predictive in sources:
        study = study_definition(directory)
        metadata = source_metadata(study)
        args = metadata['args']
        if args.get('predictive', False) != predictive:
            raise ValueError(f'Unexpected prediction mode in {directory}')
        runs = choose_runs(pd.read_csv(study.runs), study, metadata)
        selection = (study.robots, study.services, study.lambdas, study.seeds, study.horizon,
                     study.scenario, args['alpha'])
        known = runs.groupby('seed').known.first()
        if grid is None:
            grid, task_counts = selection, known
        elif selection != grid or not known.equals(task_counts):
            raise ValueError(f'Scenario settings or task counts differ in {directory}')
        if 'p90_completion' not in runs or runs.p90_completion.isna().any():
            raise ValueError(f'Missing p90 completion records in {directory}')
        columns = [*KEYS, 'mean_completion_time', 'fleet_travel', 'p90_completion']
        frames.append(runs[columns].assign(predictive=predictive))
        path = study.runs.relative_to(ROOT) if study.runs.is_relative_to(ROOT) else study.runs
        provenance.append(dict(runs=str(path), predictive=predictive,
                               sha256=hashlib.sha256(study.runs.read_bytes()).hexdigest()))

    runs = pd.concat(frames, ignore_index=True)
    online = {(algo, idle) for algo in ('greedy', 'greedy_reassign', 'greedy_ls') for idle in POLICY_NAMES}
    policies = online | {('offline_greedy', 'home'), ('offline_ls', 'home')}
    expected = {(algo, idle, p) for algo, idle in policies for p in (False, True)}
    actual = set(zip(runs.algorithm, runs.idle, runs.predictive))
    if actual != expected or runs.duplicated([*KEYS, 'predictive']).any():
        raise ValueError('Unexpected or duplicate algorithm, depot, or prediction combinations')
    robots, services, lambdas, seeds, horizon, scenario, alpha = grid
    settings = dict(robots=robots, services=services, lambdas=lambdas, seeds=seeds, horizon=horizon,
                    scenario=scenario, alpha=alpha, sources=provenance, configuration_count=len(actual))
    return runs, settings


def summarize_runs(source, study_settings=None):
    runs, settings = load_study(source)
    services = settings['services']
    if study_settings is not None:
        for key in ('robots', 'seeds', 'horizon', 'scenario'):
            if settings[key] != study_settings[key]:
                raise ValueError(f'Trade-off sweep does not match the study {key}')
        services = study_settings['services']
        if not set(services).issubset(settings['services']):
            raise ValueError('Trade-off sweep does not cover the selected service times')
        if set(study_settings['alphas'].values()) - {None, *settings['alpha']}:
            raise ValueError('Trade-off sweep does not match the selected depot alpha')

    keys = ['service_time', 'algorithm', 'idle', 'predictive', 'lam']
    points = runs[runs.service_time.isin(services)].groupby(keys, as_index=False).agg(
        n=('seed', 'size'), travel=('fleet_travel', 'mean'), completion=('mean_completion_time', 'mean'),
        p90_completion=('p90_completion', 'mean'), travel_sd=('fleet_travel', 'std'),
        completion_sd=('mean_completion_time', 'std'))
    if not points.n.eq(len(settings['seeds'])).all():
        raise ValueError('Trade-off sweep has incomplete matched scenarios')
    return runs, points, settings


def write_tradeoffs(source=SWEEP, out=FINAL):
    runs, points, settings = summarize_runs(source)
    out.mkdir(parents=True, exist_ok=True)
    points.to_csv(out / 'tradeoff_values.csv', index=False)
    runs.drop(columns='p90_completion').to_csv(source / 'matched_runs.csv', index=False)
    (source / 'study.json').write_text(json.dumps(settings, indent=2) + '\n')
    return points
