"""Choose where robots with empty tours go between task assignments.

    home               Return to depot D (default).
    pseudo_depot       Keep one idle robot near the high-level tasks on each
                       side of D while that side has unvisited tasks in T_H.
    pseudo_depot_used  Only robots previously assigned tasks may take a point.

The policy uses known task locations and remaining tours. Once all high-level
tasks are complete, no more low-level tasks can appear. All idle robots then
return to D.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from statistics import median

from .objective import Tours
from .problem import Cell, Instance, Task


class IdlePolicy(ABC):
    """Parent class of all idle policies. A subclass must implement goals() and set
    `name`; start() is called once at the start of every mission."""
    name = "unnamed"     # reported in Result.idle

    def start(self, instance: Instance) -> None:
        self.grid, self.depot = instance.grid, instance.depot

    @abstractmethod
    def goals(self, positions: list[Cell], tours: Tours, pending: list[Task]) -> dict[int, Cell]:
        """The cell each robot with an empty tour heads to, by robot index."""


class Home(IdlePolicy):
    """Head straight back to the depot."""
    name = "home"

    def goals(self, positions, tours, pending):
        return {i: self.depot for i, tour in enumerate(tours) if not tour}


class PseudoDepot(IdlePolicy):
    """Assign free waiting points to idle robots, closest pair first.

    A point becomes free when its robot receives tasks or its side has no
    unvisited high-level tasks left. Robots with no point return to D.
    At alpha = 0 the points lie at D. At alpha = 1 they lie at the center
    of each side's high-level tasks, adjusted to a reachable cell.
    """
    name = "pseudo_depot"

    def __init__(self, alpha: float = 0.5):
        if not 0 <= alpha <= 1:
            raise ValueError("alpha must be between 0 and 1")
        self.alpha = alpha

    def start(self, instance):
        super().start(instance)
        self.points, self.sides = pseudo_depots(instance, self.alpha)
        self.holder: list[int | None] = [None] * len(self.points)     # robot at each point

    def goals(self, positions, tours, pending):
        idle = [i for i, tour in enumerate(tours) if not tour]
        unvisited = {task for task in pending if task.level == "H"}
        open_points = [k for k, side in enumerate(self.sides) if not unvisited.isdisjoint(side)]
        for k, robot in enumerate(self.holder):
            if robot is not None and (tours[robot] or k not in open_points):
                self.holder[k] = None
        free = [k for k in open_points if self.holder[k] is None]
        waiting = [i for i in idle if i not in self.holder]
        for _, k, i in sorted((self.grid.dist(positions[i], self.points[k]), k, i)
                              for k in free for i in waiting if self.may_park(i)):
            if self.holder[k] is None and i not in self.holder:
                self.holder[k] = i
        held = {robot: self.points[k] for k, robot in enumerate(self.holder) if robot is not None}
        return {i: held.get(i, self.depot) for i in idle}

    def may_park(self, robot: int) -> bool:
        """Any idle robot may take a free point."""
        return True


class PseudoDepotUsed(PseudoDepot):
    """Only robots that have already received a task may use a pseudo-depot."""
    name = "pseudo_depot_used"

    def start(self, instance):
        super().start(instance)
        self.used: set[int] = set()

    def goals(self, positions, tours, pending):
        self.used |= {i for i, tour in enumerate(tours) if tour}
        return super().goals(positions, tours, pending)

    def may_park(self, robot):
        return robot in self.used


def pseudo_depots(instance: Instance, alpha: float) -> tuple[list[Cell], list[tuple[Task, ...]]]:
    """Return each waiting point and the high-level tasks on its side of D.

    For each nonempty side, take the coordinate-wise median of its high-level
    task locations. Choose the reachable cell nearest D + alpha * (median − D).
    """
    dx, dy = instance.depot
    sides = [tuple(t for t in instance.high_tasks if t.pos[0] < dx),
             tuple(t for t in instance.high_tasks if t.pos[0] >= dx)]
    sides = [side for side in sides if side]
    reachable = instance.grid.distances_from(instance.depot)
    points = []
    for side in sides:
        mx, my = median(t.pos[0] for t in side), median(t.pos[1] for t in side)
        tx, ty = dx + alpha * (mx - dx), dy + alpha * (my - dy)
        points.append(min(reachable, key=lambda c: (abs(c[0] - tx) + abs(c[1] - ty), c)))
    return points, sides


# Idle policies available by name in run(), scripts.collect and the GUI.
IDLE_POLICIES: dict[str, type[IdlePolicy]] = {
    Home.name: Home,
    PseudoDepot.name: PseudoDepot,
    PseudoDepotUsed.name: PseudoDepotUsed,
}
