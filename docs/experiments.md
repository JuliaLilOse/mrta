# Experiments

[README](../README.md) · [Model](model.md) · [Statistics](statistics.md)

## Experimental results

All three tables show means over the same 30 scenarios with 8 robots,
30 high-level tasks and the Home policy.

### Where the Reassign curve doubles back

With prediction off and a service time of 60 steps, fleet travel increases
as λ drops from 0.80 to 0.50. Lowering λ again to 0.20 reduces both travel
and mean task completion time.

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

[Reassign data (CSV)](../results/final/03_reassign_evidence.csv)

### Initial robot deployment

How many robots does Local Search assign tasks to before departure?
With prediction off, the mean is the same for all three service times.

| λ | Prediction off | Prediction on, 0 steps | Prediction on, 20 steps | Prediction on, 60 steps |
|---:|---:|---:|---:|---:|
| 0.00 | 8.00 | 8.00 | 8.00 | 8.00 |
| 0.50 | 5.13 | 8.00 | 8.00 | 8.00 |
| 0.80 | 2.93 | 7.93 | 8.00 | 8.00 |
| 0.90 | 2.17 | 5.87 | 8.00 | 8.00 |
| 0.95 | 1.60 | 3.90 | 7.70 | 8.00 |
| 0.99 | 1.07 | 1.73 | 3.30 | 5.47 |

[Initial deployment data (CSV)](../results/final/04_initial_deployment.csv)

### Robot collaboration

At λ = 0.80 and a service time of 60 steps, all 8 robots eventually
complete tasks with Local Search. With prediction off, fewer robots start
with tasks and a larger share of low-level tasks go to a robot other than
the one that discovered them.

| Mean per mission | Prediction off | Prediction on |
|---|---:|---:|
| Robots initially assigned tasks | 2.93 | 8.00 |
| Robots completing tasks | 8.00 | 8.00 |
| Cross-robot pickup rate | 76.1% | 45.6% |
| Shared-cluster rate | 72.5% | 62.1% |
| Task completion time (steps) | 278.1 | 264.4 |
| Fleet travel (moves) | 1163.2 | 1106.6 |

