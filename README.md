# MRTA

A simulator for multi-robot task allocation as new tasks are discovered. Robots
visit known high-level tasks, reveal nearby low-level tasks, complete the work and
return to a depot. Low-level tasks can require service time.

The study compares completion time, fleet travel and collaboration across three
allocation algorithms and three idle policies. Travel counts grid moves; there is
no battery model.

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

## Commands

| Task | Command | New simulations? |
| --- | --- | --- |
| Explore a mission | `python -m scripts.gui` | Yes |
| Collect experiment records | `python -m scripts.collect --out results/my_study` | Yes |
| Generate figures and tables | `python -m scripts.results` | No, unless recovery is explicitly requested |
| Optional research tables | `python -m scripts.analysis.research_summary` | No |
| Optional pseudo-depot diagnostics | `python -m scripts.analysis.depot_usage` | Yes |

In the viewer, choose **Offline Greedy** to fix the sensor assignments and order
before departure. Each robot serves the tasks it discovers before continuing its
sensor tour. Turn on **Predictive planning** with any algorithm to estimate hidden
service and travel during planning. Hidden tasks still appear when their sensor
is served, and reported costs use the actual mission.

Collection saves scenario checkpoints; repeat the same command with `--resume`
after an interruption. Use a separate output folder for each experiment.

`python -m scripts.results` prepares saved records and writes PNG/SVG figures,
numerical summaries and an ordered README to `results/final/`. For another
collected study, use `python -m scripts.results --study results/my_study`.

The [current figures](results/final/README.md) include **Offline Greedy + home**
as the reference baseline, with prediction off. The baseline uses the same 30
scenarios, eight robots, and service times as the existing methods. Its raw
records are stored separately in `results/offline_greedy_baseline/`. To recreate
that source before rebuilding the charts, run:

```bash
python -m scripts.collect --seeds 30 --high 30 --robots 8 --service-time 0 20 60 \
  --horizon 10000 --configurations offline_greedy:home --jobs 4 \
  --out results/offline_greedy_baseline
python -m scripts.results
```

## Reference

- [Workflow](docs/experiments.md): commands, studies, outputs and data preservation.
- [Model](docs/model.md): simulation rules, parameters, algorithms and Python API.
- [Statistics](docs/statistics.md): metric definitions and interpretation.

`results/` is ignored by Git. Back up source records, metadata and checkpoints
separately.

Run checks with `python -m pytest -q`.
