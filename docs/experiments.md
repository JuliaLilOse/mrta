# Experiment workflow

[README](../README.md) · [Model](model.md) · [Statistics](statistics.md)

Run commands from the repository root with the virtual environment activated.
Collection and depot diagnostics run new simulations; plotting and research
summaries use saved data.

## Viewer

```bash
python -m scripts.gui
```

The viewer pauses at time zero. Press ▶ to play or ⏭ to see the final allocation.
Changing a setting recomputes the mission. Compare keeps a reference mission.
Service duration supports 0–60, high-level tasks 1–40, and seeds 0–999; typed
values apply on Enter. The map and results panel show discovery, completion,
travel, sharing and per-robot details. Use the viewer for spatial discovery
examples; there is no separate discovery-map exporter.

## Collect data

Start with a small check:

```bash
python -m scripts.collect --seeds 1 --high 5 --robots 4 --algorithm greedy greedy_reassign --idle home --lam 0 0.5 --jobs 1 --out results/quickstart
```

This collects four missions. The full default collector runs 7,200 missions.
Choose a new output folder: collection replaces that folder's exported CSVs.
For service-time experiments, choose a sufficiently long horizon:

```bash
python -m scripts.collect --seeds 30 --high 30 --robots 8 --service-time 0 20 60 --horizon 10000 --jobs 4 --out results/my_study
```

Use `--configurations algorithm:idle ...` for exact combinations rather than the
cross-product of `--algorithm` and `--idle`. Use `--help` for geometry, lambda,
alpha and other options. Each setting uses matching scenario seeds.

The collector writes `runs.csv`, `tasks.csv`, `robots.csv` and `meta.json`.
[Statistics](statistics.md) defines the rows and fields.

### Resume collection

Every completed scenario, including task and robot records, is saved atomically
under `<out>/checkpoints/`. Repeat the same collection command with `--resume` to
reuse those scenarios; an unfinished scenario restarts. Settings and code must
match, but worker count may change. Exports are assembled in deterministic order
when collection completes. Run without `--resume` to start fresh. Historical
study checkpoints use a different format and are not imported by this collector.

## Generate results

```bash
python -m scripts.results
```

This prepares and validates the current saved study, then generates figures.
It does not run simulations unless `--recover` is explicitly requested.

| Stage | Module | Default output |
| --- | --- | --- |
| Validate and combine records | `scripts.data.prepare` | `results/prepared/` |
| Plot prepared data and write tables | `scripts.figures.plot` | `results/final/` |

Prepared metadata records settings, coverage, source hashes and prepared-file
hashes. Plotting verifies prepared files and preparation-code version. To run
stages separately, use `python -m scripts.data.prepare` or
`python -m scripts.figures.plot`, adding `--study` for another study.

### Current study settings

`studies/current.json` selects eight robots, 30 high-level tasks and seeds 0–29
on an 80×40 grid. Low-level service durations are 0/20/60, with no high-level
service time. λ values are 0/0.5/0.8/0.9/0.95/0.99; alpha is 0.5. Revelation
probability is 0.6, maximum cluster size 6, cluster radius 6, and horizon 10,000.
Legacy blank alpha values are preserved and recorded in metadata.

The trade-off covers all nine algorithm/policy combinations. Detailed records
cover six: Greedy + home; Reassign + home, pseudo-depot and used-only;
Local search + home and pseudo-depot. Missing detailed metrics for the other
three configurations are not zeros. Four-robot and service-40 source records
remain preserved but are excluded from this presentation.

### Figures and tables

| Figure stem | Content |
| --- | --- |
| `01_tradeoff` | Mean fleet travel versus mean per-mission completion time; ± one scenario standard deviation; each service panel fits its own travel range. |
| `02_completion_time_boxplots` | Individual high- and low-level task completion times pooled across matched scenarios. |
| `03_total_fleet_tour_length_boxplots` | One fleet travel total per scenario. |
| `04a_task_balance` | Task balance across all robots, including unused robots. |
| `04b_cross_robot_pickup_rate` | Low-level tasks completed by another robot, as a percentage of low-level tasks. |
| `07_aligned_tasks_and_travel_service_*` | One task/travel comparison per service duration, using the same task-ranked robots in both panels. |

