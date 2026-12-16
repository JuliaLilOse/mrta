from .greedy import Greedy


class GreedyReassign(Greedy):
    """Reassign constructs the same initial tours over T_H as Greedy.

    Upon discovery, keep tasks in service fixed and use GreedyInsert to rebuild
    the tours from all other known, unfinished high- and low-level tasks.
    Both robot assignments and visiting order can change.
    """
    name = "greedy_reassign"

    def update(self, positions, step, tours, pending, revealed):
        active = self.objective.active
        tours = [[active[i]] if i in active else [] for i in range(len(positions))]
        return self.insert_all(positions, step, tours,
                               [task for task in pending if task not in self.objective.remaining])
