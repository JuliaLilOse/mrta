"""Alternative collaboration views from enriched baseline exports."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import pandas as pd


def main():
    root=Path('results/six_series_service_0_20/collaboration_analysis')
    runs=pd.read_csv(root/'runs.csv')
    robots=pd.read_csv(root/'robots.csv')
    robots['work_share']=robots.low_tasks/robots.groupby('run').low_tasks.transform('sum')*100
    robots['rank']=robots.groupby('run').low_tasks.rank(method='first',ascending=False).astype(int)
    total=robots.groupby('run')[['low_tasks','other_discovered_tasks']].sum()
    total['help_percent']=100*total.other_discovered_tasks/total.low_tasks
    data=robots.merge(runs,on='run',suffixes=('_robot',''))
    runs=runs.join(total.help_percent,on='run')
    configs=[('greedy','home'),('greedy_ls','home'),('greedy_ls','pseudo_depot'),('greedy_reassign','home'),('greedy_reassign','pseudo_depot'),('greedy_reassign','pseudo_depot_used')]
    labels=['Greedy · home','Local search · home','Local search · pseudo-depot','Reassign · home','Reassign · pseudo-depot','Reassign · used-only pseudo-depot']
    colors=['#377da8','#d98b32']
    for fleet in (4,8):
        for lam in sorted(runs.lam.unique()):
            fig,axes=plt.subplots(3,2,figsize=(12,11),sharey=True,constrained_layout=True)
            for ax,(algo,idle),label in zip(axes.flat,configs,labels):
                g=data[(data.robots==fleet)&(data.lam==lam)&(data.algorithm==algo)&(data.idle==idle)]
                for j,s in enumerate((0,20)):
                    values=[g[(g.service_time==s)&(g['rank']==r)].work_share.dropna() for r in range(1,fleet+1)]
                    boxes=ax.boxplot(values,positions=[r+(-.18 if j==0 else .18) for r in range(1,fleet+1)],widths=.3,patch_artist=True,manage_ticks=False,showfliers=True)
                    for box in boxes['boxes']: box.set(facecolor=colors[j],alpha=.7)
                    for median in boxes['medians']: median.set(color='black')
                ax.axhline(100/fleet,color='#888888',linestyle=':',linewidth=1)
                ax.set(title=label,xticks=range(1,fleet+1),xlabel='Workload rank (1 = busiest)',ylabel='Share of low-level tasks (%)',ylim=(-2,102))
                ax.grid(axis='y',alpha=.15)
            fig.legend(handles=[Patch(color=c,label=f'Service {s}') for c,s in zip(colors,(0,20))],loc='outside lower center',ncol=2)
            fig.suptitle(f'Workload distribution · {fleet} robots · λ = {lam:g}\nEach box summarizes 30 runs; dotted line = equal share',fontsize=14)
            fig.savefig(root/f'workload_rank_{fleet}_lambda_{lam:g}.png',dpi=150)
            plt.close(fig)
            fig,axes=plt.subplots(3,2,figsize=(11,11),sharex=True,sharey=True,constrained_layout=True)
            for ax,(algo,idle),label in zip(axes.flat,configs,labels):
                g=runs[(runs.robots==fleet)&(runs.lam==lam)&(runs.algorithm==algo)&(runs.idle==idle)]
                pairs=g.pivot(index='seed',columns='service_time',values='help_percent')
                if pairs[[0,20]].isna().any().any(): raise ValueError('Missing paired observation')
                for _,row in pairs.iterrows():
                    ax.plot([0,1],[row[0],row[20]],color='#81919b',alpha=.35,linewidth=1)
                for x,s,c in zip((0,1),(0,20),colors):
                    ax.scatter([x]*len(pairs),pairs[s],color=c,alpha=.65,s=23,zorder=3)
                ax.plot([0,1],[pairs[0].mean(),pairs[20].mean()],color='#222222',marker='D',linewidth=2.5,label='Mean across runs',zorder=4)
                ax.set(title=label,xticks=[0,1],xticklabels=['Service 0','Service 20'],ylabel="Tasks from others’ discoveries (%)",ylim=(-2,102),xlim=(-.25,1.25))
                ax.grid(axis='y',alpha=.15)
            fig.legend(*axes[0,0].get_legend_handles_labels(),loc='outside lower center')
            fig.suptitle(f'Helping with discovered work · {fleet} robots · λ = {lam:g}\nEach thin line joins the same scenario; black diamonds show means',fontsize=14)
            fig.savefig(root/f'helping_pairs_{fleet}_lambda_{lam:g}.png',dpi=150)
            plt.close(fig)
    print('Created workload-rank and paired-helping plots for both fleet sizes and every lambda.')

if __name__=='__main__': main()
