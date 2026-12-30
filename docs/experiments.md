# Experiments

[README](../README.md) · [Model](model.md) · [Statistics](statistics.md)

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

## Paper figures

After [setup](../README.md#setup), run this command from the repository root.

```bash
python -m scripts.figures
```

It reads [trade-off means](../results/final/tradeoff_values.csv) and
[deployment and task shares](../results/final/deployment_values.csv) and
rebuilds Figures 2–4 as PNGs in `docs/figures/`. No simulations are needed.
Each results figure fits one paper column, with service times of 0, 20 and 60
steps from top to bottom. Figure 1 is a separately prepared timeline.

To export the PDFs for Figures 2–4 to `results/final/` from the same saved data:

```bash
python -m scripts.figures --pdf
```

1. [Illustrative example of replanning](figures/MRTA-five-planner-timeline.svg)
   shows all five planning methods in scenario 5, with four robots, 15
   high-level tasks, λ = 0.8 and a service time of 10 steps.
2. [Local Search performance](figures/01_local_search_tradeoffs.png) compares
   Offline LS, online LS and predictive LS with Home, plus online LS under
   both pseudo-depot policies without prediction.
3. [Robot deployment and collaboration](figures/02_local_search_deployment.png)
   compares LS with and without prediction under Home. For each service time,
   the upper plot shows the number of robots initially assigned tasks (black
   line) and the number completing at least one task (full bar). In the lower
   plot, each segment shows the mean share of all tasks at a given workload rank.
   Hatching marks tasks discovered by another robot.
4. [Comparison of online planning algorithms](figures/03_online_planners.png) compares
   Greedy, Reassign and LS under Home without prediction.

## Experimental results

The following CSVs provide supplementary evidence averaged across the same 30
scenarios under Home.

- [Reassign travel and completion times](../results/final/reassign_evidence.csv)
- [Local Search collaboration](../results/final/collaboration_evidence.csv) at
  λ = 0.80 and a service time of 60 steps

Initial deployment counts are included in [deployment values](../results/final/deployment_values.csv).

To reproduce the supporting CSVs independently, run
`python -m scripts.figures.reassign_evidence` or
`python -m scripts.figures.local_search_evidence`.

## Reproduce the study

To regenerate the underlying data, collect the five sets of runs below.
If you already have them, [skip to plotting](#plot-the-figures).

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

After collecting the runs, refresh the paper results with one command.

```bash
python -m scripts.figures --refresh
```

This checks the five collections, recomputes the trade-off means and
replays the Local Search and Reassign cases used in the supplementary evidence. It updates
the three PNGs in `docs/figures/` and saves the evidence CSVs, plot data and vector
copies of the figures in `results/final/`.

### Research summaries

For additional numerical comparisons, run

```bash
python -m scripts.results
python -m scripts.analysis.research_summary
```

The first command prepares the records selected by the
[study settings](../studies/current.json) and writes CSV summaries in
`results/supplementary/final/`. The second writes four CSVs in its
`research/` subdirectory. The [paired comparisons](statistics.md#paired-comparisons)
use 5,400 missions with prediction off, including 3,780 with detailed records.
