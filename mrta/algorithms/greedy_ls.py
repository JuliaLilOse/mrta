from ..objective import Tours
from .greedy import Greedy


class GreedyLocalSearch(Greedy):
    """Local Search revisits earlier insertion decisions after GreedyInsert.

    Initially, GreedyInsert places T_H in empty tours. Upon discovery, it adds
    newly revealed low-level tasks to the remaining tours. Local Search can
    then revise earlier assignments and visiting orders while keeping tasks
    in service fixed.
    """
    name = "greedy_ls"
    EPS = 1e-9          # An accepted move must decrease J(Π) by more than EPS.

    def initial(self, positions, step, tasks):
        return self.improve(positions, step, super().initial(positions, step, tasks))

    def update(self, positions, step, tours, pending, revealed):
        return self.improve(positions, step, super().update(positions, step, tours, pending, revealed))

    def improve(self, positions, step, tours: Tours) -> Tours:
        tours = [list(tour) for tour in tours]
        # Repeat both passes until neither improves J(Π). The | operator
        # runs 2-opt even when relocation improves the tours.
        while self.relocate(positions, step, tours) | self.two_opt(positions, step, tours):
            pass
        return tours

    def relocate(self, positions, step, tours: Tours) -> bool:
        """Try each movable task at its cheapest position in the same or another tour.

        Keep improving relocations immediately and return whether any were made.
        """
        cost = self.objective.tour_cost
        moved = False
        for i in range(len(tours)):
            k = self.objective.locked_prefix(tours[i])
            while k < len(tours[i]):
                task = tours[i].pop(k)
                # Compare the saving from removal with the cost of reinsertion.
                removal = (cost(positions[i], step, tours[i][:k] + [task] + tours[i][k:])
                           - cost(positions[i], step, tours[i]))
                arrs = [self.objective.insertion_context(p, step, tour) for p, tour in zip(positions, tours)]
                delta, j, at = self.best_insertion(positions, step, tours, arrs, task)
                if delta < removal - self.EPS:
                    tours[j].insert(at, task)
                    moved = True
                    if j == i and at <= k:      # The next task shifts to k + 1.
                        k += 1
                else:
                    tours[i].insert(k, task)
                    k += 1
        return moved

    def two_opt(self, positions, step, tours: Tours) -> bool:
        """Apply 2-opt by reversing consecutive tasks within a single tour.

        Accept each improving reversal immediately. Scan each tour until a
        full pass finds no improvement, then return whether any tour changed.
        """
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
