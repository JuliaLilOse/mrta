"""Consolidated descriptive summaries and matched comparisons from prepared data.

python -m scripts.analysis.research_summary
Reads saved records only; no enrichment pipeline or simulations.
Bootstrap intervals are pointwise, without multiple-comparison correction.
Service effects describe the whole regime, not a causal benefit of collaboration.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.data.prepare import load
from scripts.data.study_config import KEYS, add_study_arguments, study_from_args

METRICS = ['shared_cluster_rate', 'mean_wait', 'p90_completion',
           'max_completion', 'energy', 'objective']
SETTING = ['robots', 'algorithm', 'idle', 'lam', 'service_time']


def summarize(values, rng):
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if not len(values):
        return dict(n=0, mean=np.nan, std=np.nan, ci_low=np.nan, ci_high=np.nan)
    boot = rng.choice(values, size=(5000, len(values)), replace=True).mean(axis=1)
    return dict(n=len(values), mean=values.mean(), std=values.std(ddof=1) if len(values)>1 else np.nan,
                ci_low=np.quantile(boot, .025), ci_high=np.quantile(boot, .975))


def matched(a, b, what):
    if not a.index.is_unique or not b.index.is_unique or set(a.index) != set(b.index):
        raise ValueError(f'Expected matched seeds {what}')
    return a.reindex(b.index)


def analysis_runs(runs, tasks):
    """Derive detailed metrics from validated assignments, preserving missing coverage."""
    derived=[]
    for key, group in tasks.groupby(KEYS):
        lows=group[group.level.eq('L')]
        clusters=lows.groupby('cluster_id').agg(size=('task','size'),robots=('robot','nunique'))
        eligible=clusters[clusters['size'].ge(2)]
        derived.append(dict(zip(KEYS,key),
            shared_cluster_rate=eligible.robots.ge(2).mean() if len(eligible) else np.nan,
            p90_completion=group.completion.quantile(.9), max_completion=group.completion.max()))
    data=runs.drop(columns=['shared_cluster_rate','p90_completion','max_completion'],errors='ignore')
    return data.merge(pd.DataFrame(derived),on=KEYS,how='left',validate='one_to_one')


def build_summaries(data):
    if data.duplicated(KEYS).any():
        raise ValueError('Duplicate scenario settings')
    rng=np.random.default_rng(2026)
    setting_rows=[]
    for setting,group in data.groupby(SETTING):
        for metric in METRICS:
            setting_rows.append(dict(zip(SETTING,setting),metric=metric,scenarios=len(group),
                                     **summarize(group[metric],rng)))
    pairs=[];effects=[]
    baseline_service=min(data.service_time)
    pair_keys=['robots','algorithm','idle','lam']
    for setting,group in data.groupby(pair_keys):
        baseline=group[group.service_time.eq(baseline_service)].set_index('seed')
        for service in sorted(set(data.service_time)-{baseline_service}):
            current=matched(group[group.service_time.eq(service)].set_index('seed'),baseline,'across service durations')
            for metric in METRICS:
                factor=100 if metric=='shared_cluster_rate' else 1
                delta=(current[metric]-baseline[metric])*factor
                identity=dict(zip(pair_keys,setting),service_time=service,baseline_service_time=baseline_service,
                              metric=metric,units='percentage points' if factor==100 else 'native units')
                for seed,value in delta.items():
                    pairs.append(dict(identity,seed=seed,change=value))
                valid=current[metric].notna()&baseline[metric].notna()
                effects.append(dict(identity,scenarios=len(current),
                    baseline_mean=baseline.loc[valid,metric].mean()*factor,
                    target_mean=current.loc[valid,metric].mean()*factor,**summarize(delta,rng)))
    comparisons=[]
    configurations=set(zip(data.algorithm,data.idle))
    contrasts=[]
    for algo,idle in sorted(configurations):
        if idle=='home' and algo!='greedy' and ('greedy','home') in configurations:
            contrasts.append((algo,idle,'greedy','home'))
        if idle!='home' and (algo,'home') in configurations:
            contrasts.append((algo,idle,algo,'home'))
    for setting,group in data.groupby(['robots','lam','service_time']):
        for algo,idle,base_algo,base_idle in contrasts:
            a=group[group.algorithm.eq(algo)&group.idle.eq(idle)].set_index('seed')
            b=group[group.algorithm.eq(base_algo)&group.idle.eq(base_idle)].set_index('seed')
            a=matched(a,b,'across configurations')
            for metric in METRICS:
                shared=metric=='shared_cluster_rate'
                # Zero baselines cannot define a percentage change; keep these pairs missing.
                delta=(a[metric]-b[metric])*100 if shared else (a[metric]/b[metric].where(b[metric].gt(0))-1)*100
                comparisons.append(dict(zip(['robots','lam','service_time'],setting),
                    algorithm=algo,idle=idle,baseline_algorithm=base_algo,baseline_idle=base_idle,
                    metric=metric,scenarios=len(a),units='percentage points' if shared else 'percent change per seed',
                    **summarize(delta,rng)))
    pair_columns=pair_keys+['service_time','baseline_service_time','metric','units','seed','change']
    effect_columns=pair_keys+['service_time','baseline_service_time','metric','units','scenarios','baseline_mean','target_mean','n','mean','std','ci_low','ci_high']
    comparison_columns=['robots','lam','service_time','algorithm','idle','baseline_algorithm','baseline_idle','metric','scenarios','units','n','mean','std','ci_low','ci_high']
    return dict(summary_by_setting=pd.DataFrame(setting_rows),
                paired_service_changes=pd.DataFrame(pairs,columns=pair_columns),
                research_service_effects=pd.DataFrame(effects,columns=effect_columns),
                research_matched_comparisons=pd.DataFrame(comparisons,columns=comparison_columns))


TRADEOFF_MEASURES = ['mean_wait','energy','mission_end','task_balance','tour_length_balance']
TRADEOFF_CHANGES = ['completion_reduction_pct','travel_increase_pct','mission_reduction_pct',
                    'task_balance_change','tour_length_balance_change']
TRADEOFF_GROUP = ['comparison','algorithm','idle','baseline_algorithm','baseline_idle',
                  'robots','service_time','lam']


def tradeoff_comparisons(data):
    """Joint outcomes and paired changes; keep missing detailed coverage explicit."""
    data=data.copy()
    for metric in TRADEOFF_MEASURES:
        if metric not in data:
            data[metric]=np.nan
    configurations=set(zip(data.algorithm,data.idle))
    contrasts=[]
    for algo,idle in sorted(configurations):
        if (algo,idle)!=('greedy','home') and ('greedy','home') in configurations:
            contrasts.append((algo,idle,'greedy','home','vs_greedy_home'))
        if idle!='home' and (algo,'home') in configurations:
            contrasts.append((algo,idle,algo,'home','vs_same_algorithm_home'))
    pairs=[];summaries=[]
    for setting,group in data.groupby(['robots','service_time','lam']):
        for algo,idle,base_algo,base_idle,comparison in contrasts:
            target=group[group.algorithm.eq(algo)&group.idle.eq(idle)].set_index('seed')
            baseline=group[group.algorithm.eq(base_algo)&group.idle.eq(base_idle)].set_index('seed')
            target=matched(target,baseline,'for trade-off comparisons')
            identity=dict(zip(['robots','service_time','lam'],setting),comparison=comparison,
                          algorithm=algo,idle=idle,baseline_algorithm=base_algo,baseline_idle=base_idle)
            change=pd.DataFrame(index=baseline.index)
            for metric,output,sign in [('mean_wait','completion_reduction_pct',-1),
                                       ('energy','travel_increase_pct',1),
                                       ('mission_end','mission_reduction_pct',-1)]:
                denominator=baseline[metric].where(baseline[metric].gt(0))
                change[output]=sign*100*(target[metric]/denominator-1)
            for metric in ['task_balance','tour_length_balance']:
                change[metric+'_change']=target[metric]-baseline[metric]
            for metric in TRADEOFF_MEASURES:
                change['target_'+metric]=target[metric]
                change['baseline_'+metric]=baseline[metric]
            for key,value in identity.items():
                change[key]=value
            pairs.append(change.reset_index())
            summary=dict(identity,scenarios=len(target))
            for metric in TRADEOFF_CHANGES:
                finite=change.loc[np.isfinite(change[metric]),metric]
                summary[metric+'_n']=len(finite)
                summary[metric+'_mean']=finite.mean()
                for suffix,quantile in [('q1',.25),('median',.5),('q3',.75)]:
                    summary[metric+'_'+suffix]=finite.quantile(quantile)
            valid=np.isfinite(target.mean_wait)&np.isfinite(baseline.mean_wait)&np.isfinite(target.energy)&np.isfinite(baseline.energy)
            faster=target.mean_wait.lt(baseline.mean_wait)&valid
            less_travel=target.energy.lt(baseline.energy)&valid
            summary.update(joint_valid_scenarios=int(valid.sum()),faster_scenarios=int(faster.sum()),
                less_travel_scenarios=int(less_travel.sum()),
                faster_and_more_travel_scenarios=int((faster&target.energy.gt(baseline.energy)).sum()),
                faster_and_less_travel_scenarios=int((faster&less_travel).sum()))
            summaries.append(summary)
    pair_columns=['seed',*TRADEOFF_GROUP,*TRADEOFF_CHANGES,
                  *['target_'+m for m in TRADEOFF_MEASURES],*['baseline_'+m for m in TRADEOFF_MEASURES]]
    summary_columns=[*TRADEOFF_GROUP,'scenarios',
        *[m+'_'+suffix for m in TRADEOFF_CHANGES for suffix in ['n','mean','q1','median','q3']],
        'joint_valid_scenarios','faster_scenarios','less_travel_scenarios',
        'faster_and_more_travel_scenarios','faster_and_less_travel_scenarios']
    return (pd.concat(pairs,ignore_index=True)[pair_columns] if pairs else pd.DataFrame(columns=pair_columns),
            pd.DataFrame(summaries,columns=summary_columns))


def research_summary(prepared, output):
    runs,tasks,_,meta=load(prepared,with_metadata=True)
    data=analysis_runs(runs,tasks)
    tables=build_summaries(data)
    pairs,summary=tradeoff_comparisons(data)
    tables['paired_configuration_changes']=pairs
    tables['tradeoff_summary']=summary
    out=Path(output)/'research';out.mkdir(parents=True,exist_ok=True)
    for name,table in tables.items():
        table.to_csv(out/f'{name}.csv',index=False)
    import json
    (out/'meta.json').write_text(json.dumps(dict(
        prepared_sha256=meta['prepared_sha256'],baseline_service_time=int(data.service_time.min()),
        bootstrap=dict(draws=5000,seed=2026,interval='pointwise 95% percentile interval of scenario means'),
        coverage='n is the finite observation or paired-change count; scenarios is total expected coverage',
        shared_cluster_rate='fraction of clusters with >=2 low-level tasks completed by >=2 robots; no eligible clusters is missing',
        service_changes='target minus lowest service duration; whole-system regime effects, not isolated benefits of collaboration',
        configuration_changes='per-seed percent change; cluster sharing uses percentage points; nonpositive percentage baselines excluded',
        tradeoff_changes='completion/mission reduction positive means faster; travel increase positive means more travel. Balance changes are target minus baseline in Jain index units. Quartiles describe scenario variation, not confidence intervals.',
        mission_duration='mission_end: time through final depot return',
        joint_counts='strict faster/less-travel counts exclude ties; joint_valid_scenarios is the complete paired denominator',
        contrasts='vs_greedy_home combines algorithm/policy effects; vs_same_algorithm_home isolates policy with algorithm fixed'),indent=2)+'\n')
    print(f'Wrote research summaries only to {out}')
    return tables


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    add_study_arguments(parser,filters=False)
    args=parser.parse_args()
    try:
        study=study_from_args(args)
        research_summary(study.prepared,study.final)
    except (ValueError,FileNotFoundError) as exc:
        parser.error(str(exc))


if __name__=='__main__': main()
