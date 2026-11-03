from .greedy_ls import GreedyLocalSearch


class GreedyLocalSearchExtended(GreedyLocalSearch):
    """Local search plus swaps and relocation of consecutive two-task blocks.

    Start with the original relocate/2-opt local optimum. Accept the first
    improving swap or pair move, then run the original moves again. Stop when
    none of the four neighborhoods improves J. Only affected route costs are
    evaluated; every move includes waiting and the eventual return home.
    """
    name = "greedy_ls_extended"

    def improve(self, positions, step, tours):
        tours = super().improve(positions, step, tours)
        while self.swap(positions, step, tours) or self.move_pair(positions, step, tours):
            tours = super().improve(positions, step, tours)
        return tours

    def swap(self, positions, step, tours):
        """Exchange two tasks within or between routes; accept first improvement."""
        cost = self.objective.tour_cost
        costs = [cost(p, step, tour) for p, tour in zip(positions, tours)]
        for i, source in enumerate(tours):
            for a in range(self.objective.locked_prefix(source), len(source)):
                for j in range(i, len(tours)):
                    first_b = a + 1 if j == i else self.objective.locked_prefix(tours[j])
                    for b in range(first_b, len(tours[j])):
                        first = list(source)
                        if i == j:
                            first[a], first[b] = first[b], first[a]
                            delta = cost(positions[i], step, first) - costs[i]
                        else:
                            second = list(tours[j])
                            first[a], second[b] = second[b], first[a]
                            delta = (cost(positions[i], step, first)
                                     + cost(positions[j], step, second) - costs[i] - costs[j])
                        if delta < -self.EPS:
                            tours[i] = first
                            if i != j:
                                tours[j] = second
                            return True
        return False

    def move_pair(self, positions, step, tours):
        """Move an adjacent pair anywhere, keeping or reversing its order."""
        cost = self.objective.tour_cost
        costs = [cost(p, step, tour) for p, tour in zip(positions, tours)]
        for i, source in enumerate(tours):
            for a in range(self.objective.locked_prefix(source), len(source) - 1):
                pair = source[a:a + 2]
                shortened = source[:a] + source[a + 2:]
                removal_delta = cost(positions[i], step, shortened) - costs[i]
                for j in range(len(tours)):
                    target = shortened if i == j else tours[j]
                    for b in range(self.objective.locked_prefix(target), len(target) + 1):
                        for block in (pair, pair[::-1]):
                            inserted = target[:b] + block + target[b:]
                            if i == j:
                                delta = cost(positions[i], step, inserted) - costs[i]
                            else:
                                delta = (removal_delta + cost(positions[j], step, inserted)
                                         - costs[j])
                            if delta < -self.EPS:
                                tours[i] = shortened
                                tours[j] = inserted
                                return True
        return False
