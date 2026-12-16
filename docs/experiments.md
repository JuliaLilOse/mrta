# Experiments

[README](../README.md) · [Model](model.md) · [Statistics](statistics.md)

## Experimental setup

Eight robots start at a common depot on an open 80 × 40 grid. Each of the
30 high-level tasks has a 60% chance of revealing one to six low-level
tasks within six moves.

We tested 22 configurations on the same 30 scenarios (seeds 0–29), with
service times of 0, 20 and 60 steps and 21 values of $\lambda$ (0 to 0.95
in steps of 0.05, plus 0.99). All **41,580 missions** finished before the
10,000-step horizon.

Each cluster size from one to six is equally likely, giving a mean of
$(1+6)/2 = 3.5$ tasks per revealed cluster. For [predictive planning](model.md#predictive-planning),
the expected number of low-level tasks per high-level task is
$0.6 \times 3.5 = 2.1$. Each cluster has one fewer trip between tasks
than it has tasks, so we expect $0.6 \times (3.5-1) = 1.5$ such trips.
The expected time spent reaching and serving low-level tasks per
high-level visit is therefore

$$
0.6\,d_{\mathrm{first}} + 1.5\,d_{\mathrm{between}} + 2.1\,s.
$$

## Comparisons

- **Offline and online planning.** The five-algorithm figure compares Greedy,
  Reassign and Local Search with Offline Greedy and Offline Local Search.
  All five use Home with prediction off.
- **Variation across scenarios.** Matching seeds keeps task locations and
  clusters fixed across planners. [Statistics](statistics.md) explains
  paired comparisons and the error bars.
- **Prediction and staging.** The nine-panel figure compares Home and both
  pseudo-depot policies ($\alpha = 0.5$) with prediction off and on.
  Greedy and Reassign use Offline Greedy as their baseline. Local Search
  uses Offline Local Search.

The online planners contribute 18 configurations (3 planners × 3 idle
policies × 2 prediction settings). The two offline planners use Home with
prediction off and on, adding four configurations.

## Reproduce the figures

After [setup](../README.md#setup), run these commands from the repo root
in Bash or Zsh. A fresh checkout needs all five collections because Git
ignores `results/`. With saved collections, [skip to plotting](#plot-the-figures).

### Collect the runs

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

Each collection links mission results (`runs.csv`), task completions
(`tasks.csv`) and robot travel and task counts (`robots.csv`) by run ID.
`meta.json` records the settings, command and code version.

### Plot the figures

```bash
python -m scripts.figures.presentation_tradeoffs
```

`results/final/` contains both figures in PNG and SVG and the 1,386 plotted
points in `tradeoff_values.csv`. Individual runs are in
`results/algorithm_tradeoffs/matched_runs.csv`. To refresh the README
previews, copy both PNGs from `results/final/` to `docs/figures/`.

### Supplementary figures

The supplementary figures draw from the same 41,580 runs. For the detailed
task, travel and collaboration plots, the [study settings](../studies/current.json)
select 3,780 runs across seven configurations and six values of $\lambda$.
To build the figures in `results/supplementary/final/`, run

```bash
python -m scripts.results
```

The `budget_comparisons/` subfolder contains the trade-off values and budget
rankings. The ranked task and aligned travel plots share `ranked_robot_task_values.csv`.
Use `--out` to choose a different folder for both `prepared/` and `final/`.

### Research summaries

After `python -m scripts.results`, run

```bash
python -m scripts.analysis.research_summary
```

This reads 5,400 saved runs with prediction off across ten configurations
and six values of $\lambda$. All 5,400 have mission statistics, including
P90 and cluster sharing. The 3,780 runs with detailed task records are a
subset of these runs.

The script writes four CSVs to `results/supplementary/final/research/`.

- `summary_by_setting.csv` summarizes each metric across scenarios.
- `service_effects.csv` compares service times 20 and 60 with 0.
- `algorithm_comparisons.csv` compares planners and staging policies,
  including how often both completion time and travel decreased.
- `paired_changes.csv` records both values and their difference or
  percentage change for each matched seed and metric.

See [paired comparisons](statistics.md#paired-comparisons) for units and
confidence intervals. Prediction effects are analyzed separately.
