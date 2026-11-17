"""Expected hidden work, using the scenario prior and a random cluster visit order."""
from functools import lru_cache
from itertools import combinations

from .problem import Cell, ClusterPrior, Grid


class Prediction:
    def __init__(self, grid: Grid, depot: Cell, prior: ClusterPrior, sensors, service_time: int):
        self.grid = grid
        self.probability = prior.probability
        self.cells = {}
        self.work = {}
        self.departure = lru_cache(maxsize=None)(self._departure)
        if not self.probability:
            return
        for i, task in enumerate(sensors):
            lo, hi = prior.sections[i] if prior.sections else (0, grid.width)
            distances = grid.distances_from(task.pos)
            cells = tuple(c for c, d in distances.items()
                          if c not in (task.pos, depot) and lo <= c[0] < hi and d <= prior.radius)
            if not cells:
                continue
            self.cells[task] = cells
            sizes = [min(n, len(cells)) for n in range(1, prior.max_size + 1)]
            count = self.probability * sum(sizes) / len(sizes)
            pairs = self.probability * sum(n * (n - 1) / 2 for n in sizes) / len(sizes)
            first = sum(distances[c] for c in cells) / len(cells)
            pair_count = len(cells) * (len(cells) - 1) // 2
            between = (sum(grid.dist(a, b) for a, b in combinations(cells, 2)) / pair_count
                       if pair_count else 0)
            travel = self.probability * first + (count - self.probability) * between
            # Hidden completions include each preceding leg and service interval.
            wait_offset = count * (first + service_time) + pairs * (between + service_time)
            self.work[task] = (count, travel, wait_offset)

    def _departure(self, task, goal: Cell) -> float:
        direct = self.grid.dist(task.pos, goal)
        cells = self.cells.get(task)
        if not cells:
            return direct
        distances = self.grid.distances_from(goal)
        return ((1 - self.probability) * direct
                + self.probability * sum(distances[c] for c in cells) / len(cells))
