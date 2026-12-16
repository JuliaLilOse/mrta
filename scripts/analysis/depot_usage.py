"""Optional pseudo-depot trip diagnostics across matched service times.

python -m scripts.analysis.depot_usage --service-time 0 20 60 --horizon 10000
Runs new simulations. Existing historical depot-usage data is not an input.
"""
import argparse
import itertools
import os
import json
import hashlib
import shlex
import sys
from pathlib import Path
from datetime import datetime
import numpy as np
from statistics import median

import pandas as pd
from concurrent.futures import ProcessPoolExecutor

from mrta import ALGORITHMS, LAMBDAS, PseudoDepot, make_instance, run


class TripLog(PseudoDepot):
    """PseudoDepot that records each parking trip; it moves robots exactly as PseudoDepot does."""

    def start(self, instance):
        super().start(instance)
        self.trips, self.open, self.used, self.last, self.step = [], {}, set(), None, 0

    def advance(self, positions):
        if self.last is not None:          # count the moves made since the last step
            for trip in self.open.values():
                robot=trip['robot']
                trip['moves'] += int(positions[robot] != self.last[robot])
                trip['waiting_steps'] += int(positions[robot] == self.last[robot] == self.points[trip['point']])
                trip['reached'] |= positions[robot] == self.points[trip['point']]

    def goals(self, positions, tours, pending):
        self.advance(positions)
        before = {robot: k for k, robot in enumerate(self.holder) if robot is not None}
        goals = super().goals(positions, tours, pending)
        after = {robot: k for k, robot in enumerate(self.holder) if robot is not None}
        for robot, k in before.items():
            if after.get(robot) != k:
                self.close(robot, positions, tours)
        for robot, k in after.items():
            if before.get(robot) != k:
                left = [self.grid.dist(self.points[k], t.pos) for t in pending
                        if t.level == "H" and t in self.sides[k]]
                self.open[robot] = dict(robot=robot, point=k, start_step=self.step, moves=0,
                                        start_pos=positions[robot], reached=False, waiting_steps=0,
                                        first_trip_unused_robot=robot not in self.used,
                                        side_unvisited=len(left), side_sensors=len(self.sides[k]),
                                        nearest_unvisited=min(left), median_unvisited=median(left))
        for robot, trip in self.open.items():
            trip["reached"] |= positions[robot] == self.points[trip["point"]]
        self.used |= {i for i, tour in enumerate(tours) if tour}
        self.last, self.step = list(positions), self.step + 1
        return goals

    def close(self, robot, positions, tours):
        trip, pos, dist = self.open.pop(robot), positions[robot], self.grid.dist
        called = bool(tours[robot])
        trip.update(end_step=self.step, duration=self.step-trip["start_step"], outcome="called" if called else "unused",
                    extra_moves=None if called else
                    trip["moves"] + dist(pos, self.depot) - dist(trip["start_pos"], self.depot),
                    head_start=dist(self.depot, tours[robot][0].pos) - dist(pos, tours[robot][0].pos)
                    if called else None)
        del trip["start_pos"]
        self.trips.append(trip)

    def finish(self, positions, complete):
        """Count the final move; unfinished parking at the cutoff is censored."""
        self.advance(positions)
        for robot in list(self.open):
            self.close(robot, positions, [[]] * len(positions))
            if not complete:
                self.trips[-1].update(outcome='censored',extra_moves=None)


RUN_KEYS = ['seed','algorithm','alpha','robots','lam','service_time']
SETTING = RUN_KEYS[1:]
TRIP_FIELDS = ['robot','point','start_step','moves','reached','waiting_steps',
               'first_trip_unused_robot','side_unvisited','side_sensors','nearest_unvisited',
               'median_unvisited','end_step','duration','outcome','extra_moves','head_start']
DIAGNOSTICS = ['trips','unused_trips','called_trips','unused_trips_pct','parked_robots',
               'parked_never_called_pct','unused_from_never_used_robot_pct','unused_extra_moves',
               'unused_extra_moves_pct_fleet_travel',
               'called_head_start','mean_parking_duration','mean_waiting_steps',
               'robots_used','mean_completion_time','mission_duration','fleet_travel']