These are the main figures. The separate ranked views are supplementary:

| Figure stem | Content |
| --- | --- |
| `05_ranked_robot_travel` | Mean travel stacked by robot travel rank. |
| `06_ranked_robot_tasks` | Mean tasks stacked by workload rank, with pickup hatching. |

Boxplot horizontal lines mark means, with medians hidden; boxes retain the middle 50%. Y-axes fit all whiskers and means with minimal padding. Outlier dots
are omitted. All observations remain in the calculations.
Task-balance and pickup-rate lines use scenario means with middle-50% shading.
Every figure is saved as PNG and SVG. The current study produces ten pairs.
`README.md` in the output folder lists them; `manifest.json` records their hashes.
Summary CSVs retain the plotted values. Rank colors represent within-mission
ranks, not fixed robot IDs; task-rank ties use robot ID. Idle robots are retained.
Task labels show mean scenario-level collaboration (% of low-level tasks);
travel labels show average robots completing at least one task. Movement alone
does not count as use. Undefined pickup rates remain missing, with valid counts
in `task_bar_collaboration_values.csv`. Rank tables include `used_fraction`.

The main workflow also writes `service_comparison_metrics.csv`,
`paired_service_changes.csv` and `paired_service_summary.csv`. These compare each
service duration with the lowest duration using matched scenarios. Measures are
task share and travel share of the two busiest **task-ranked** robots, plus
cross-robot pickups divided by **all tasks**. Changes are percentage points.
This pickup denominator differs from the main pickup-rate figure. A single-duration
study produces empty comparison tables with headers. See [statistics](statistics.md)
for variation, uncertainty and interpretation.

## Different studies

```bash
python -m scripts.results --study results/my_study
```

A collected study is a folder containing the three CSVs and metadata. Analysis
outputs go to `<study>/analysis/prepared/` and `<study>/analysis/final/`; source
exports are left unchanged. Settings and captions adapt to the saved records.
Select one fleet, and optionally restrict services or lambda values:

```bash
python -m scripts.results --study results/my_study --robots 4 --services 0 20 60 --lambdas 0 0.8 0.95 --out results/my_study_4_robots
```

Use `--alpha` if several pseudo-depot positions were collected. Analysis requires
one coherent geometry, one fleet size, complete settings and matching seeds.
Missing scenarios, duplicates and unfinished missions are rejected. A new study
uses all available configurations unless a study JSON selects a detailed subset.

For custom source paths or selections, save a study JSON. Paths are relative to
that file; unknown setting names are rejected. For example, `studies/my_study.json`:

```json
{
  "name": "My study",
  "runs": "../results/my_study/runs.csv",
  "tasks": "../results/my_study/tasks.csv",
  "robot_records": "../results/my_study/robots.csv",
  "metadata": "../results/my_study/meta.json",
  "output": "../results/my_study/analysis",
  "robots": 4,
  "services": [0, 20, 60],
  "scenario": {"n_high": 20},
  "detailed_configurations": [["greedy", "home"], ["greedy_ls", "home"]]
}
```

Run with `python -m scripts.results --study studies/my_study.json`. Other JSON
options include `lambdas`, `seeds`, `configurations`, `alpha`, `horizon` and
`scenario` geometry/generation settings. The horizon comes from recorded metadata
or an explicit setting; no completion cutoff is silently assumed.

## Recover missing task/robot records

```bash
python -m scripts.data.prepare --recover --jobs 4
python -m scripts.figures.plot
```

Add `--study` for another study. Recovery requires accepted run records and
metadata with model hashes. It replays the detailed configurations, reconstructs
recorded scenarios and checks task counts, completion sums, fleet travel and
mission end. Started service remains non-preemptive. Fingerprinted checkpoints
under `<analysis-output>/prepared/recovery/` allow resume.

Recovery writes prepared data, leaving source exports unchanged. Explicit
`--recover` replays selected configurations even if older task/robot files exist;
without it, invalid records stop preparation. Recovery can be lengthy. Reprepare
after changing source records or preparation code.

## Optional research summaries

```bash
python -m scripts.analysis.research_summary
```

This reads prepared data and writes only tables under `final/research/`; it does
not prepare data, simulate missions or redraw figures. Add `--study` for another
prepared study. Outputs include:

