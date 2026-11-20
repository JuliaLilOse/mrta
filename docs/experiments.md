# Experiments

[README](../README.md) · [Model](model.md) · [Statistics](statistics.md)

## Rebuild the current figures

From the repo root with the virtual environment activated, run:

```bash
python -m scripts.figures.presentation_tradeoffs
```

The command reads saved runs and writes two PNG/SVG pairs to `results/final/`.
The nine-panel figure compares Greedy, Reassign and Local Search across idle
policies and prediction settings. Greedy and Reassign use Offline Greedy as
their reference. Local Search uses Offline Local Search. The five-algorithm
figure uses Home with prediction off.

The figures use 41,580 runs across seeds 0–29, eight robots, 30 high-level tasks,
service times 0, 20 and 60, and 21 λ values (0 to 0.95 by 0.05, plus 0.99).
Use `results/algorithm_tradeoffs/matched_runs.csv` for individual runs and
`results/final/tradeoff_values.csv` for plotted summaries.

## Recollect the figure data

These commands reproduce the five input collections in Bash or Zsh. They use
the default 80 × 40 open grid, reveal probability 0.6, cluster size up to six,
six-move radius and pseudo-depot α = 0.5.

```bash
common=(--seeds 30 --high 30 --robots 8 --service-time 0 20 60 --horizon 10000 --jobs 8)
online=(--algorithm greedy greedy_reassign greedy_ls --idle home pseudo_depot pseudo_depot_used)
python -m scripts.collect "${common[@]}" "${online[@]}" --out results/tradeoff_21
python -m scripts.collect "${common[@]}" "${online[@]}" --predictive --out results/algorithm_tradeoffs/online_predictive
python -m scripts.collect "${common[@]}" --configurations offline_greedy:home --out results/offline_greedy_baseline
python -m scripts.collect "${common[@]}" --configurations offline_ls:home --out results/algorithm_tradeoffs/offline_ls
python -m scripts.collect "${common[@]}" --configurations offline_greedy:home offline_ls:home \
  --predictive --out results/algorithm_tradeoffs/offline_predictive
python -m scripts.figures.presentation_tradeoffs
```

Use a separate output folder for a custom collection. Run
`python -m scripts.collect --help` for flags. To resume an interrupted
collection, repeat the command with `--resume` and the same code and settings.
You can change `--jobs`.

## Detailed and archived data

The additional 12,960 runs in `results/tradeoff_step1/` cover four and eight
robots, service times 0, 20, 40 and 60, and six λ values.
`studies/current.json` selects eight robots and service times 0, 20 and 60
for supplementary analysis. Use `python -m scripts.data.prepare` to prepare those
records, or `python -m scripts.results --study results/my_study` for supplementary
figures from a custom collection.

Earlier results are in `results/old_assumption/`. The paired diamond study and
its travel-budget step graph are in `results/old_assumption/paired_diamond/`.
