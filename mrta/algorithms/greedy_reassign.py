from .greedy import Greedy


class GreedyReassign(Greedy):
    """Greedy cheapest insertion, as in Greedy, but on a reveal the current
    tours are dropped and every unserved task is reassigned from scratch.

    Comparing it with Greedy shows what keeping placed tasks fixed costs.
    """
    name = "greedy_reassign"

    def update(self, positions, step, tours, pending, revealed):
        return self.insert_all(positions, step, [[] for _ in positions], pending)
