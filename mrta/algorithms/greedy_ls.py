from ..objective import Tours
from .greedy import Greedy


class GreedyLocalSearch(Greedy):
    """Greedy cheapest insertion, as in Greedy, then local search on the plan after
    every step (initial and each reveal). Two moves, each kept only if it lowers J:

        relocate   take one task out and put it at its cheapest place in any tour
        2-opt      reverse a stretch of one tour

    Repeats until neither move lowers J. Unlike Greedy, tasks already placed can move,
    between robots too.
    """
    name = "greedy_ls"
    EPS = 1e-9          # smallest drop in J that counts as an improvement

    def initial(self, positions, step, tasks):
        return self.improve(positions, step, super().initial(positions, step, tasks))

    def update(self, positions, step, tours, pending, revealed):
        return self.improve(positions, step, super().update(positions, step, tours, pending, revealed))

    def improve(self, positions, step, tours: Tours) -> Tours:
        tours = [list(tour) for tour in tours]
        while self.relocate(positions, step, tours) | self.two_opt(positions, step, tours):
            pass
        return tours

    def relocate(self, positions, step, tours: Tours) -> bool:
        """Move tasks one at a time to their cheapest place; True if any moved."""
        cost = self.objective.tour_cost
        moved = False
        for i in range(len(tours)):
            k = self.objective.locked_prefix(tours[i])
            while k < len(tours[i]):
                task = tours[i].pop(k)
                # what taking it out saves, against the cheapest place to put it back
                removal = (cost(positions[i], step, tours[i][:k] + [task] + tours[i][k:])
                           - cost(positions[i], step, tours[i]))
                arrs = [self.objective.insertion_context(p, step, tour) for p, tour in zip(positions, tours)]
                delta, j, at = self.best_insertion(positions, step, tours, arrs, task)
                if delta < removal - self.EPS:
                    tours[j].insert(at, task)
                    moved = True
                    if j == i and at <= k:      # put back earlier: the next task is one on
                        k += 1
                else:
                    tours[i].insert(k, task)
                    k += 1
        return moved

    def two_opt(self, positions, step, tours: Tours) -> bool:
        """Reverse stretches of each tour while that lowers its cost; True if any did."""
        cost = self.objective.tour_cost
        changed = False
        for i, tour in enumerate(tours):
            best = cost(positions[i], step, tour)
            improved = True
            while improved:
                improved = False
                for a in range(self.objective.locked_prefix(tour), len(tour) - 1):
                    for b in range(a + 1, len(tour)):
                        trial = tour[:a] + tour[a:b + 1][::-1] + tour[b + 1:]
                        c = cost(positions[i], step, trial)
                        if c < best - self.EPS:
                            tour[:], best, improved, changed = trial, c, True, True
        return changed
