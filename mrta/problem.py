"""Problem definition: grid, tasks, instance generation and grid distances."""
from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

Cell = tuple[int, int]

NEIGHBOURS = ((1, 0), (-1, 0), (0, 1), (0, -1))


@dataclass(eq=False)
class Task:
    """A location that one robot must visit.

    High-level tasks (level "H") are known at t = 0. Each may hide a cluster of
    low-level tasks (level "L") that are revealed when the parent is completed.
    """
    id: int
    pos: Cell
    level: str
    release: Optional[int] = None      # time the task became known
    done_at: Optional[int] = None      # time the task was serviced
    hidden_children: list[Task] = field(default_factory=list)

    @property
    def wait(self) -> Optional[int]:
        if self.release is None or self.done_at is None:
            return None
        return self.done_at - self.release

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


@dataclass
class Instance:
    grid: Grid
    depot: Cell
    high_tasks: list[Task]

    @property
    def all_tasks(self) -> list[Task]:
        return self.high_tasks + [c for h in self.high_tasks for c in h.hidden_children]


def make_instance(width=20, height=20, obstacles=frozenset(), depot=None,
                  n_high=10, reveal_prob=0.5, cluster_size=4, cluster_radius=3,
                  seed=0) -> Instance:
    """Random instance. Only cells reachable from the depot are used for tasks.

    The depot defaults to the middle of the bottom edge of the area.
    """
    rng = random.Random(seed)
    if depot is None:
        depot = (width // 2, 0)
    grid = Grid(width, height, obstacles)
    reachable = sorted(c for c in grid.distances_from(depot) if c != depot)
    if n_high > len(reachable):
        raise ValueError("more high-level tasks than reachable cells")

    high_cells = rng.sample(reachable, n_high)
    taken = set(high_cells)
    high, next_id = [], 0
    for pos in high_cells:
        h = Task(next_id, pos, "H", release=0)
        next_id += 1
        if rng.random() < reveal_prob:
            near = [c for c in reachable
                    if c not in taken and abs(c[0] - pos[0]) + abs(c[1] - pos[1]) <= cluster_radius]
            for c in rng.sample(near, min(cluster_size, len(near))):
                h.hidden_children.append(Task(next_id, c, "L"))
                taken.add(c)
                next_id += 1
        high.append(h)
    return Instance(grid, depot, high)
