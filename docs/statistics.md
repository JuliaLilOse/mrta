# Statistics

[README](../README.md) · [Model](model.md) · [Experiments](experiments.md)

## Mission performance

The [objective](model.md#objective) uses the sum of task completion times.
The figures use the mean because the number of tasks varies by scenario.

- **Mean task completion time** averages the time from departure through
  completion, including service, over all high-level and low-level tasks.
- **P90** is the 90th percentile of those completion times, calculated by
  linear interpolation between sorted values.
- **Fleet travel** counts all robots' grid moves, including idle
  repositioning and the return to the depot.
- **Mission duration** runs from departure until all tasks are complete
  and all robots are back at the depot.

## Collaboration

- **Shared-cluster rate** considers only clusters with at least two
  low-level tasks. It measures the fraction served by two or more robots.
- **Cross-robot pickup rate** is the percentage of low-level tasks completed
  by a robot other than the discoverer.

If one robot discovers four tasks and another completes all four, that
counts as four pickups and zero shared clusters. A rate is undefined when
its denominator is zero.

## Comparing scenarios

For each configuration, service time and $\lambda$, we compute metrics per
mission and average across 30 equally weighted scenarios. The reported P90
is the mean of the mission-level percentiles.

### Paired comparisons

The [research summaries](experiments.md#research-summaries) match runs by
seed. They compare planners against Greedy with Home, and each staging
policy against Home for the same planner.

For planner and staging comparisons, we calculate the percentage change
for each seed with a positive baseline using
$100\,(\text{target}-\text{baseline})/\text{baseline}$, then average across
seeds. Service-time comparisons instead subtract the result at zero service
time in the original units. All shared-cluster changes use percentage points.

The summaries use 5,000 bootstrap samples of scenarios to estimate a 95%
percentile confidence interval for each mean.

## Reading the paper figures

[Figures 2 and 4](experiments.md#paper-figures) plot mean completion time
against mean fleet travel on linear axes. Lines connect the 21 values of
λ in decreasing order, so travel can reverse direction. Insets show the
lowest completion times. Circles mark the minima for online LS with Home
in Figure 2 and each planner in Figure 4.

In Figure 3, robots are ordered within each mission by the number of tasks
completed, breaking ties by robot ID. We average the shares at each position
over 30 missions. Both the solid and hatched portions use **all completed
tasks** as the denominator. The [pickup rate](#collaboration) uses only
low-level tasks.
