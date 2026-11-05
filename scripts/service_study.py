"""Compare three algorithm/idle configurations with L service times.

    python -m scripts.service_study --seeds 30 --jobs 8

Each seed is checkpointed separately, so interrupted experiments can resume.
Completion times from mission start define J; tasks.csv also records starts and
discovery times. Service and idle time consume no movement energy. H service is
zero; L service is fixed, non-preemptive, and known to the planner.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import itertools
import json
from pathlib import Path

from mrta import ALGORITHMS, IDLE_POLICIES, LAMBDAS, PseudoDepot, make_instance, run
from scripts.collaboration_metrics import enrich
from scripts.collect import git_state, write_csv


CONFIGURATIONS = [('greedy', 'home'), ('greedy_ls', 'home'), ('greedy_reassign', 'pseudo_depot')]


def scenario(job):
    seed, settings, out, fingerprint = job
    path = Path(out) / 'checkpoints' / f'seed_{seed:03d}.json'
    if path.exists():
        saved = json.loads(path.read_text())
        if saved['fingerprint'] != fingerprint:
            raise ValueError(f'Checkpoint settings differ: {path}')
        return str(path)
    inst = make_instance(seed=seed, width=80, height=40, n_high=30,
                         reveal_prob=0.6, max_cluster_size=6, cluster_radius=6)
    rows = []
    for duration, m, lam, (algorithm, idle) in itertools.product(
            settings['service_times'], settings['robots'], settings['lam'], settings['configurations']):
        policy = PseudoDepot(0.5) if idle == 'pseudo_depot' else idle
        result = run(inst, m=m, lam=lam, horizon=settings['horizon'], algorithm=algorithm,
                     idle=policy, service_time=duration)
        if result.served != len(inst.all_tasks) or result.mission_end == settings['horizon']:
            raise ValueError(f'Incomplete mission: seed={seed}, service={duration}, '
                             f'm={m}, lambda={lam}, algorithm={algorithm}; increase horizon')
        tasks = [dict(task=task.id, level=task.level, wait=finish,
                      start_time=result.started_at[task], revealed_at=result.revealed_at.get(task, 0),
                      response_time=result.started_at[task] - result.revealed_at.get(task, 0),
                      service_duration=duration if task.level == 'L' else 0,
                      robot=result.served_by[task] + 1) for task, finish in result.done_at.items()]
        low = [task for task in tasks if task['level'] == 'L']
        row = dict(seed=seed, algorithm=algorithm, idle=idle,
                   alpha=0.5 if idle == 'pseudo_depot' else None, robots=m, lam=lam,
                   service_time=duration, width=80, height=40, n_high=30,
                   reveal_prob=0.6, max_cluster_size=6, cluster_radius=6,
                   objective=result.objective, mean_wait=result.mean_wait, energy=result.energy,
                   served=result.served, known=result.known, mean_start_wait=result.mean_start_wait,
                   mean_low_response=sum(t['response_time'] for t in low) / len(low) if low else 0,
                   makespan=result.makespan, mission_end=result.mission_end,
                   plan_seconds=result.plan_seconds)
        robots = [dict(robot=i, tour_length=n) for i, n in enumerate(result.tour_lengths, 1)]
        enrich(row, robots, tasks, inst)
        rows.append(dict(row=row, robots=robots, tasks=tasks))
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(dict(fingerprint=fingerprint, runs=rows)))
    temp.replace(path)
    return str(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--seeds', type=int, default=30)
    ap.add_argument('--service-times', type=int, nargs='+', default=[0, 5, 20])
    ap.add_argument('--robots', type=int, nargs='+', default=[4, 8])
    ap.add_argument('--lam', type=float, nargs='+', default=LAMBDAS)
    ap.add_argument('--horizon', type=int, default=10000)
    ap.add_argument('--jobs', type=int, default=8)
    ap.add_argument('--configurations', nargs='+',
                    choices=[f'{algorithm}:{idle}' for algorithm in ALGORITHMS for idle in IDLE_POLICIES],
                    default=[f'{algorithm}:{idle}' for algorithm, idle in CONFIGURATIONS],
                    help='exact algorithm:idle pairs to collect; useful for adding only new controls')
    ap.add_argument('--out', default='results/service_times_30')
    args = ap.parse_args()
    if args.seeds < 1 or args.jobs < 1 or args.horizon < 1:
        ap.error('seeds, jobs and horizon must be positive')
    if any(s < 0 for s in args.service_times) or any(m < 1 for m in args.robots):
        ap.error('service times must be nonnegative; robot counts must be positive')
    if any(not 0 <= lam <= 1 for lam in args.lam):
        ap.error('lambda must be between 0 and 1')
    out = Path(args.out)
    (out / 'checkpoints').mkdir(parents=True, exist_ok=True)
    settings = {key: getattr(args, key) for key in ['service_times', 'robots', 'lam', 'horizon']}
    settings['configurations'] = [pair.split(':') for pair in args.configurations]
    root = Path(__file__).resolve().parents[1]
    files = ['mrta/sim.py', 'mrta/objective.py', 'mrta/idle.py', 'mrta/problem.py',
             'scripts/service_study.py', 'scripts/collaboration_metrics.py']
    files += [str(p.relative_to(root)) for p in sorted((root / 'mrta/algorithms').glob('*.py'))]
    hashes = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in files}
    fingerprint = hashlib.sha256(json.dumps([settings, hashes], sort_keys=True).encode()).hexdigest()
    commit, changed = git_state()
    (out / 'meta.json').write_text(json.dumps(dict(args=vars(args), settings=settings,
        configurations=settings['configurations'], code_sha256=hashes, fingerprint=fingerprint,
        git_commit=commit, uncommitted_changes=changed), indent=2))
    jobs = [(seed, settings, str(out), fingerprint) for seed in range(args.seeds)]
    with ProcessPoolExecutor(args.jobs) as pool:
        paths = []
        for i, path in enumerate(pool.map(scenario, jobs), 1):
            paths.append(path)
            print(f'{i}/{args.seeds} seeds checkpointed', flush=True)
    runs, robots, tasks = [], [], []
    for path in paths:
        for result in json.loads(Path(path).read_text())['runs']:
            run_id = len(runs)
            runs.append(dict(run=run_id, **result['row']))
            robots.extend(dict(run=run_id, **robot) for robot in result['robots'])
            tasks.extend(dict(run=run_id, **task) for task in result['tasks'])
    for name, rows in [('runs', runs), ('robots', robots), ('tasks', tasks)]:
        write_csv(out / f'{name}.csv', rows)
    print(f'{len(runs)} complete runs written to {out}', flush=True)


if __name__ == '__main__':
    main()
