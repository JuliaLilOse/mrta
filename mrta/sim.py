"""Discrete-time simulation of the method:

1.  Get T_H
1a.     compute initial tours pi_1..pi_m over T_H
2.  for time = 0 to time = horizon (1000 by default)
3.      T_L, T_H <- check if T_H locations were reached
3a.     if T_L is not empty: assign T_L u T_H, update tours pi_1..pi_m
4.      move all robots along pi_1..pi_m (a robot with an empty tour heads
        where the idle policy sends it: back to the depot by default)
The mission ends early when every known task is served and every robot is
back at the depot.

Steps 1a and 3a are delegated to an Algorithm (see mrta/algorithms/), chosen
by name (a key of ALGORITHMS) or passed in directly as an Algorithm subclass.
Where idle robots go in step 4 is up to an IdlePolicy (see mrta/idle.py), chosen
separately by name (a key of IDLE_POLICIES) or passed in as a policy object.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .algorithms import ALGORITHMS, Algorithm
from .idle import IDLE_POLICIES, IdlePolicy
from .objective import Objective, Tours
from .prediction import Prediction
from .problem import Cell, Instance, Task

# λ values compared by scripts.collect and offered in the GUI: the weight on energy, with
# 1 - λ on waiting. Waiting sums over every task, so it outweighs energy unless λ
# is close to 1; one cell of travel costs λ / (1 - λ) units of waiting, here
# 0, 1, 4, 9, 19 and 99. The values are closest together from 0.8 up, where waiting
# rises fastest; 0.5 is the knee of the wait–energy curve. (Results before 2026-11-05
# also have 0.25, 0.6 and 0.7.)
LAMBDAS = [0, 0.5, 0.8, 0.9, 0.95, 0.99]


@dataclass
class Result:
    algorithm: str
    idle: str                 # name of the idle policy
    lam: float
    objective: float          # J = (1 - lam) * total_wait + lam * energy
    total_wait: int
    energy: int
    tour_lengths: list[int]   # each robot's moves, including the way back; sums to energy
    served: int
    known: int                # tasks revealed during the run (T_H + revealed T_L)
    makespan: int             # time at which the last task was serviced
    mission_end: int          # time at which the simulation stopped
    replans: int              # number of step-3a updates
    plan_seconds: float       # wall-clock time spent in the algorithm
    service_time: int = 0     # fixed, non-preemptive L service; H service stays zero
    total_start_wait: int = 0 # sum of service start times, censored at horizon
    started_at: dict[Task, int] = field(repr=False, default_factory=dict)
    done_at: dict[Task, int] = field(repr=False, default_factory=dict)   # service time per served task
    # Robot index (0-based) that served each task, and that revealed each T_L task
    # (by serving its sensor), and the time each T_L task was revealed.
    served_by: dict[Task, int] = field(repr=False, default_factory=dict)
    discovered_by: dict[Task, int] = field(repr=False, default_factory=dict)
    revealed_at: dict[Task, int] = field(repr=False, default_factory=dict)
    # Only filled with record=True: each robot's cell at every time step, and
    # every plan made (step 1a, then each 3a) as (time, tours).
    trajectories: list[list[Cell]] = field(repr=False, default_factory=list)
    plans: list[tuple[int, Tours]] = field(repr=False, default_factory=list)

    predictive: bool = False

    @property
    def mean_wait(self) -> float:
        return self.total_wait / self.known if self.known else 0.0

    @property
    def mean_start_wait(self) -> float:
        return self.total_start_wait / self.known if self.known else 0.0

    @property
    def handoffs(self) -> int:
        """Served T_L tasks whose robot is not the one that revealed them."""
        return sum(self.served_by[task] != robot for task, robot in self.discovered_by.items()
                   if task in self.served_by)


def run(instance: Instance, m: int = 4, lam: float = 0.5, horizon: int = 1000,
        algorithm: str | type[Algorithm] = "greedy", idle: str | IdlePolicy = "home",
        record: bool = False, service_time: int = 0, *, predictive: bool = False) -> Result:
    """Simulate one mission, optionally scoring tours with expected hidden work."""
    algo_cls = _resolve_algorithm(algorithm)
    policy = _resolve_idle(idle)
    _validate(instance, m, lam, horizon)
    grid, depot = instance.grid, instance.depot
    objective = Objective(grid, depot, lam, service_time=service_time)
    algo = algo_cls(objective)
    policy.start(instance)

    pos: list[Cell] = [depot] * m
    moves = [0] * m
    known: list[Task] = list(instance.high_tasks)
    pending: list[Task] = list(known)
    done_at: dict[Task, int] = {}
    started_at: dict[Task, int] = {}
    active: dict[int, tuple[Task, int]] = {}  # robot -> task and finish time
    served_by: dict[Task, int] = {}
    discovered_by: dict[Task, int] = {}
    revealed_at: dict[Task, int] = {}
    trajectories =[[depot] for _ in range(m)] if record else []
    plans: list[tuple[int, Tours]] = []

    clock = time.perf_counter()
    if predictive:
        objective.prediction = Prediction(grid, depot, instance.cluster_prior, instance.high_tasks, service_time)
    tours = algo.initial(list(pos), 0, list(pending))                     # 1a
    plan_seconds = time.perf_counter() - clock
    _check_tours(algo, tours, pending, m)
    if record:
        plans.append((0, [list(tour) for tour in tours]))
    replans = 0

    for step in range(horizon + 1):                                       # 2
        # A new plan can put a task under a robot that is already standing on
        # it, so check arrivals again after every update until nothing changes.
        while revealed := _serve_arrivals(tours, pos, step, pending, done_at,    # 3
                                          served_by, discovered_by, revealed_at,
                                          started_at, active, service_time,
                                          algo.immediate_clusters):
            pending += revealed                                           # 3a
            known += revealed
            objective.reveal_robots = {task: discovered_by[task] for task in revealed}
            objective.active = {i: task for i, (task, _) in active.items()}
            objective.remaining = {task: finish - step for task, finish in active.values()}
            clock = time.perf_counter()
            tours = algo.update(list(pos), step, [list(tour) for tour in tours],
                                list(pending), list(revealed))
            plan_seconds += time.perf_counter() - clock
            _check_tours(algo, tours, pending, m)
            if any(not tours[i] or tours[i][0] is not task for i, (task, _) in active.items()):
                raise ValueError(f'algorithm {algo.name!r} interrupted a task in service')
            if record:
                plans.append((step, [list(tour) for tour in tours]))
            replans += 1

        mission_end = step
        if step == horizon or (not pending and all(p == depot for p in pos)):
            break

        idle_goals = policy.goals(list(pos), tours, list(pending))        # 4
        for i in range(m):
            goal = tours[i][0].pos if tours[i] else idle_goals[i]
            if i not in active and pos[i] != goal:
                pos[i] = grid.next_step(pos[i], goal)
                moves[i] += 1
            if record:
                trajectories[i].append(pos[i])

    # If the horizon stopped the robots early, charge their way back to the depot.
    tour_lengths = [moves[i] + grid.dist(pos[i], depot) for i in range(m)]
    energy = sum(tour_lengths)
    # Known tasks not served by the horizon are charged as waiting until the horizon.
    total_wait = sum(done_at.get(task, horizon) for task in known)

    return Result(
        algorithm=algo.name, idle=policy.name, lam=lam, predictive=predictive,
        objective=(1 - lam) * total_wait + lam * energy,
        total_wait=total_wait, energy=energy, tour_lengths=tour_lengths,
        service_time=service_time, started_at=started_at,
        total_start_wait=sum(started_at.get(task, horizon) for task in known),
        served=len(done_at), known=len(known),
        makespan=max(done_at.values(), default=0), mission_end=mission_end,
        replans=replans, plan_seconds=plan_seconds,
        done_at=done_at, served_by=served_by, discovered_by=discovered_by,
        revealed_at=revealed_at, trajectories=trajectories, plans=plans,
    )


def _serve_arrivals(tours, pos: list[Cell], step: int, pending: list[Task],
                    done_at: dict[Task, int], served_by: dict[Task, int],
                    discovered_by: dict[Task, int], revealed_at: dict[Task, int],
                    started_at: dict[Task, int], active: dict[int, tuple[Task, int]],
                    service_time: int, immediate_clusters: bool) -> list[Task]:
    """Start/finish non-preemptive service at tour heads; return revealed L tasks."""
    revealed: list[Task] = []
    for robot, (tour, cell) in enumerate(zip(tours, pos)):
        while tour and tour[0].pos == cell:
            task = tour[0]
            started_at.setdefault(task, step)
            if task.level == 'L' and service_time:
                active.setdefault(robot, (task, step + service_time))
                if active[robot][0] is not task:
                    raise ValueError('active service task no longer at tour head')
                if step < active[robot][1]:
                    break
                del active[robot]
            tour.pop(0)
            done_at[task] = step
            served_by[task] = robot
            pending.remove(task)
            revealed += task.cluster
            discovered_by.update(dict.fromkeys(task.cluster, robot))
            revealed_at.update(dict.fromkeys(task.cluster, step))
            if immediate_clusters and task.cluster:
                break
    return revealed


def _resolve_algorithm(algorithm: str | type[Algorithm]) -> type[Algorithm]:
    if isinstance(algorithm, str):
        if algorithm not in ALGORITHMS:
            raise ValueError(f"algorithm must be one of {tuple(ALGORITHMS)}, got {algorithm!r}")
        return ALGORITHMS[algorithm]
    return algorithm


def _resolve_idle(idle: str | IdlePolicy) -> IdlePolicy:
    if isinstance(idle, str):
        if idle not in IDLE_POLICIES:
            raise ValueError(f"idle must be one of {tuple(IDLE_POLICIES)}, got {idle!r}")
        return IDLE_POLICIES[idle]()
    return idle


def _validate(instance: Instance, m: int, lam: float, horizon: int) -> None:
    if m < 1:
        raise ValueError("m must be at least 1")
    if not 0 <= lam <= 1:
        raise ValueError("lam must be between 0 and 1")
    if horizon < 0:
        raise ValueError("horizon must be at least 0")
    reachable = instance.grid.distances_from(instance.depot)
    unreachable = [task for task in instance.all_tasks if task.pos not in reachable]
    if unreachable:
        raise ValueError(f"tasks not reachable from the depot: {unreachable}")


def _check_tours(algo: Algorithm, tours, pending: list[Task], m: int) -> None:
    """An algorithm must return m tours covering every pending task exactly once."""
    planned = [id(task) for tour in tours for task in tour]
    if len(tours) != m or sorted(planned) != sorted(id(task) for task in pending):
        raise ValueError(f"algorithm {algo.name!r} returned tours that do not cover "
                         f"every pending task exactly once across {m} robots")
