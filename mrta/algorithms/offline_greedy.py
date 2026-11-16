from ..objective import Objective
from .greedy import Greedy


class OfflineGreedy(Greedy):
    """Fix the sensor tours at time zero and serve each cluster on discovery."""

    name = "offline_greedy"
    immediate_clusters = True

    def update(self, positions, step, tours, pending, revealed):
        clusters = {}
        for task in revealed:
            robot = self.objective.reveal_robots[task]
            clusters.setdefault(robot, []).append(task)
        # The sensor has already been removed from the head. Serve its cluster
        # in a local greedy tour before resuming the fixed sensor sequence.
        for robot, tasks in clusters.items():
            tail = tours[robot]
            destination = tail[0].pos if tail else self.objective.depot
            local = Objective(self.objective.grid, destination, self.objective.lam,
                              service_time=self.objective.service_time)
            tours[robot] = Greedy(local).initial([positions[robot]], step, tasks)[0] + tail
        return tours
