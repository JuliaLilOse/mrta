"""Problem definition: grid, tasks, instance generation and grid distances."""
from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field
from typing import Literal

Cell = tuple[int, int]

NEIGHBOURS = ((1, 0), (-1, 0), (0, 1), (0, -1))


@dataclass(frozen=True, eq=False)
class Task:
    """A location that one robot must visit. Tasks are never modified.

    High-level tasks (level "H", T_H) are known from the start. Each may hide a
    cluster of low-level tasks (level "L", T_L) that is revealed when the
    high-level task is completed. Tasks compare by identity, so two tasks on
    the same cell differ.
    """
    id: int
    pos: Cell
    level: Literal["H", "L"]
    cluster: tuple[Task, ...] = ()

    def __post_init__(self):
        if self.level not in ("H", "L"):
            raise ValueError(f'task level must be "H" or "L", got {self.level!r}')
        if self.level == "L" and self.cluster:
            raise ValueError("only high-level tasks can hide a cluster")
        object.__setattr__(self, "cluster", tuple(self.cluster))

    def __repr__(self) -> str:
        return f"Task({self.level}{self.id}@{self.pos})"


class Grid:
    """X-by-Y 4-connected grid with obstacles and cached BFS distances."""

    def __init__(self, width: int, height: int, obstacles=frozenset()):
        self.width = width
        self.height = height
        self.obstacles = frozenset(obstacles)
        self._bfs: dict[Cell, dict[Cell, int]] = {}

    def free(self, c: Cell) -> bool:
        return 0 <= c[0] < self.width and 0 <= c[1] < self.height and c not in self.obstacles

    def neighbours(self, c: Cell):
        for dx, dy in NEIGHBOURS:
            n = (c[0] + dx, c[1] + dy)
            if self.free(n):
                yield n

    def distances_from(self, src: Cell) -> dict[Cell, int]:
        if src not in self._bfs:
            dist = {src: 0}
            q = deque([src])
            while q:
                c = q.popleft()
                for n in self.neighbours(c):
                    if n not in dist:
                        dist[n] = dist[c] + 1
                        q.append(n)
            self._bfs[src] = dist
        return self._bfs[src]

    def dist(self, a: Cell, b: Cell) -> int:
        if not self.obstacles and self.free(a) and self.free(b):
            return abs(a[0] - b[0]) + abs(a[1] - b[1])
        # Distances are symmetric, so reuse whichever BFS is already cached.
        if b in self._bfs and a not in self._bfs:
            a, b = b, a
        return self.distances_from(a)[b]

    def next_step(self, cur: Cell, goal: Cell) -> Cell:
        """One move along a shortest path from cur towards goal."""
        to_goal = self.distances_from(goal)
        for n in self.neighbours(cur):
            if to_goal.get(n) == to_goal[cur] - 1:
                return n
        raise ValueError(f"no step from {cur} towards {goal}")


@dataclass(frozen=True)
class ClusterPrior:
    probability: float = 0.6
    max_size: int = 6
    radius: int = 6


@dataclass(frozen=True)
class Instance:
    """A problem to solve: the grid, the depot D and the high-level tasks T_H
    (each carrying its hidden cluster of T_L tasks). Never modified."""
    grid: Grid
    depot: Cell
    high_tasks: tuple[Task, ...]
    cluster_prior: ClusterPrior = field(default_factory=ClusterPrior, repr=False, compare=False)

    def __post_init__(self):
        object.__setattr__(self, "high_tasks", tuple(self.high_tasks))

    @property
    def all_tasks(self) -> list[Task]:
        return list(self.high_tasks) + [low for high in self.high_tasks for low in high.cluster]


def followup_cells(grid: Grid, parent: Cell, depot: Cell, radius: int) -> list[Cell]:
    """Reachable survey cells within the shortest-path radius."""
    return [cell for cell, distance in grid.distances_from(parent).items()
            if 0 < distance <= radius and cell != depot]


def make_instance(width=80, height=40, obstacles=frozenset(), depot=None,
                  n_high=10, reveal_prob=0.6, max_cluster_size=6, cluster_radius=6,
                  seed=0) -> Instance:
    """Random coastline instance: a long strip whose bottom edge is the shore.

    The coast is split into n_high equal sections along x, each with one sensor
    (high-level task) near the middle of its section, so sensors are spread
    along the coast. With probability reveal_prob a sensor hides a cluster of
    low-level tasks within cluster_radius shortest-path moves of it. The
    cluster's size is random, from 1 to max_cluster_size (fewer if there are
    not enough free cells nearby). The depot defaults to the middle of the shore. Only cells
    reachable from the depot are used.
    """
    rng = random.Random(seed)
    if depot is None:
        depot = (width // 2, 0)
    grid = Grid(width, height, obstacles)
    if not grid.free(depot):
        raise ValueError(f"depot {depot} is outside the grid or on an obstacle")
    if n_high < 1:
        raise ValueError("n_high must be at least 1")
    if max_cluster_size < 1:
        raise ValueError("max_cluster_size must be at least 1")
    if n_high > width:
        raise ValueError(f"cannot fit {n_high} coast sections in width {width}")
    reachable = sorted(c for c in grid.distances_from(depot) if c != depot)

    high, next_id = [], n_high
    for high_id in range(n_high):
        # This sensor's section of the coast: columns [lo, hi).
        lo, hi = high_id * width // n_high, (high_id + 1) * width // n_high
        section = [c for c in reachable if lo <= c[0] < hi]
        margin = (hi - lo) // 4
        middle = [c for c in section if lo + margin <= c[0] < hi - margin]
        if not middle:
            raise ValueError(f"no reachable cell for sensor {high_id} in columns {lo}-{hi - 1}")
        pos = rng.choice(middle)

        cluster = []
        if rng.random() < reveal_prob:
            cells = sorted(followup_cells(grid, pos, depot, cluster_radius))
            size = rng.randint(1, max_cluster_size)
            for c in rng.sample(cells, min(size, len(cells))):
                cluster.append(Task(next_id, c, "L"))
                next_id += 1
        high.append(Task(high_id, pos, "H", tuple(cluster)))
    return Instance(grid, depot, high, ClusterPrior(reveal_prob, max_cluster_size, cluster_radius))
