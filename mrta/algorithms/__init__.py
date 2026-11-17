"""Algorithms for steps 1a and 3a of the method, one per file.

To add an algorithm, create a file here with a subclass of Algorithm that
implements initial() and update() and sets `name`, then add it to ALGORITHMS.
"""
from .base import Algorithm
from .greedy import Greedy
from .greedy_reassign import GreedyReassign
from .greedy_ls import GreedyLocalSearch
from .offline_greedy import OfflineGreedy
from .offline_local_search import OfflineLocalSearch

# Algorithms available by name in run(), scripts.collect and the GUI.
ALGORITHMS: dict[str, type[Algorithm]] = {
    Greedy.name: Greedy,
    GreedyReassign.name: GreedyReassign,
    GreedyLocalSearch.name: GreedyLocalSearch,
    OfflineGreedy.name: OfflineGreedy,
    OfflineLocalSearch.name: OfflineLocalSearch,
}

__all__ = ["ALGORITHMS", "Algorithm", "Greedy", "GreedyLocalSearch", "GreedyReassign", "OfflineGreedy", "OfflineLocalSearch"]
