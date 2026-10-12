from ..objective import Tours
from .base import Algorithm


class Greedy(Algorithm):
    """Greedy cheapest insertion: repeatedly place the (task, robot, position)
    that increases J the least. A task can go anywhere in a tour, not just at
    the end, but once placed it is never moved.

    On a reveal the current tours are kept and only the new tasks are inserted.
    """
    name = "greedy"

    def initial(self, starts, step, tasks):
        return self.insert_all(starts, step, [[] for _ in starts], tasks)

    def update(self, starts, step, tours, pending, revealed):
        return self.insert_all(starts, step, tours, revealed)

    def insert_all(self, starts, step, tours: Tours, tasks) -> Tours:
        """Repeatedly insert the task whose best insertion is cheapest. Returns new tours."""
        tours = [list(tour) for tour in tours]
        remaining = list(tasks)
        while remaining:
            arrs = [self.objective.arrivals(s, step, tour) for s, tour in zip(starts, tours)]
            best = None
            for task in remaining:
                delta, i, k = self.best_insertion(starts, step, tours, arrs, task)
                if best is None or delta < best[0]:
                    best = (delta, task, i, k)
            _, task, i, k = best
            tours[i].insert(k, task)
            remaining.remove(task)
        return tours

    def best_insertion(self, starts, step, tours: Tours, arrs, task):
        """(delta, robot, index) of the cheapest place to insert task."""
        best = None
        for i, (start, tour) in enumerate(zip(starts, tours)):
            for k in range(len(tour) + 1):
                delta = self.objective.insertion_delta(start, step, tour, arrs[i], task, k)
                if best is None or delta < best[0]:
                    best = (delta, i, k)
        return best
