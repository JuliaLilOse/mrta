"""Initial tour construction and replanning upon task discovery.

Each procedure returns one ordered list of remaining tasks per robot. Together,
these lists cover every known, unfinished task exactly once. A task in service
must stay first in its robot's tour until service is complete.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..objective import Objective, Tours
from ..problem import Cell, Task


class Algorithm(ABC):
    """Base class for planners that use `self.objective` to evaluate tours."""
    immediate_clusters = False
    name = "unnamed"     # reported in Result.algorithm

    def __init__(self, objective: Objective):
        self.objective = objective

    @abstractmethod
    def initial(self, positions: list[Cell], step: int, tasks: list[Task]) -> Tours:
        """Construct initial tours over the high-level tasks T_H from depot D at time 0."""

    @abstractmethod
    def update(self, positions: list[Cell], step: int, tours: Tours,
               pending: list[Task], revealed: list[Task]) -> Tours:
        """Update the remaining tours from the robots' current positions at time s.

        `revealed` contains only the newly discovered low-level tasks from T_L.
        `pending` includes these tasks and all other known, unfinished tasks.
        """
