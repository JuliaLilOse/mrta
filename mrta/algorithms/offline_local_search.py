from .greedy_ls import GreedyLocalSearch
from .offline_greedy import OfflineGreedy


class OfflineLocalSearch(OfflineGreedy, GreedyLocalSearch):
    """Offline Local Search uses Local Search to construct initial tours over T_H.

    High-level task assignments and visiting order then stay fixed. As in
    Offline Greedy, the discovering robot uses GreedyInsert for each cluster.
    """

    name = "offline_ls"