def run_seed(seed, args):
    inst = make_instance(seed=seed,n_high=args.high,width=args.width,height=args.height,
                         reveal_prob=args.reveal_prob,max_cluster_size=args.max_cluster_size,
                         cluster_radius=args.cluster_radius)
    trips, missions = [], []
    for service,m,algo,alpha,lam in itertools.product(
            args.service_time,args.robots,args.algorithm,args.alpha,args.lam):
        policy=TripLog(alpha)
        result=run(inst,m=m,lam=lam,horizon=args.horizon,algorithm=algo,idle=policy,
                   service_time=service,record=True)
        positions=[trajectory[-1] for trajectory in result.trajectories]
        complete=result.served==len(inst.all_tasks) and all(pos==inst.depot for pos in positions)
        policy.finish(positions,complete)
        key=dict(seed=seed,algorithm=algo,alpha=alpha,robots=m,lam=lam,service_time=service)
        missions.append(dict(key,complete=complete,served=result.served,total_tasks=len(inst.all_tasks),
            fleet_travel=result.fleet_travel,mean_completion_time=result.mean_completion_time,
            mission_duration=result.mission_end,robots_used=len(set(result.served_by.values()))))
        trips.extend(dict(key,**trip) for trip in policy.trips)
    return trips,missions


def summarize_trips(trips, missions):
    """One observation per scenario; keep zero-trip missions in denominators."""
    groups={key:group for key,group in trips.groupby(RUN_KEYS)}
    records=[]
    for mission in missions.to_dict('records'):
        key=tuple(mission[k] for k in RUN_KEYS)
        group=groups.get(key,trips.iloc[:0])
        unused=group[group.outcome.eq('unused')]
        called=group[group.outcome.eq('called')]
        parked=group.groupby('robot').outcome.apply(lambda values:values.eq('unused').all())
        total=len(group)
        row=dict(mission,trips=total,unused_trips=len(unused),called_trips=len(called),
            unused_trips_pct=100*len(unused)/total if total else np.nan,
            parked_robots=len(parked),parked_never_called_pct=100*parked.mean() if len(parked) else np.nan,
            unused_from_never_used_robot_pct=100*unused.first_trip_unused_robot.mean() if len(unused) else np.nan,
            unused_extra_moves=unused.extra_moves.sum(),
            unused_extra_moves_pct_fleet_travel=(
                100*unused.extra_moves.sum()/mission['fleet_travel'] if mission['fleet_travel'] else np.nan),
            called_head_start=called.head_start.mean(),mean_parking_duration=group.duration.mean(),
            mean_waiting_steps=group.waiting_steps.mean(),censored_trips=int(group.outcome.eq('censored').sum()))
        # Cut-off missions remain in raw exports but do not enter outcome comparisons.
        if not mission['complete']:
            for metric in DIAGNOSTICS:
                row[metric]=np.nan
        records.append(row)
    per_run=pd.DataFrame(records)
    long=per_run.melt(id_vars=RUN_KEYS+['complete'],value_vars=DIAGNOSTICS,var_name='metric',value_name='value')
    summary=long.groupby(SETTING+['metric']).value.agg(
        scenarios='size',valid_scenarios='count',mean='mean',std='std',minimum='min',
        median='median',maximum='max').reset_index()
    baseline_service=int(per_run.service_time.min())
    match=[k for k in RUN_KEYS if k!='service_time']
    baseline=per_run[per_run.service_time.eq(baseline_service)].set_index(match)
    changes=[]
    for service in sorted(set(per_run.service_time)-{baseline_service}):
        target=per_run[per_run.service_time.eq(service)].set_index(match)
        if not baseline.index.is_unique or not target.index.is_unique or set(baseline.index)!=set(target.index):
            raise ValueError('Expected matching scenario seeds for service comparisons')
        delta=(target.reindex(baseline.index)[DIAGNOSTICS]-baseline[DIAGNOSTICS]).reset_index()
        delta['service_time']=service;delta['baseline_service_time']=baseline_service
        changes.append(delta)
    paired=pd.concat(changes,ignore_index=True) if changes else pd.DataFrame(
        columns=match+DIAGNOSTICS+['service_time','baseline_service_time'])
    pair_long=paired.melt(id_vars=RUN_KEYS+['baseline_service_time'],value_vars=DIAGNOSTICS,
                          var_name='metric',value_name='change')
    paired_summary=pair_long.groupby(SETTING+['baseline_service_time','metric']).change.agg(
        scenarios='size',valid_pairs='count',mean='mean',std='std',
        q1=lambda x:x.quantile(.25),median='median',q3=lambda x:x.quantile(.75)).reset_index()
    return dict(per_scenario=per_run,summary=summary,paired_service_changes=paired,
                paired_service_summary=paired_summary)


