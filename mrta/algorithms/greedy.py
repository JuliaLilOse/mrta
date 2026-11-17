from ..objective import Tours
from .base import Algorithm


class Greedy(Algorithm):
    """Greedy cheapest insertion: repeatedly place the (task, robot, position)
    that increases J the least. A task can go anywhere in a tour, not just at
    the end, but once placed it is never moved.

    On a reveal the current tours are kept and only the new tasks are inserted.
    """
    name = "greedy"

    def initial(self, positions, step, tasks):
        return self.insert_all(positions, step, [[] for _ in positions], tasks)

    def update(self, positions, step, tours, pending, revealed):
        return self.insert_all(positions, step, tours, revealed)

    def insert_all(self, positions, step, tours: Tours, tasks) -> Tours:
        """Repeatedly insert the task whose best insertion is cheapest. Returns new tours."""
        tours = [list(tour) for tour in tours]
        remaining = list(tasks)
        while remaining:
            arrs = [self.objective.insertion_context(p, step, tour) for p, tour in zip(positions, tours)]
            best = None
            for task in remaining:
                delta, i, k = self.best_insertion(positions, step, tours, arrs, task)
                if best is None or delta < best[0]:
                    best = (delta, task, i, k)
            _, task, i, k = best
            tours[i].insert(k, task)
            remaining.remove(task)
        return tours

    def best_insertion(self, positions, step, tours: Tours, arrs, task):
        """(delta, robot, index) of the cheapest place to insert task."""
        best = None
        for i, (position, tour) in enumerate(zip(positions, tours)):
            for k in range(self.objective.locked_prefix(tour), len(tour) + 1):
                delta = self.objective.insertion_delta(position, step, tour, arrs[i], task, k)
                if best is None or delta < best[0]:
                    best = (delta, i, k)
        return best
