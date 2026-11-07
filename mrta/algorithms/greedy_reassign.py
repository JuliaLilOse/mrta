from .greedy import Greedy


class GreedyReassign(Greedy):
    """Greedy cheapest insertion, as in Greedy, but on a reveal the current
    tours are dropped and every unserved task is reassigned from scratch.

    Comparing it with Greedy shows what keeping placed tasks fixed costs.
    """
    name = "greedy_reassign"

    def update(self, positions, step, tours, pending, revealed):
        active = self.objective.active
        tours = [[active[i]] if i in active else [] for i in range(len(positions))]
        return self.insert_all(positions, step, tours,
                               [task for task in pending if task not in self.objective.remaining])
