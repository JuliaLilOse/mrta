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

## Paper figures

1. [Improving Local Search](docs/figures/01_local_search_tradeoffs.png)
2. [Robot deployment and task distribution](docs/figures/02_local_search_deployment.png)
3. [Greedy, Reassign and Local Search](docs/figures/03_online_planners.png)

Rebuild all three PNGs from the saved results in `results/final/`.

```bash
python -m scripts.figures
```

## Study details

- [Simulator model](docs/model.md)
- [Experiments and results](docs/experiments.md)
- [Metrics and paired comparisons](docs/statistics.md)
