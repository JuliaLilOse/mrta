# Planning for Tasks Discovered During a Mission

A fleet of robots leaves a common depot to visit known high-level tasks.
Each visit can reveal nearby low-level tasks. This simulator compares how
Greedy, Reassign and Local Search update robot tours and how those decisions
affect task completion times and fleet travel.

## Setup

Use Python 3.11 or later. Run the following commands from the repository root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, use `py -3 -m venv .venv` and `.venv\Scripts\Activate.ps1` for
the first two steps.

## Run the simulator

The viewer requires Tk and a graphical desktop.

```bash
python -m scripts.gui
```

Run the tests with `python -m pytest -q`.

## Explore the study

- [Simulator model](docs/model.md) covers the objective, planners, prediction and idle policies.
- [Experiments](docs/experiments.md) describes the study and how to reproduce the figures.
- [Experimental results](docs/experiments.md#experimental-results) include CSVs and reproduction commands for Reassign and Local Search.
- [Statistics](docs/statistics.md) defines the metrics and paired comparisons.

### Completion time and fleet travel

- [Five algorithms without prediction](docs/figures/01_tradeoff_five_algorithms.png)
- [Six configurations with and without prediction](docs/figures/01_tradeoff_six_configurations.png)
- [Effects of prediction and staging](docs/figures/01_tradeoff_offline_baselines_slide.png)

### Mission collaboration

- [Local Search Mission Collaboration](docs/figures/02_mission_collaboration_local_search.png)
- [Greedy Mission Collaboration](docs/figures/02_mission_collaboration_greedy.png)
- [Reassign Mission Collaboration](docs/figures/02_mission_collaboration_reassign.png)
