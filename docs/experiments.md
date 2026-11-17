# Experiments

[README](../README.md) · [Model](model.md) · [Statistics](statistics.md)

Run commands from the repository root with the virtual environment activated.

## 1. Use the simulator

```bash
python -m scripts.gui
```

Press ▶ to play or ⏭ to see the final allocation. Change settings to explore
another mission. Compare keeps a reference mission; typed values apply on Enter.

## 2. Update the current graphs

```bash
python -m scripts.results
```

This rebuilds the graphs from saved data. It does not run new simulations.
Open `results/final/README.md` for the figure list. Graphs are saved as PNG and
SVG, alongside CSV tables of their values.

The current experiment uses 30 scenarios, eight robots, 30 high-level tasks,
service times 0/20/60 and λ = 0/0.5/0.8/0.9/0.95/0.99.

| Main graphs | Show |
| --- | --- |
| Completion–travel trade-off | Mean task completion time versus fleet travel |
| Completion and travel boxplots | Variation in task completion times and fleet travel |
| Cross-robot pickup rate | How often another robot completes discovered tasks |
| Aligned task/travel views | Robot workload and travel side by side for each service time |

Separate ranked task and travel graphs are supplementary. There are nine figure
pairs in total. See [Statistics](statistics.md) for help reading them.

Keep the saved data backed up separately: `results/` is ignored by Git.

## 3. Run new experiments

Use this when you need new simulation data, such as different robot counts or
service times. For example:

```bash
python -m scripts.collect --seeds 30 --high 30 --robots 8 --service-time 0 20 60 --horizon 10000 --jobs 4 --out results/new_experiment
```

This runs 30 scenarios for each combination of algorithm, idle policy, λ and
service time. The values after each flag set the number of scenarios, high-level
tasks, robots, service times, time limit and parallel workers.
`results/new_experiment` is an example name for the output folder; choose a new
name for each experiment because a fresh collection replaces that folder's exports.

Once collection finishes, generate its graphs:

```bash
python -m scripts.results --study results/new_experiment
```

They appear in `results/new_experiment/analysis/final/`. This leaves the current
experiment's graphs unchanged.

If collection is interrupted, repeat the collection command with `--resume`
added. Completed scenarios are reused; unfinished ones restart. Code and settings
must match, though `--jobs` may change.

<details>
<summary>Advanced options and reference</summary>

### Select settings

`python -m scripts.collect --help` lists all collection options.
Collection defaults to 21 λ values (0 to 0.95 in steps of 0.05, plus 0.99).
Use `--lam` to select a different sweep.
Use `--seed-start 30 --seeds 30` to validate on fresh scenarios 30–59.
Use `--configurations algorithm:idle ...` to select exact algorithm/policy pairs.

For results, `--robots`, `--services`, `--lambdas` and `--alpha` select saved data.
Select one fleet size and one geometry, with complete missions and matching
settings/seeds. Missing scenarios and duplicates are rejected.

For custom sources or selections, copy `studies/current.json` and pass it with
`--study`. Paths are relative to the JSON file.

### Current experiment coverage

`studies/current.json` defines the current settings: an 80×40 grid, reveal
probability 0.6, maximum cluster size/radius 6, α = 0.5 and horizon 10,000.

The default rebuild uses all 22 configurations from the matched algorithm
sweeps for the main travel-budget frontier. The figure labels the winners and runners-up at
600, 800, 1,000, and 1,250 mean fleet moves. The companion Markdown table
lists the top two distinct algorithms at each budget, ranked by mean completion.
p90 is the average of the scenario-level 90th-percentile task completion times.
Run `python -m scripts.figures.budget_comparisons` to rebuild the main frontier,
boxplot, and three collaboration figures in `results/final/budget_comparisons/`.
Detailed figures use the original six-value study selection.

Detailed figures cover seven configurations:
Greedy + home; Reassign + home, pseudo-depot and used-only; Local search + home
and pseudo-depot; and Offline Greedy + home. The offline baseline uses prediction
turned off and has zero cross-robot pickups whenever low-level tasks exist.
Missing detailed coverage is unavailable, not zero.

The current experiment reads these saved sources:

| Input | Purpose |
| --- | --- |
| `results/tradeoff_step1/runs.csv` and `meta.json` | Run outcomes and provenance |
| `results/task_distribution/tasks.csv` | Task assignments, completion times and discoverers |
| `results/service_sharing_matrix/per_robot.csv` | Robot travel and pickup counts |
| `results/offline_greedy_baseline/` | Offline baseline runs, tasks and robots for the matched scenarios |
| `results/tradeoff_21/` and `results/algorithm_tradeoffs/` | Matched prediction-off and prediction-on sweeps for the main frontier |

New collections save `runs.csv`, `tasks.csv`, `robots.csv` and `meta.json` together.

### Preparation and recovery

`scripts.results` validates records in `prepared/` before generating graphs in
`final/`. To run the stages separately, use `python -m scripts.data.prepare` and
`python -m scripts.figures.plot`. Add `--study` for another experiment.
Reprepare after changing sources or preparation code.

If task or robot records are missing, `python -m scripts.results --recover` can
rebuild them by replaying and verifying the saved missions.

### Research summaries

```bash
python -m scripts.analysis.research_summary
```

Reads already prepared data and writes tables to `final/research/`. Add `--study`
for another experiment. It compares completion, mission duration, travel
and sharing, with paired changes and 95% bootstrap intervals.

Service comparisons use the lowest duration as baseline. Configuration comparisons
use Greedy + home or the same algorithm's home policy. Output metadata identifies
baselines and units; valid counts report available coverage.

### Pseudo-depot diagnostics

```bash
python -m scripts.analysis.depot_usage --seeds 30 --robots 8 --service-time 0 20 60 --horizon 10000 --jobs 4 --out results/depot_service_comparison
```

Runs new `pseudo_depot` simulations to measure unused trips, extra travel,
waiting, robot use and mission outcomes. Use a new output folder; existing results
are protected. This command has no checkpoint/resume support.

Rates are averaged per scenario; undefined rates stay missing. Horizon-cut trips
are censored, and incomplete missions are excluded from outcome comparisons.
Geometric head starts compare distance with leaving from the depot, not causal
time savings. Parking duration includes travel and waiting.

### Tests

Run `python -m pytest -q`. Native viewer checks require a graphical desktop and
are enabled with `MRTA_TEST_TK=1`.

</details>
