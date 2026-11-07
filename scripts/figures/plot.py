"""One plotting workflow for the four current results, using results/prepared only.

python -m scripts.figures.plot
Preparation is separate: python -m scripts.data.prepare
"""
import argparse
import hashlib
import math
from itertools import cycle
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np
import pandas as pd

from scripts.data.prepare import load
from scripts.data.study_config import ROOT, series_for, add_study_arguments, study_from_args
from scripts.data.study_config import KEYS, MEAN_COMPLETION, TOTAL_TRAVEL, TASK_BALANCE, PICKUP_RATE, ALGORITHM_NAMES

OUT = ROOT / 'results/final'
SETTING = ['service_time', 'algorithm', 'idle', 'lam']
MARKER_SHAPES = ['o', 's', '^', 'D', 'v', 'P', 'X', 'h', '*']
FIGURES = ['01_tradeoff', '02_completion_time_boxplots', '03_total_fleet_tour_length_boxplots',
           '04a_task_balance', '04b_cross_robot_pickup_rate', '05_ranked_robot_travel', '06_ranked_robot_tasks']

def write_results_readme(settings, prepared, out, figure_names):
    """Keep the generated output index short and specific to this study."""
    titles = dict(zip(FIGURES, ['Performance trade-off','Task completion times','Fleet travel',
        'Task balance','Cross-robot pickup rate','Ranked robot travel','Ranked task counts']))
    main_rows=[]
    supplementary_rows=[]
    for stem in figure_names:
        title=titles.get(stem, 'Aligned tasks and travel · service '+stem.rsplit('_',1)[-1])
        rows=supplementary_rows if stem in FIGURES[5:] else main_rows
        rows.append(f"| {title} | [PNG]({stem}.png) · [SVG]({stem}.svg) |")
    text=(f"# {settings['name']}: results\n\n"
          f"{settings['robots']} robots · {len(settings['seeds'])} matched scenarios\n\n"
          f"Service durations: {settings['services']} · λ: {settings['lambdas']}\n\n"
          f"Trade-off: {len(settings['configurations'])} configurations. Detailed figures: {len(settings['detailed_configurations'])}.\n\n"
          "## Main figures\n\n| Figure | Files |\n| --- | --- |\n"+'\n'.join(main_rows)+'\n\n'
          "## Supplementary figures\n\n| Figure | Files |\n| --- | --- |\n"+'\n'.join(supplementary_rows)+'\n\n'
          "Trade-off points are means; whiskers show one scenario standard deviation. "
          "Boxplot lines show means; boxes show the middle 50%. Y-axes fit all whiskers and means with minimal padding; outlier dots are omitted. Collaboration bands show variation, not confidence intervals.\n\n"
          "Rank colors identify within-mission ranks. Aligned panels share task ranks. "
          "Task labels show mean collaboration (% of low-level tasks); travel labels show "
          "mean robots completing at least one task. Hatching marks cross-robot pickups.\n\n"
          "CSV files retain plotted values and paired service changes; undefined rates stay missing. "
          "Paired-table pickup share uses all tasks, unlike the pickup-rate figure.\n\n"
          f"Prepared source: `{prepared}`. See its `meta.json` for settings, coverage and hashes. "
          "`manifest.json` records figure hashes. Repository instructions are in `docs/experiments.md`.\n")
    (Path(out)/'README.md').write_text(text)


