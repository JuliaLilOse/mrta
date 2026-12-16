# Experiments

[README](../README.md) · [Model](model.md) · [Statistics](statistics.md)

## Experimental setup

- **Environment** — 8 robots, one depot and 30 high-level tasks on an open
  80 × 40 grid. Each task has a 60% chance of revealing 1–6 low-level tasks
  within six moves.
- **Service times** — 0, 20 or 60 steps per low-level task.
- **Travel weights** — $\lambda$ runs from 0 to 0.95 in steps of 0.05,
  with one additional value at 0.99.
- **Scenarios** — the same 30 seeds (0–29) for every setting, with a
  10,000-step limit per mission.

Greedy, Reassign and Local Search each use all three [idle policies](model.md#idle-policies)
with prediction off and on. Both pseudo-depot policies use $\alpha=0.5$.
Offline Greedy and Offline Local Search use Home with prediction off and on.

Together these give **41,580 missions** across 22 configurations, 30 seeds,
3 service times and 21 travel weights.

## Reproduce the figures

Follow the [setup instructions](../README.md#setup). Git ignores `results/`,
so a fresh checkout needs all five collections. If you already have them,
[skip to plotting](#plot-the-figures).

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

The five-algorithm figure uses Home with prediction off. The nine-panel
figure compares idle policies and prediction against offline baselines.
Both figures and `tradeoff_values.csv` go to `results/final/`. To refresh
the README previews, copy both PNGs to `docs/figures/`.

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
