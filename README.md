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
- [Statistics](docs/statistics.md) defines the metrics and paired comparisons.

### Completion time and fleet travel

- [Five algorithms without prediction](docs/figures/01_tradeoff_five_algorithms.png)
- [Six configurations with and without prediction](docs/figures/01_tradeoff_six_configurations.png)
- [Effects of prediction and staging](docs/figures/01_tradeoff_offline_baselines_slide.png)

### Where the Reassign curve doubles back

At a service time of 60 steps, decreasing λ from 0.80 to 0.50 increases fleet
travel. Decreasing it again to 0.20 reduces both travel and mean task
completion time. Each column averages the same 30 scenarios with 8 robots,
the Home policy and prediction off.

| Mean per mission | λ = 0.80 | λ = 0.50 | λ = 0.20 |
|---|---:|---:|---:|
| Travel before final returns (moves) | 923.0 | 989.3 | 946.6 |
| Final returns to the depot (moves) | 272.3 | 405.9 | 339.0 |
| **Total fleet travel (moves)** | **1195.3** | **1395.3** | **1285.6** |
| Low-level task discovery (steps) | 108.5 | 63.4 | 43.8 |
| Discovery to completion (steps) | 284.3 | 302.3 | 312.6 |
| Low-level task completion (steps) | 392.8 | 365.7 | 356.5 |
| **Task completion across all tasks (steps)** | **303.9** | **270.2** | **258.0** |

From λ = 0.50 to 0.20, robots discover low-level tasks 19.5 steps earlier
on average. Shorter final trips back to the depot account for 67.0 of the
109.7 moves saved. Differences use the unrounded means.

[CSV](results/final/03_reassign_evidence.csv) ·
[LaTeX table](results/final/03_reassign_evidence.tex) ·
[Reproduce the table](docs/experiments.md#reassign-table)

### Mission collaboration

- [Local Search Mission Collaboration](docs/figures/02_mission_collaboration_local_search.png)
- [Greedy Mission Collaboration](docs/figures/02_mission_collaboration_greedy.png)
- [Reassign Mission Collaboration](docs/figures/02_mission_collaboration_reassign.png)