def draw_tradeoff(stats, series, settings, out):
    services = settings['services']
    markers = dict(zip(settings['lambdas'], cycle(MARKER_SHAPES)))
    cols = min(3, len(services)); rows = math.ceil(len(services)/cols)
    fig, axes = plt.subplots(rows, cols, figsize=(max(10,6*cols), 7.2*rows), squeeze=False)
    for ax in axes.flat[len(services):]: ax.set_visible(False)
    for ax, service in zip(axes.flat, services):
        panel = stats[stats.service_time.eq(service)]
        for algo, idle, label, color, style, _ in series:
            q = panel[panel.algorithm.eq(algo) & panel.idle.eq(idle)].sort_values('lam')
            ax.errorbar(q.travel, q.completion,
                        xerr=q.travel_sd,
                        yerr=q.completion_sd,
                        fmt='none', ecolor=color, alpha=.22, elinewidth=.8, zorder=1)
            ax.plot(q.travel, q.completion, color=color, linestyle=style, lw=1.7)
            for row in q.itertuples():
                ax.scatter(row.travel, row.completion, color=color,
                           marker=markers[row.lam], s=29, zorder=3)
        # Fit each service panel to its observations, including the full whiskers.
        lower=(panel.travel-panel.travel_sd).min()
        upper=(panel.travel+panel.travel_sd).max()
        padding=max((upper-lower)*.04,1)
        ax.set_xlim(max(0,lower-padding),upper+padding)
        ax.set_title(f'Service time {service}', loc='left', fontweight='bold', fontsize=13, pad=12)
        ax.set_xlabel('Fleet travel (moves)', fontsize=11)
        ax.set_ylabel('Mean completion time', fontsize=11)
        ax.grid(alpha=.15)
        ax.spines[['top', 'right']].set_visible(False)
        ax.set_ylim(bottom=0)
    fig.suptitle('Completion time vs travel',y=.975,fontsize=18,fontweight='bold')
    fig.text(.5,.908,f"{settings['robots']} robots · {len(settings['seeds'])} matched scenarios",
             ha='center',fontsize=11)
    fig.text(.5,.865,'Mean ± 1 SD · Panel scales differ',
             ha='center',fontsize=10,color='#505a64')
    # Algorithm headings avoid repeating long names for every policy.
    algorithms=list(dict.fromkeys(row[0] for row in series))
    centers=np.linspace(.19,.81,len(algorithms)) if len(algorithms)>1 else [.5]
    policy_labels={'home':'Home','pseudo_depot':'Pseudo-depot','pseudo_depot_used':'Pseudo-depot (used only)'}
    for center,algorithm in zip(centers,algorithms):
        handles=[Line2D([],[],color=color,linestyle=style,lw=2,label=policy_labels[idle])
                 for algo,idle,label,color,style,_ in series if algo==algorithm]
        fig.legend(handles=handles,title=ALGORITHM_NAMES[algorithm],loc='upper center',
                   bbox_to_anchor=(center,.215),frameon=False,fontsize=10,title_fontsize=11,
                   handlelength=2.7,labelspacing=.6)
    lambdas=[Line2D([],[],color='#4d5660',marker=marker,linestyle='none',label=f'λ = {value:g}')
             for value,marker in markers.items()]
    fig.legend(handles=lambdas,loc='lower center',bbox_to_anchor=(.5,.012),
               ncol=min(6,len(lambdas)),frameon=False,fontsize=10,columnspacing=2)
    fig.subplots_adjust(left=.065,right=.985,top=.78,bottom=.30,wspace=.28,hspace=.4)
    fig.savefig(out / '01_tradeoff.png', dpi=180, facecolor='white')
    fig.savefig(out / '01_tradeoff.svg', facecolor='white')
    plt.close(fig)