- Setting summaries and matched service changes for cluster sharing,
  mean/P90/max completion, travel and objective.
- Matched configuration comparisons, with mean changes and reproducible
  5,000-draw pointwise 95% bootstrap intervals.
- `paired_configuration_changes.csv` and `tradeoff_summary.csv`: completion and
  mission-duration reductions, travel increases, task/travel balance changes,
  paired-change quartiles and joint faster/less-travel counts.

Service comparisons use the lowest collected duration as baseline. Configuration
comparisons hold the home policy fixed against Greedy, or compare policies within
an algorithm. Trade-off tables additionally compare every alternative with Greedy
+ home, representing combined configuration effects. Mission duration includes
final depot return. Balance changes use Jain index differences; performance changes
use per-scenario percentages, excluding nonpositive baselines. Cluster-sharing
changes use percentage points.

Missing detailed coverage stays missing. `n`, `_n`, `valid_pairs` and
`joint_valid_scenarios` report usable observations alongside total `scenarios`.
Strict faster/less-travel counts exclude ties. Bootstrap intervals are descriptive
and have no multiple-comparison correction; quartiles show scenario variation.
Changing service adds work and alters discovery timing, so comparisons do not
isolate a causal benefit of collaboration. `meta.json` records provenance and units.

## Optional pseudo-depot diagnostics

```bash
python -m scripts.analysis.depot_usage --seeds 30 --robots 8 --service-time 0 20 60 --horizon 10000 --jobs 4 --out results/depot_service_comparison
```

This runs new instrumented `pseudo_depot` simulations on matched seeds. Select
algorithms, lambda values, alpha, high-level task count and geometry with command
options. Defaults use service 0/20/60 and horizon 10,000, writing to
`results/depot_usage_service_times/`. Existing results are protected from
replacement; use a new output folder. This command does not instrument `home`
or `pseudo_depot_used`.

Outputs are `trips.csv`, `runs.csv`, `per_scenario.csv`, `summary.csv`,
`paired_service_changes.csv`, `paired_service_summary.csv` and metadata with
settings/code hashes. They measure unused trips, extra moves, geometric head
starts, parking/waiting duration, robot use, completion, mission duration and travel.
A head start compares first-task distance with starting at the depot; it is not a
causal time-saving estimate. Parking duration includes travel and waiting; service
adds no moves.

Rates are calculated per scenario before equal-weight summaries. Zero-trip missions
keep zero counts; undefined rates stay missing. Paired changes match seed,
algorithm, alpha, fleet and lambda against the lowest duration. Rate changes are
percentage points; other changes use native units. Horizon-cut trips are censored,
not classified as unused. Incomplete missions remain in raw records but are excluded
from outcome comparisons; increase the horizon if necessary. This diagnostic has
no checkpoint/resume option.

## Saved data and cleanup history

The current study still depends on these historical sources:

| Input | Purpose |
| --- | --- |
| `results/tradeoff_step1/runs.csv` and `meta.json` | Accepted run outcomes and provenance |
| `results/task_distribution/tasks.csv` | Task assignments, completion times and discoverers |
| `results/service_sharing_matrix/per_robot.csv` | Robot travel and pickup counts |

Preparation validates mission completion, the settings grid, task counts and
completion sums, fleet travel, all robot IDs, per-robot pickups and discoverers
against their parent tasks. It calculates detailed metrics before scenario summaries.

`results/` is ignored by Git. Preserve source records, metadata, prepared data and
checkpoints separately. Old-looking folders may contain required data, not just
retired plots. Superseded figures are under `results/archive/2026-11-07/`; historical
move/hash manifests remain there. Existing result-folder READMEs describe those
saved outputs and are not instructions for the current workflow.

The 13 reviewed archived scripts became two maintained optional tools under
`scripts/analysis/`; useful plotting, recovery and comparison features were
consolidated and the other 11 scripts deleted. The unused archive helpers and
obsolete multi-script instructions were removed.

## Tests

Run `python -m pytest -q`. Checks are grouped by model, recorded data, study
collection/preparation, plotting, research summaries, depot diagnostics and viewer
behavior. Native viewer checks are opt-in with `MRTA_TEST_TK=1` on a graphical
desktop. Structural filename checks and cosmetic layout snapshots are not part
of the suite.
