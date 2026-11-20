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

## Reading the current figures

Each point summarizes one λ setting across matched seeds. Its coordinates are
mean fleet travel and mean task completion time, with each scenario weighted
equally. Whiskers show ±1 standard deviation across scenarios. Squares mark the
least travel on each curve and circles mark the fastest completion. Service-time
columns use different axis scales.

Solid and dashed lines in the nine-panel figure show prediction off and on,
respectively. Every curve in the five-algorithm figure uses Home and prediction
off. The lines connect the tested λ settings in order.
