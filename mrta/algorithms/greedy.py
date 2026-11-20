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
        if not remaining:
            return tours

        def evaluate(robot):
            position, tour = positions[robot], tours[robot]
            context = self.objective.insertion_context(position, step, tour)
            return {task: self._best_slot(position, step, tour, context, task)
                    for task in remaining}

        # Only the tour that receives an insertion changes its candidate costs.
        # Task order, then robot order, then slot order still resolve ties.
        costs = [evaluate(robot) for robot in range(len(tours))]
        while remaining:
            task = min(remaining, key=lambda task: min(cost[task][0] for cost in costs))
            _, robot, slot = min((cost[task][0], robot, cost[task][1])
                                 for robot, cost in enumerate(costs))
            tours[robot].insert(slot, task)
            remaining.remove(task)
            if remaining:
                costs[robot] = evaluate(robot)
        return tours

    def _best_slot(self, position, step, tour, context, task):
        slots = range(self.objective.locked_prefix(tour), len(tour) + 1)
        return min((self.objective.insertion_delta(position, step, tour, context, task, slot), slot)
                   for slot in slots)

    def best_insertion(self, positions, step, tours: Tours, arrs, task):
        """(delta, robot, index) of the cheapest place to insert task."""
        best = None
        for robot, (position, tour, context) in enumerate(zip(positions, tours, arrs)):
            delta, slot = self._best_slot(position, step, tour, context, task)
            if best is None or delta < best[0]:
                best = delta, robot, slot
        return best
