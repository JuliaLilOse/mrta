"""Evaluate the objective for tours Π = {π_1, …, π_m}.

    J(Π) = (1 − λ) Σ_{t ∈ 𝒯} C(t, Π) + λ Σ_{i=1}^m ℓ(π_i),   0 ≤ λ ≤ 1

The planners in mrta/algorithms seek to minimize J(Π). For a completed mission,
𝒯 = T_H ∪ T_L. C(t, Π) measures time from departure until task t is complete,
including service for low-level tasks. ℓ(π_i) counts robot i's grid moves,
including its return to depot D. Service and idling in place add no moves.

When replanning, compare the remaining tours from the robots' current cells.
Start the clock at step0 so completion times still count from mission start.
Completed tasks and past moves contribute the same amount to every candidate.
Optional prediction estimates the effect of low-level tasks yet to be revealed.
"""
from __future__ import annotations

from .prediction import Prediction
from .problem import Cell, Grid, Task

Tours = list[list[Task]]  # One ordered list of remaining tasks per robot.


class Objective:
    """Score candidate tours on grid G with travel weight λ and return cell D."""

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
        """Return the remaining service time, always zero for high-level tasks."""
        return self.remaining.get(task, self.service_time if task.level == 'L' else 0)

    def locked_prefix(self, tour: list[Task]) -> int:
        """A task in service must stay at the head of its current robot's tour."""
        return int(bool(tour) and tour[0] in self.remaining)

    def arrivals(self, position: Cell, step0: int, tour: list[Task]) -> list[int]:
        """Compute C(t, Π) in tour order, including service through each task t."""
        times, pos, at = [], position, step0
        for task in tour:
            at += self.grid.dist(pos, task.pos)
            if self.service_time:
                at += self.duration(task)
            pos = task.pos
            times.append(at)
        return times

    def insertion_context(self, position: Cell, step: int, tour: list[Task]):
        """Cache elapsed time and downstream task weight for candidate insertions."""
        if not self.prediction or not self.prediction.work:
            return self.arrivals(position, step, tour)
        prediction = self.prediction
        elapsed = [float(step)]
        weights = []
        previous = None
        for task in tour:
            leg = (prediction.departure(previous, task.pos) if previous is not None
                   else self.grid.dist(position, task.pos))
            count, hidden_travel, _ = prediction.work.get(task, (0, 0, 0))
            elapsed.append(elapsed[-1] + leg + self.duration(task)
                           + hidden_travel + count * self.service_time)
            weights.append(1 + count)
            previous = task
        downstream = [0.0] * (len(tour) + 1)
        for k in range(len(tour) - 1, -1, -1):
            downstream[k] = downstream[k + 1] + weights[k]
        return elapsed, downstream

    def tour_cost(self, position: Cell, step0: int, tour: list[Task]) -> float:
        """Combine summed task completion times and travel for one remaining tour."""
        if self.prediction and self.prediction.work:
            return self._predicted_cost(position, step0, tour)
        arr = self.arrivals(position, step0, tour)
        total_completion_time = sum(arr)  # Sum of C(t, Π) for tasks in this tour.
        last = tour[-1].pos if tour else position
        # Subtract service from elapsed time to count only moves, including the return.
        travel = (arr[-1] - step0 if tour else 0) + self.grid.dist(last, self.depot)
        if self.service_time:
            travel -= sum(self.duration(task) for task in tour)
        return (1 - self.lam) * total_completion_time + self.lam * travel

    def _predicted_cost(self, position: Cell, step: int, tour: list[Task]) -> float:
        """Estimate the tour's contribution to J(Π) including expected low-level tasks."""
        prediction = self.prediction
        travel, total_completion_time, elapsed = 0.0, 0.0, float(step)
        previous = None
        for task in tour:
            leg = (prediction.departure(previous, task.pos) if previous is not None
                   else self.grid.dist(position, task.pos))
            elapsed += leg + self.duration(task)
            travel += leg
            count, hidden_travel, offset = prediction.work.get(task, (0, 0, 0))
            # Each expected low-level completion includes the time to its parent.
            total_completion_time += (1 + count) * elapsed + offset
            elapsed += hidden_travel + count * self.service_time
            travel += hidden_travel
            previous = task
        travel += (prediction.departure(previous, self.depot) if previous is not None
                   else self.grid.dist(position, self.depot))
        return (1 - self.lam) * total_completion_time + self.lam * travel

    def total_cost(self, positions: list[Cell], step0: int, tours: Tours) -> float:
        """Sum the contributions to J(Π) across all remaining tours."""
        return sum(self.tour_cost(p, step0, tour) for p, tour in zip(positions, tours))

    def insertion_delta(self, position: Cell, step0: int, tour: list[Task], arr,
                        task: Task, k: int) -> float:
        """Return the change in J(Π) from inserting task t at position k in π_i.

        Use the cached insertion context (arr) to include the change in travel,
        the new task's completion time and any delay to subsequent tasks.
        """
        if self.prediction and self.prediction.work:
            prediction = self.prediction
            elapsed, downstream = arr
            goal = tour[k].pos if k < len(tour) else self.depot
            if k:
                previous = tour[k - 1]
                incoming = prediction.departure(previous, task.pos)
                replaced = prediction.departure(previous, goal)
            else:
                incoming = self.grid.dist(position, task.pos)
                replaced = self.grid.dist(position, goal)
            count, hidden_travel, offset = prediction.work.get(task, (0, 0, 0))
            duration = self.duration(task)
            extra_travel = incoming + hidden_travel + prediction.departure(task, goal) - replaced
            delay = extra_travel + duration + count * self.service_time
            completion_delta = ((1 + count) * (elapsed[k] + incoming + duration)
                                + offset + downstream[k] * delay)
            return (1 - self.lam) * completion_delta + self.lam * extra_travel
        d = self.grid.dist
        prev = position if k == 0 else tour[k - 1].pos
        at_prev = step0 if k == 0 else arr[k - 1]
        duration = self.duration(task) if self.service_time else 0
        completion_time = at_prev + d(prev, task.pos) + duration
        if k < len(tour):
            nxt = tour[k].pos
            detour = d(prev, task.pos) + d(task.pos, nxt) - d(prev, nxt)
            # The detour and service time delay every subsequent task.
            completion_delta = completion_time + (detour + duration) * (len(tour) - k)
            return (1 - self.lam) * completion_delta + self.lam * detour
        extra = d(prev, task.pos) + d(task.pos, self.depot) - d(prev, self.depot)
        return (1 - self.lam) * completion_time + self.lam * extra
