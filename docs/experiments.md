# Experiments

[README](../README.md) · [Model](model.md) · [Statistics](statistics.md)

## Experimental results

- Reassign travel and completion times · [CSV](../results/final/03_reassign_evidence.csv) · [LaTeX](../results/final/03_reassign_evidence.tex)
- Initial robot deployment · [CSV](../results/final/04_initial_deployment.csv) · [LaTeX](../results/final/04_initial_deployment.tex)
- Robot collaboration · [CSV](../results/final/05_collaboration.csv) · [LaTeX](../results/final/05_collaboration.tex)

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

The five-algorithm figure uses Home with prediction off. The nine-panel
figure compares idle policies and prediction against offline baselines.
Both figures and `tradeoff_values.csv` go to `results/final/`. To refresh
the README previews, copy both PNGs to `docs/figures/`.

### Reassign table

To reproduce just the [Reassign table](#experimental-results)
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

The main figure command also builds the [CSV](../results/final/03_reassign_evidence.csv)
and [LaTeX table](../results/final/03_reassign_evidence.tex). The CSV keeps
the unrounded means. The table rounds to one decimal place.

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
  The LaTeX table combines the three identical means without prediction.
- `results/final/05_collaboration` compares the same 30 scenarios with and
  without prediction at λ = 0.80 and a service time of 60 steps. Robots
  completing tasks are counted once per mission. The [collaboration rates](statistics.md#collaboration)
  are computed within each mission and then averaged as percentages.

Each table has a CSV of unrounded means and a LaTeX file ready for `\input`.
