# Recorded data and statistics

[Back to the README](../README.md) · [Model](model.md) · [Experiments](experiments.md)

## Saved records

| File | One row represents |
| --- | --- |
| `runs.csv` | A mission: settings, completion summaries, fleet travel, objective and coverage |
| `tasks.csv` | A completed task: level, robot, completion/service times, parent and discoverer |
| `robots.csv` | A robot, including unused robots: travel and task/pickup counts |
| `meta.json` | Experiment settings, command and code provenance |

Saved names retain their original IDs: `energy` means fleet travel, `tour_length`
means robot travel, `wait` means completion time from mission start, and
`collaboration` means cross-robot pickup rate. `H` and `L` mean high- and low-level.
Older records may contain fewer fields. Missing detailed coverage is unavailable,
not zero.

## Metrics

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


The study uses complete missions. For horizon-stopped runs,
unserved **known** tasks are charged completion time equal to the horizon and
tour length includes a shortest return to the depot that may not have been executed.
Completion percentiles and cluster-sharing rates are left undefined for
incomplete task sets.

## Reading figures

| Figure | How to read it |
| --- | --- |
| Trade-off | Points show mean fleet travel and mean task completion time across scenarios. Whiskers show ±1 standard deviation. Each service panel has its own axis scales. |
| Boxplots | Lines show means; boxes show the middle 50%; whiskers extend to observations within 1.5 × IQR. Outlier dots are hidden, but all data contribute to the statistics. Completion boxes pool tasks; travel boxes use one fleet total per scenario. |
| Balance and pickup curves | Lines show scenario means; bands show the middle 50%. Bands may be uneven around the mean and are not confidence intervals. |
| Ranked task/travel bars | Segments average robot ranks across scenarios, including idle robots. Aligned panels use task-count ranks; separate travel plots rank by travel. Colors identify rank, not a fixed robot. Hatching marks low-level tasks completed by another robot. |

Task-bar labels show mean cross-robot pickup rates. Travel-bar labels show the
mean number of robots completing at least one task. A visible segment does not
mean that rank was active in every scenario. Missing pickup rates are excluded,
with valid counts reported. Pooled task observations are not independent scenarios.

## Reading comparisons

Comparisons pair matching scenarios before summarizing changes.

- **Service tables:** concentration measures the two busiest task-ranked robots'
  share of tasks or travel. Pickup share uses all tasks; pickup rate uses only
  low-level tasks. Share/rate changes are target minus baseline, in percentage points.
- **Research tables:** positive completion-time or mission-duration reductions
  mean faster performance; positive travel increases mean extra movement. Mission
  duration includes depot return. Balance changes use Jain index units.
- **Uncertainty:** pointwise 95% bootstrap intervals describe uncertainty in the
  mean, without adjustment for multiple comparisons. Joint faster/less-travel
  counts exclude ties; percentage changes exclude nonpositive baselines.

More balance or sharing alone does not establish better performance. Service
duration also changes workload and discovery timing, so these comparisons do
not isolate the benefit of collaboration.
