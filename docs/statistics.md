# Performance Metrics and Statistical Analysis

[README](../README.md) · [Model](model.md) · [Experiments](experiments.md)

## Mission performance

The [planning objective](model.md#objective) uses the **sum** of task
completion times. The trade-off figures use the **mean** to account for
differences in the number of tasks discovered across scenarios.

- **Mean task completion time** averages $C(t,\Pi)$ over all high-level and
  low-level tasks. Each time starts at departure and includes any service.
- **90th percentile completion time (P90)** estimates when the fleet has
  completed 90% of its tasks. We use linear interpolation between sorted
  completion times.
- **Fleet travel** is the sum of $\ell(\pi_i)$ across all robots. It counts
  grid moves, including repositioning while idle and returning to the depot.
- **Mission duration** runs from departure until all tasks are complete and
  all robots are back at the depot.

## Collaboration

- **Shared-cluster rate** considers clusters with at least two low-level
  tasks. It measures the fraction served by two or more robots.
- **Cross-robot pickup rate** is the percentage of all low-level tasks
  completed by a robot other than the one that discovered them.

If one robot discovers a cluster and another robot completes all four tasks
in it, that counts as four pickups and zero shared clusters. A rate is
undefined when its denominator is zero.

## Comparing scenarios

For each configuration, service time and $\lambda$, we compute each metric
per mission and then average across the 30 matched scenarios. Each scenario
has equal weight. The reported P90 is the mean of 30 mission-level percentiles.

Paired comparisons match runs by scenario seed. For example, we measure
the effect of prediction by computing the difference (on minus off) for
each seed with all other settings fixed, then averaging those differences.

### Paired comparisons

The [research summaries](experiments.md#research-summaries) compare each
configuration with Greedy using Home. For staging, they also compare each
pseudo-depot policy with Home for the same algorithm. For Greedy these
baselines coincide, so the comparison appears once.

For each seed, the percentage change is

$$
100\,\frac{\text{target}-\text{baseline}}{\text{baseline}}.
$$

Negative values mean less travel or shorter times. We average these changes
across seeds with positive baselines. Service-time comparisons use the
original units and subtract the result at the lowest service time.
In both comparisons, changes in shared-cluster rate use percentage points.

The `scenarios` column counts matched scenarios and `n` counts valid
observations or changes. The 95% confidence intervals for each mean use
5,000 bootstrap samples of scenarios. Quartiles describe variation across
scenarios. Win counts use strict comparisons of mean completion time and
fleet travel. They repeat on each metric row for the same comparison.

## Reading the trade-off figures

Each point shows mean fleet travel on the horizontal axis and mean task
completion time on a logarithmic vertical axis. Whiskers show one sample
standard deviation in each direction across scenarios. Axis ranges vary
by service time.

Lines connect the tested $\lambda$ values in order. On each curve, a square
marks the lowest mean travel and a circle marks the lowest mean completion
time. In the nine-panel figure, solid lines show prediction off and dashed
lines show prediction on.
