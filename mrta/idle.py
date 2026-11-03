"""Idle policies: where a robot with an empty tour goes in step 4.

The idle policy is chosen separately from the algorithm, so any policy can be
paired with any algorithm (run(..., algorithm="greedy_reassign", idle="pseudo_depot")).

    home           head back to the depot (the default)
    loiter         wait where it finished while some sensor is unvisited, then go home
    halfway_home   travel halfway home, wait while some sensor is unvisited, then go home
    pseudo_depot   wait at a pseudo-depot partway between the depot and the sensors
                   on its side of the coast, one robot per point, while that side
                   still has an unvisited sensor; other idle robots go home
    pseudo_depot_used  the same, but only robots that have had tasks may wait at a point;
                   robots the algorithm never used stay home

A policy sees only what the robots know: the sensor positions and which tasks are
still pending, never the clusters a sensor hides. Once every sensor is visited no
cluster can appear, so every policy sends the robots home.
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


class Loiter(IdlePolicy):
    """Wait where the robot finished while some sensor is unvisited, then go home."""
    name = "loiter"

    def goals(self, positions, tours, pending):
        wait = any(task.level == "H" for task in pending)
        return {i: positions[i] if wait else self.depot for i, tour in enumerate(tours) if not tour}


class HalfwayHome(IdlePolicy):
    """At the start of each idle spell, choose a fixed stop halfway home.

    The stop is on a shortest return path (round odd distances toward home).
    Stay there while any sensor is unvisited; otherwise return all the way.
    A task assignment cancels the stop. Robots already home remain there.
    With no further assignments, stopping adds no travel to the return home.
    """
    name = "halfway_home"

    def start(self, instance):
        super().start(instance)
        self.stops: dict[int, Cell] = {}

    def goals(self, positions, tours, pending):
        idle = [i for i, tour in enumerate(tours) if not tour]
        if not any(task.level == "H" for task in pending):
            self.stops.clear()
            return {i: self.depot for i in idle}
        self.stops = {i: stop for i, stop in self.stops.items() if not tours[i]}
        for i in idle:
            if i not in self.stops:
                stop = positions[i]
                for _ in range((self.grid.dist(stop, self.depot) + 1) // 2):
                    stop = self.grid.next_step(stop, self.depot)
                self.stops[i] = stop
        return {i: self.stops[i] for i in idle}


class PseudoDepot(IdlePolicy):
    """Keep one idle robot at each pseudo-depot (see pseudo_depots) while its side of
    the coast has an unvisited sensor, so a nearby helper is ready when a cluster is
    revealed. Free points go to the nearest idle robots, closest pair first; a point
    frees up when its robot is given tasks or its side has nothing left to reveal.
    Robots greedy never used may take a point too. Other idle robots go home.

    alpha sets how far the points sit from the depot: 0 is the depot itself, 1 the
    middle of the side's sensors.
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
        """Whether an idle robot may take a free point; any robot may."""
        return True


class PseudoDepotUsed(PseudoDepot):
    """PseudoDepot where only robots that have had tasks may take a point. A robot the
    algorithm left out of its plan stays home instead of waiting in the field, where
    the algorithm rarely calls on it (see scripts/depot_usage.py)."""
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
    """One pseudo-depot for each side of the depot (left, right) that has sensors:
    the middle of that side's sensors (the coordinate-wise median), pulled back toward
    the depot to depot + alpha * (middle - depot), then moved to the nearest cell
    reachable from the depot. Returns the points and, for each, the sensors on its side."""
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
    Loiter.name: Loiter,
    HalfwayHome.name: HalfwayHome,
    PseudoDepot.name: PseudoDepot,
    PseudoDepotUsed.name: PseudoDepotUsed,
}
