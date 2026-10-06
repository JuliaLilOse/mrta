"""Tour planning for the objective  J = sum_t w(t) + lambda * sum_i e(pi_i).

A tour for robot i starts at its current cell at the current time t0, visits its
tasks in order, and (for costing) returns to the depot. Robots move one cell per
time step, so the arrival time at a task is t0 plus the grid distance travelled.

    wait(task)  = arrival(task) - task.release
    energy(tour) = moves to the last task + moves back to the depot

Minimising the sum of arrival times makes this a multi-vehicle traveling
repairman (minimum-latency) problem rather than a classic distance-minimising
mTSP: the order of a tour matters, not just which tasks it contains.
"""
from __future__ import annotations

from .problem import Cell, Grid, Task

Tours = list[list[Task]]


class Planner:
    def __init__(self, grid: Grid, depot: Cell, lam: float):
        self.grid = grid
        self.depot = depot
        self.lam = lam

    # ---- costs -------------------------------------------------------------

    def arrivals(self, start: Cell, t0: int, tour: list[Task]) -> list[int]:
        times, pos, t = [], start, t0
        for task in tour:
            t += self.grid.dist(pos, task.pos)
            pos = task.pos
            times.append(t)
        return times

    def tour_cost(self, start: Cell, t0: int, tour: list[Task]) -> float:
        arr = self.arrivals(start, t0, tour)
        wait = sum(a - task.release for a, task in zip(arr, tour))
        last = tour[-1].pos if tour else start
        energy = (arr[-1] - t0 if tour else 0) + self.grid.dist(last, self.depot)
        return wait + self.lam * energy

    def total_cost(self, starts: list[Cell], t0: int, tours: Tours) -> float:
        return sum(self.tour_cost(s, t0, tour) for s, tour in zip(starts, tours))

    def insertion_delta(self, start: Cell, t0: int, tour: list[Task], arr: list[int],
                        task: Task, k: int) -> float:
        """Cost change from inserting task at index k of tour (arr = its arrivals)."""
        d = self.grid.dist
        prev = start if k == 0 else tour[k - 1].pos
        t_prev = t0 if k == 0 else arr[k - 1]
        wait = t_prev + d(prev, task.pos) - task.release
        if k < len(tour):
            nxt = tour[k].pos
            detour = d(prev, task.pos) + d(task.pos, nxt) - d(prev, nxt)
            # every later task is delayed by the detour
            return wait + detour * (len(tour) - k) + self.lam * detour
        extra = d(prev, task.pos) + d(task.pos, self.depot) - d(prev, self.depot)
        return wait + self.lam * extra

    def best_insertion(self, starts, t0, tours, task, arrs=None):
        """(delta, robot, index) of the cheapest place to insert task."""
        best = None
        for i, (s, tour) in enumerate(zip(starts, tours)):
            arr = arrs[i] if arrs else self.arrivals(s, t0, tour)
            for k in range(len(tour) + 1):
                delta = self.insertion_delta(s, t0, tour, arr, task, k)
                if best is None or delta < best[0]:
                    best = (delta, i, k)
        return best

    # ---- construction + improvement ----------------------------------------

    def insert_all(self, starts: list[Cell], t0: int, tours: Tours, tasks: list[Task]) -> Tours:
        """Cheapest insertion: repeatedly insert the task whose best insertion is cheapest."""
        tours = [list(t) for t in tours]
        remaining = list(tasks)
        while remaining:
            arrs = [self.arrivals(s, t0, t) for s, t in zip(starts, tours)]
            best = None
            for task in remaining:
                delta, i, k = self.best_insertion(starts, t0, tours, task, arrs)
                if best is None or delta < best[0]:
                    best = (delta, task, i, k)
            _, task, i, k = best
            tours[i].insert(k, task)
            remaining.remove(task)
        return tours

    def relocate(self, starts: list[Cell], t0: int, tours: Tours, max_passes=50) -> Tours:
        """Local search: move single tasks (within or between tours) while it improves J."""
        tours = [list(t) for t in tours]
        cost = [self.tour_cost(s, t0, t) for s, t in zip(starts, tours)]
        for _ in range(max_passes):
            improved = False
            for i in range(len(tours)):
                a = 0
                while a < len(tours[i]):
                    task = tours[i][a]
                    without = tours[i][:a] + tours[i][a + 1:]
                    removal = self.tour_cost(starts[i], t0, without) - cost[i]
                    trial = [without if j == i else t for j, t in enumerate(tours)]
                    delta, j, k = self.best_insertion(starts, t0, trial, task)
                    if removal + delta < -1e-9:
                        trial[j] = trial[j][:k] + [task] + trial[j][k:]
                        tours = trial
                        cost[i] = self.tour_cost(starts[i], t0, tours[i])
                        cost[j] = self.tour_cost(starts[j], t0, tours[j])
                        improved = True
                    else:
                        a += 1
            if not improved:
                break
        return tours

    def plan(self, starts: list[Cell], t0: int, tasks: list[Task]) -> Tours:
        """Full (re)plan from scratch over the given unserved tasks."""
        tours = self.insert_all(starts, t0, [[] for _ in starts], tasks)
        return self.relocate(starts, t0, tours)
