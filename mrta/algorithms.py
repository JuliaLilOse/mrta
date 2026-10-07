"""Pluggable algorithms for the two planning steps of the method.

    1a. initial(starts, t0, tasks)                  - tours over T_H at t = 0
    3a. update(starts, t, tours, pending, revealed) - tours after T_L tasks appear

`starts` are the robots' current cells, `tours` the current (partly executed)
tours, `pending` every unserved known task (already including `revealed`), and
`revealed` only the tasks that just appeared. Both return one task list per
robot covering every task in `pending`.

To add an algorithm, subclass Algorithm and register it:

    @register("my_algo")
    class MyAlgo(Algorithm):
        def initial(self, starts, t0, tasks): ...
        def update(self, starts, t, tours, pending, revealed): ...

`self.planner` gives access to the objective (tour_cost, total_cost) and the
existing heuristics (insert_all, relocate, best_insertion).
"""
from __future__ import annotations

from .planner import Planner, Tours
from .problem import Cell, Task

ALGORITHMS: dict[str, type[Algorithm]] = {}


def register(name: str):
    def deco(cls: type[Algorithm]) -> type[Algorithm]:
        cls.name = name
        ALGORITHMS[name] = cls
        return cls
    return deco


class Algorithm:
    name = "base"

    def __init__(self, planner: Planner):
        self.planner = planner

    def initial(self, starts: list[Cell], t0: int, tasks: list[Task]) -> Tours:
        """Step 1a. Default: cheapest insertion + relocate."""
        return self.planner.plan(starts, t0, tasks)

    def update(self, starts: list[Cell], t: int, tours: Tours,
               pending: list[Task], revealed: list[Task]) -> Tours:
        """Step 3a."""
        raise NotImplementedError


@register("replan")
class Replan(Algorithm):
    """Re-solve over all unserved tasks from the robots' current cells."""

    def update(self, starts, t, tours, pending, revealed):
        return self.planner.plan(starts, t, pending)


@register("insert")
class Insert(Algorithm):
    """Keep current tours, cheapest-insert only the new tasks (baseline)."""

    def update(self, starts, t, tours, pending, revealed):
        return self.planner.insert_all(starts, t, tours, revealed)
