"""Enrich saved service-study exports and plot paired service-time baselines."""
import argparse
import hashlib
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
from scripts.collaboration_metrics import INSTANCE_COLUMNS, enrich, instance_of
from scripts.collect import write_csv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--results', default='results/six_series_service_0_20')
    args = ap.parse_args()
    src = Path(args.results)
    out = src / 'collaboration_analysis'
    out.mkdir(exist_ok=True)
    meta = json.loads((src/'meta.json').read_text())
    expected = meta.get('code_sha256', {}).get('mrta/problem.py')
    if expected != hashlib.sha256(Path('mrta/problem.py').read_bytes()).hexdigest():
        raise ValueError('Cannot reconstruct cluster IDs: scenario generator hash differs or is missing')
    runs = pd.read_csv(src/'runs.csv').to_dict('records')
    tasks = {k:g.to_dict('records') for k,g in pd.read_csv(src/'tasks.csv').groupby('run')}
    robots = {k:g.to_dict('records') for k,g in pd.read_csv(src/'robots.csv').groupby('run')}
    instances = {}
    for row in runs:
        key = tuple(row[k] for k in INSTANCE_COLUMNS)
        if key not in instances:
            instances[key] = instance_of(row)
        rid = row['run']
        enrich(row, robots[rid], tasks[rid], instances[key])
        if not row['metrics_complete']:
            raise ValueError(f'Incomplete run {rid}')
    all_robots = [r for rs in robots.values() for r in rs]
    all_tasks = [t for ts in tasks.values() for t in ts]
    for name, data in [('runs', runs), ('robots', all_robots), ('tasks', all_tasks)]:
        write_csv(out/f'{name}.csv', data)
    df = pd.DataFrame(runs)
    df['configuration'] = df.algorithm + ' + ' + df.idle
    keys = ['configuration','robots','lam','service_time']
    metrics = ['shared_cluster_rate','mean_wait','p90_completion','max_completion','energy','objective']
    summary = df.groupby(keys)[metrics].agg(['mean','std','count'])
    summary.to_csv(out/'summary_by_setting.csv')
    means = df.groupby(keys)[metrics].mean().reset_index()
    paired = df.pivot(index=['seed','configuration','robots','lam'], columns='service_time', values=metrics)
    if {0,20}.issubset(set(df.service_time)):
        delta = pd.DataFrame({m:paired[m][20]-paired[m][0] for m in metrics})
        delta.to_csv(out/'paired_changes_20_minus_0.csv')
        delta.groupby(['configuration','robots','lam']).agg(['mean','std','count']).to_csv(out/'paired_summary.csv')
    plt.rcParams.update({'font.size':9})
    labels = ['Shared clusters (%)','Mean completion time','P90 completion time','Maximum completion time','Travel energy','Objective J']
    for fleet in sorted(df.robots.unique()):
        fig, axes = plt.subplots(3,2,figsize=(15,13),constrained_layout=True)
        for ax,metric,label in zip(axes.flat,metrics,labels):
            for idx,(config, group) in enumerate(means[means.robots==fleet].groupby('configuration')):
                for duration, g in group.groupby('service_time'):
                    g=g.sort_values('lam')
                    ax.plot(g.lam, g[metric]*(100 if metric=='shared_cluster_rate' else 1),
                            color=f'C{idx}',linestyle='--' if duration==0 else '-',
                            label=f'{config}; service {duration}')
            ax.set(xlabel='Energy weight λ',ylabel=label)
            ax.grid(alpha=.2)
        handles, names=axes.flat[0].get_legend_handles_labels()
        fig.legend(handles,names,loc='outside lower center',ncol=3,fontsize=8)
        fig.suptitle(f'{fleet} robots · per-run metrics averaged across scenario seeds')
        fig.savefig(out/f'baseline_{fleet}_robots.png',dpi=160)
        plt.close(fig)
    rb = pd.DataFrame(all_robots).merge(df[['run',*keys]],on='run')
    rb.groupby(keys+['robot'])[['low_tasks','own_discovered_tasks','other_discovered_tasks']].mean().to_csv(out/'robot_summary.csv')
    for (fleet,lam), group in rb.groupby(['robots','lam']):
        configs=sorted(group.configuration.unique()); durations=sorted(group.service_time.unique())
        fig,axes=plt.subplots(len(configs),len(durations),figsize=(12,16),sharey=True,squeeze=False,constrained_layout=True)
        for i,config in enumerate(configs):
            for j,duration in enumerate(durations):
                g=group[(group.configuration==config)&(group.service_time==duration)].groupby('robot')[['own_discovered_tasks','other_discovered_tasks']].mean()
                ax=axes[i,j]
                ax.bar(g.index,g.own_discovered_tasks,label='Own discoveries',color='#397ca5')
                ax.bar(g.index,g.other_discovered_tasks,bottom=g.own_discovered_tasks,label="Others’ discoveries",color='#e2a04a')
                ax.set(title=f'{config} · service {duration}',xlabel='Robot ID',ylabel='Mean low-level tasks',xticks=g.index)
        fig.suptitle(f'{fleet} robots · λ={lam} · fixed robot IDs across seeds')
        fig.legend(*axes[0,0].get_legend_handles_labels(),loc='outside lower center',ncol=2)
        fig.savefig(out/f'robot_work_{fleet}_lambda_{lam:g}.png',dpi=120)
        plt.close(fig)
    source_hashes = {n: hashlib.sha256((src/n).read_bytes()).hexdigest()
                     for n in ['runs.csv', 'robots.csv', 'tasks.csv', 'meta.json']}
    (out/'analysis_meta.json').write_text(json.dumps({
        'source': str(src),
        'source_hashes': source_hashes,
        'p90': 'linear interpolation, all H and L task completion times within each run',
        'shared_cluster_rate': 'fraction among clusters with at least two L tasks; undefined if none',
        'summary': 'equal weight per run; comparisons separated by lambda and fleet; robot IDs not ranked',
    }, indent=2))
    print(means.groupby(['configuration','service_time']).shared_cluster_rate.mean().to_string())
    print(f'Wrote enriched data, summaries and plots to {out}')

if __name__ == '__main__':
    main()
