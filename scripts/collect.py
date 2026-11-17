"""Run every algorithm with the selected idle policies (or exact --configurations) for
each lambda, sensor count, robot count and service time over several random instances
and save the raw results. Every combination runs on the same seeds.

Writes three CSVs to the output folder (plot them with scripts/figures/plot.py), linked by `run`:

    runs.csv     one row per run: scenario, algorithm, idle policy (and its alpha),
                 lambda, J, wait, energy
    robots.csv   one row per robot per run: its tour length
    tasks.csv    one row per served task per run: its level (H/L) and wait

Also writes meta.json: the command, date, git commit, files with uncommitted
changes and every option, so a results folder can be
traced back to the code and settings that made it.

    python -m scripts.collect
    python -m scripts.collect --seeds 30 --robots 4
    python -m scripts.collect --idle home pseudo_depot pseudo_depot_used
    python -m scripts.collect --seeds 30 --service-time 0 20 --horizon 10000 \\
        --configurations greedy:home greedy_ls:home greedy_reassign:pseudo_depot
"""
import argparse
import csv
import hashlib
import inspect
import itertools
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime

from scripts.data.collaboration_metrics import enrich

from mrta import ALGORITHMS, IDLE_POLICIES, PseudoDepot, make_instance, run


# Preserve the existing sample points and fill in the gaps at 0.05 intervals.
TRADEOFF_LAMBDAS = [i / 20 for i in range(20)] + [0.99]


def main():
    # Scenario options default to make_instance's own defaults.
    defaults = {name: p.default for name, p in inspect.signature(make_instance).parameters.items()}
    ap = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    ap.add_argument("--seeds", type=int, default=100, help="number of random scenarios")
    ap.add_argument("--seed-start", type=int, default=0, help="first random scenario seed")
    ap.add_argument("--high", type=int, nargs="+", default=[30],
                    help="number(s) of sensors (high-level tasks)")
    ap.add_argument("--robots", type=int, nargs="+", default=[4, 8], help="number(s) of robots m")
    ap.add_argument("--lam", type=float, nargs="+", default=TRADEOFF_LAMBDAS, help="lambda value(s), each in [0, 1]")
    ap.add_argument("--algorithm", nargs="+", choices=list(ALGORITHMS), default=list(ALGORITHMS),
                    help="algorithm(s) to run")
    ap.add_argument("--idle", nargs="+", choices=list(IDLE_POLICIES), default=["home", "pseudo_depot"],
                    help="idle policy(ies) to run with each algorithm")
    ap.add_argument("--configurations", nargs="+", metavar="ALGORITHM:IDLE",
                    choices=[f"{a}:{i}" for a in ALGORITHMS for i in IDLE_POLICIES],
                    help="exact algorithm:idle pairs to run, instead of every --algorithm with every --idle")
    ap.add_argument("--alpha", type=float, nargs="+", default=[0.5],
                    help="pseudo-depot position(s), each in [0, 1]: 0 at the depot, 1 in the "
                         "middle of its side's sensors (pseudo-depot policies only)")
    ap.add_argument("--width", type=int, default=defaults["width"], help="grid width (length of the coast)")
    ap.add_argument("--height", type=int, default=defaults["height"], help="grid height")
    ap.add_argument("--reveal-prob", type=float, default=defaults["reveal_prob"],
                    help="chance a sensor hides a cluster")
    ap.add_argument("--max-cluster-size", type=int, default=defaults["max_cluster_size"],
                    help="largest cluster; each cluster has a random size from 1 to this")
    ap.add_argument("--cluster-radius", type=int, default=defaults["cluster_radius"],
                    help="max moves from a sensor to its low-level tasks")
    ap.add_argument("--predictive", action="store_true", help="estimate hidden work during planning")
    ap.add_argument("--horizon", type=int, default=1000, help="time at which the simulation stops")
    ap.add_argument("--service-time", type=int, nargs="+", default=[0],
                    help="fixed non-preemptive service duration(s) for each low-level task")
    ap.add_argument("--out", default="results", help="output folder")
    ap.add_argument("--jobs", type=int, default=os.cpu_count(),
                    help="scenarios run in parallel (1 = one at a time)")
    ap.add_argument("--resume", action="store_true", help="reuse completed scenario checkpoints for identical settings and code")
    args = ap.parse_args()
    if args.seeds < 1:
        ap.error("--seeds must be at least 1")
    if args.seed_start < 0:
        ap.error("--seed-start must be nonnegative")
    if args.jobs < 1:
        ap.error("--jobs must be at least 1")
    if any(s < 0 for s in args.service_time):
        ap.error("--service-time values must be nonnegative")
    if not all(0 <= alpha <= 1 for alpha in args.alpha):
        ap.error("--alpha values must be between 0 and 1")
    pairs = ([pair.split(":") for pair in args.configurations] if args.configurations else
             [(algo, idle) for algo in args.algorithm for idle in args.idle])
    # Pseudo-depot policies run once per alpha; alpha is blank for the others.
    configs = [(algo, idle, alpha) for algo, idle in pairs
               for alpha in (args.alpha if issubclass(IDLE_POLICIES[idle], PseudoDepot) else [None])]
    os.makedirs(args.out, exist_ok=True)

    # Each scenario (seed, sensor count) runs in its own process; results come back in
    # scenario order, so run ids are the same whatever the number of jobs.
    scenarios = list(itertools.product(range(args.seed_start, args.seed_start + args.seeds), args.high))
    signature = collection_signature(args, configs)
    checkpoint_dir = Path(args.out)/'checkpoints'/signature
    if args.resume and not checkpoint_dir.is_dir():
        ap.error('No matching checkpoints for these settings and code; run without --resume to start a new collection')
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    runs, robots, tasks = [], [], []
    with ProcessPoolExecutor(args.jobs) as pool:
        results = pool.map(checkpointed_scenario, scenarios, itertools.repeat(args), itertools.repeat(configs),
                           itertools.repeat(str(checkpoint_dir)), itertools.repeat(args.resume))
        for done, scenario_runs in enumerate(results, start=1):
            for run_row, robot_rows, task_rows in scenario_runs:
                run_id = len(runs)
                runs.append(dict(run=run_id, **run_row))
                robots += [dict(run=run_id, **robot) for robot in robot_rows]
                tasks += [dict(run=run_id, **task) for task in task_rows]
            print(f"\r{done}/{len(scenarios)} scenarios", end="", flush=True)
    print()

    for name, rows in (("runs", runs), ("robots", robots), ("tasks", tasks)):
        write_csv(os.path.join(args.out, f"{name}.csv"), rows)
    commit, changed = git_state()
    meta = dict(command=shlex.join(["python", "-m", "scripts.collect", *sys.argv[1:]]),
                created=datetime.now().isoformat(timespec="seconds"),
                git_commit=commit, uncommitted_changes=changed, args=vars(args),
                code_sha256={str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                             for p in sorted(Path('mrta').rglob('*.py'))})
    with open(os.path.join(args.out, "meta.json"), "w") as f:
        json.dump(meta, f, indent=2)
    print(f"{len(runs)} runs written to {args.out}/")
    unserved = sum(r["known"] - r["served"] for r in runs)
    if unserved:
        print(f"note: {unserved} known tasks were not served by the horizon and are not in tasks.csv")


