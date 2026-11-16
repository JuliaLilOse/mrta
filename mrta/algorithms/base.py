"""The interface every algorithm implements.

    1a. initial(positions, step, tasks)                    - tours over T_H at time 0
    3a. update(positions, step, tours, pending, revealed)  - tours after T_L tasks appear

`positions` are the robots' current cells, `tours` the current (partly executed)
tours, `pending` every unserved known task (already including `revealed`), and
`revealed` only the tasks that just appeared. Both return one task list per
robot, together covering every task in `tasks` / `pending` exactly once.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..objective import Objective, Tours
from ..problem import Cell, Task


class Algorithm(ABC):
    """Parent class of all algorithms. A subclass must implement both steps and
    set `name`; `self.objective` scores tours (tour_cost, total_cost, insertion_delta)."""
    immediate_clusters = False
    name = "unnamed"     # reported in Result.algorithm

    def __init__(self, objective: Objective):
        self.objective = objective

    @abstractmethod
    def initial(self, positions: list[Cell], step: int, tasks: list[Task]) -> Tours:
        """Step 1a."""

    @abstractmethod
    def update(self, positions: list[Cell], step: int, tours: Tours,
               pending: list[Task], revealed: list[Task]) -> Tours:
        """Step 3a."""
