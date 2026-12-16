from ..objective import Objective
from .greedy import Greedy


class OfflineGreedy(Greedy):
    """Offline Greedy fixes high-level task assignments and visiting order at time 0.

    The robot that reveals a cluster completes all its low-level tasks
    before resuming its high-level tour.
    """

    name = "offline_greedy"
    immediate_clusters = True

    def update(self, positions, step, tours, pending, revealed):
        clusters = {}
        for task in revealed:
            robot = self.objective.reveal_robots[task]
            clusters.setdefault(robot, []).append(task)
        # GreedyInsert orders each cluster for the discovering robot alone.
        # Score the onward trip to its next high-level task or, if none, depot D.
        for robot, tasks in clusters.items():
            tail = tours[robot]
            destination = tail[0].pos if tail else self.objective.depot
            local = Objective(self.objective.grid, destination, self.objective.lam,
                              service_time=self.objective.service_time)
            tours[robot] = Greedy(local).initial([positions[robot]], step, tasks)[0] + tail
        return tours
