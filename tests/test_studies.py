"""Collection/resume and end-to-end preparation of different studies."""
import hashlib
import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from scripts import collect
from scripts.collect import run_scenario, write_csv
from scripts.data.prepare import prepare, load
from scripts.data.study_config import ROOT, study_definition
from scripts.figures.plot import plot, FIGURES


def exports(folder, fleets=(2,), services=(0, 3), lambdas=(0, .7), probability=1, highs=(3,),
            configs=(('greedy','home',None),('greedy_reassign','pseudo_depot',.25))):
    folder.mkdir()
    args=SimpleNamespace(width=12,height=8,reveal_prob=probability,max_cluster_size=2,cluster_radius=2,
                         service_time=list(services),robots=list(fleets),lam=list(lambdas),horizon=600)
    runs=[];tasks=[];robots=[]
    for seed in range(2):
        for high in highs:
            for row, rr, tt in run_scenario((seed,high),args,configs):
                identity=len(runs)
                runs.append(dict(run=identity,**row))
                robots.extend(dict(run=identity,**r) for r in rr)
                tasks.extend(dict(run=identity,**t) for t in tt)
    for name,rows in [('runs',runs),('tasks',tasks),('robots',robots)]:
        write_csv(folder/f'{name}.csv',rows)
    metadata=dict(args=dict(seeds=2,horizon=600,configurations=list(dict.fromkeys(f'{a}:{i}' for a,i,_ in configs))),
                  code_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
                               for p in (ROOT/'mrta').rglob('*.py')})
    (folder/'meta.json').write_text(json.dumps(metadata))
    return folder


@pytest.fixture
def native(tmp_path):
    return exports(tmp_path/'study')


def test_native_exports_infer_settings_and_preserve_sources(native):
    before={p.name:p.read_bytes() for p in native.iterdir()}
    study=study_definition(native)
    runs,tasks,robots=prepare(study=study)
    meta=json.loads((study.prepared/'meta.json').read_text())
    assert len(runs)==16 and len(robots)==32 and len(tasks)>0
    assert meta['settings']['services']==[0,3] and meta['settings']['lambdas']==[0,.7]
    assert meta['settings']['robots']==2 and len(meta['settings']['configurations'])==2
    assert runs.detailed_records.all() and runs.task_balance.between(.5,1).all()
    assert all((native/name).read_bytes()==contents for name,contents in before.items())
    loaded=load(study.prepared)
    assert len(loaded[0])==16


def test_multiple_fleets_need_explicit_selection(tmp_path):
    folder=exports(tmp_path/'multi',fleets=(2,3))
    with pytest.raises(ValueError,match='select one with --robots'):
        prepare(study=study_definition(folder))
    runs,_,robots=prepare(study=study_definition(folder,robots=3))
    assert runs.robots.eq(3).all() and robots.groupby(['seed','service_time','algorithm','idle','lam']).size().eq(3).all()


def test_multiple_scenario_settings_can_be_selected_in_json(tmp_path):
    folder=exports(tmp_path/'multi',highs=(3,4))
    definition=tmp_path/'study.json'
    definition.write_text(json.dumps(dict(runs='multi/runs.csv',tasks='multi/tasks.csv',robot_records='multi/robots.csv',
        metadata='multi/meta.json',output='selected',scenario=dict(n_high=4))))
    runs,tasks,_=prepare(study=study_definition(definition))
    assert runs.n_high.eq(4).all()
    assert tasks[tasks.level.eq('H')].groupby(['seed','service_time','algorithm','idle','lam']).size().eq(4).all()


def test_multiple_alpha_values_need_explicit_selection(tmp_path):
    folder=exports(tmp_path/'alpha',configs=(('greedy_reassign','pseudo_depot',.25),
                                           ('greedy_reassign','pseudo_depot',.75)))
    with pytest.raises(ValueError,match='Incomplete or duplicate'):
        prepare(study=study_definition(folder))
    runs,_,_=prepare(study=study_definition(folder,alpha=.75))
    assert len(runs)==8 and runs.alpha.eq(.75).all()


def test_missing_configuration_cell_is_rejected(native):
    runs=pd.read_csv(native/'runs.csv');runs.iloc[1:].to_csv(native/'runs.csv',index=False)
    with pytest.raises(ValueError,match='Incomplete or duplicate'):
        prepare(study=study_definition(native))


def test_filters_and_output_folder(native,tmp_path):
    study=study_definition(native,out=tmp_path/'alternative',services=[3],lambdas=[.7])
    runs,_,_=prepare(study=study)
    assert len(runs)==4 and runs.service_time.eq(3).all() and runs.lam.eq(.7).all()
    assert study.prepared==tmp_path/'alternative/prepared'