def main():
    ap = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    ap.add_argument("--seeds", type=int, default=100, help="number of random scenarios")
    ap.add_argument("--high", type=int, default=30, help="number of high-level tasks")
    ap.add_argument("--robots", type=int, nargs="+", default=[4, 8], help="number(s) of robots m")
    ap.add_argument("--lam", type=float, nargs="+", default=LAMBDAS, help="lambda value(s)")
    ap.add_argument("--algorithm", nargs="+", choices=list(ALGORITHMS), default=list(ALGORITHMS))
    ap.add_argument("--alpha", type=float, nargs="+", default=[0.5], help="pseudo-depot position(s)")
    ap.add_argument("--horizon", type=int, default=10000, help="time at which the simulation stops")
    ap.add_argument("--out", default="results/depot_usage_service_times", help="output folder")
    ap.add_argument("--jobs", type=int, default=os.cpu_count(), help="seeds run in parallel")
    ap.add_argument('--service-time',type=int,nargs='+',default=[0,20,60],help='low-level task service durations on matched seeds')
    ap.add_argument('--width',type=int,default=80)
    ap.add_argument('--height',type=int,default=40)
    ap.add_argument('--reveal-prob',type=float,default=.6)
    ap.add_argument('--max-cluster-size',type=int,default=6)
    ap.add_argument('--cluster-radius',type=int,default=6)
    args = ap.parse_args()
    if args.seeds<1 or args.jobs<1 or args.high<1 or args.horizon<1:
        ap.error('Seeds, jobs, high-level task count and horizon must be positive')
    for name in ['service_time','robots','algorithm','alpha','lam']:
        values=getattr(args,name)
        if len(values)!=len(set(values)):
            ap.error(f'{name} values must be distinct')
    if any(s<0 for s in args.service_time) or any(m<1 for m in args.robots):
        ap.error('Service durations must be nonnegative and robot counts positive')
    if not all(0<=v<=1 for v in args.lam+args.alpha):
        ap.error('Lambda and alpha must lie between 0 and 1')
    # Avoid replacing existing historical or completed diagnostic collections.
    if any((Path(args.out)/name).exists() for name in ['trips.csv','runs.csv','summary.csv']):
        ap.error('Output folder already contains diagnostic results; choose a new --out folder')
    os.makedirs(args.out, exist_ok=True)

    trips, runs = [], []
    with ProcessPoolExecutor(args.jobs) as pool:
        for done, (t, r) in enumerate(pool.map(run_seed, range(args.seeds), itertools.repeat(args)), 1):
            trips += t
            runs += r
            print(f"\r{done}/{args.seeds} seeds", end="", flush=True)
    print()
    trips=pd.DataFrame(trips,columns=RUN_KEYS+TRIP_FIELDS)
    missions=pd.DataFrame(runs)
    trips.to_csv(Path(args.out)/'trips.csv',index=False)
    missions.to_csv(Path(args.out)/'runs.csv',index=False)
    tables=summarize_trips(trips,missions)
    for name,table in tables.items():
        table.to_csv(Path(args.out)/f'{name}.csv',index=False)
    root=Path(__file__).resolve().parents[2]
    sources=[*sorted((root/'mrta').rglob('*.py')),Path(__file__).resolve()]
    metadata=dict(created=datetime.now().isoformat(timespec='seconds'),args=vars(args),
        command=shlex.join(['python','-m','scripts.analysis.depot_usage',*sys.argv[1:]]),
        code_sha256={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
        definitions=dict(used='robot completes at least one task',
            unused='parking ends without assignment after the side has no undiscovered high-level tasks',
            called='robot assigned tasks while traveling to or waiting at the point',
            censored='parking unresolved at simulation cutoff; excluded from outcome comparisons',
            head_start='depot-to-first-task distance minus distance from robot at assignment; geometric, not causal time savings',
            unused_extra_moves='parking moves plus return distance minus direct return from parking start',
            summary='equal-weight per-scenario means; undefined rates remain missing, valid counts reported',
            paired_changes='target minus lowest service duration; percentage-rate changes are percentage points, other changes native units',
            duration='time from parking assignment to release, including travel and waiting',
            waiting_steps='stationary steps at the pseudo-depot, not service time'))
    (Path(args.out)/'meta.json').write_text(json.dumps(metadata,indent=2)+'\n')
    print(f'Wrote {len(missions)} missions and {len(trips)} parking trips to {args.out}')
    incomplete=int((~missions.complete).sum())
    if incomplete:
        print(f'{incomplete} incomplete missions retained in raw records but excluded from comparison metrics; increase --horizon.')


if __name__ == '__main__':
    main()