def draw_boxes(data, column, metric, title, ylabel, subtitle, settings, series, out):
    services, lambdas = settings['services'], settings['lambdas']
    fig, axes = plt.subplots(len(services), 1, figsize=(14, max(6,4*len(services)+1)), squeeze=False)
    group_spacing = .78
    step = .70/len(series)
    stats = []
    for ax, service in zip(axes.flat, services):
        panel = data[data.service_time.eq(service)]
        for j, (algo, idle, label, color, *_) in enumerate(series):
            arrays, positions = [], []
            for k, lam in enumerate(lambdas):
                q = panel[panel.algorithm.eq(algo) & panel.idle.eq(idle) & panel.lam.eq(lam)]
                if set(q.seed) != set(settings['seeds']):
                    raise ValueError('Each box must include all matching scenario seeds')
                v = q[column].to_numpy()
                if not np.isfinite(v).all():
                    raise ValueError('Missing observations')
                arrays.append(v)
                positions.append(k * group_spacing + (j - (len(series)-1)/2) * step)
                q1, median, q3 = np.quantile(v, [.25, .5, .75])
                stats.append(dict(service_time=service, algorithm=algo, idle=idle, lam=lam,
                                  metric=metric, observations=len(v), scenarios=len(settings['seeds']),
                                  q1=q1, mean=float(v.mean()), median=median, q3=q3))
            boxes = ax.boxplot(arrays, positions=positions, widths=step*.985, patch_artist=True,
                               whis=1.5, showfliers=False, manage_ticks=False, showmeans=True, meanline=True,
                               medianprops=dict(visible=False),
                               meanprops=dict(color='#20262d',linestyle='-',linewidth=1.3),
                               boxprops=dict(edgecolor=color, linewidth=.7),
                               whiskerprops=dict(color=color, linewidth=.8),
                               capprops=dict(color=color, linewidth=.8))
            for box in boxes['boxes']:
                box.set_facecolor(color)
                box.set_alpha(.75)
        ax.set_xticks(np.arange(len(lambdas))*group_spacing, [f'{lam:g}' for lam in lambdas])
        ax.set_xlim(-.45, (len(lambdas)-1)*group_spacing + .45)
        # Fit the displayed whiskers and means, with minimal breathing room.
        extent=np.concatenate([np.asarray(line.get_ydata(),dtype=float)
                               for line in ax.lines if line.get_visible()])
        lower,upper=extent.min(),extent.max()
        padding=max((upper-lower)*.025,1)
        ax.set_ylim(max(0,lower-padding),upper+padding)
        ax.set_xlabel('λ (travel weight)', fontsize=11)
        ax.set_ylabel(ylabel, fontsize=11)
        ax.set_title(f'Service time {service}', loc='left', fontweight='bold', fontsize=13, pad=9)
        ax.tick_params(labelsize=11)
        ax.grid(axis='y', alpha=.17)
        ax.set_axisbelow(True)
        ax.spines[['top', 'right']].set_visible(False)
    fig.suptitle(title,y=.98,fontsize=18,fontweight='bold')
    fig.text(.5,.94,f"{settings['robots']} robots · {len(settings['seeds'])} matched scenarios · Panel scales differ",
             ha='center',fontsize=11)
    fig.text(.5,.913,subtitle,ha='center',fontsize=10,color='#505a64')
    handles=[Patch(facecolor=color,label=label.replace(' + ',' · '))
             for algo,idle,label,color,*_ in series]
    fig.legend(handles=handles,loc='lower center',bbox_to_anchor=(.5,.063),
               ncol=min(3,len(handles)),frameon=False,fontsize=10,columnspacing=2,labelspacing=.7)
    fig.text(.5,.034,'Line: mean · Box: middle 50% · Whiskers: within 1.5 × IQR',
             ha='center',fontsize=10,color='#505a64')
    fig.subplots_adjust(left=.075,right=.985,top=.86,bottom=.16,hspace=.45)
    fig.savefig(out / f'{metric}.png', dpi=170, facecolor='white')
    fig.savefig(out / f'{metric}.svg', facecolor='white')
    plt.close(fig)
    return stats

