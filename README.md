# Adapting to Hidden Work in Multi-Robot Task Allocation

A fleet of robots starts at a common depot to visit known high-level tasks.
Completing a high-level task can reveal a cluster of nearby low-level tasks
that robots can collaborate to complete. This simulator compares Greedy,
Reassign and Local Search with Offline Greedy and Offline Local Search, and
examines how prediction and pseudo-depots affect the trade-off between mean
task completion time and total fleet travel.

The study covers 41,580 simulated missions across 22 planning configurations.

![Illustrative example of replanning with all five planning methods](docs/figures/MRTA-five-planner-timeline.svg)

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

1. [Illustrative example of replanning](docs/figures/MRTA-five-planner-timeline.svg)
2. [Local Search performance](docs/figures/01_local_search_tradeoffs.png)
3. [Robot deployment and collaboration](docs/figures/02_local_search_deployment.png)
4. [Comparison of online planning algorithms](docs/figures/03_online_planners.png)

Rebuild the three results figures (Figures 2–4) from the saved results in `results/final/`.

```bash
python -m scripts.figures
```

To export the PDFs used in the paper to `results/final/` without rerunning simulations:

```bash
python -m scripts.figures --pdf
```

## Study details

- [Simulator model](docs/model.md)
- [Experiments and results](docs/experiments.md)
- [Metrics and paired comparisons](docs/statistics.md)