def test_no_low_level_tasks_have_undefined_rates_and_dynamic_single_panel(tmp_path):
    folder=exports(tmp_path/'empty_clusters',fleets=(1,),services=(7,),lambdas=(.4,),probability=0,
                   configs=(('greedy','home',None),))
    study=study_definition(folder)
    runs,_,_=prepare(study=study)
    assert runs.cross_robot_pickup_rate.isna().all() and runs.task_balance.eq(1).all()
    plot(study.prepared,study.final)
    assert all((study.final/(name+ext)).exists() for name in FIGURES for ext in ['.png','.svg'])
    summary=pd.read_csv(study.final/'collaboration_values.csv')
    assert summary.loc[summary.metric.eq('collaboration'),'valid_scenarios'].eq(0).all()
    assert (study.final/'07_aligned_tasks_and_travel_service_7.png').exists()
    manifest=json.loads((study.final/'manifest.json').read_text())
    assert any(row['file']=='07_aligned_tasks_and_travel_service_7.svg' for row in manifest)


def test_invalid_settings_and_source_output_collision(tmp_path):
    wrong=tmp_path/'wrong.json';wrong.write_text('{"servces": [0]}')
    with pytest.raises(ValueError,match='Unknown study settings'):study_definition(wrong)
    wrong.write_text(json.dumps(dict(runs='output/prepared/runs.csv',output='output')))
    with pytest.raises(ValueError,match='overlap source'):study_definition(wrong)
    with pytest.raises(ValueError):study_definition(tmp_path,services=[0,0])
    with pytest.raises(ValueError):study_definition(tmp_path,lambdas=[1.5])


def test_prepared_records_are_checked_before_plotting(native):
    study=study_definition(native);prepare(study=study)
    with (study.prepared/'robots.csv').open('a') as f:f.write('\n')
    with pytest.raises(ValueError,match='Prepared data changed'):load(study.prepared)


def test_generic_recovery_uses_recorded_geometry_fleet_service_and_alpha(native,monkeypatch):
    module=importlib.import_module('scripts.data.prepare')
    expected=pd.read_csv(native/'tasks.csv')
    # Explicit recovery must work even when an existing export has partial coverage.
    expected.iloc[:1].to_csv(native/'tasks.csv',index=False)
    original=(native/'tasks.csv').read_bytes()
    with pytest.raises(ValueError):
        prepare(study=study_definition(native))
    class SerialPool:
        def __init__(self,**kwargs):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def map(self,fn,groups):return map(fn,groups)
    monkeypatch.setattr(module,'ProcessPoolExecutor',SerialPool)
    study=study_definition(native)
    runs,tasks,robots=prepare(study=study,recover=True,jobs=1)
    assert len(runs)==16 and len(robots)==32
    key=['seed','service_time','robots','algorithm','idle','lam','task']
    source=expected.merge(pd.read_csv(native/'runs.csv')[['run',*key[:-1]]],on='run')
    paired=tasks.merge(source,on=key,suffixes=('_replayed','_source'),validate='one_to_one')
    assert len(paired)==len(expected) and np.allclose(paired.completion,paired.wait)
    assert np.array_equal(paired.robot_replayed,paired.robot_source)
    assert (native/'tasks.csv').read_bytes()==original


def test_mean_tradeoff_and_ranked_travel_preserve_fleet_totals(native):
    study=study_definition(native)
    runs,_,robots=prepare(study=study)
    plot(study.prepared,study.final)
    keys=['service_time','algorithm','idle','lam']
    actual=pd.read_csv(study.final/'tradeoff_values.csv').set_index(keys)
    assert not {'mean_frontier','frontier_fraction','scenario_frontier'} & set(actual.columns)
    expected=runs.groupby(keys).agg(travel=('energy','mean'),completion=('mean_wait','mean'))
    np.testing.assert_allclose(actual.loc[expected.index,['travel','completion']],expected)
    ranked=pd.read_csv(study.final/'ranked_robot_travel_values.csv')
    totals=ranked.groupby(keys)['mean'].sum()
    np.testing.assert_allclose(totals,expected.travel.reindex(totals.index))
    assert ranked.groupby(keys)['rank'].apply(list).map(lambda ranks:ranks==[1,2]).all()


def test_ranked_task_counts_keep_idle_robots_ties_and_pickups():
    from scripts.figures.plot import ranked_task_values
    rows=[]
    # Equal total tasks, different pickup counts; input intentionally out of ID order.
    for seed, work in [(0,[(2,1,2),(1,3,0),(3,0,0)]),
                       (1,[(3,0,0),(2,2,0),(1,0,4)])]:
        for robot,solid,pickups in work:
            rows.append(dict(seed=seed,robots=3,service_time=20,algorithm='greedy',idle='home',
                             lam=.5,robot=robot,solid=solid,pickups=pickups))
    values=ranked_task_values(pd.DataFrame(rows)).sort_values('rank')
    np.testing.assert_allclose(values.solid,[1.5,1.5,0])
    np.testing.assert_allclose(values.pickups,[2,1,0])
    assert values.scenarios.eq(2).all()
    assert (values.solid+values.pickups).sum()==6