def draw_collaboration(summary, metric, title, subtitle, ylabel, settings, series, out, fairness=False, filename=None):
    colors = {0: '#2779ad', 20: '#23846c', 60: '#ce6b31'}
    styles = {0: ('-', 'o'), 20: ('-.', '^'), 60: ('--', 's')}
    services, lambdas = settings['services'], settings['lambdas']
    palette = cycle(['#7d62b2','#b88825','#338fa2','#a4577d','#65758b'])
    shapes = cycle([('-.','^'),(':','D'),('--','v'),('-','P')])
    for value in services:
        if value not in colors: colors[value] = next(palette)
        if value not in styles: styles[value] = next(shapes)
    with plt.rc_context({'font.size': 11, 'axes.spines.top': False,
                         'axes.spines.right': False, 'svg.fonttype': 'none'}):
        cols = min(3,len(series)); rows = math.ceil(len(series)/cols)
        fig, axes = plt.subplots(rows, cols, figsize=(max(10,14*cols/3),max(6,4.3*rows)), sharex=True, sharey=True, squeeze=False)
        for ax in axes.flat[len(series):]: ax.set_visible(False)
        x = np.arange(len(lambdas))
        for ax, (algo, idle, label, *_) in zip(axes.flat, series):
            for service in services:
                q = summary[(summary.algorithm == algo) & (summary.idle == idle)
                            & summary.service_time.eq(service) & summary.metric.eq(metric)]
                q = q.set_index('lam').loc[lambdas]
                line, marker = styles[service]
                if len(lambdas) == 1:
                    valid = q['mean'].notna().to_numpy()
                    if valid.any():
                        mid = q['mean'].to_numpy()[valid]
                        # The mean need not lie inside the quartiles.
                        ax.vlines(x[valid],q.q1.to_numpy()[valid],q.q3.to_numpy()[valid],
                                  color=colors[service],lw=1.8)
                        ax.plot(x[valid],mid,linestyle='none',marker=marker,
                                color=colors[service],markersize=5.5)
                else:
                    ax.fill_between(x, q.q1.to_numpy(), q.q3.to_numpy(),
                                    color=colors[service], alpha=.18, linewidth=0)
                    ax.plot(x, q['mean'].to_numpy(), color=colors[service],
                            linestyle=line, marker=marker, lw=2.2, markersize=5.5)
            ax.set_title(label, loc='left', fontsize=11.5, fontweight='bold', pad=12)
            ax.set_xticks(x, [f'{lam:g}' for lam in lambdas])
            ax.tick_params(axis='x', labelbottom=True)
            ax.set_xlim(-.15, len(lambdas) - .85)
            if fairness:
                lower = 1/settings['robots']
                ax.set_ylim(max(0,lower-.02),1.02)
                ticks = sorted({t for t in [lower,.25,.5,.75,1] if t>=lower})
                ax.set_yticks(ticks,[f'{v:g}' for v in ticks])
            else:
                ax.set_ylim(-2, 102)
                ax.set_yticks([0, 25, 50, 75, 100])
            ax.grid(axis='y', color='#cdd3d8', alpha=.55, lw=.65)
            ax.set_axisbelow(True)
        for ax in axes[:, 0]:
            ax.set_ylabel(ylabel)
        for ax in axes[-1, :]:
            ax.set_xlabel('λ (travel weight)')
        fig.suptitle(title,y=.98,fontsize=18,fontweight='bold')
        fig.text(.5,.935,f"{settings['robots']} robots · {len(settings['seeds'])} matched scenarios",
                 ha='center',fontsize=11)
        fig.text(.5,.90,subtitle,ha='center',fontsize=10,color='#505a64')
        handles=[Line2D([],[],color=colors[service],lw=2.2,linestyle=styles[service][0],
                        marker=styles[service][1],label=f'{service}') for service in services]
        fig.legend(handles=handles,title='Service time',loc='lower center',bbox_to_anchor=(.5,.045),
                   ncol=min(6,len(handles)),frameon=False,fontsize=11,title_fontsize=10)
        spread='Bars' if len(lambdas)==1 else 'Shading'
        fig.text(.5,.018,f"Mean · {spread}: middle 50% · λ settings equally spaced",
                 ha='center',fontsize=10,color='#505a64')
        legend_rows=math.ceil(len(services)/6)
        fig.subplots_adjust(left=.07,right=.985,bottom=.19+.03*(legend_rows-1),top=.81,wspace=.23,hspace=.45)
        fig.savefig(out / f'{filename or metric}.png', dpi=180, facecolor='white')
        fig.savefig(out / f'{filename or metric}.svg', facecolor='white')
        plt.close(fig)


def ranked_travel_values(robots):
    """Rank travel within each mission, then average each rank across scenarios."""
    ranked = robots.copy()
    ranked['used'] = (ranked.solid+ranked.pickups).gt(0)
    ranked['rank'] = ranked.groupby(KEYS).travel.rank(method='first', ascending=False).astype(int)
    return ranked.groupby(SETTING+['rank']).agg(mean=('travel','mean'),scenarios=('robot','size'),used_fraction=('used','mean')).reset_index()


def ranked_task_values(robots):
    """Include idle robots; break equal task counts by robot ID within each mission."""
    ranked = robots.sort_values(KEYS+['robot']).copy()
    ranked['total'] = ranked.solid + ranked.pickups
    ranked['used'] = ranked.total.gt(0)
    ranked['rank'] = ranked.groupby(KEYS).total.rank(method='first',ascending=False).astype(int)
    aggregation = dict(solid=('solid','mean'), pickups=('pickups','mean'), scenarios=('robot','size'),used_fraction=('used','mean'))
    if 'travel' in ranked:
        aggregation['travel'] = ('travel','mean')
    return ranked.groupby(SETTING+['rank']).agg(**aggregation).reset_index()


ROBOT_RANK_COLORS = ['#64a5d2', '#edaa62', '#79b894', '#bb91c5',
                     '#e58686', '#c6bb68', '#85c4c7', '#a59c90']


