from ..objective import Tours
from .base import Algorithm


class Greedy(Algorithm):
    """Greedy uses GreedyInsert to place the high-level tasks T_H in empty tours.

    Upon discovery, it inserts only the newly revealed low-level tasks into
    the remaining tours. Existing tasks keep their robot and relative order.
    """
    name = "greedy"

    def initial(self, positions, step, tasks):
        return self.insert_all(positions, step, [[] for _ in positions], tasks)

    def update(self, positions, step, tours, pending, revealed):
        return self.insert_all(positions, step, tours, revealed)

    def insert_all(self, positions, step, tours: Tours, tasks) -> Tours:
        """Apply GreedyInsert to a copy of the tours.

        At each iteration, compare all unassigned tasks, robots i and feasible
        positions in π_i. Select the insertion that increases J(Π) the least.
        """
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
        # Break ties by input task order, then robot index, then insertion position.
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
        # No insertion may precede a task already in service.
        slots = range(self.objective.locked_prefix(tour), len(tour) + 1)
        return min((self.objective.insertion_delta(position, step, tour, context, task, slot), slot)
                   for slot in slots)

    def best_insertion(self, positions, step, tours: Tours, arrs, task):
        """Return (ΔJ, robot, index) for the cheapest feasible insertion of one task."""
        best = None
        for robot, (position, tour, context) in enumerate(zip(positions, tours, arrs)):
            delta, slot = self._best_slot(position, step, tour, context, task)
            if best is None or delta < best[0]:
                best = delta, robot, slot
        return best
