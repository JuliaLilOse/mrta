"""Paired service effects and within-regime performance comparisons across seeds.

No raw J is pooled across lambda values. Bootstrap intervals resample scenario
seeds within each setting. They are descriptive pointwise intervals, not a
multiple-comparison significance test or a causal effect of collaboration.
"""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path('results/six_series_service_0_20/collaboration_analysis')
METRICS = ['shared_cluster_rate', 'mean_wait', 'p90_completion',
           'max_completion', 'energy', 'objective']


def summarize(values, rng):
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if not len(values):
        return dict(n=0, mean=np.nan, ci_low=np.nan, ci_high=np.nan)
    boot = rng.choice(values, size=(5000, len(values)), replace=True).mean(axis=1)
    return dict(n=len(values), mean=values.mean(),
                ci_low=np.quantile(boot, .025), ci_high=np.quantile(boot, .975))


def matched(a, b, what):
    """Line `a` up with `b` by seed; both must hold exactly the same seeds once."""
    if not a.index.is_unique or not b.index.is_unique or set(a.index) != set(b.index):
        raise ValueError(f'Expected matched seeds {what}')
    return a.reindex(b.index)


def main():
    df = pd.read_csv(ROOT/'runs.csv')
    if not df.metrics_complete.all():
        raise ValueError('Complete runs required')
    rng = np.random.default_rng(2026)
    effects = []
    keys = ['algorithm', 'idle', 'robots', 'lam']
    for setting, g in df.groupby(keys):
        zero = g[g.service_time == 0].set_index('seed')
        twenty = g[g.service_time == 20].set_index('seed')
        twenty = matched(twenty, zero, 'for service 0 and 20')
        for metric in METRICS:
            factor = 100 if metric == 'shared_cluster_rate' else 1
            effects.append(dict(zip(keys, setting), metric=metric,
                                units='percentage points' if factor == 100 else 'native units',
                                service_0_mean=zero[metric].mean()*factor,
                                service_20_mean=twenty[metric].mean()*factor,
                                **summarize((twenty[metric]-zero[metric])*factor, rng)))
    pd.DataFrame(effects).to_csv(ROOT/'research_service_effects.csv', index=False)
    comparisons = []
    # Main algorithm comparison holds the home policy fixed. Separate contrasts
    # test positioning while holding the algorithm fixed.
    contrasts = [('greedy_ls','home','greedy','home'),
                 ('greedy_reassign','home','greedy','home'),
                 ('greedy_ls','pseudo_depot','greedy_ls','home'),
                 ('greedy_reassign','pseudo_depot','greedy_reassign','home')]
    for setting,g in df.groupby(['robots','lam','service_time']):
        for algo,idle,base_algo,base_idle in contrasts:
            a=g[(g.algorithm==algo)&(g.idle==idle)].set_index('seed')
            b=g[(g.algorithm==base_algo)&(g.idle==base_idle)].set_index('seed')
            a=matched(a, b, 'across configurations')
            for metric in METRICS:
                shared=metric=='shared_cluster_rate'
                delta=(a[metric]-b[metric])*100 if shared else (a[metric]/b[metric]-1)*100
                comparisons.append(dict(zip(['robots','lam','service_time'],setting),
                                        configuration=f'{algo} + {idle}',
                                        reference=f'{base_algo} + {base_idle}',metric=metric,
                                        units='percentage points' if shared else 'percent change per seed',
                                        **summarize(delta,rng)))
    pd.DataFrame(comparisons).to_csv(ROOT/'research_matched_comparisons.csv',index=False)
    effects=pd.DataFrame(effects)
    print('Sharing change (percentage points), home policy; paired mean [95% bootstrap interval]')
    sub=effects[(effects.metric=='shared_cluster_rate')&(effects.idle=='home')&effects.lam.isin([.5,.9,.99])]
    print(sub[['algorithm','robots','lam','mean','ci_low','ci_high']].to_string(index=False, float_format=lambda x: f'{x:.2f}'))


if __name__=='__main__': main()