def rank_color(rank, fleet):
    """One distinct color per within-mission robot rank, shared by all panels."""
    if fleet <= len(ROBOT_RANK_COLORS):
        return to_rgb(ROBOT_RANK_COLORS[int(rank)-1])
    return plt.get_cmap('turbo')((rank-1)/max(1,fleet-1))[:3]


def draw_ranked_travel(values, settings, series, out, task_counts=False, aligned=False, bar_metrics=None):
    services, lambdas = settings['services'], settings['lambdas']
    if aligned and len(services)>1:
        stems = []
        for service in services:
            stems += draw_ranked_travel(values,{**settings,'services':[service]},series,out,aligned=True,bar_metrics=bar_metrics)
        return stems
    columns = 1
    fig, axes = plt.subplots(2 if aligned else len(services), columns,
        figsize=(18 if aligned else 16, 12 if aligned else 4.6*len(services)+2), squeeze=False)
    step = .96/len(series)
    for r, service in enumerate(services):
        panel = values[values.service_time.eq(service)]
        for c in range(2 if aligned else 1):
            ax = axes[c,0] if aligned else axes[r,0]
            show_tasks = c==0 if aligned else task_counts
            observations = panel
            for j, (algo, idle, label, color, *_) in enumerate(series):
                for k, lam in enumerate(lambdas):
                    q = observations[observations.algorithm.eq(algo) & observations.idle.eq(idle) & observations.lam.eq(lam)]
                    q = q.sort_values('rank')
                    bottom = 0
                    for row in q.to_dict('records'):
                        segments = ([(row['solid'],None),(row['pickups'],'///')] if show_tasks
                                    else [(row['travel'] if aligned else row['mean'],None)])
                        shade = rank_color(row['rank'],settings['robots'])
                        for height, hatch in segments:
                            # Lighter pickup fill makes the thick black pattern legible.
                            fill = tuple(.45+.55*v for v in shade) if hatch else shade
                            with plt.rc_context({'hatch.linewidth':1.5}):
                                ax.bar(k+(j-(len(series)-1)/2)*step,height,bottom=bottom,
                                       width=step*.98,color=fill,edgecolor='#171717' if hatch else '#4b5054',
                                       linewidth=.55,hatch=hatch)
                            bottom += height
                    label = f"{q.used_fraction.sum():.1f}"
                    if show_tasks:
                        metric = bar_metrics[bar_metrics.service_time.eq(service) & bar_metrics.algorithm.eq(algo)
                                             & bar_metrics.idle.eq(idle) & bar_metrics.lam.eq(lam)].iloc[0]
                        label = f"{metric.mean_collaboration:.1f}%" if pd.notna(metric.mean_collaboration) else 'N/A'
                    ax.annotate(label,(k+(j-(len(series)-1)/2)*step,bottom),
                                xytext=(0,4),textcoords='offset points',ha='center',va='bottom',
                                fontsize=8,color='#20272b')
            ax.set(ylabel='Mean tasks completed' if show_tasks else 'Mean fleet travel (moves)',
                   xlabel='λ (travel weight)', ylim=(0,None))
            panel_title = ('Tasks' if show_tasks else 'Travel') if aligned else f'Service time {service}'
            label_description = 'Labels: mean collaboration (%)' if show_tasks else 'Labels: mean robots used'
            ax.set_title(panel_title+'\n'+label_description,pad=12,fontsize=11,linespacing=1.5)
            if show_tasks:
                maximum = panel.groupby(['algorithm','idle','lam'])[['solid','pickups']].sum().sum(axis=1).max()
                ax.set_ylim(0,max(1,maximum)*1.1)
            ax.set_xticks(range(len(lambdas)),[f'λ = {v:g}' for v in lambdas])
            ax.tick_params(axis='x',which='major',pad=19,length=0)
            # Bar numbers identify configurations independently of robot rank shades.
            for k in range(len(lambdas)):
                for j in range(len(series)):
                    ax.text(k+(j-(len(series)-1)/2)*step,-.025,str(j+1),
                            transform=ax.get_xaxis_transform(),ha='center',va='top',fontsize=8,color='#303740')
            ax.set_xlim(-.55,len(lambdas)-.45)
            ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
            ax.spines[['top','right']].set_visible(False)
    title = (f"Tasks and travel · service time {services[0]}" if aligned else
             'Ranked task counts and cross-robot pickups' if task_counts else 'Ranked per-robot travel breakdown')
    fig.suptitle(title,fontsize=20,y=.975)
    fig.text(.5,.943,f"{settings['robots']} robots · {len(settings['seeds'])} matched scenarios",ha='center',fontsize=11)
    # One key for configuration numbers, robot ranks, pickup pattern and bar labels.
    handles = [Patch(facecolor='none',edgecolor='none',label=f'{j+1}. {row[2]}') for j,row in enumerate(series)]
    handles += [Patch(facecolor=rank_color(rank,settings['robots']),label=f'Rank {rank}')
                for rank in range(1,settings['robots']+1)]
    if task_counts or aligned:
        with plt.rc_context({'hatch.linewidth':1.5}):
            handles.append(Patch(facecolor='white',edgecolor='#171717',hatch='///',label='Cross-robot pickup'))
    explanation = 'Robot rank: busiest first' + (' · Same ranks in both panels' if aligned else '')
    fig.legend(handles=handles,loc='lower center',bbox_to_anchor=(.5,.025),
               ncol=min(5,len(handles)),frameon=False,fontsize=10,
               title=explanation,title_fontsize=10,columnspacing=1.5,labelspacing=.6)
    fig.subplots_adjust(top=.865,bottom=.205,hspace=.65,wspace=.18,left=.075,right=.985)
    stem = f'07_aligned_tasks_and_travel_service_{services[0]:g}' if aligned else '06_ranked_robot_tasks' if task_counts else '05_ranked_robot_travel'
    for ext in ['png','svg']:
        fig.savefig(out/f'{stem}.{ext}',facecolor='white')
    plt.close(fig)
    return [stem]


