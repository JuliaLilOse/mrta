"""Build supplementary CSV summaries from saved study records.

Only --recover replays simulations to rebuild task and robot records.
"""
import argparse
from itertools import product

import numpy as np
import pandas as pd

from scripts.data.prepare import (
    append_offline_baseline, choose_runs, load, offline_baseline_runs, prepare, source_metadata,
)
from scripts.data.study_config import (
    BUDGET_FOLDER, KEYS, OFFLINE_BASELINE, add_study_arguments, study_definition, study_from_args,
)
from scripts.data.tradeoffs import summarize_runs

SETTING = ['service_time', 'algorithm', 'idle', 'lam']


def ranked_travel_values(robots):
    """Rank travel within each mission, then average each rank across scenarios."""
    ranked = robots.assign(used=(robots.solid + robots.pickups).gt(0))
    ranked['rank'] = ranked.groupby(KEYS).travel.rank(method='first', ascending=False).astype(int)
    return ranked.groupby([*SETTING, 'rank'], as_index=False).agg(
        mean=('travel', 'mean'), scenarios=('robot', 'size'), used_fraction=('used', 'mean'))


def ranked_task_values(robots):
    """Include idle robots and break ties in task count by robot ID."""
    ranked = robots.sort_values([*KEYS, 'robot']).copy()
    ranked['total'] = ranked.solid + ranked.pickups
    ranked['used'] = ranked.total.gt(0)
    ranked['rank'] = ranked.groupby(KEYS).total.rank(method='first', ascending=False).astype(int)
    metrics = dict(solid=('solid', 'mean'), pickups=('pickups', 'mean'),
                   scenarios=('robot', 'size'), used_fraction=('used', 'mean'))
    if 'travel' in ranked:
        metrics['travel'] = ('travel', 'mean')
    return ranked.groupby([*SETTING, 'rank'], as_index=False).agg(**metrics)


def paired_service_comparisons(robots, settings):
    """Compare the two busiest robots' task and travel shares across service times."""
    ranked = robots.assign(total=robots.solid + robots.pickups).sort_values(
        ['total', 'robot'], ascending=[False, True])
    totals = ranked.groupby(KEYS)[['total', 'travel', 'pickups']].sum()
    top = ranked.groupby(KEYS).head(2).groupby(KEYS)[['total', 'travel']].sum()
    shares = pd.DataFrame({
        'work_concentration': top.total / totals.total.replace(0, np.nan),
        'travel_concentration': top.travel / totals.travel.replace(0, np.nan),
        'pickup_share': totals.pickups / totals.total.replace(0, np.nan),
    })

    if set(robots.service_time) != set(settings['services']) or robots.duplicated([*KEYS, 'robot']).any():
        raise ValueError('Missing or duplicate paired service scenarios')
    baseline, *others = sorted(settings['services'])
    reference = shares.xs(baseline, level='service_time')
    changes = []
    for service in others:
        current = shares.xs(service, level='service_time')
        if not current.index.equals(reference.index):
            raise ValueError('Missing or duplicate paired service scenarios')
        delta = ((current - reference) * 100).reset_index()
        changes.append(delta.assign(service_time=service, baseline_service_time=baseline))

    pairs = pd.concat(changes, ignore_index=True) if changes else (
        reference.iloc[:0].reset_index().assign(service_time=baseline, baseline_service_time=baseline))
    long = pairs.melt(id_vars=[*KEYS, 'baseline_service_time'], var_name='metric', value_name='change_pp')
    keys = ['robots', 'algorithm', 'idle', 'lam', 'service_time', 'baseline_service_time', 'metric']
    summary = long.groupby(keys).change_pp.agg(
        n='size', valid_pairs='count', mean='mean', minimum='min', q1=lambda x: x.quantile(.25),
        median='median', q3=lambda x: x.quantile(.75), maximum='max').reset_index()
    return shares.reset_index(), pairs, summary


def distribution_values(tasks, runs, settings):
    """Retain the original task and travel quartiles at the selected travel weights."""
    weights = sorted(settings['lambdas'])
    half = (len(weights) + 1) // 2
    rows = []
    seeds = set(settings['seeds'])
    for data, column, metric, selected in [
        (tasks, 'completion_time', '02_completion_time_boxplots', weights[:half]),
        (runs, 'fleet_travel', '03_total_fleet_tour_length_boxplots', weights[-half:]),
    ]:
        groups = data.groupby(SETTING)
        for service, (algorithm, idle), lam in product(
                settings['services'], settings['detailed_configurations'], selected):
            key = (service, algorithm, idle, lam)
            if key not in groups.indices:
                raise ValueError('Missing matching scenarios in distribution summaries')
            sample = groups.get_group(key)
            if set(sample.seed) != seeds:
                raise ValueError('Missing matching scenarios in distribution summaries')
            values = sample[column].to_numpy()
            if not np.isfinite(values).all():
                raise ValueError('Missing observations')
            q1, median, q3 = np.quantile(values, [.25, .5, .75])
            rows.append(dict(zip(SETTING, key), metric=metric, observations=len(values),
                             scenarios=len(seeds), q1=q1, mean=values.mean(), median=median, q3=q3))
    return pd.DataFrame(rows)


