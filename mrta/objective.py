"""The objective  min_Pi  (1 - lambda) * sum_{t in T} w(t, pi) + lambda * sum_i e(pi_i),
with 0 <= lambda <= 1, for scoring tours.

This module only evaluates tours; building them is the job of an algorithm
(mrta/algorithms/).

A task's wait depends on the tour pi it is in: a tour starts at its robot's
current cell, visits its tasks in order, and (for costing) returns to the
depot. Robots move one cell per unit of time, so

    w(t, pi) = step0 + travel along pi + service through task t
    e(pi_i)  = moves to the last task + moves back to the depot

where step0 is the time at which the tour is planned (0 for the initial tours),
so every task's wait counts from time 0.

This is a multi-vehicle traveling repairman problem (MVTRP): because the
objective sums completion times (arrivals when service is zero), the order matters, not just
which tasks it contains.
"""
from __future__ import annotations

from .prediction import Prediction
from .problem import Cell, Grid, Task

Tours = list[list[Task]]


class Objective:
    """Scores tours on a given grid, depot and lambda."""

    def __init__(self, grid: Grid, depot: Cell, lam: float, service_time: int = 0, *,
                 prediction: Prediction | None = None):
        self.grid = grid
        self.depot = depot
        self.lam = lam
        if not isinstance(service_time, int) or service_time < 0:
            raise ValueError('service_time must be a nonnegative integer')
        self.service_time = service_time
        self.prediction = prediction
        self.reveal_robots: dict[Task, int] = {}
        self.active: dict[int, Task] = {}
        self.remaining: dict[Task, int] = {}

    def duration(self, task: Task) -> int:
        """Full service for unstarted L tasks; remaining service for active tasks."""
        return self.remaining.get(task, self.service_time if task.level == 'L' else 0)

    def locked_prefix(self, tour: list[Task]) -> int:
        """A task in service must stay at the head of its current robot's tour."""
        return int(bool(tour) and tour[0] in self.remaining)

    def arrivals(self, position: Cell, step0: int, tour: list[Task]) -> list[int]:
        """Predicted completion times (arrival times when service_time is zero)."""
        times, pos, at = [], position, step0
        for task in tour:
            at += self.grid.dist(pos, task.pos)
            if self.service_time:
                at += self.duration(task)
            pos = task.pos
            times.append(at)
        return times

    def tour_cost(self, position: Cell, step0: int, tour: list[Task]) -> float:
        """One robot's part of J: (1 - lambda) * the waits of its tasks + lambda * its energy."""
        if self.prediction and self.prediction.work:
            return self._predicted_cost(position, step0, tour)
        arr = self.arrivals(position, step0, tour)
        wait = sum(arr)
        last = tour[-1].pos if tour else position
        energy = (arr[-1] - step0 if tour else 0) + self.grid.dist(last, self.depot)
        if self.service_time:
            energy -= sum(self.duration(task) for task in tour)
        return (1 - self.lam) * wait + self.lam * energy

    def _predicted_cost(self, position: Cell, step: int, tour: list[Task]) -> float:
        prediction = self.prediction
        travel, wait, elapsed = 0.0, 0.0, float(step)
        previous = None
        for task in tour:
            leg = (prediction.departure(previous, task.pos) if previous is not None
                   else self.grid.dist(position, task.pos))
            elapsed += leg + self.duration(task)
            travel += leg
            count, hidden_travel, offset = prediction.work.get(task, (0, 0, 0))
            wait += (1 + count) * elapsed + offset
            elapsed += hidden_travel + count * self.service_time
            travel += hidden_travel
            previous = task
        travel += (prediction.departure(previous, self.depot) if previous is not None
                   else self.grid.dist(position, self.depot))
        return (1 - self.lam) * wait + self.lam * travel

    def total_cost(self, positions: list[Cell], step0: int, tours: Tours) -> float:
        """J for a set of tours, one per robot."""
        return sum(self.tour_cost(p, step0, tour) for p, tour in zip(positions, tours))

    def insertion_delta(self, position: Cell, step0: int, tour: list[Task], arr: list[int],
                        task: Task, k: int) -> float:
        """Cost change from inserting task at index k of tour (arr = its arrivals)."""
        if self.prediction and self.prediction.work:
            inserted = tour[:k] + [task] + tour[k:]
            return self.tour_cost(position, step0, inserted) - self.tour_cost(position, step0, tour)
        d = self.grid.dist
        prev = position if k == 0 else tour[k - 1].pos
        at_prev = step0 if k == 0 else arr[k - 1]
        duration = self.duration(task) if self.service_time else 0
        wait = at_prev + d(prev, task.pos) + duration
        if k < len(tour):
            nxt = tour[k].pos
            detour = d(prev, task.pos) + d(task.pos, nxt) - d(prev, nxt)
            # every later task is delayed by the detour
            return (1 - self.lam) * (wait + (detour + duration) * (len(tour) - k)) + self.lam * detour
        extra = d(prev, task.pos) + d(task.pos, self.depot) - d(prev, self.depot)
        return (1 - self.lam) * wait + self.lam * extra