def paired_service_comparisons(robots, settings):
    """Pair by scenario; travel concentration uses the two busiest TASK robots."""
    metrics = ['work_concentration','travel_concentration','pickup_share']
    records = []
    for key, group in robots.groupby(KEYS):
        ranked = group.assign(total=group.solid+group.pickups).sort_values(
            ['total','robot'],ascending=[False,True])
        top = ranked.head(2)
        tasks = ranked.total.sum()
        travel = ranked.travel.sum()
        records.append(dict(zip(KEYS,key),
            work_concentration=top.total.sum()/tasks if tasks else np.nan,
            travel_concentration=top.travel.sum()/travel if travel else np.nan,
            pickup_share=ranked.pickups.sum()/tasks if tasks else np.nan))
    per_scenario = pd.DataFrame(records)
    pair_keys = [k for k in KEYS if k != 'service_time']
    baseline_service = min(settings['services'])
    baseline = per_scenario[per_scenario.service_time.eq(baseline_service)].set_index(pair_keys)[metrics]
    changes = []
    for service in sorted(settings['services']):
        if service == baseline_service:
            continue
        current = per_scenario[per_scenario.service_time.eq(service)].set_index(pair_keys)[metrics]
        if not current.index.is_unique or not baseline.index.is_unique or set(current.index)!=set(baseline.index):
            raise ValueError('Missing or duplicate paired service scenarios')
        delta = ((current.reindex(baseline.index)-baseline)*100).reset_index()
        delta['service_time'] = service
        delta['baseline_service_time'] = baseline_service
        changes.append(delta)
    pairs = pd.concat(changes,ignore_index=True) if changes else pd.DataFrame(
        columns=pair_keys+metrics+['service_time','baseline_service_time'])
    long = pairs.melt(id_vars=KEYS+['baseline_service_time'],value_vars=metrics,
                      var_name='metric',value_name='change_pp')
    summary_keys = ['robots','algorithm','idle','lam','service_time','baseline_service_time','metric']
    if long.empty:
        summary = pd.DataFrame(columns=summary_keys+['n','valid_pairs','mean','minimum','q1','median','q3','maximum'])
    else:
        summary = long.groupby(summary_keys).change_pp.agg(n='size',valid_pairs='count',mean='mean',
            minimum='min',q1=lambda x:x.quantile(.25),median='median',
            q3=lambda x:x.quantile(.75),maximum='max').reset_index()
    return per_scenario,pairs,summary


