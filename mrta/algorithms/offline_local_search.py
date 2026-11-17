from .greedy_ls import GreedyLocalSearch
from .offline_greedy import OfflineGreedy


class OfflineLocalSearch(OfflineGreedy, GreedyLocalSearch):
    """Improve the initial sensor tours, then keep them fixed during execution."""

    name = "offline_ls"