See the [collaboration definitions](statistics.md#collaboration) and
[collaboration data (CSV)](../results/final/05_collaboration.csv).

## Experimental setup

- **Environment** — 8 robots, one depot and 30 high-level tasks on an open
  80 × 40 grid. Each task has a 60% chance of revealing 1–6 low-level tasks
  within six moves.
- **Service times** — 0, 20 or 60 steps per low-level task.
- **Travel weights** — λ runs from 0 to 0.95 in steps of 0.05,
  with one additional value at 0.99.
- **Scenarios** — the same 30 seeds (0–29) for every setting, with a
  10,000-step limit per mission.

Greedy, Reassign and Local Search each use all three [idle policies](model.md#idle-policies)
with prediction off and on. Both pseudo-depot policies use α = 0.5.
Offline Greedy and Offline Local Search use Home with prediction off and on.

Together these give **41,580 missions** across 22 configurations, 30 seeds,
3 service times and 21 travel weights.

## Reproduce the figures

Follow the [setup instructions](../README.md#setup). The full set of figures
requires five collections. If you already have them, [skip to plotting](#plot-the-figures).
You can [build the Reassign table](#reassign-table) without these collections.

### Collect the runs

Run these commands from the repository root in Bash or Zsh.

```bash
common=(--seeds 30 --high 30 --robots 8 --service-time 0 20 60 --horizon 10000 --jobs 8)
online=(--algorithm greedy greedy_reassign greedy_ls --idle home pseudo_depot pseudo_depot_used)
python -m scripts.collect "${common[@]}" "${online[@]}" --out results/tradeoff_21
python -m scripts.collect "${common[@]}" "${online[@]}" --predictive --out results/algorithm_tradeoffs/online_predictive
python -m scripts.collect "${common[@]}" --configurations offline_greedy:home --out results/offline_greedy_baseline
python -m scripts.collect "${common[@]}" --configurations offline_ls:home --out results/algorithm_tradeoffs/offline_ls
python -m scripts.collect "${common[@]}" --configurations offline_greedy:home offline_ls:home \
  --predictive --out results/algorithm_tradeoffs/offline_predictive
```

To resume, repeat the interrupted command with `--resume` and the same
code and settings. Only `--jobs` may change.

### Plot the figures

```bash
python -m scripts.figures.presentation_tradeoffs
```

All three trade-off figures show service times of 0, 20 and 60 steps.

- The five-algorithm figure uses Home with prediction off.
- The [six-configuration figure](figures/01_tradeoff_six_configurations.png)
  uses Home throughout. It shows Local Search and Reassign with and without
  prediction, Greedy with prediction and Offline Local Search without prediction.
- The nine-panel figure compares Home and Pseudo-depot with prediction off
  and on against offline baselines that use Home.

The three mission collaboration figures show Local Search, Greedy and
Reassign with Home and prediction off. Each column shows a service time,
and each bar averages 30 missions at one of the six travel weights in the
[study settings](../studies/current.json).

Within each mission, we rank robots by tasks completed, breaking ties by
robot ID. The travel bars use the same ranks. Hatching marks low-level
tasks completed by another robot. The labels show the mean
[pickup rate](statistics.md#collaboration) above the task bars and the
mean number of robots completing at least one task above the travel bars.

All six figures are saved as PNG and SVG in `results/final/` alongside
`tradeoff_values.csv` and `mission_collaboration_values.csv`. The collaboration
figures also include PDF versions. To rebuild just these three
figures from `results/tradeoff_21/`, run
`python -m scripts.figures.mission_collaboration`. To refresh the README
previews, copy the main figure PNGs to `docs/figures/`.

### Reassign table

To reproduce just the [Reassign table](#where-the-reassign-curve-doubles-back)
from a fresh checkout, run

```bash
python -m scripts.figures.reassign_evidence
```

The [generator](../scripts/figures/reassign_evidence.py) replays seeds 0–29
at λ = 0.80, 0.50 and 0.20 with 8 robots, a service time of 60 steps, Home
and prediction off. These 90 missions come from the main experiment.
If the original sweep is present, the generator checks each replay against
the corresponding task count, total completion time, fleet travel and
mission end time in `results/tradeoff_21/runs.csv`.

Final returns count each robot's moves after its last task, excluding
time spent waiting. Discovery and completion times are measured from
departure. The time from discovery to completion includes travel,
waiting and service. We average task times within each mission first,
then give each scenario equal weight.

The main figure command also builds `results/final/03_reassign_evidence.csv`.
The CSV keeps the unrounded means. The table rounds to one decimal place.

### Local Search tables

To regenerate both tables from a fresh checkout, run

```bash
python -m scripts.figures.local_search_evidence
```

The [generator](../scripts/figures/local_search_evidence.py) replays 1,080
Local Search missions with Home, eight robots and 30 high-level tasks.
It uses seeds 0–29, three service times, the six detailed travel weights
and prediction off and on. The main figure command also runs this step.

- `results/final/04_initial_deployment` counts nonempty tours before departure.
  The table combines the three identical means without prediction.
- `results/final/05_collaboration` compares the same 30 scenarios with and
  without prediction at λ = 0.80 and a service time of 60 steps. Robots
  completing tasks are counted once per mission. The [collaboration rates](statistics.md#collaboration)
  are computed within each mission and then averaged as percentages.

### Supplementary figures

```bash
python -m scripts.results
```

The supplementary figures reuse the same runs. The [study settings](../studies/current.json)
select 3,780 runs for detailed task, travel and collaboration plots.
Outputs go to `results/supplementary/final/`.

### Research summaries

After building the supplementary figures, run

```bash
python -m scripts.analysis.research_summary
```

The [paired comparisons](statistics.md#paired-comparisons) and summaries
use 5,400 runs with prediction off, including the 3,780 detailed runs.
The script writes four CSVs to `results/supplementary/final/research/`.