def plot(prepared=None, output=None):
    prepared = Path(prepared) if prepared is not None else ROOT/'results/prepared'
    out = Path(output) if output is not None else OUT
    runs,tasks,robots,meta = load(prepared,with_metadata=True)
    settings = meta['settings']
    series = series_for(settings['configurations'])
    detailed = series_for(settings['detailed_configurations'])
    out.mkdir(parents=True,exist_ok=True)
    stats=runs.groupby(SETTING).agg(n=('seed','size'),travel=('energy','mean'),completion=('mean_wait','mean'),
        travel_sd=('energy',lambda x:x.std(ddof=1) if len(x)>1 else 0),
        completion_sd=('mean_wait',lambda x:x.std(ddof=1) if len(x)>1 else 0)).reset_index()
    stats.to_csv(out/'tradeoff_values.csv',index=False)
    draw_tradeoff(stats,series,settings,out)
    chosen=runs[runs.detailed_records.eq(True)]
    count=len(settings['seeds'])
    box_stats=draw_boxes(tasks,'completion','02_completion_time_boxplots','Task completion times','Task completion time',
        'High- and low-level tasks · Time from mission start',settings,detailed,out)
    box_stats+=draw_boxes(chosen,'energy','03_total_fleet_tour_length_boxplots','Fleet travel','Fleet travel (moves)',
        'One fleet total per scenario · Includes idle travel and depot return',settings,detailed,out)
    pd.DataFrame(box_stats).to_csv(out/'boxplot_values.csv',index=False)
    long=chosen.rename(columns={'cross_robot_pickup_rate':'collaboration'}).melt(
        id_vars=KEYS,value_vars=['task_balance','collaboration'],var_name='metric',value_name='value')
    summary=long.groupby([*SETTING,'metric']).value.agg(n='size',valid_scenarios='count',
        q1=lambda x:x.quantile(.25),mean='mean',median='median',q3=lambda x:x.quantile(.75)).reset_index()
    if not summary.n.eq(count).all():raise ValueError('Missing matching scenarios in collaboration summaries')
    summary.to_csv(out/'collaboration_values.csv',index=False)
    fleet=settings['robots']
    draw_collaboration(summary,'task_balance','Task balance',
        'All tasks and robots included · 1 = even split',
        TASK_BALANCE,settings,detailed,out,fairness=True,filename='04a_task_balance')
    draw_collaboration(summary,'collaboration','Cross-robot pickups',
        'Low-level tasks completed by another robot',
        'Pickup rate (%)',settings,detailed,out,filename='04b_cross_robot_pickup_rate')
    ranked = ranked_travel_values(robots)
    ranked.to_csv(out/'ranked_robot_travel_values.csv',index=False)
    draw_ranked_travel(ranked,settings,detailed,out)
    ranked_tasks = ranked_task_values(robots)
    ranked_tasks.to_csv(out/'ranked_robot_task_values.csv',index=False)
    bar_metrics = chosen.groupby(SETTING).agg(mean_collaboration=('cross_robot_pickup_rate','mean'),
        valid_scenarios=('cross_robot_pickup_rate','count')).reset_index()
    bar_metrics.to_csv(out/'task_bar_collaboration_values.csv',index=False)
    draw_ranked_travel(ranked_tasks,settings,detailed,out,task_counts=True,bar_metrics=bar_metrics)
    ranked_tasks.to_csv(out/'aligned_task_travel_values.csv',index=False)
    aligned_figures = draw_ranked_travel(ranked_tasks,settings,detailed,out,aligned=True,bar_metrics=bar_metrics)
    service_metrics, service_pairs, service_summary = paired_service_comparisons(robots,settings)
    for name, table in [('service_comparison_metrics',service_metrics),
                        ('paired_service_changes',service_pairs),('paired_service_summary',service_summary)]:
        table.to_csv(out/f'{name}.csv',index=False)
    ordered_figures=FIGURES[:5]+aligned_figures+FIGURES[5:]
    manifest=[dict(file=name+ext,source=str(prepared),sha256=hashlib.sha256((out/(name+ext)).read_bytes()).hexdigest())
              for name in ordered_figures for ext in ['.png','.svg']]
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    write_results_readme(settings,prepared,out,ordered_figures)
    print(f'Generated four results and supplements ({len(FIGURES)+len(aligned_figures)} PNG/SVG pairs) in {out}')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    add_study_arguments(parser,filters=False)
    args=parser.parse_args()
    try:
        study=study_from_args(args)
        plot(study.prepared,study.final)
    except (ValueError, FileNotFoundError) as exc:
        parser.error(str(exc))


if __name__=='__main__':main()