def test_paired_service_comparisons_use_matched_scenarios_and_task_ranked_travel():
    from scripts.figures.plot import paired_service_comparisons
    rows=[]
    for seed in [0,1]:
        for service,work in [(0,[(1,4,0,1),(2,3,0,1),(3,1,2,8)]),
                             (20,[(1,6,0,2),(2,2,0,2),(3,0,2,6)])]:
            for robot,solid,pickups,travel in work:
                rows.append(dict(seed=seed,service_time=service,robots=3,algorithm='greedy',
                                 idle='home',lam=.5,robot=robot,solid=solid,pickups=pickups,travel=travel))
    data=pd.DataFrame(rows).sample(frac=1,random_state=4)
    metrics,pairs,summary=paired_service_comparisons(data,{'services':[0,20]})
    # Tied task counts use robot ID; travel follows task ranks, not travel ranks.
    np.testing.assert_allclose(pairs.work_concentration,10)
    np.testing.assert_allclose(pairs.travel_concentration,20)
    np.testing.assert_allclose(pairs.pickup_share,0)
    assert pairs.baseline_service_time.eq(0).all() and summary.valid_pairs.eq(2).all()
    with pytest.raises(ValueError,match='paired service'):
        paired_service_comparisons(data[~((data.seed==1)&(data.service_time==20))],{'services':[0,20]})
    data.travel=0
    _,_,summary=paired_service_comparisons(data,{'services':[0,20]})
    assert summary.loc[summary.metric.eq('travel_concentration'),'valid_pairs'].eq(0).all()
    _,pairs,summary=paired_service_comparisons(data[data.service_time.eq(20)],{'services':[20]})
    assert pairs.empty and summary.empty and 'valid_pairs' in summary


def test_aligned_travel_follows_task_identity():
    from scripts.figures.plot import ranked_task_values
    rows=[]
    for robot,solid,pickups,travel in [(3,0,0,0),(2,3,0,90),(1,3,0,10)]:
        rows.append(dict(seed=0,service_time=0,robots=3,algorithm='greedy',idle='home',lam=.5,
                         robot=robot,solid=solid,pickups=pickups,travel=travel))
    ranked=ranked_task_values(pd.DataFrame(rows)).sort_values('rank')
    # Robot 1 wins the task-count tie despite traveling less; idle robot remains.
    np.testing.assert_allclose(ranked.travel,[10,90,0])
    assert ranked.travel.sum()==100



def test_bar_participation_labels_average_scenario_counts_not_visible_ranks():
    from scripts.figures.plot import ranked_task_values,ranked_travel_values
    rows=[]
    for seed,counts in [(0,[1,0,0]),(1,[1,1,1])]:
        for robot,count in enumerate(counts,1):
            rows.append(dict(seed=seed,service_time=20,robots=3,algorithm='greedy',idle='home',
                             lam=.5,robot=robot,solid=0,pickups=count,travel=10))
    data=pd.DataFrame(rows)
    for values in [ranked_task_values(data),ranked_travel_values(data)]:
        assert values.used_fraction.sum()==2
        assert len(values)==3  # All three ranks are visible, but average use is two.



def test_resume_reuses_completed_scenarios_and_retries_interrupted_one(tmp_path, monkeypatch):
    calls=[]
    records=[({'seed':0},[{'robot':1}],[{'task':1}])]
    def simulate(scenario,args,configs):
        calls.append(scenario)
        if scenario[0]==1 and len(calls)==2:
            raise RuntimeError('interrupted')
        return records
    monkeypatch.setattr(collect,'run_scenario',simulate)
    args=SimpleNamespace()
    collect.checkpointed_scenario((0,3),args,[],str(tmp_path),False)
    with pytest.raises(RuntimeError):
        collect.checkpointed_scenario((1,3),args,[],str(tmp_path),False)
    assert not (tmp_path/'seed_1_high_3.json').exists()
    reused=collect.checkpointed_scenario((0,3),args,[],str(tmp_path),True)
    assert json.dumps(reused)==json.dumps(records)
    collect.checkpointed_scenario((1,3),args,[],str(tmp_path),True)
    assert calls==[(0,3),(1,3),(1,3)]
    path=tmp_path/'seed_0_high_3.json'
    saved=json.loads(path.read_text());saved['records'][0][0]['seed']=99
    path.write_text(json.dumps(saved))
    with pytest.raises(ValueError,match='content changed'):
        collect.checkpointed_scenario((0,3),args,[],str(tmp_path),True)


def test_resume_signature_tracks_settings_and_code_but_allows_worker_changes(monkeypatch):
    args=SimpleNamespace(seeds=2,jobs=1,out='first',resume=False)
    signature=collect.collection_signature(args,[])
    args.jobs=4;args.out='other';args.resume=True
    assert collect.collection_signature(args,[])==signature
    args.seeds=3
    assert collect.collection_signature(args,[])!=signature
    args.seeds=2
    from pathlib import Path
    original=Path.read_bytes
    monkeypatch.setattr(Path,'read_bytes',lambda p:original(p)+b'changed' if p.name=='sim.py' else original(p))
    assert collect.collection_signature(args,[])!=signature
