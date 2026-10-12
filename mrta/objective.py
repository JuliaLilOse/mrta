"""The objective  min_Pi  sum_{t in T} w(t, pi) + lambda * sum_i e(pi_i), for scoring tours.

This module only evaluates tours; building them is the job of an algorithm
(mrta/algorithms/).

A task's wait depends on the tour pi it is in: a tour starts at its robot's
current cell, visits its tasks in order, and (for costing) returns to the
depot. Robots move one cell per unit of time, so

    w(t, pi) = step0 + grid distance along pi up to task t
    e(pi_i)  = moves to the last task + moves back to the depot

where step0 is the time at which the tour is planned (0 for the initial tours),
so every task's wait counts from time 0.

This is a multi-vehicle traveling repairman problem (MVTRP): because the
objective sums wait (arrival) times, the order of a tour matters, not just
which tasks it contains.
"""
from __future__ import annotations

from .problem import Cell, Grid, Task

Tours = list[list[Task]]


class Objective:
    """Scores tours on a given grid, depot and lambda."""

    def __init__(self, grid: Grid, depot: Cell, lam: float):
        self.grid = grid
        self.depot = depot
        self.lam = lam

    def arrivals(self, start: Cell, step0: int, tour: list[Task]) -> list[int]:
        """Time at which the robot reaches each task of its tour."""
        times, pos, at = [], start, step0
        for task in tour:
            at += self.grid.dist(pos, task.pos)
            pos = task.pos
            times.append(at)
        return times

    def tour_cost(self, start: Cell, step0: int, tour: list[Task]) -> float:
        """One robot's part of J: the waits of its tasks + lambda * its energy."""
        arr = self.arrivals(start, step0, tour)
        wait = sum(arr)
        last = tour[-1].pos if tour else start
        energy = (arr[-1] - step0 if tour else 0) + self.grid.dist(last, self.depot)
        return wait + self.lam * energy

    def total_cost(self, starts: list[Cell], step0: int, tours: Tours) -> float:
        """J for a set of tours, one per robot."""
        return sum(self.tour_cost(s, step0, tour) for s, tour in zip(starts, tours))

    def insertion_delta(self, start: Cell, step0: int, tour: list[Task], arr: list[int],
                        task: Task, k: int) -> float:
        """Cost change from inserting task at index k of tour (arr = its arrivals)."""
        d = self.grid.dist
        prev = start if k == 0 else tour[k - 1].pos
        at_prev = step0 if k == 0 else arr[k - 1]
        wait = at_prev + d(prev, task.pos)
        if k < len(tour):
            nxt = tour[k].pos
            detour = d(prev, task.pos) + d(task.pos, nxt) - d(prev, nxt)
            # every later task is delayed by the detour
            return wait + detour * (len(tour) - k) + self.lam * detour
        extra = d(prev, task.pos) + d(task.pos, self.depot) - d(prev, self.depot)
        return wait + self.lam * extra
