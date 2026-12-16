"""Summarize saved runs and compare settings on matched scenario seeds.

python -m scripts.analysis.research_summary
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.data.prepare import load
from scripts.data.study_config import KEYS, add_study_arguments, study_from_args

METRICS = ['shared_cluster_rate', 'mean_completion_time', 'p90_completion',
           'max_completion', 'fleet_travel', 'objective', 'mission_end']
SETTING = ['robots', 'algorithm', 'idle', 'lam', 'service_time']
REFERENCE = ('greedy', 'home')
BOOTSTRAP_DRAWS = 5000
BOOTSTRAP_SEED = 2026

STATS = ['scenarios', 'n', 'mean', 'std', 'ci_low', 'ci_high']
COUNTS = ['joint_valid_scenarios', 'faster_scenarios', 'less_travel_scenarios',
          'faster_and_more_travel_scenarios', 'faster_and_less_travel_scenarios']
COMPARISON = ['comparison', *SETTING, 'baseline_algorithm', 'baseline_idle']
PAIR_COLUMNS = [*COMPARISON, 'baseline_service_time', 'metric', 'units', 'seed',
                'baseline_value', 'target_value', 'change']


def analysis_runs(runs, tasks):
    """Use saved metrics even for runs outside the detailed task selection."""
    fields = ['p90_completion', 'max_completion', 'shared_cluster_rate']
    missing = runs.reindex(columns=fields).isna()
    if not missing.any().any():
        return runs

    # Older exports may lack some metrics. Only fill gaps with matching task records.
    data = runs.set_index(KEYS)
    for field in fields:
        if field not in data:
            data[field] = np.nan
    if not tasks.empty:
        details = tasks.merge(runs.loc[missing.any(axis=1), KEYS], on=KEYS, validate='many_to_one')
        times = details.groupby(KEYS).completion_time
        if missing.p90_completion.any():
            data['p90_completion'] = data.p90_completion.fillna(times.quantile(.9))
        if missing.max_completion.any():
            data['max_completion'] = data.max_completion.fillna(times.max())
        if missing.shared_cluster_rate.any():
            clusters = details[details.level.eq('L')].groupby([*KEYS, 'cluster_id']).agg(
                size=('task', 'size'), robots=('robot', 'nunique'))
            eligible = clusters[clusters['size'].ge(2)]
            rates = eligible.robots.ge(2).groupby(level=KEYS).mean()
            data['shared_cluster_rate'] = data.shared_cluster_rate.fillna(rates)
    return data.reset_index()


def summarize(values, rng, *, quartiles=False):
    values = np.asarray(values, dtype=float)
    valid = values[np.isfinite(values)]
    row = dict(scenarios=len(values), n=len(valid))
    if not len(valid):
        return row
    boot = rng.choice(valid, size=(BOOTSTRAP_DRAWS, len(valid)), replace=True).mean(axis=1)
    low, high = np.quantile(boot, [.025, .975])
    row.update(mean=valid.mean(), std=valid.std(ddof=1) if len(valid) > 1 else np.nan,
               ci_low=low, ci_high=high)
    if quartiles:
        row['q1'], row['median'], row['q3'] = np.quantile(valid, [.25, .5, .75])
    return row


def baselines(setting, configurations, first_service):
    """Yield each distinct reference for this algorithm, idle policy and service time."""
    robots, algorithm, idle, lam, service = setting
    if service != first_service:
        yield 'vs_baseline_service', (robots, algorithm, idle, lam, first_service)
    if REFERENCE in configurations and (algorithm, idle) != REFERENCE:
        yield 'vs_greedy_home', (robots, *REFERENCE, lam, service)
    # For Greedy, the two home references are the same.
    home = (algorithm, 'home')
    if idle != 'home' and home != REFERENCE and home in configurations:
        yield 'vs_same_algorithm_home', (robots, *home, lam, service)


def joint_counts(target, baseline):
    """Count strict wins only when both outcomes are available for both runs."""
    columns = ['mean_completion_time', 'fleet_travel']
    valid = (np.isfinite(target[columns]) & np.isfinite(baseline[columns])).all(axis=1)
    faster = valid & target.mean_completion_time.lt(baseline.mean_completion_time)
    less = valid & target.fleet_travel.lt(baseline.fleet_travel)
    more = target.fleet_travel.gt(baseline.fleet_travel)
    return dict(joint_valid_scenarios=valid.sum(), faster_scenarios=faster.sum(),
                less_travel_scenarios=less.sum(), faster_and_more_travel_scenarios=(faster & more).sum(),
                faster_and_less_travel_scenarios=(faster & less).sum())


def paired_values(target, baseline, metric, service_change):
    """Return paired values, signed changes and their units in seed order."""
    new, old = target[metric], baseline[metric]
    if metric == 'shared_cluster_rate':
        return new * 100, old * 100, (new - old) * 100, 'percentage points'
    if service_change:
        return new, old, new - old, 'native units'
    # A zero baseline has no defined percentage change, but still counts for raw wins.
    return new, old, (new - old) / old.where(old.gt(0)) * 100, 'percent change per seed'


def build_summaries(data):
    if data.duplicated(KEYS).any():
        raise ValueError('Duplicate scenario settings')
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    first_service = data.service_time.min()
    configurations = set(zip(data.algorithm, data.idle))
    groups = {key: group.set_index('seed').sort_index().reindex(columns=METRICS)
              for key, group in data.groupby(SETTING)}
    settings, services, algorithms, pairs = [], [], [], []
    for key, target in groups.items():
        setting = dict(zip(SETTING, key))
        for metric in METRICS:
            settings.append(dict(setting, metric=metric, **summarize(target[metric], rng)))

        for comparison, base_key in baselines(key, configurations, first_service):
            baseline = groups.get(base_key)
            if baseline is None or not target.index.equals(baseline.index):
                raise ValueError(f'Expected matched seeds for {key} and {base_key}')
            by_service = comparison == 'vs_baseline_service'
            reference = dict(comparison=comparison, baseline_algorithm=base_key[1],
                             baseline_idle=base_key[2], baseline_service_time=base_key[4])
            counts = {} if by_service else joint_counts(target, baseline)
            for metric in METRICS:
                new, old, delta, units = paired_values(target, baseline, metric, by_service)
                identity = dict(setting, **reference, metric=metric, units=units)
                pairs.extend(dict(identity, seed=seed, baseline_value=b, target_value=a, change=d)
                             for seed, b, a, d in zip(target.index, old, new, delta))
                stats = summarize(delta, rng, quartiles=not by_service)
                if by_service:
                    valid = np.isfinite(delta)
                    services.append(dict(identity, baseline_mean=old[valid].mean(),
                                         target_mean=new[valid].mean(), **stats))
                else:
                    algorithms.append(dict(identity, **stats, **counts))

    return {
        'summary_by_setting': pd.DataFrame(settings, columns=[*SETTING, 'metric', *STATS]),
        'service_effects': pd.DataFrame(services, columns=[
            *SETTING, 'baseline_service_time', 'metric', 'units', 'baseline_mean', 'target_mean', *STATS]),
        'algorithm_comparisons': pd.DataFrame(algorithms, columns=[
            *COMPARISON, 'metric', 'units', *STATS, 'q1', 'median', 'q3', *COUNTS]),
        'paired_changes': pd.DataFrame(pairs, columns=PAIR_COLUMNS),
    }


def research_summary(prepared, output):
    runs, tasks, _, meta = load(prepared, with_metadata=True)
    tables = build_summaries(analysis_runs(runs, tasks))
    out = Path(output) / 'research'
    out.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(out / f'{name}.csv', index=False)
    metadata = dict(
        prepared_sha256=meta['prepared_sha256'], runs=len(runs),
        baseline_service_time=int(runs.service_time.min()),
        bootstrap=dict(draws=BOOTSTRAP_DRAWS, seed=BOOTSTRAP_SEED,
                       interval='Pointwise 95% percentile interval for each mean'),
        coverage='The scenarios column counts all matched seeds. The n column counts finite values or changes.',
        shared_cluster_rate='Fraction of eligible clusters in setting summaries. Paired values use '
                            'percentages and changes use percentage points.',
        service_changes='Target minus lowest service duration in native units, except cluster sharing.',
        configuration_changes='100 * (target - baseline) / baseline per seed, except cluster sharing. '
                              'Nonpositive baselines have no percentage change.',
        mission_end='Time through final depot return.',
        joint_counts='Strict wins among pairs with both completion and travel. The same counts '
                     'appear on each metric row for a comparison.',
        contrasts='Greedy home is the common reference. Staging also uses the same algorithm at '
                  'home when distinct. Each pair appears once per metric.')
    (out / 'meta.json').write_text(json.dumps(metadata, indent=2) + '\n')
    print(f'Wrote research summaries for {len(runs):,} runs to {out}')
    return tables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_study_arguments(parser, filters=False)
    args = parser.parse_args()
    try:
        study = study_from_args(args)
        research_summary(study.prepared, study.final)
    except (ValueError, FileNotFoundError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
