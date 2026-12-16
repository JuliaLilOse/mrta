"""Simulate initial tour construction and replanning upon task discovery.

All m robots start at depot D. The planner's initial() procedure constructs
tours over the known high-level tasks T_H. Completing a high-level task may
reveal a cluster of low-level tasks from T_L. The planner's update() procedure
assigns newly revealed tasks before the robots move again.

At each time step, a robot moves one cell horizontally or vertically, stays
to service a low-level task, or waits at its destination. The idle policy
sends robots with empty tours back to D by default. The simulation stops
when all tasks are complete and all robots are at D, or at the time horizon.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .algorithms import ALGORITHMS, Algorithm
from .idle import IDLE_POLICIES, IdlePolicy
from .objective import Objective, Tours
from .prediction import Prediction
from .problem import Cell, Instance, Task

# λ weights total fleet travel and 1 − λ weights the sum of task completion times.
# The viewer offers these six values. scripts.collect uses a finer range by default.
LAMBDAS = [0, 0.5, 0.8, 0.9, 0.95, 0.99]


@dataclass
class Result:
    algorithm: str
    idle: str                 # name of the idle policy
    lam: float                # Travel weight λ in [0, 1].
    objective: float          # J(Π) for the simulated mission.
    total_completion_time: int  # Sum of C(t, Π) over known tasks.
    fleet_travel: int         # Sum of ℓ(π_i) across robots.
    tour_lengths: list[int]   # Each robot's grid moves ℓ(π_i), including return to D.
    served: int
    known: int                # Number of high-level and revealed low-level tasks.
    makespan: int             # Completion time of the last task completed.
    mission_end: int          # time at which the simulation stopped
    replans: int              # Number of updates triggered by task discovery.
    plan_seconds: float       # wall-clock time spent in the algorithm
    service_time: int = 0     # Fixed service time for each low-level task in this mission.
    total_service_start_time: int = 0  # Sum of service start times, capped at the horizon.
    started_at: dict[Task, int] = field(repr=False, default_factory=dict)
    done_at: dict[Task, int] = field(repr=False, default_factory=dict)  # C(t, Π) for each completed task.
    # Robot indices start at zero. The robot that completes a low-level task
    # may differ from the robot that revealed it.
    served_by: dict[Task, int] = field(repr=False, default_factory=dict)
    discovered_by: dict[Task, int] = field(repr=False, default_factory=dict)
    revealed_at: dict[Task, int] = field(repr=False, default_factory=dict)
    # With record=True, save robot positions at every step and the remaining
    # tours after initial planning and each update as (time, tours).
    trajectories: list[list[Cell]] = field(repr=False, default_factory=list)
    plans: list[tuple[int, Tours]] = field(repr=False, default_factory=list)

    predictive: bool = False

    @property
    def mean_completion_time(self) -> float:
        return self.total_completion_time / self.known if self.known else 0.0

    @property
    def mean_service_start_time(self) -> float:
        return self.total_service_start_time / self.known if self.known else 0.0

    @property
    def handoffs(self) -> int:
        """Count low-level tasks completed by a robot other than their discoverer."""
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
    tours = algo.initial(list(pos), 0, list(pending))
    plan_seconds = time.perf_counter() - clock
    _check_tours(algo, tours, pending, m)
    if record:
        plans.append((0, [list(tour) for tour in tours]))
    replans = 0

    for step in range(horizon + 1):
        # A robot may already be at its newly assigned task. Check arrivals
        # again after each update before advancing the mission clock.
        while revealed := _serve_arrivals(tours, pos, step, pending, done_at,
                                          served_by, discovered_by, revealed_at,
                                          started_at, active, service_time,
                                          algo.immediate_clusters):
            pending += revealed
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

        idle_goals = policy.goals(list(pos), tours, list(pending))
        for i in range(m):
            goal = tours[i][0].pos if tours[i] else idle_goals[i]
            if i not in active and pos[i] != goal:
                pos[i] = grid.next_step(pos[i], goal)
                moves[i] += 1
            if record:
                trajectories[i].append(pos[i])

    # At the horizon, include the shortest remaining return to D in fleet travel.
    tour_lengths = [moves[i] + grid.dist(pos[i], depot) for i in range(m)]
    fleet_travel = sum(tour_lengths)
    # Use the horizon as the completion time of each known, unfinished task.
    total_completion_time = sum(done_at.get(task, horizon) for task in known)

    return Result(
        algorithm=algo.name, idle=policy.name, lam=lam, predictive=predictive,
        objective=(1 - lam) * total_completion_time + lam * fleet_travel,
        total_completion_time=total_completion_time, fleet_travel=fleet_travel, tour_lengths=tour_lengths,
        service_time=service_time, started_at=started_at,
        total_service_start_time=sum(started_at.get(task, horizon) for task in known),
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
    """Process service at each tour's first task and return newly revealed low-level tasks."""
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