def rank_budgets(points):
    """Compare the best two distinct algorithms within each travel limit."""
    rows = []
    for _, panel in points.groupby('service_time'):
        for budget in (600, 800, 1000, 1250):
            best = (panel[panel.travel.le(budget)].sort_values(['completion', 'travel', 'algorithm'])
                    .drop_duplicates('algorithm').head(2))
            tied = len(best) == 2 and best.completion.nunique() == 1
            for rank, row in enumerate(best.itertuples(), 1):
                rows.append(dict(service_time=row.service_time, budget=budget, rank=1 if tied else rank,
                                 algorithm=row.algorithm, idle=row.idle, predictive=row.predictive,
                                 lam=row.lam, travel=row.travel, completion=row.completion,
                                 p90_completion=row.p90_completion))
    return pd.DataFrame(rows)


def write_study_tradeoffs(study, runs, settings):
    """Use the complete matched sweep when configured, otherwise summarize the selected study."""
    if study.budget_tradeoff_source is not None:
        _, points, _ = summarize_runs(study.budget_tradeoff_source, settings)
        out = study.final / BUDGET_FOLDER
        out.mkdir(parents=True, exist_ok=True)
        points.to_csv(out / 'tradeoff_values.csv', index=False)
        rank_budgets(points).to_csv(out / 'tradeoff_budget_rankings.csv', index=False)
        return

    if study.tradeoff_source is not None:
        source = study_definition(study.tradeoff_source, robots=settings['robots'], services=settings['services'])
        source.seeds = settings['seeds']
        baseline = settings.get('offline_baseline_source')
        source.configurations = [pair for pair in settings['configurations']
                                 if not baseline or tuple(pair) != OFFLINE_BASELINE]
        source.scenario = settings['scenario'].copy()
        metadata = source_metadata(source)
        source.lambdas = metadata.get('args', {}).get('lam')
        if not source.lambdas:
            raise ValueError(f'Trade-off sweep settings are missing from {source.metadata}')
        runs = choose_runs(pd.read_csv(source.runs), source, metadata)
        if baseline:
            _, _, offline = offline_baseline_runs(baseline, source)
            runs = append_offline_baseline(runs, offline)

    points = runs.groupby(SETTING, as_index=False).agg(
        n=('seed', 'size'), travel=('fleet_travel', 'mean'), completion=('mean_completion_time', 'mean'),
        travel_sd=('fleet_travel', 'std'), completion_sd=('mean_completion_time', 'std'))
    points.loc[points.n.eq(1), ['travel_sd', 'completion_sd']] = 0
    points.to_csv(study.final / 'tradeoff_values.csv', index=False)


def build_summaries(study):
    runs, tasks, robots, meta = load(study.prepared, with_metadata=True)
    settings = meta['settings']
    detailed = runs[runs.detailed_records]
    collaboration = detailed.groupby(SETTING).cross_robot_pickup_rate.agg(
        n='size', valid_scenarios='count', q1=lambda x: x.quantile(.25),
        mean='mean', median='median', q3=lambda x: x.quantile(.75)).reset_index()
    if not collaboration.n.eq(len(settings['seeds'])).all():
        raise ValueError('Missing matching scenarios in collaboration summaries')
    collaboration.insert(len(SETTING), 'metric', 'collaboration')
    task_rates = collaboration[[*SETTING, 'mean', 'valid_scenarios']].rename(
        columns={'mean': 'mean_collaboration'})
    metrics, changes, summary = paired_service_comparisons(robots, settings)
    tables = {
        'boxplot_values': distribution_values(tasks, detailed, settings),
        'collaboration_values': collaboration,
        'task_bar_collaboration_values': task_rates,
        'ranked_robot_travel_values': ranked_travel_values(robots),
        'ranked_robot_task_values': ranked_task_values(robots),
        'service_comparison_metrics': metrics,
        'paired_service_changes': changes,
        'paired_service_summary': summary,
    }
    study.final.mkdir(parents=True, exist_ok=True)
    write_study_tradeoffs(study, runs, settings)
    for name, table in tables.items():
        table.to_csv(study.final / f'{name}.csv', index=False)
    print(f'Wrote supplementary CSV summaries to {study.final}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_study_arguments(parser)
    parser.add_argument('--recover', action='store_true', help='Recover missing task/robot records by verified replay')
    parser.add_argument('--jobs', type=int, default=4, help='Recovery workers (only used with --recover)')
    args = parser.parse_args()
    try:
        study = study_from_args(args)
        prepare(args.recover, args.jobs, study)
        build_summaries(study)
    except (ValueError, FileNotFoundError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
