# Recorded data and statistics

[Back to the README](../README.md) · [Model](model.md) · [Experiments](experiments.md)

## Consistent terminology

Use **high-level tasks**, **low-level tasks**, **task completion time**,
**tour length**, **task balance**, and **cross-robot pickup rate** in the current
results. High-level tasks may represent sensor visits, but task levels are the
standard names in figures and documentation.

Saved identifiers are retained for compatibility and provenance:

| Saved field or ID | Display name |
| --- | --- |
| `H`, `L` | High-level task, low-level task |
| `energy` | Total fleet tour length (moves) |
| `tour_length` | One robot's tour length (moves) |
| `travel` in older derived tables | Tour length; the table states whether fleet or robot level |
| `wait` | Task completion time, from mission start |
| `mean_wait` | Mean task completion time |
| `task_balance` | Task balance (Jain's index) |
| `collaboration` in current figure data | Cross-robot pickup rate (%) |

These are display-name changes, not changes to the model or saved values.
Archived figures retain their original terminology. Configuration names and
colors are defined once in `scripts/data/study_config.py`.

Batch collection writes three linked tables and an experiment record:

| File | What one row represents | Recorded information |
| --- | --- | --- |
| `runs.csv` | One mission under one configuration and parameter setting | Scenario seed and generation settings; algorithm, idle policy, alpha, fleet size, lambda and service duration; completion-time summaries, total tour length, objective, mission timing, task coverage, cluster sharing and planning runtime. |
| `tasks.csv` | One completed task | Task ID and level, completing robot, completion time (`wait`), service start time, revelation time, service duration, parent cluster and discovering robot. |
| `robots.csv` | One robot in one mission, including unused robots | Tour length (`tour_length`), low-level task count, and counts split into own discoveries and tasks discovered by another robot. |
| `meta.json` | One experiment | Command and settings, creation time, code revision and uncommitted changes. Study-specific metadata also records source hashes. |

Prepared tables are validated inputs to plotting and optional research analysis.
Missing detailed coverage means unavailable, not zero; the study definition and
prepared metadata record coverage. See the [workflow](experiments.md) for sources,
settings and outputs.

The current collector includes these fields; older saved studies can have fewer
columns. Some historical task and robot records were recovered by checked
replays rather than recorded in their original exports.

The principal recorded statistics have the following meanings:

| Statistic | Definition |
| --- | --- |
| Mean task completion time (`mean_wait`) | Average completion time from **mission start**, including movement time and service. This is not the delay from task discovery. |
| Mean service start time (`mean_start_wait`) | Average time from mission start until task service begins. |
| P90 / maximum completion (`p90_completion`, `max_completion`) | The 90th percentile and maximum across all high- and low-level task completions within a complete mission. P90 uses linear interpolation. |
| Total tour length (`energy`) | Fleet movement, including idle repositioning and depot return; the sum of per-robot tour lengths. Waiting and service add no movement cost. |
| Last task completion (`makespan`) | Time the last served task finishes, before any remaining depot return. |
| Mission end (`mission_end`) | Simulation stop time; final depot return time for normally completed missions. |
| Task coverage (`served`, `known`, `metrics_complete`) | Completed and revealed task counts, plus a check that the full generated task set was completed. |
| Shared-cluster rate (`shared_cluster_rate`) | Fraction of clusters containing at least two low-level tasks whose low-level tasks were completed by at least two robots. No eligible clusters gives an undefined rate. |
| Planning runtime (`plan_seconds`) | Wall-clock time spent computing the initial plan and subsequent updates; separate from simulated mission time. |
| Objective (`objective`) | `J = (1 - lambda) * summed completion times + lambda * total tour length`. The planners seek improvements in this score; global optimality is not guaranteed. |

The in-memory simulation result also retains summed completion times, the
number of replans, task discovery/completion mappings, and, when recording is
enabled, robot trajectories and plan history. Not all of these are exported by
the standard collector.

Analysis calculates the following additional statistics from the records:

- **Task balance:** Jain's index on every robot's completed high- plus low-level
  task count, including zero-work robots.
- **Tour-length balance:** Jain's index on every robot's tour length, including robots with no movement. For either measure, `F = (sum x)^2 / (m * sum x^2)`: 1 is an equal
  split and `1/m` means one robot accounts for everything. All-zero allocations
  are undefined. Indices are calculated per mission before summarizing scenarios.
- **Cross-robot pickup rate:** completed low-level tasks served by a robot other
  than their discoverer, divided by all completed low-level tasks. This differs
  from the shared-cluster rate above.
- **Scenario summaries:** means, medians, quartiles and paired changes across
  matching seeds, separately for each configuration and parameter setting.


The reported study uses complete missions. For a run stopped at the horizon,
unserved **known** tasks are charged completion time equal to the horizon and
tour length includes a shortest return to the depot that may not have been executed.
Completion percentiles and cluster-sharing rates are left undefined for
incomplete task sets. Do not interpret horizon-stopped runs as complete missions.

## Reading figures and comparisons

Trade-off points are scenario means of fleet travel and per-mission mean task
completion. Whiskers are ± one sample standard deviation, showing scenario
variation. Each service panel uses its own travel and completion scales; compare
axis values when comparing services.

Boxplot horizontal lines show means; medians are hidden. Boxes show the middle 50%,
with 1.5-IQR whiskers. Outlier dots are hidden. Y-axes fit the full whiskers
and means with minimal padding.
All observations still contribute to the statistics. Completion boxes
pool individual tasks; travel boxes contain one fleet total per scenario. Pooled
tasks are not independent scenario replicates. Collaboration lines show scenario means; bands show middle-50%
variation, which need not be centered on the mean. These ranges are not confidence intervals.

Ranked task/travel bars average each within-mission rank across scenarios, including
idle robots. The aligned view uses task-count ranks in both panels; standalone
travel bars rank by travel. Colors identify rank, not a fixed robot. Task-rank ties
use robot ID. Hatching marks low-level tasks completed by another robot; solid
parts contain high-level tasks and own-discovery work. Bar totals equal mean task
counts or mean fleet travel.

Task-bar labels average per-scenario cross-robot pickup percentages. Travel-bar
labels average the number of robots completing at least one task; movement alone
does not count. A visible rank segment need not mean that many robots were used
in every scenario. Undefined pickup rates remain missing; valid counts are reported.

For paired service tables, work concentration is the task share of the two busiest
task-ranked robots; travel concentration is those same robots' travel share.
Pickup share uses **all tasks** as denominator, whereas pickup rate uses only
low-level tasks. Service changes are target minus baseline in percentage points.

Optional research tables compute changes within matched scenarios before taking
means, quartiles or bootstrap intervals. Their pointwise 95% bootstrap intervals
estimate uncertainty in the mean and are not adjusted for multiple comparisons.
Mission-duration reductions include depot return. Completion/mission reductions
are positive for faster performance; travel increases are positive for extra
movement. Balance changes are differences in Jain index units. Joint faster/less-
travel counts use the same paired runs and exclude ties. Nonpositive percentage
baselines are excluded; valid counts identify coverage.

More balance, sharing or pickups alone does not establish better performance.
Service duration adds work and can change discovery timing, so service comparisons
do not isolate a causal benefit of collaboration.
