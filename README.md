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

In the viewer, choose **Offline Greedy** or **Offline Local Search** to fix the
sensor assignments and order before departure. Each robot serves the tasks it
discovers before continuing its sensor tour. Turn on **Predictive planning**
with any algorithm to estimate hidden service and travel during planning.
Hidden tasks still appear when their sensor is served, and reported costs use
the actual mission. [How predictive planning works](docs/model.md#predictive-planning)

Collection saves scenario checkpoints; repeat the same command with `--resume`
after an interruption. Use a separate output folder for each experiment.

`python -m scripts.results` prepares saved records and writes PNG/SVG figures,
numerical summaries and an ordered README to `results/final/`. For another
collected study, use `python -m scripts.results --study results/my_study`.

The [main trade-off figure](results/final/budget_comparisons/01_tradeoff.svg) compares all 22
tested configurations and labels the winner and runner-up at 600, 800, 1,000, and 1,250 mean
fleet moves. The [companion table](results/final/budget_comparisons/tradeoff_budget_rankings.md)
lists both the winner and runner-up with their settings, mean completion, and
p90 completion. The rebuild uses the saved runs from the algorithm-specific
trade-off study below.

The [main boxplots](results/final/budget_comparisons/02_travel_budget_boxplots.svg) show completion
and fleet travel across the matched scenarios for those same settings. Hatched
boxes compare each non-default setting with its algorithm's best home setting
with prediction off under the same travel budget.

The [collaboration figures](results/final/README.md) use those same winners
and runners-up at each service time. They align task counts and fleet travel
by robot rank and mark cross-robot pickups with hatching.

Run `python -m scripts.figures.budget_comparisons` to rebuild just these five
figures and their tables in `results/final/budget_comparisons/`.

The [detailed figures](results/final/README.md) include **Offline Greedy + home**
as a reference baseline, with prediction off. The baseline uses the same 30
scenarios, eight robots, and service times as the existing methods. Its raw
records are stored separately in `results/offline_greedy_baseline/`. To recreate
that source before rebuilding the charts, run:

```bash
python -m scripts.collect --seeds 30 --high 30 --robots 8 --service-time 0 20 60 \
  --horizon 10000 --configurations offline_greedy:home --jobs 4 \
  --out results/offline_greedy_baseline
python -m scripts.results
```

## Algorithm-specific trade-off study

The [separate trade-off study](results/algorithm_tradeoffs/README.md) has one
chart each for Local Search, Greedy and Reassign. Each chart compares the
online method across the three idle policies with prediction off and on.
The offline home references also compare prediction off and on. Local Search
uses Offline Local Search, and Greedy and Reassign share Offline Greedy.

The study reuses the matching prediction-off runs from the current study.
Collect the offline prediction-on runs and rebuild the three figures with:

```bash
python -m scripts.collect --seeds 30 --high 30 --robots 8 --service-time 0 20 60 \
  --horizon 10000 --configurations offline_greedy:home offline_ls:home \
  --predictive --jobs 8 --out results/algorithm_tradeoffs/offline_predictive
python -m scripts.figures.algorithm_tradeoffs
```


The [validation study](results/prediction_validation/README.md) repeats selected
prediction comparisons on fresh seeds 30–59. It includes paired changes and
95% bootstrap intervals at λ = 0.5, 0.7, 0.85 and 0.9. Collect fresh scenarios
with `--seed-start 30 --seeds 30`.

## Reference

- [Workflow](docs/experiments.md): commands, studies, outputs and data preservation.
- [Model](docs/model.md): simulation rules, parameters, algorithms and Python API.
- [Statistics](docs/statistics.md): metric definitions and interpretation.

`results/` is ignored by Git. Back up source records, metadata and checkpoints
separately.

Run checks with `python -m pytest -q`.
