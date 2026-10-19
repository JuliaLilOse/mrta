"""Run every algorithm for each lambda over several random instances and save the raw results.

--robots and --high take several values; every combination is run on the same
seeds, so robot and sensor counts can be compared.

Writes three CSVs to the output folder (plot them with scripts/plot.py):

    runs.csv     one row per run: scenario, algorithm, lambda, J, wait, energy, handoffs, ...
    robots.csv   one row per robot per run: its tour length
    tasks.csv    one row per served task per run: its level (H/L), wait, when it was
                 revealed, its response time (wait - revealed_at), the robot that
                 served it and, for low-level tasks, the robot that revealed it

A handoff is a low-level task served by a different robot from the one that revealed it.

`run` is the same id in all three files, so rows can be matched up.

Also writes meta.json: the command, date, git commit, files with uncommitted
changes and every option, so a results folder can be traced back to the code
and settings that made it.

    python -m scripts.collect --seeds 30 --robots 4
    python -m scripts.collect --algorithm greedy --lam 0 0.5 0.9
    python -m scripts.collect --high 5 10 20 40 --robots 2 4 8 --out results/grid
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
    ap.add_argument("--robots", type=int, nargs="+", default=[4], help="number(s) of robots m")
    ap.add_argument("--lam", type=float, nargs="+", default=LAMBDAS, help="lambda value(s), each in [0, 1]")
    ap.add_argument("--width", type=int, default=defaults["width"], help="grid width (length of the coast)")
    ap.add_argument("--height", type=int, default=defaults["height"], help="grid height")
    ap.add_argument("--high", type=int, nargs="+", default=[defaults["n_high"]],
                    help="number(s) of sensors (high-level tasks)")
    ap.add_argument("--reveal-prob", type=float, default=defaults["reveal_prob"],
                    help="chance a sensor hides a cluster")
    ap.add_argument("--max-cluster-size", type=int, default=defaults["max_cluster_size"],
                    help="largest cluster; each cluster has a random size from 1 to this")
    ap.add_argument("--cluster-radius", type=int, default=defaults["cluster_radius"],
                    help="max moves from a sensor to its low-level tasks")
    ap.add_argument("--horizon", type=int, default=1000, help="time at which the simulation stops")
    ap.add_argument("--out", default="results", help="output folder")
    ap.add_argument("--algorithm", nargs="+", choices=list(ALGORITHMS), default=list(ALGORITHMS),
                    help="algorithm(s) to run")
    args = ap.parse_args()
    if args.seeds < 1:
        ap.error("--seeds must be at least 1")
    os.makedirs(args.out, exist_ok=True)

    runs, robots, tasks = [], [], []
    for seed in range(args.seeds):
        for n_high in args.high:
            scenario = dict(width=args.width, height=args.height, n_high=n_high,
                            reveal_prob=args.reveal_prob, max_cluster_size=args.max_cluster_size,
                            cluster_radius=args.cluster_radius)
            inst = make_instance(seed=seed, **scenario)
            for m, algo, lam in itertools.product(args.robots, args.algorithm, args.lam):
                res = run(inst, m=m, lam=lam, horizon=args.horizon, algorithm=algo)
                run_id = len(runs)

                runs.append(dict(run=run_id, seed=seed, algorithm=algo, lam=lam,
                                 robots=m, horizon=args.horizon, **scenario,
                                 objective=res.objective, total_wait=res.total_wait,
                                 mean_wait=res.mean_wait, energy=res.energy,
                                 makespan=res.makespan, served=res.served, known=res.known,
                                 handoffs=res.handoffs, replans=res.replans,
                                 plan_seconds=round(res.plan_seconds, 4)))

                for robot, length in enumerate(res.tour_lengths, start=1):
                    robots.append(dict(run=run_id, robot=robot, tour_length=length))

                # Robots are numbered from 1, as in robots.csv; sensors have no discoverer
                # and are known from time 0, so their response is their wait.
                for task, wait in res.done_at.items():
                    found = res.discovered_by.get(task)
                    revealed = res.revealed_at.get(task, 0)
                    tasks.append(dict(run=run_id, task=task.id, level=task.level, wait=wait,
                                      revealed_at=revealed, response=wait - revealed,
                                      robot=res.served_by[task] + 1,
                                      discovered_by="" if found is None else found + 1))

    write_csv(os.path.join(args.out, "runs.csv"), runs)
    write_csv(os.path.join(args.out, "robots.csv"), robots)
    write_csv(os.path.join(args.out, "tasks.csv"), tasks)
    commit, changed = git_state()
    meta = dict(command=shlex.join(["python", "-m", "scripts.collect", *sys.argv[1:]]),
                created=datetime.now().isoformat(timespec="seconds"),
                git_commit=commit, uncommitted_changes=changed, args=vars(args))
    with open(os.path.join(args.out, "meta.json"), "w") as f:
        json.dump(meta, f, indent=2)
    unserved = sum(r["known"] - r["served"] for r in runs)
    print(f"{len(runs)} runs, {len(robots)} robot rows, {len(tasks)} task rows written to {args.out}/")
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
    if not rows:
        print(f"skipped {path}: no rows")
        return
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
