import numpy as np
import pandas as pd
import pytest
from scripts.analysis.research_summary import analysis_runs,build_summaries,METRICS


def test_matched_service_changes_use_native_units_and_sharing_percentage_points():
    rows=[]
    for seed in [0,1]:
        for service in [0,20,60]:
            row=dict(seed=seed,robots=2,algorithm='greedy',idle='home',lam=.5,service_time=service)
            row.update({m:10+service+seed for m in METRICS})
            row['shared_cluster_rate']=.25+service/100
            rows.append(row)
    data=pd.DataFrame(rows)
    tables=build_summaries(data)
    effects=tables['research_service_effects']
    for service in [20,60]:
        q=effects[effects.service_time.eq(service)]
        np.testing.assert_allclose(q['mean'],service)
        np.testing.assert_allclose(q.ci_low,service)
        np.testing.assert_allclose(q.ci_high,service)
        assert q.n.eq(2).all()
    assert tables['research_matched_comparisons'].empty
    # Matching is enforced, rather than subtracting unrelated group means.
    with pytest.raises(ValueError,match='matched seeds'):
        build_summaries(data[~(data.seed.eq(1)&data.service_time.eq(20))])
    single=build_summaries(data[data.service_time.eq(20)])
    assert single['paired_service_changes'].empty and 'change' in single['paired_service_changes']


def test_task_derived_cluster_sharing_and_missing_coverage():
    key=dict(seed=0,robots=3,algorithm='greedy',idle='home',lam=.5,service_time=0)
    rows=[]
    # One eligible cluster split across robots; singleton excluded from denominator.
    for task,level,cluster,robot,completion in [(0,'H',None,1,1),(1,'L',0,1,2),
                                              (2,'L',0,2,3),(3,'H',None,2,4),(4,'L',3,2,10)]:
        rows.append(dict(key,task=task,level=level,cluster_id=cluster,robot=robot,completion=completion))
    runs=pd.DataFrame([dict(key,mean_wait=4,energy=10,objective=15),
                       dict(key,algorithm='greedy_ls',mean_wait=4,energy=10,objective=15)])
    data=analysis_runs(runs,pd.DataFrame(rows))
    assert data.iloc[0].shared_cluster_rate==1
    assert data.iloc[0].max_completion==10
    assert data.iloc[0].p90_completion==pytest.approx(7.6)
    assert pd.isna(data.iloc[1].shared_cluster_rate)
    summary=build_summaries(data)['summary_by_setting']
    missing=summary[summary.algorithm.eq('greedy_ls')&summary.metric.eq('shared_cluster_rate')].iloc[0]
    assert missing.n==0 and missing.scenarios==1


def test_tradeoff_joint_counts_mission_duration_balance_and_quartiles():
    from scripts.analysis.research_summary import tradeoff_comparisons
    rows=[]
    # Faster/less travel, faster/more travel, tie, slower/less travel.
    for seed,(completion,travel) in enumerate([(8,8),(8,12),(10,10),(12,8)]):
        key=dict(seed=seed,robots=2,service_time=20,lam=.5,idle='home')
        rows.append(dict(key,algorithm='greedy',mean_wait=10,energy=10,mission_end=20,
                         task_balance=.5,tour_length_balance=.6))
        rows.append(dict(key,algorithm='greedy_ls',mean_wait=completion,energy=travel,mission_end=16,
                         task_balance=.7 if seed else np.nan,tour_length_balance=.7))
    pairs,summary=tradeoff_comparisons(pd.DataFrame(rows))
    row=summary.iloc[0]
    assert row.joint_valid_scenarios==4 and row.faster_scenarios==2 and row.less_travel_scenarios==2
    assert row.faster_and_less_travel_scenarios==1 and row.faster_and_more_travel_scenarios==1
    np.testing.assert_allclose(pairs.mission_reduction_pct,20)
    assert row.completion_reduction_pct_median==pytest.approx(10)
    assert row.completion_reduction_pct_q1==pytest.approx(-5)
    assert row.task_balance_change_n==3 and row.task_balance_change_median==pytest.approx(.2)
    assert row.tour_length_balance_change_median==pytest.approx(.1)
    changed=pd.DataFrame(rows);changed.loc[(changed.algorithm=='greedy')&(changed.seed==0),'mission_end']=0
    _,summary=tradeoff_comparisons(changed)
    assert summary.iloc[0].mission_reduction_pct_n==3
    with pytest.raises(ValueError,match='matched seeds'):
        tradeoff_comparisons(changed.iloc[1:])


def test_tradeoff_contrasts_include_combined_configuration_and_policy_effects():
    from scripts.analysis.research_summary import tradeoff_comparisons
    rows=[]
    for algo,idle in [('greedy','home'),('greedy_ls','home'),('greedy_ls','pseudo_depot')]:
        rows.append(dict(seed=0,robots=2,service_time=0,lam=.5,algorithm=algo,idle=idle,
                         mean_wait=10,energy=10,mission_end=20,task_balance=1,tour_length_balance=1))
    pairs,summary=tradeoff_comparisons(pd.DataFrame(rows))
    assert len(summary)==3
    depot=summary[(summary.algorithm=='greedy_ls')&(summary.idle=='pseudo_depot')]
    assert set(depot.comparison)=={'vs_greedy_home','vs_same_algorithm_home'}
