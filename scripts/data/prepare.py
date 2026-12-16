"""Prepare validated records for a selected study; keep all source files unchanged."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
import hashlib
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd

from mrta import make_instance, run, IDLE_POLICIES
from scripts.data.study_config import (ALL_SERIES, KEYS, OFFLINE_BASELINE, ROOT, add_study_arguments,
                                      study_definition, study_from_args, series_for)

SCENARIO_KEYS = ['width', 'height', 'n_high', 'reveal_prob', 'max_cluster_size', 'cluster_radius']


def select(frame, pairs=None):
    if pairs is None:
        return frame.copy()
    chosen = {tuple(p[:2]) for p in pairs}
    return frame[pd.Series([(a,i) in chosen for a,i in zip(frame.algorithm,frame.idle)], index=frame.index)].copy()


def source_metadata(study):
    return json.loads(study.metadata.read_text()) if study.metadata.exists() else {}


def normalize_run_columns(raw):
    """Read run CSVs from earlier experiments without rewriting the source files."""
    previous = {
        'energy': 'fleet_travel',
        'mean_wait': 'mean_completion_time',
        'total_wait': 'total_completion_time',
        'mean_start_wait': 'mean_service_start_time',
    }
    return raw.rename(columns={old: new for old, new in previous.items() if new not in raw})


def choose_runs(raw, study, meta):
    raw = normalize_run_columns(raw)
    required = set(KEYS + ['known','served','mean_completion_time','fleet_travel','mission_end','n_high'])
    if required - set(raw):
        raise ValueError(f'Run table is missing fields: {sorted(required-set(raw))}')
    args = meta.get('args', {})
    if study.horizon is None:
        study.horizon = args.get('horizon', meta.get('horizon', meta.get('settings',{}).get('horizon')))
    if not isinstance(study.horizon, int) or study.horizon < 1:
        raise ValueError('The study needs a positive horizon in metadata or its JSON settings')
    fleets = sorted(raw.robots.unique())
    if study.robots is None:
        if len(fleets) != 1:
            raise ValueError(f'Input contains fleets {fleets}; select one with --robots')
        study.robots = int(fleets[0])
    runs = raw[raw.robots.eq(study.robots)].copy()
    for key, value in study.scenario.items():
        if key not in SCENARIO_KEYS:
            raise ValueError(f'Unknown scenario setting: {key}')
        if key in runs:
            runs = runs[runs[key].eq(value) | runs[key].isna()]
    if study.alpha is not None and 'alpha' in runs:
        runs = runs[runs.idle.eq('home') | runs.alpha.eq(study.alpha)]
    if study.services is None:
        study.services = sorted(int(s) for s in runs.service_time.unique())
    if study.lambdas is None:
        study.lambdas = sorted(float(l) for l in runs.lam.unique())
    if study.seeds is None:
        count = args.get('seeds', meta.get('seeds'))
        start = args.get('seed_start', 0)
        study.seeds = list(range(start, start + count)) if isinstance(count,int) else sorted(int(s) for s in runs.seed.unique())
    if study.configurations is None:
        requested = args.get('configurations')
        if requested:
            study.configurations = [p.split(':') if isinstance(p,str) else p for p in requested]
        elif args.get('algorithm') and args.get('idle'):
            study.configurations = list(itertools.product(args['algorithm'], args['idle']))
        else:
            present = set(zip(runs.algorithm, runs.idle))
            study.configurations = [list(s[:2]) for s in ALL_SERIES if s[:2] in present]
            if present - {s[:2] for s in ALL_SERIES}:
                raise ValueError('Study contains unregistered algorithm/policy IDs')
    series_for(study.configurations)
    if study.detailed_configurations is None:
        study.detailed_configurations = list(study.configurations)
    if not set(map(tuple,study.detailed_configurations)) <= set(map(tuple,study.configurations)):
        raise ValueError('Detailed configurations must be a subset of the trade-off configurations')
    runs = select(runs, study.configurations)
    runs = runs[runs.service_time.isin(study.services) & runs.lam.isin(study.lambdas) & runs.seed.isin(study.seeds)].copy()
    if runs.empty:
        raise ValueError('No runs match the requested study settings')
    for key in ['services','lambdas','seeds']:
        if not getattr(study,key):
            raise ValueError(f'No {key} selected')
    if not all(isinstance(s,int) and s >= 0 for s in study.services) or not all(0 <= l <= 1 for l in study.lambdas):
        raise ValueError('Invalid service durations or lambda values')
    if 'total_completion_time' not in runs:
        runs['total_completion_time'] = (runs.mean_completion_time * runs.known).round()
    if 'alpha' not in runs:
        runs['alpha'] = np.nan
    validate_run_settings(runs, study)
    for key in SCENARIO_KEYS:
        values = runs[key].dropna().unique() if key in runs else []
        if len(values) == 1:
            study.scenario[key] = float(values[0]) if key == 'reveal_prob' else int(values[0])
    return runs


def validate_run_settings(runs, study):
    expected = pd.MultiIndex.from_tuples(
        [(seed,s,study.robots,a,i,lam) for seed,s,(a,i),lam in
         itertools.product(study.seeds,study.services,study.configurations,study.lambdas)], names=KEYS)
    actual = pd.MultiIndex.from_frame(runs[KEYS])
    if not actual.is_unique or len(actual)!=len(expected) or len(expected.difference(actual)):
        raise ValueError('Incomplete or duplicate settings/seed grid. Select one fleet, alpha and scenario parameter set; do not pool settings.')
    outcomes = ['fleet_travel', 'mean_completion_time', 'total_completion_time', 'mission_end']
    if (not np.isfinite(runs[[*outcomes, 'known']]).all().all()
            or not runs.served.eq(runs.known).all() or not runs.mission_end.lt(study.horizon).all()
            or not runs[outcomes].ge(0).all().all()
            or not runs.known.gt(0).all()):
        raise ValueError('All source missions must finish before the study horizon with finite outcomes')
    if 'metrics_complete' in runs and not runs.metrics_complete.eq(True).all():
        raise ValueError('Study contains incomplete task sets')
    if not np.allclose(runs.mean_completion_time*runs.known, runs.total_completion_time):
        raise ValueError('Mean and summed completion times disagree')
    for key in SCENARIO_KEYS:
        if key in runs and runs[key].dropna().nunique() > 1:
            raise ValueError(f'Multiple {key} settings; select one scenario setting in study JSON')
    task_counts = runs.groupby('seed').known.nunique()
    if not task_counts.eq(1).all():
        raise ValueError('Configurations do not share the same task sets')
    pseudo = runs[runs.idle.ne('home')]
    if not study.allow_missing_alpha and pseudo.alpha.isna().any():
        raise ValueError('Pseudo-depot alpha is missing; supply complete exports or an explicit legacy study definition')
    if (not pseudo.alpha.dropna().between(0,1).all()
            or (pseudo.groupby(['algorithm','idle']).alpha.nunique() > 1).any()):
        raise ValueError('Select one valid alpha per configuration, using --alpha if needed')


def attach_keys(frame, raw_runs, selected_runs=None):
    if 'run' in frame and 'run' in raw_runs:
        if not frame.run.isin(raw_runs.run).all():
            raise ValueError('Unknown run IDs in task/robot exports')
        if selected_runs is not None:
            frame = frame[frame.run.isin(selected_runs.run)].copy()
    if all(k in frame for k in KEYS):
        return frame.copy()
    if 'run' not in frame or 'run' not in raw_runs:
        raise ValueError('Task/robot exports need run IDs or explicit setting keys')
    lookup = raw_runs[['run',*KEYS]]
    if lookup.run.duplicated().any() or not frame.run.isin(lookup.run).all():
        raise ValueError('Invalid or ambiguous run IDs in task/robot exports')
    return frame.merge(lookup,on='run',validate='many_to_one')


def filter_details(frame, runs, pairs):
    target = select(runs,pairs)[KEYS]
    return frame.merge(target,on=KEYS,how='inner',validate='many_to_one')


def normalize_records(task_source, robot_source, raw_runs, runs, study):
    tasks = filter_details(attach_keys(task_source,raw_runs,runs),runs,study.detailed_configurations)
    if 'completion_time' not in tasks:
        # Older task exports used 'wait' in raw records and 'completion' after preparation.
        previous = 'completion' if 'completion' in tasks else 'wait'
        tasks = tasks.rename(columns={previous: 'completion_time'})
    needed = set(['task','level','robot','completion_time','cluster_id','discovered_by'])
    if needed-set(tasks):
        raise ValueError(f'Task exports are missing {sorted(needed-set(tasks))}; use --recover for older records')
    robots = filter_details(attach_keys(robot_source,raw_runs,runs),runs,study.detailed_configurations)
    if 'travel' not in robots and 'tour_length' in robots:
        robots = robots.rename(columns={'tour_length':'travel'})
    if not {'robot','travel'} <= set(robots):
        raise ValueError('Robot exports need robot IDs and per-robot tour lengths')
    counts = tasks.groupby(KEYS+['robot']).size()
    index = pd.MultiIndex.from_frame(robots[KEYS+['robot']])
    if 'pickups' not in robots:
        if 'other_discovered_tasks' not in robots:
            raise ValueError('Robot exports need cross-robot task counts; use --recover for older records')
        robots['pickups'] = robots.other_discovered_tasks
    if 'solid' not in robots:
        robots['solid'] = counts.reindex(index,fill_value=0).to_numpy()-robots.pickups
    lows = tasks[tasks.level.eq('L')].groupby(KEYS+['robot']).size().reindex(index,fill_value=0).to_numpy()
    if 'low_tasks' in robots and not np.array_equal(robots.low_tasks.to_numpy(),lows):
        raise ValueError('Robot low-level task counts disagree with assignments')
    if 'own_discovered_tasks' in robots and not np.array_equal(robots.own_discovered_tasks.to_numpy(),lows-robots.pickups):
        raise ValueError('Robot own-discovery counts disagree with assignments')
    return tasks,robots


def validate_records(runs, tasks, robots, detailed_pairs=None):
    """Reject missing records and wrong robot identities, even if fleet totals match."""
    robot_counts = runs.robots.unique()
    if len(robot_counts) != 1:
        raise ValueError('Select one fleet size for an analysis')
    fleet = int(robot_counts[0])
    target = select(runs, detailed_pairs).set_index(KEYS).sort_index()
    if tasks.duplicated(KEYS + ['task']).any() or robots.duplicated(KEYS + ['robot']).any():
        raise ValueError('Duplicate task or robot records')
    if (tasks[['completion_time', 'robot']].isna().any().any() or not tasks.completion_time.ge(0).all()
            or not tasks.level.isin(['H', 'L']).all()
            or not tasks.robot.isin(range(1, fleet + 1)).all()):
        raise ValueError('Invalid task record')
    lows = tasks[tasks.level.eq('L')]
    if lows.discovered_by.isna().any() or not lows.discovered_by.isin(range(1, fleet + 1)).all():
        raise ValueError('Low-level task discoverers are required')
    high = tasks[tasks.level.eq('H')][[*KEYS, 'task', 'robot']].rename(
        columns={'task': 'cluster_id', 'robot': 'actual_discoverer'})
    origins = lows.merge(high, on=[*KEYS, 'cluster_id'], how='left', validate='many_to_one')
    if origins.actual_discoverer.isna().any() or not origins.discovered_by.eq(origins.actual_discoverer).all():
        raise ValueError('Low-level task discoverers disagree with their high-level task assignments')
    task_totals = tasks.groupby(KEYS).completion_time.agg(['count', 'sum']).sort_index()
    robot_totals = robots.groupby(KEYS).agg(n=('robot', 'size'), tour_length=('travel', 'sum')).sort_index()
    if (not task_totals.index.equals(target.index) or not robot_totals.index.equals(target.index)
            or not robot_totals.n.eq(fleet).all()
            or not robots.robot.isin(range(1, fleet + 1)).all()
            or robots[['solid', 'pickups', 'travel']].isna().any().any()
            or not robots[['solid', 'pickups', 'travel']].ge(0).all().all()
            or not task_totals['count'].eq(target.known).all()
            or not task_totals['sum'].eq(target.total_completion_time).all()
            or not robot_totals.tour_length.eq(target.fleet_travel).all()):
        raise ValueError('Task/robot records do not reproduce accepted mission totals')
    counts = tasks.groupby(KEYS + ['robot']).size().rename('tasks')
    pickup_counts = lows[lows.robot.ne(lows.discovered_by)].groupby(KEYS + ['robot']).size()
    ordered = robots.set_index(KEYS + ['robot']).sort_index()
    expected_tasks = counts.reindex(ordered.index, fill_value=0)
    expected_pickups = pickup_counts.reindex(ordered.index, fill_value=0)
    if (not expected_tasks.eq(ordered.solid + ordered.pickups).all()
            or not expected_pickups.eq(ordered.pickups).all()):
        raise ValueError('Per-robot tasks or cross-robot pickups disagree with assignments')
    high_counts = tasks[tasks.level.eq('H')].groupby(KEYS).size().reindex(target.index, fill_value=0)
    if not high_counts.eq(target.n_high).all():
        raise ValueError('High-level task counts disagree with accepted runs')


def recover_seed(job):
    seed, rows, fingerprint, output, scenario, horizon = job
    output = Path(output)
    path = output/'checkpoints'/f'seed_{seed:02d}.json'
    path.parent.mkdir(parents=True,exist_ok=True)
    cache = json.loads(path.read_text()) if path.exists() else dict(fingerprint=fingerprint,runs=[])
    if cache['fingerprint'] != fingerprint:
        raise ValueError('Recovery checkpoint source changed')
    saved = {tuple(r['key'][k] for k in KEYS) for r in cache['runs']}
    for row in rows:
        if tuple(row[k] for k in KEYS) in saved:
            continue
        params = dict(scenario)
        for key in SCENARIO_KEYS:
            if key in row and pd.notna(row[key]):
                params[key] = float(row[key]) if key == 'reveal_prob' else int(row[key])
        if 'n_high' not in params:
            raise ValueError('Recovery requires recorded scenario parameters')
        instance = make_instance(seed=seed,**params)
        alpha = row.get('alpha',.5)
        if pd.isna(alpha):alpha=.5
        policy = IDLE_POLICIES[row['idle']](alpha=float(alpha)) if row['idle']!='home' else 'home'
        result = run(instance,m=int(row['robots']),algorithm=row['algorithm'],idle=policy,lam=row['lam'],
                     service_time=int(row['service_time']),horizon=horizon,
                     predictive=row.get('predictive', False))
        if (result.fleet_travel!=row['fleet_travel'] or result.total_completion_time!=row['total_completion_time']
                or result.mission_end!=row['mission_end'] or result.served!=row['known']):
            raise ValueError('Recovered mission differs from accepted outcomes')
        key = {k:row[k] for k in KEYS}
        parents = {t.id:h.id for h in instance.high_tasks for t in h.cluster}
        tasks = [dict(**key,task=t.id,level=t.level,completion_time=at,robot=result.served_by[t]+1,
                      cluster_id=parents.get(t.id),discovered_by=result.discovered_by[t]+1 if t.level=='L' else None)
                 for t,at in result.done_at.items()]
        robots=[]
        for robot,length in enumerate(result.tour_lengths,1):
            own=[t for t in tasks if t['robot']==robot]
            pickups=sum(t['level']=='L' and t['discovered_by']!=robot for t in own)
            robots.append(dict(**key,robot=robot,travel=length,solid=len(own)-pickups,pickups=pickups))
        cache['runs'].append(dict(key=key,tasks=tasks,robots=robots))
        temp=path.with_suffix('.tmp');temp.write_text(json.dumps(cache));temp.replace(path)
    return path


def recover_records(runs,jobs,study,meta):
    hashes=meta.get('code_sha256')
    if not hashes:
        raise ValueError('Recovery requires model hashes in study metadata; current collection records these hashes')
    for name,expected in hashes.items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=expected:
            raise ValueError(f'Model changed; cannot replay this study: {name}')
    selection=dict(robots=study.robots,scenario=study.scenario,horizon=study.horizon,alpha=study.alpha,
                   services=study.services,lambdas=study.lambdas,seeds=study.seeds,
                   configurations=study.detailed_configurations)
    fingerprint=hashlib.sha256(study.runs.read_bytes()+study.metadata.read_bytes()
                               +json.dumps(selection,sort_keys=True).encode()).hexdigest()
    output=study.prepared/'recovery'/fingerprint[:16]
    groups=[(int(seed),g.to_dict('records'),fingerprint,output,study.scenario,study.horizon)
            for seed,g in select(runs,study.detailed_configurations).groupby('seed')]
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        paths=list(pool.map(recover_seed,groups))
    selected={tuple(v) for v in select(runs,study.detailed_configurations)[KEYS].itertuples(index=False,name=None)}
    recovered=[r for p in paths for r in json.loads(p.read_text())['runs']
               if tuple(r['key'][k] for k in KEYS) in selected]
    return (pd.DataFrame([t for r in recovered for t in r['tasks']]),
            pd.DataFrame([t for r in recovered for t in r['robots']]),paths)


def offline_baseline_runs(directory, reference):
    """Select the separately collected baseline on the reference study grid."""
    baseline = study_definition(directory, robots=reference.robots,
                                services=reference.services, lambdas=reference.lambdas)
    baseline.seeds = reference.seeds
    baseline.scenario = reference.scenario.copy()
    baseline.configurations = baseline.detailed_configurations = [OFFLINE_BASELINE]
    metadata = source_metadata(baseline)
    raw = pd.read_csv(baseline.runs)
    runs = choose_runs(raw, baseline, metadata)
    if baseline.horizon != reference.horizon:
        raise ValueError('Offline baseline and reference study have different horizons')
    return baseline, raw, runs


def append_offline_baseline(runs, baseline):
    combined = pd.concat([runs, baseline], ignore_index=True)
    if combined.duplicated(KEYS).any():
        raise ValueError('Offline baseline overlaps existing study runs')
    if not combined.groupby('seed').known.nunique().eq(1).all():
        raise ValueError('Offline baseline and reference study do not share the same task sets')
    return combined


def prepare(recover=False,jobs=4,study=None):
    if jobs<1:raise ValueError('jobs must be positive')
    study=study or study_definition()
    raw_runs=pd.read_csv(study.runs)
    meta=source_metadata(study)
    runs=choose_runs(raw_runs,study,meta)
    sources=[study.runs]+([study.metadata] if study.metadata.exists() else [])
    if recover:
        tasks,robots,paths=recover_records(runs,jobs,study,meta)
        sources += paths
    elif study.tasks.exists() and study.robot_records.exists():
        tasks,robots=normalize_records(pd.read_csv(study.tasks),pd.read_csv(study.robot_records),raw_runs,runs,study)
        sources += [study.tasks,study.robot_records]
    else:
        raise ValueError('Task/robot sources missing. Use --recover to replay this study, or supply their paths in study JSON.')
    if study.offline_baseline_source is not None:
        baseline, baseline_raw, baseline_runs = offline_baseline_runs(study.offline_baseline_source, study)
        baseline_tasks, baseline_robots = normalize_records(
            pd.read_csv(baseline.tasks), pd.read_csv(baseline.robot_records),
            baseline_raw, baseline_runs, baseline)
        runs = append_offline_baseline(runs, baseline_runs)
        tasks = pd.concat([tasks, baseline_tasks], ignore_index=True)
        robots = pd.concat([robots, baseline_robots], ignore_index=True)
        study = replace(study, configurations=[*study.configurations, OFFLINE_BASELINE],
                        detailed_configurations=[*study.detailed_configurations, OFFLINE_BASELINE])
        sources += [baseline.runs, baseline.tasks, baseline.robot_records, baseline.metadata]
    validate_records(runs,tasks,robots,study.detailed_configurations)
    runs=runs.sort_values(KEYS).reset_index(drop=True)
    tasks=tasks.sort_values(KEYS+['task']).reset_index(drop=True)
    robots=robots.sort_values(KEYS+['robot']).reset_index(drop=True)
    robots['task_count']=robots.solid+robots.pickups
    pickups=robots.groupby(KEYS).agg(cross_robot_pickups=('pickups','sum'))
    chosen=select(runs,study.detailed_configurations).set_index(KEYS)
    low_count=(chosen.known-chosen.n_high).replace(0,np.nan)
    pickups['cross_robot_pickup_rate']=100*pickups.cross_robot_pickups/low_count
    pickups['detailed_records']=True
    runs=runs.merge(pickups,left_on=KEYS,right_index=True,how='left',validate='one_to_one')
    runs['detailed_records']=runs.detailed_records.eq(True)
    study.prepared.mkdir(parents=True,exist_ok=True)
    for name,frame in [('runs',runs),('tasks',tasks),('robots',robots)]:
        frame.to_csv(study.prepared/f'{name}.csv',index=False)
    alphas={f'{a}:{i}': (float(g.alpha.dropna().iloc[0]) if g.alpha.notna().any() else None)
            for (a,i),g in runs.groupby(['algorithm','idle'])}
    settings=dict(name=study.name,robots=int(study.robots),services=study.services,lambdas=study.lambdas,
                  seeds=study.seeds,configurations=study.configurations,detailed_configurations=study.detailed_configurations,
                  horizon=int(study.horizon),scenario=study.scenario,alphas=alphas)
    if study.offline_baseline_source is not None:
        settings["offline_baseline_source"] = str(study.offline_baseline_source)
    metadata=dict(schema_version=2,preparation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        settings=settings,coverage=dict(runs_configurations=len(study.configurations),tasks_and_robots_configurations=len(study.detailed_configurations)),
        legacy_missing_alpha_runs=int((runs.idle.ne('home')&runs.alpha.isna()).sum()),
        source_sha256={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
        prepared_sha256={name:hashlib.sha256((study.prepared/name).read_bytes()).hexdigest()
                        for name in ['runs.csv','tasks.csv','robots.csv']})
    (study.prepared/'meta.json').write_text(json.dumps(metadata,indent=2)+'\n')
    print(f'Prepared {len(runs)} runs, {len(tasks)} tasks and {len(robots)} robot records in {study.prepared}')
    return runs,tasks,robots


def load(prepared=None,with_metadata=False):
    prepared=Path(prepared) if prepared is not None else study_definition().prepared
    meta=json.loads((prepared/'meta.json').read_text())
    if meta.get('schema_version')!=2 or meta.get('preparation_sha256')!=hashlib.sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('Preparation code changed; run preparation again')
    for name,expected in meta['prepared_sha256'].items():
        if hashlib.sha256((prepared/name).read_bytes()).hexdigest()!=expected:
            raise ValueError(f'Prepared data changed: {name}; run preparation again')
    frames=tuple(pd.read_csv(prepared/f'{name}.csv') for name in ['runs','tasks','robots'])
    return (*frames,meta) if with_metadata else frames


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    add_study_arguments(parser)
    parser.add_argument('--recover',action='store_true')
    parser.add_argument('--jobs',type=int,default=4)
    args=parser.parse_args()
    try:
        prepare(args.recover,args.jobs,study_from_args(args))
    except (ValueError, FileNotFoundError) as exc:
        parser.error(str(exc))


if __name__=='__main__':main()
