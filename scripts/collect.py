"""Run every algorithm for each lambda, sensor count and robot count over several random
instances and save the raw results. Every combination runs on the same seeds.

Writes three CSVs to the output folder (plot them with scripts/plot.py), linked by `run`:

    runs.csv     one row per run: scenario, algorithm, lambda, J, wait, energy
    robots.csv   one row per robot per run: its tour length
    tasks.csv    one row per served task per run: its level (H/L) and wait

Also writes meta.json: the command, date, git commit, files with uncommitted
changes and every option, so a results folder can be traced back to the code
and settings that made it.

    python -m scripts.collect
    python -m scripts.collect --seeds 30 --high 10 --robots 4
"""
import argparse
import csv
import inspect
import itertools
import json
import os
import shlex
import subprocess
import sys
from datetime import datetime

from mrta import ALGORITHMS, LAMBDAS, make_instance, run


def main():
    # Scenario options default to make_instance's own defaults.
    defaults = {name: p.default for name, p in inspect.signature(make_instance).parameters.items()}
    ap = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    ap.add_argument("--seeds", type=int, default=100, help="number of random scenarios")
    ap.add_argument("--high", type=int, nargs="+", default=[10, 30],
                    help="number(s) of sensors (high-level tasks)")
    ap.add_argument("--robots", type=int, nargs="+", default=[4, 8], help="number(s) of robots m")
    ap.add_argument("--lam", type=float, nargs="+", default=LAMBDAS, help="lambda value(s), each in [0, 1]")
    ap.add_argument("--algorithm", nargs="+", choices=list(ALGORITHMS), default=list(ALGORITHMS),
                    help="algorithm(s) to run")
    ap.add_argument("--width", type=int, default=defaults["width"], help="grid width (length of the coast)")
    ap.add_argument("--height", type=int, default=defaults["height"], help="grid height")
    ap.add_argument("--reveal-prob", type=float, default=defaults["reveal_prob"],
                    help="chance a sensor hides a cluster")
    ap.add_argument("--max-cluster-size", type=int, default=defaults["max_cluster_size"],
                    help="largest cluster; each cluster has a random size from 1 to this")
    ap.add_argument("--cluster-radius", type=int, default=defaults["cluster_radius"],
                    help="max moves from a sensor to its low-level tasks")
    ap.add_argument("--horizon", type=int, default=1000, help="time at which the simulation stops")
    ap.add_argument("--out", default="results", help="output folder")
    args = ap.parse_args()
    if args.seeds < 1:
        ap.error("--seeds must be at least 1")
    os.makedirs(args.out, exist_ok=True)

    runs, robots, tasks = [], [], []
    for seed, n_high in itertools.product(range(args.seeds), args.high):
        scenario = dict(width=args.width, height=args.height, n_high=n_high,
                        reveal_prob=args.reveal_prob, max_cluster_size=args.max_cluster_size,
                        cluster_radius=args.cluster_radius)
        inst = make_instance(seed=seed, **scenario)
        for m, algo, lam in itertools.product(args.robots, args.algorithm, args.lam):
            res = run(inst, m=m, lam=lam, horizon=args.horizon, algorithm=algo)
            run_id = len(runs)
            runs.append(dict(run=run_id, seed=seed, algorithm=algo, lam=lam, robots=m, **scenario,
                             objective=res.objective, mean_wait=res.mean_wait, energy=res.energy,
                             served=res.served, known=res.known))
            robots += [dict(run=run_id, robot=i, tour_length=length)
                       for i, length in enumerate(res.tour_lengths, start=1)]
            tasks += [dict(run=run_id, level=task.level, wait=wait) for task, wait in res.done_at.items()]

    for name, rows in (("runs", runs), ("robots", robots), ("tasks", tasks)):
        write_csv(os.path.join(args.out, f"{name}.csv"), rows)
    commit, changed = git_state()
    meta = dict(command=shlex.join(["python", "-m", "scripts.collect", *sys.argv[1:]]),
                created=datetime.now().isoformat(timespec="seconds"),
                git_commit=commit, uncommitted_changes=changed, args=vars(args))
    with open(os.path.join(args.out, "meta.json"), "w") as f:
        json.dump(meta, f, indent=2)
    print(f"{len(runs)} runs written to {args.out}/")
    unserved = sum(r["known"] - r["served"] for r in runs)
    if unserved:
        print(f"note: {unserved} known tasks were not served by the horizon and are not in tasks.csv")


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
