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

View the [five-algorithm comparison](docs/figures/01_tradeoff_five_algorithms.png)
or the [effects of prediction and staging](docs/figures/01_tradeoff_offline_baselines_slide.png).

[View experimental results](docs/experiments.md#experimental-results)
