"""Discrete-time simulation of the method:

1.  Get T_H; compute initial tours pi_1..pi_m over T_H.
2.  for t = 0 .. T:
3.      check which tour heads were reached; completed T_H tasks may reveal T_L.
3a.     if new T_L tasks appeared: update tours over all unserved tasks.
4.      move every robot one cell along its tour; a robot with an empty tour
        heads back to the depot.
The mission ends when every known task is served and every robot is back at
the depot (or at the horizon T).

Steps 1a and 3a are delegated to an Algorithm (see mrta/algorithms.py), chosen
by name via `policy` or passed in directly as an Algorithm subclass:
    "replan"  - re-solve over all unserved tasks from the robots' current cells.
    "insert"  - keep current tours, cheapest-insert only the new tasks (baseline).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .algorithms import ALGORITHMS, Algorithm
from .planner import Planner
from .problem import Cell, Instance, Task

POLICIES = tuple(ALGORITHMS)


@dataclass
class Result:
    policy: str
    lam: float
    objective: float          # J = total_wait + lam * energy
    total_wait: int
    energy: int
    served: int
    known: int                # tasks revealed during the run (T_H + revealed T_L)
    makespan: int             # time step at which the last task was serviced
    mission_end: int          # time step at which all robots were back at the depot
    replans: int
    plan_seconds: float
    trajectories: list[list[Cell]] = field(repr=False, default_factory=list)
    tasks: list[Task] = field(repr=False, default_factory=list)   # all T_H and T_L, incl. never revealed

    @property
    def mean_wait(self) -> float:
        return self.total_wait / self.known if self.known else 0.0


def run(instance: Instance, m: int = 4, lam: float = 0.5, T: int = 1000,
        policy: str | type[Algorithm] = "replan", record: bool = False) -> Result:
    if isinstance(policy, str):
        if policy not in ALGORITHMS:
            raise ValueError(f"policy must be one of {tuple(ALGORITHMS)}")
        algo_cls = ALGORITHMS[policy]
    else:
        algo_cls = policy
    if not 0 <= lam <= 1:
        raise ValueError("lam must be between 0 and 1")
    grid, depot = instance.grid, instance.depot

    # Work on fresh copies so one instance can be run under several settings.
    high = _fresh_copy(instance.high_tasks)
    planner = Planner(grid, depot, lam)
    algo = algo_cls(planner)

    pos: list[Cell] = [depot] * m
    moves = [0] * m
    pending: list[Task] = list(high)
    known: list[Task] = list(high)
    trajectories = [[depot] for _ in range(m)] if record else []

    t_plan = time.perf_counter()
    tours = algo.initial(list(pos), 0, list(pending))               # 1a
    _check_tours(algo, tours, pending, m)
    plan_seconds = time.perf_counter() - t_plan
    replans = 0
    makespan = 0

    for t in range(T + 1):                                         # 2
        # A new plan can put a task under a robot that is already standing on
        # it, so check arrivals again after every update until nothing changes.
        while True:
            revealed: list[Task] = []
            for i in range(m):                                     # 3
                while tours[i] and tours[i][0].pos == pos[i]:
                    task = tours[i].pop(0)
                    task.done_at = t
                    makespan = t
                    pending.remove(task)
                    for child in task.hidden_children:
                        child.release = t
                        revealed.append(child)
            if not revealed:
                break

            pending += revealed                                    # 3a
            known += revealed
            t_plan = time.perf_counter()
            tours = algo.update(list(pos), t, [list(x) for x in tours],
                                list(pending), list(revealed))
            _check_tours(algo, tours, pending, m)
            plan_seconds += time.perf_counter() - t_plan
            replans += 1

        mission_end = t
        if t == T or (not pending and all(p == depot for p in pos)):
            break

        for i in range(m):                                         # 4
            goal = tours[i][0].pos if tours[i] else depot
            if pos[i] != goal:
                pos[i] = grid.next_step(pos[i], goal)
                moves[i] += 1
            if record:
                trajectories[i].append(pos[i])

    # Robots return to the depot; if the horizon cut that short, charge the rest.
    energy = sum(moves) + sum(grid.dist(p, depot) for p in pos)
    # Unserved known tasks are charged as waiting until the horizon.
    total_wait = sum((k.done_at if k.done_at is not None else T) - k.release for k in known)

    return Result(
        policy=algo.name, lam=lam,
        objective=total_wait + lam * energy,
        total_wait=total_wait, energy=energy,
        served=sum(k.done_at is not None for k in known), known=len(known),
        makespan=makespan, mission_end=mission_end, replans=replans, plan_seconds=plan_seconds,
        trajectories=trajectories,
        tasks=high + [c for h in high for c in h.hidden_children],
    )


def _check_tours(algo: Algorithm, tours, pending: list[Task], m: int) -> None:
    """An algorithm must return m tours covering every pending task exactly once."""
    planned = [id(task) for tour in tours for task in tour]
    if len(tours) != m or sorted(planned) != sorted(id(task) for task in pending):
        raise ValueError(f"algorithm {algo.name!r} returned tours that do not cover "
                         f"every pending task exactly once across {m} robots")


def _fresh_copy(high: list[Task]) -> list[Task]:
    out = []
    for h in high:
        kids = [Task(c.id, c.pos, c.level) for c in h.hidden_children]
        out.append(Task(h.id, h.pos, h.level, release=0, hidden_children=kids))
    return out
