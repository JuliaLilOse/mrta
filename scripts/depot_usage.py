"""Measure how often robots sent to a pseudo-depot end up serving nothing from it.

A parking trip starts when the pseudo_depot policy gives an idle robot a point and ends
when it lets the robot go, for one of two reasons:

    called    the robot was given tasks (on the way, or while waiting)
    unused    its side has no unvisited sensor left, so the robot heads home
              (or the horizon stopped the mission first)

Runs the pseudo_depot policy for every algorithm, robot count and lambda over the same
seeds as scripts.collect and writes to the output folder:

    trips.csv     one row per parking trip: who, when, outcome, whether the robot reached
                  the point, its moves on the trip, and
                    extra_moves   for an unused trip, moves beyond going straight home
                                  from where the trip started
                    head_start    for a called trip, how many moves closer the robot was
                                  to its first task than the depot is
                    first_trip_unused_robot  the robot had never had a task before this trip
                    side_unvisited, side_sensors  unvisited / all sensors on the point's
                                  side when the trip started
                    nearest_unvisited, median_unvisited  moves from the point to the
                                  nearest / median unvisited sensor on its side then
    summary.csv   per algorithm, robot count and lambda: trips per run, % of trips unused,
                  % of parked robots never called from a point, and the unused trips'
                  extra moves as % of fleet energy

    python -m scripts.depot_usage
    python -m scripts.depot_usage --seeds 30 --robots 4 --alpha 0.25 0.5
"""
import argparse
import itertools
import os
from statistics import median

import pandas as pd
from concurrent.futures import ProcessPoolExecutor

from mrta import ALGORITHMS, LAMBDAS, PseudoDepot, make_instance, run


class TripLog(PseudoDepot):
    """PseudoDepot that records each parking trip; it moves robots exactly as PseudoDepot does."""

    def start(self, instance):
        super().start(instance)
        self.trips, self.open, self.used, self.last, self.step = [], {}, set(), None, 0

    def goals(self, positions, tours, pending):
        if self.last is not None:          # count the moves made since the last step
            for trip in self.open.values():
                trip["moves"] += positions[trip["robot"]] != self.last[trip["robot"]]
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
                                        start_pos=positions[robot], reached=False,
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
        trip.update(end_step=self.step, outcome="called" if called else "unused",
                    extra_moves=None if called else
                    trip["moves"] + dist(pos, self.depot) - dist(trip["start_pos"], self.depot),
                    head_start=dist(self.depot, tours[robot][0].pos) - dist(pos, tours[robot][0].pos)
                    if called else None)
        del trip["start_pos"]
        self.trips.append(trip)

    def finish(self, positions):
        """Close the trips the horizon cut short, as unused."""
        for robot in list(self.open):
            self.close(robot, positions, [[]] * len(positions))


def run_seed(seed, args):
    inst = make_instance(seed=seed, n_high=args.high)
    rows, runs = [], []
    for m, algo, alpha, lam in itertools.product(args.robots, args.algorithm, args.alpha, args.lam):
        policy = TripLog(alpha)
        res = run(inst, m=m, lam=lam, horizon=args.horizon, algorithm=algo, idle=policy, record=True)
        policy.finish([traj[-1] for traj in res.trajectories])
        key = dict(seed=seed, algorithm=algo, alpha=alpha, robots=m, lam=lam)
        runs.append(dict(key, energy=res.energy))
        rows += [dict(key, **trip) for trip in policy.trips]
    return rows, runs


def main():
    ap = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    ap.add_argument("--seeds", type=int, default=100, help="number of random scenarios")
    ap.add_argument("--high", type=int, default=30, help="number of sensors (high-level tasks)")
    ap.add_argument("--robots", type=int, nargs="+", default=[4, 8], help="number(s) of robots m")
    ap.add_argument("--lam", type=float, nargs="+", default=LAMBDAS, help="lambda value(s)")
    ap.add_argument("--algorithm", nargs="+", choices=list(ALGORITHMS), default=list(ALGORITHMS))
    ap.add_argument("--alpha", type=float, nargs="+", default=[0.5], help="pseudo-depot position(s)")
    ap.add_argument("--horizon", type=int, default=1000, help="time at which the simulation stops")
    ap.add_argument("--out", default="results/depot_usage", help="output folder")
    ap.add_argument("--jobs", type=int, default=os.cpu_count(), help="seeds run in parallel")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    trips, runs = [], []
    with ProcessPoolExecutor(args.jobs) as pool:
        for done, (t, r) in enumerate(pool.map(run_seed, range(args.seeds), itertools.repeat(args)), 1):
            trips += t
            runs += r
            print(f"\r{done}/{args.seeds} seeds", end="", flush=True)
    print()
    trips, runs = pd.DataFrame(trips), pd.DataFrame(runs)
    trips.to_csv(os.path.join(args.out, "trips.csv"), index=False)

    keys = ["algorithm", "alpha", "robots", "lam"]
    trips["unused"] = trips.outcome == "unused"
    per_robot = trips.groupby(keys + ["seed", "robot"]).unused.all().rename("never_called").reset_index()
    summary = pd.DataFrame({
        "runs": runs.groupby(keys).size(),
        "trips_per_run": trips.groupby(keys).size() / runs.groupby(keys).size(),
        "unused_trips_pct": 100 * trips.groupby(keys).unused.mean(),
        "unused_from_never_used_robot_pct": 100 * trips[trips.unused].groupby(keys)
                                            .first_trip_unused_robot.mean(),
        "parked_robots_per_run": per_robot.groupby(keys).size() / runs.groupby(keys).size(),
        "parked_never_called_pct": 100 * per_robot.groupby(keys).never_called.mean(),
        "unused_extra_moves_pct_energy": 100 * trips.groupby(keys).extra_moves.sum()
                                         / runs.groupby(keys).energy.sum(),
        "called_head_start": trips.groupby(keys).head_start.mean(),
    }).fillna({"trips_per_run": 0})
    summary.round(2).to_csv(os.path.join(args.out, "summary.csv"))
    print(summary.round(1).to_string())


if __name__ == "__main__":
    main()