def collection_signature(args, configs):
    """Worker count and output location do not change simulation results."""
    settings = {k:v for k,v in vars(args).items() if k not in {'jobs','out','resume'}}
    root = Path(__file__).resolve().parents[1]
    sources = [*sorted((root/'mrta').rglob('*.py')), Path(__file__).resolve(),
               root/'scripts/data/collaboration_metrics.py']
    payload = dict(version=1, settings=settings, configurations=configs,
                   code={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources})
    return hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()


def checkpointed_scenario(scenario, args, configs, directory, resume):
    """Save a whole scenario atomically, including task and robot records."""
    seed, high = scenario
    path = Path(directory)/f'seed_{seed}_high_{high}.json'
    if resume and path.exists():
        saved = json.loads(path.read_text())
        payload = json.dumps(saved['records'],sort_keys=True,allow_nan=False)
        if saved['sha256'] != hashlib.sha256(payload.encode()).hexdigest():
            raise ValueError(f'Checkpoint content changed: {path}')
        return saved['records']
    records = run_scenario(scenario,args,configs)
    payload = json.dumps(records,sort_keys=True,allow_nan=False)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(dict(records=records,sha256=hashlib.sha256(payload.encode()).hexdigest()),allow_nan=False))
    temporary.replace(path)
    return records


def run_scenario(scenario, args, configs):
    """Every combination of service time, robots, configuration (algorithm, idle policy,
    alpha) and lambda on one instance. Returns, per run, its runs.csv row (without the
    run id), its robots.csv rows and its tasks.csv rows."""
    seed, n_high = scenario
    params = dict(width=args.width, height=args.height, n_high=n_high,
                  reveal_prob=args.reveal_prob, max_cluster_size=args.max_cluster_size,
                  cluster_radius=args.cluster_radius)
    inst = make_instance(seed=seed, **params)
    out = []
    for service, m, (algo, idle, alpha), lam in itertools.product(
            args.service_time, args.robots, configs, args.lam):
        policy = IDLE_POLICIES[idle](alpha) if alpha is not None else idle
        res = run(inst, m=m, lam=lam, horizon=args.horizon, algorithm=algo, idle=policy,
                  service_time=service, predictive=getattr(args, "predictive", False))
        row = dict(seed=seed, algorithm=algo, idle=idle, alpha=alpha, lam=lam, robots=m, **params,
                   objective=res.objective, mean_wait=res.mean_wait, energy=res.energy,
                   served=res.served, known=res.known, service_time=service, predictive=res.predictive,
                   mean_start_wait=res.mean_start_wait, mission_end=res.mission_end,
                   makespan=res.makespan, plan_seconds=res.plan_seconds)
        robot_rows = [dict(robot=i, tour_length=n) for i, n in enumerate(res.tour_lengths, 1)]
        task_rows = [dict(task=t.id, level=t.level, wait=finish,
                          start_time=res.started_at[t], revealed_at=res.revealed_at.get(t, 0),
                          service_duration=service if t.level == 'L' else 0,
                          robot=res.served_by[t]+1) for t, finish in res.done_at.items()]
        enrich(row, robot_rows, task_rows, inst)
        out.append((row, robot_rows, task_rows))
    return out


def git_state():
    """The current commit and the files with uncommitted changes, or (None, None) outside git."""
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        git = lambda *cmd: subprocess.run(["git", *cmd], cwd=repo, capture_output=True, text=True,
                                          check=True).stdout
        return git("rev-parse", "HEAD").strip(), [line[3:] for line in git("status", "--porcelain").splitlines()]
    except (OSError, subprocess.CalledProcessError):
        return None, None


def write_csv(path, rows):
    """Write a list of dicts as a CSV, using the first row's keys as the header."""
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
