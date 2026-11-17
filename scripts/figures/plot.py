"""Plot prepared results and the separate trade-off sweep when configured.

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
from matplotlib.lines import Line2D
from matplotlib.ticker import LogLocator, MaxNLocator, NullFormatter, StrMethodFormatter
from matplotlib.patches import Patch
import numpy as np
import pandas as pd

from scripts.data.prepare import append_offline_baseline, choose_runs, load, offline_baseline_runs, source_metadata
from scripts.data.study_config import ROOT, series_for, add_study_arguments, study_definition, study_from_args
from scripts.data.study_config import KEYS, MEAN_COMPLETION, TOTAL_TRAVEL, ALGORITHM_NAMES, OFFLINE_BASELINE
from scripts.data.study_config import ALGORITHM_COLORS, POLICY_HATCHES, STYLES
from scripts.figures.budget_tradeoff import BUDGETS, TABLE_NAME
from scripts.figures.budget_comparisons import BOXPLOTS as BUDGET_BOXPLOTS
from scripts.figures.budget_comparisons import FOLDER as BUDGET_FOLDER
from scripts.figures.budget_comparisons import build_budget_comparisons
from scripts.figures.budget_collaboration import FIGURE_PREFIX as BUDGET_COLLABORATION
from scripts.figures.budget_collaboration import rank_color

OUT = ROOT / 'results/final'
SETTING = ['service_time', 'algorithm', 'idle', 'lam']
FIGURES = ['01_tradeoff', '02_completion_time_boxplots', '03_total_fleet_tour_length_boxplots',
           '04b_cross_robot_pickup_rate', '05_ranked_robot_travel', '06_ranked_robot_tasks']
ORIGINAL_BOXPLOTS = [f'{name}_original' for name in FIGURES[1:3]]

def write_results_readme(settings, prepared, out, figure_names, tradeoff_settings, tradeoff_source):
    """Keep the generated output index short and specific to this study."""
    titles = dict(zip(FIGURES, ['Performance trade-off','Task completion times','Fleet travel',
        'Cross-robot pickup rate','Ranked robot travel','Ranked task counts']))
    titles.update(zip(ORIGINAL_BOXPLOTS, ['Original task completion boxplots', 'Original fleet travel boxplots']))
    titles[BUDGET_BOXPLOTS] = 'Completion and fleet travel at the reference budgets'
    main_rows=[]
    supplementary_rows=[]
    for figure in figure_names:
        stem = Path(figure).name
        label, _, service = stem.removesuffix('_original').rpartition('_')
        title = titles.get(stem, f'Aligned tasks and travel · service {service}')
        if label + '_' == BUDGET_COLLABORATION:
            title = f'Task sharing and fleet travel by budget · service {service}'
        if stem.startswith('07_aligned_') and stem.endswith('_original'):
            title = f'Original aligned task and travel bars · service {service}'
        supplementary = (stem in FIGURES[4:] or stem.endswith('_original')
                         or (stem == FIGURES[3] and 'configuration_count' in tradeoff_settings))
        rows = supplementary_rows if supplementary else main_rows
        rows.append(f"| {title} | [PNG]({figure}.png) · [SVG]({figure}.svg) |")
    coverage = (
        f"Service durations: {settings['services']} · λ: {settings['lambdas']}\n\n"
    )
    if tradeoff_source != prepared:
        coverage = (
            f"Service durations: {settings['services']} · Detailed figures λ: {settings['lambdas']}\n\n"
            f"Trade-off λ: {tradeoff_settings['lambdas']}. Source: `{tradeoff_source}`.\n\n"
        )
    baseline_note = ''
    if settings.get('offline_baseline_source'):
        baseline_note = ("Offline Greedy + home is the reference baseline for the detailed figures. Each robot serves its own "
                         "discoveries, so its cross-robot pickup rate is zero when there are low-level tasks. "
                         "Prediction is off for the baseline.\n\n")
    tradeoff_count = tradeoff_settings.get('configuration_count', len(settings['configurations']))
    tradeoff_note = 'Trade-off points are means; whiskers show one scenario standard deviation. '
    boxplot_note = 'Boxplot lines show means; boxes show the middle 50%. Outlier dots are omitted. '
    if 'configuration_count' in tradeoff_settings:
        budgets = ', '.join(f'{budget:,}' for budget in BUDGETS[:-1]) + f', and {BUDGETS[-1]:,}'
        tradeoff_note = ("The main trade-off figure ranks algorithms by mean task completion within "
                         "each mean travel budget. The figure shows the winner and runner-up, "
                         f"and the companion table gives their exact settings at {budgets} moves. "
                         f"[Winner and runner-up table]({BUDGET_FOLDER}/{TABLE_NAME}) · "
                         f"[CSV]({BUDGET_FOLDER}/tradeoff_budget_rankings.csv)\n\n")
        boxplot_note = ("The main boxplots show scenario-level mean completion and fleet travel "
                        "for the winner and runner-up. Hatched boxes show the same algorithm's "
                        "fastest tested home setting with prediction off within the same mean "
                        "travel budget, where applicable. Lines inside boxes mark means. "
                        "Boxes show the middle 50%, and dots show observations beyond the whiskers.\n\n")
        boxplot_note += ("The collaboration bars compare the same budget-selected winner and "
                         "runner-up. The task and travel rows share the within-mission task ranks. "
                         "Hatching marks low-level tasks completed by a robot other than the discoverer.\n\n")
    text=(f"# {settings['name']}: results\n\n"
          f"{settings['robots']} robots · {len(settings['seeds'])} matched scenarios\n\n"
          f"{coverage}{baseline_note}"
          f"Trade-off: {tradeoff_count} configurations. Detailed figures: {len(settings['detailed_configurations'])}.\n\n"
          "## Main figures\n\n| Figure | Files |\n| --- | --- |\n"+'\n'.join(main_rows)+'\n\n'
          "## Supplementary figures\n\n| Figure | Files |\n| --- | --- |\n"+'\n'.join(supplementary_rows)+'\n\n'
          f"{tradeoff_note}"
          f"{boxplot_note}Collaboration bands show variation, not confidence intervals.\n\n"
          "Rank colors identify within-mission ranks. Aligned panels share task ranks. "
          "Task labels show mean collaboration (% of low-level tasks); travel labels show "
          "mean robots completing at least one task. Hatching marks cross-robot pickups.\n\n"
          "CSV files retain plotted values and paired service changes; undefined rates stay missing. "
          "Paired-table pickup share uses all tasks, unlike the pickup-rate figure.\n\n"
          f"Prepared source: `{prepared}`. See its `meta.json` for settings, coverage and hashes. "
          "`manifest.json` records figure hashes. Repository instructions are in `docs/experiments.md`.\n")
    (Path(out)/'README.md').write_text(text)


# Color identifies the algorithm; line style identifies the idle policy.
TRADEOFF_POLICIES = {'home': 'Home', 'pseudo_depot': 'Pseudo-depot', 'pseudo_depot_used': 'Used only'}
TRADEOFF_MARKERS = {'s': 'Best travel', 'D': 'Candidate trade-off', 'o': 'Best completion'}

def tradeoff_points(curve):
    ordered = curve.sort_values(['travel', 'completion', 'lam'])
    # In travel order, a point is efficient only if it improves completion.
    previous_best = ordered.completion.cummin().shift().fillna(np.inf)
    frontier = ordered[ordered.completion.lt(previous_best)]
    metrics = frontier[['travel', 'completion']]
    span = metrics.max() - metrics.min()
    balanced = ((metrics - metrics.min()) / span.replace(0, 1)).sum(axis=1)
    return frontier.iloc[[0, balanced.to_numpy().argmin(), -1]]

def draw_tradeoff(stats, series, settings, out):
    services = settings['services']
    # Use linear axes when any whisker reaches zero.
    log_completion = (stats.completion - stats.completion_sd).gt(0).all()
    cols = min(3, len(services)); rows = math.ceil(len(services)/cols)
    fig, axes = plt.subplots(rows, cols, figsize=(5*cols, 4.4*rows+.6), squeeze=False)
    for ax in axes.flat[len(services):]: ax.set_visible(False)
    for i, (ax, service) in enumerate(zip(axes.flat, services)):
        panel = stats[stats.service_time.eq(service)]
        zoom = ax.inset_axes([.57, .57, .40, .39] if service == 0 else [.51, .51, .46, .45])
        if log_completion:
            zoom.set_yscale('log')
        for algo, idle, *_ in series:
            q = panel[panel.algorithm.eq(algo) & panel.idle.eq(idle)].sort_values('lam')
            color = ALGORITHM_COLORS[algo]
            ax.errorbar(q.travel, q.completion, xerr=q.travel_sd, yerr=q.completion_sd,
                        fmt='none', ecolor=color, alpha=.13, elinewidth=.6, zorder=1)
            ax.plot(q.travel, q.completion, color=color, linestyle=STYLES[idle],
                    lw=1.15, zorder=2)
            zoom.plot(q.travel, q.completion, color=color, linestyle=STYLES[idle],
                      lw=.85)

            if q.empty:
                continue
            for marker, point in zip(TRADEOFF_MARKERS, tradeoff_points(q).itertuples()):
                for target in (ax, zoom):
                    target.plot(point.travel, point.completion, linestyle='none',
                                marker=marker, ms=3.2, markerfacecolor=color if marker == 'D' else 'white',
                                markeredgecolor=color, markeredgewidth=.7, zorder=7)

        # Magnify the lowest completion times using a window relative to each panel.
        fastest = panel.completion.min()
        zoom_height = max(fastest * .25, (panel.completion.max() - fastest) * .03, 1)
        cluster = panel[panel.completion.le(fastest + zoom_height)]
        left, right = cluster.travel.min(), cluster.travel.max()
        margin = max((right - left) * .06, 1)
        zoom.set_xlim(max(0, left - margin), right + margin)
        zoom.set_ylim(fastest * .96, fastest + zoom_height)
        zoom.set_title('Low completion times', fontsize=7, pad=3)
        zoom.yaxis.set_major_locator(MaxNLocator(4))
        zoom.yaxis.set_major_formatter(StrMethodFormatter('{x:g}'))
        zoom.yaxis.set_minor_formatter(NullFormatter())
        zoom.xaxis.set_major_locator(MaxNLocator(4, integer=True))
        zoom.tick_params(labelsize=6, length=2, pad=2)
        zoom.grid(alpha=.14)
        ax.indicate_inset_zoom(zoom, edgecolor='#666666', alpha=.55, linewidth=.7)
        # Fit both axes to each service panel, including the full whiskers.
        for metric, set_limits in [('travel', ax.set_xlim), ('completion', ax.set_ylim)]:
            lower = (panel[metric] - panel[f'{metric}_sd']).min()
            upper = (panel[metric] + panel[f'{metric}_sd']).max()
            if metric == 'completion' and log_completion:
                ax.set_yscale('log')
                ax.yaxis.set_major_locator(LogLocator(subs=(1, 2, 3, 5, 7)))
                ax.yaxis.set_major_formatter(StrMethodFormatter('{x:g}'))
                ax.yaxis.set_minor_formatter(NullFormatter())
                padding = max((upper / lower) ** .04, 1.01)
                set_limits(lower / padding, upper * padding)
            else:
                padding = max((upper - lower) * .04, 1)
                set_limits(max(0, lower - padding), upper + padding)
        ax.set_title(f'Service time {service}', fontweight='bold', fontsize=11)
        ax.set_xlabel('Fleet travel (moves)', fontsize=9)
        if i % cols == 0:
            ax.set_ylabel('Mean completion time (log scale)' if log_completion else 'Mean completion time',
                          fontsize=9)
        ax.tick_params(labelsize=8)
        ax.grid(alpha=.15)
        ax.spines[['top', 'right']].set_visible(False)
    fig.suptitle('Completion time vs travel', fontsize=13, fontweight='bold')
    fig.text(.5, 1-.48/fig.get_figheight(),
             f"{settings['robots']} robots · {len(settings['seeds'])} matched scenarios · Mean ± 1 SD · Panel scales differ",
             ha='center', fontsize=8.5, color='#505a64')
    algorithms = dict.fromkeys(algo for algo, *_ in series)
    policies = dict.fromkeys(idle for _, idle, *_ in series)
    handles = [Line2D([], [], color=ALGORITHM_COLORS[algo], lw=1.4,
                      label=ALGORITHM_NAMES[algo]) for algo in algorithms]
    handles += [Line2D([], [], color='#454b54', linestyle=STYLES[idle], lw=1.4,
                       label=TRADEOFF_POLICIES[idle]) for idle in policies]
    handles += [Line2D([], [], linestyle='none', marker=marker, ms=3.2, markeredgewidth=.7,
                       markerfacecolor='#454b54' if marker == 'D' else 'white',
                       markeredgecolor='#454b54', label=label)
                for marker, label in TRADEOFF_MARKERS.items()]
    legend_columns = len(handles) if cols == 3 else min(len(handles), 3 * cols)
    fig.legend(handles=handles, loc='lower center', ncol=legend_columns,
               fontsize=8, frameon=False, handlelength=3)
    height = fig.get_figheight()
    fig.tight_layout(rect=(0, .24 * math.ceil(len(handles)/legend_columns)/height, 1, 1))
    fig.subplots_adjust(top=1-.95/height)
    fig.savefig(out / '01_tradeoff.png', dpi=180, facecolor='white')
    fig.savefig(out / '01_tradeoff.svg', facecolor='white')
    plt.close(fig)

def draw_boxes(data, column, metric, title, ylabel, subtitle, settings, series, out, *,
               filename=None, preserve=False):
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
                box.set_hatch(POLICY_HATCHES[idle])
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
    handles=[Patch(facecolor=color, edgecolor='#20262d', hatch=POLICY_HATCHES[idle],
                   label=label.replace(' + ',' · '))
             for algo,idle,label,color,*_ in series]
    fig.legend(handles=handles,loc='lower center',bbox_to_anchor=(.5,.063),
               ncol=min(3,len(handles)),frameon=False,fontsize=10,columnspacing=2,labelspacing=.7)
    fig.text(.5,.034,'Line: mean · Box: middle 50% · Whiskers: within 1.5 × IQR',
             ha='center',fontsize=10,color='#505a64')
    fig.subplots_adjust(left=.075,right=.985,top=.86,bottom=.16,hspace=.45)
    for ext in ('png', 'svg'):
        path = out / f'{filename or metric}.{ext}'
        if not preserve or not path.exists():
            fig.savefig(path, dpi=170, facecolor='white')
    plt.close(fig)
    return stats

def draw_collaboration(summary, metric, title, subtitle, ylabel, settings, series, out, filename=None):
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


def draw_ranked_travel(values, settings, series, out, task_counts=False, aligned=False,
                       bar_metrics=None, preserve=False):
    services, lambdas = settings['services'], settings['lambdas']
    if aligned and len(services)>1:
        stems = []
        for service in services:
            stems += draw_ranked_travel(values,{**settings,'services':[service]},series,out,
                                        aligned=True,bar_metrics=bar_metrics,preserve=preserve)
        return stems
    stem = f'07_aligned_tasks_and_travel_service_{services[0]:g}' if aligned else '06_ranked_robot_tasks' if task_counts else '05_ranked_robot_travel'
    if preserve:
        stem += '_original'
        if all((out / f'{stem}.{ext}').exists() for ext in ('png', 'svg')):
            return [stem]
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
    for ext in ['png','svg']:
        path = out / f'{stem}.{ext}'
        if not preserve or not path.exists():
            fig.savefig(path,facecolor='white')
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


def plot(prepared=None, output=None, tradeoff_source=None, *, budget_tradeoff_source=None):
    prepared = Path(prepared) if prepared is not None else ROOT/'results/prepared'
    out = Path(output) if output is not None else OUT
    runs,tasks,robots,meta = load(prepared,with_metadata=True)
    settings = meta['settings']
    detailed = series_for(settings['detailed_configurations'])
    tradeoff_runs, tradeoff_settings, tradeoff_input = runs, settings, prepared
    if budget_tradeoff_source is None and tradeoff_source is not None:
        source = study_definition(tradeoff_source, robots=settings['robots'], services=settings['services'])
        source.seeds = settings['seeds']
        baseline_directory = settings.get('offline_baseline_source')
        source.configurations = [pair for pair in settings['configurations']
                                 if not baseline_directory or tuple(pair) != OFFLINE_BASELINE]
        source.scenario = settings['scenario'].copy()
        metadata = source_metadata(source)
        source.lambdas = metadata.get('args', {}).get('lam')
        if not source.lambdas:
            raise ValueError(f'Trade-off sweep settings are missing from {source.metadata}')
        tradeoff_runs = choose_runs(pd.read_csv(source.runs), source, metadata)
        if baseline_directory:
            _, _, baseline_runs = offline_baseline_runs(baseline_directory, source)
            tradeoff_runs = append_offline_baseline(tradeoff_runs, baseline_runs)
        tradeoff_settings = {**settings, 'lambdas': source.lambdas}
        tradeoff_input = source.runs
    out.mkdir(parents=True,exist_ok=True)
    if budget_tradeoff_source is not None:
        tradeoff_input = Path(budget_tradeoff_source)
        stats, rankings, tradeoff_settings, budget_figures, collaboration_sources = (
            build_budget_comparisons(tradeoff_input, out / BUDGET_FOLDER, settings))
        rankings.to_csv(out / 'tradeoff_budget_rankings.csv', index=False)
    else:
        stats=tradeoff_runs.groupby(SETTING).agg(n=('seed','size'),travel=('energy','mean'),completion=('mean_wait','mean'),
            travel_sd=('energy','std'),completion_sd=('mean_wait','std')).reset_index()
        stats.loc[stats.n.eq(1), ['travel_sd', 'completion_sd']] = 0
        draw_tradeoff(stats,series_for(settings['configurations']),tradeoff_settings,out)
    stats.to_csv(out/'tradeoff_values.csv',index=False)
    chosen=runs[runs.detailed_records.eq(True)]
    count=len(settings['seeds'])
    lambdas = sorted(settings['lambdas'])
    half = (len(lambdas) + 1) // 2
    completion_settings = {**settings, 'lambdas': lambdas[:half]}
    tour_settings = {**settings, 'lambdas': lambdas[-half:]}
    preserve_boxes = budget_tradeoff_source is not None
    completion_name, travel_name = ORIGINAL_BOXPLOTS if preserve_boxes else FIGURES[1:3]
    box_stats=draw_boxes(tasks,'completion','02_completion_time_boxplots','Task completion times','Task completion time',
        'High- and low-level tasks · Time from mission start',completion_settings,detailed,out,
        filename=completion_name,preserve=preserve_boxes)
    box_stats+=draw_boxes(chosen,'energy','03_total_fleet_tour_length_boxplots','Fleet travel','Fleet travel (moves)',
        'One fleet total per scenario · Includes idle travel and depot return',tour_settings,detailed,out,
        filename=travel_name,preserve=preserve_boxes)
    pd.DataFrame(box_stats).to_csv(out/'boxplot_values.csv',index=False)
    long=chosen.rename(columns={'cross_robot_pickup_rate':'collaboration'}).melt(
        id_vars=KEYS,value_vars=['collaboration'],var_name='metric',value_name='value')
    summary=long.groupby([*SETTING,'metric']).value.agg(n='size',valid_scenarios='count',
        q1=lambda x:x.quantile(.25),mean='mean',median='median',q3=lambda x:x.quantile(.75)).reset_index()
    if not summary.n.eq(count).all():raise ValueError('Missing matching scenarios in collaboration summaries')
    summary.to_csv(out/'collaboration_values.csv',index=False)
    draw_collaboration(summary,'collaboration','Cross-robot pickups',
        ('Low-level tasks completed by another robot · Offline Greedy keeps discoveries with their robot'
         if list(OFFLINE_BASELINE) in settings['detailed_configurations'] else
         'Low-level tasks completed by another robot'),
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
    aligned_figures = draw_ranked_travel(ranked_tasks,settings,detailed,out,aligned=True,
                                        bar_metrics=bar_metrics,preserve=preserve_boxes)
    service_metrics, service_pairs, service_summary = paired_service_comparisons(robots,settings)
    for name, table in [('service_comparison_metrics',service_metrics),
                        ('paired_service_changes',service_pairs),('paired_service_summary',service_summary)]:
        table.to_csv(out/f'{name}.csv',index=False)
    ordered_figures = [*FIGURES[:4], *aligned_figures, *FIGURES[4:]]
    if preserve_boxes:
        ordered_figures = [*(f'{BUDGET_FOLDER}/{name}' for name in budget_figures), *FIGURES[3:],
                           *ORIGINAL_BOXPLOTS, *aligned_figures]
    manifest = []
    for name in ordered_figures:
        stem = Path(name).name
        is_budget_bar = stem.startswith(BUDGET_COLLABORATION)
        from_sweep = stem in ('01_tradeoff', BUDGET_BOXPLOTS) or is_budget_bar
        for ext in ('.png', '.svg'):
            path = out / (name + ext)
            entry = dict(file=name + ext, source=str(tradeoff_input if from_sweep else prepared),
                         sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            if preserve_boxes and from_sweep:
                entry['sources'] = tradeoff_settings['sources']
                if is_budget_bar:
                    entry['sources'] = [*entry['sources'], *collaboration_sources]
            manifest.append(entry)
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    write_results_readme(settings,prepared,out,ordered_figures,tradeoff_settings,tradeoff_input)
    print(f'Generated results and supplements ({len(ordered_figures)} PNG/SVG pairs) in {out}')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    add_study_arguments(parser,filters=False)
    args=parser.parse_args()
    try:
        study=study_from_args(args)
        plot(study.prepared,study.final,study.tradeoff_source,
             budget_tradeoff_source=study.budget_tradeoff_source)
    except (ValueError, FileNotFoundError) as exc:
        parser.error(str(exc))


if __name__=='__main__':main()
