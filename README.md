# MRTA

A simulator for multi-robot task allocation as new tasks are discovered. Robots
visit known high-level tasks, reveal nearby low-level tasks, complete the work and
return to a depot. Low-level tasks can require service time.

The study compares task completion time and fleet travel across three online
algorithms, two offline baselines, and three idle policies. Travel counts grid moves.

## Setup

Requires Python 3.10+. Run commands from the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, create the environment with `py -3 -m venv .venv` and activate it with
`.venv\Scripts\Activate.ps1`. The viewer requires Tk (`python -m tkinter`) and a
graphical desktop.

## Run it

| Task | Command |
| --- | --- |
| Open the simulator | `python -m scripts.gui` |
| Rebuild both figures from saved runs | `python -m scripts.figures.presentation_tradeoffs` |
| Run tests | `python -m pytest -q` |

The [main trade-off](results/final/01_tradeoff_five_algorithms.svg) compares five
algorithms with Home and prediction off. The
[nine-panel trade-off](results/final/01_tradeoff_offline_baselines_slide.svg)
shows how idle policy and prediction affect each online algorithm against its
offline baseline.

[Experiments](docs/experiments.md) · [Simulator model](docs/model.md) ·
[Metrics and figures](docs/statistics.md)

Git ignores `results/`. Keep a separate copy of any runs you want to retain.
