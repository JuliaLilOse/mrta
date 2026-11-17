# Simulator model

[Back to the README](../README.md) · [Statistics](statistics.md) · [Experiments](experiments.md)

Robots leave a depot to visit known **high-level tasks** along a coastline.
Each visit may reveal nearby **low-level tasks**, prompting the robots to replan.
The study compares task completion time with total fleet travel.

Robots move one grid cell per time step. Low-level tasks may require a fixed
service time; once service starts, it stays with that robot. High-level service
is instantaneous. Robots share discoveries, and collisions are not modeled.
A complete mission ends when all tasks are finished and every robot is home;
the time horizon can stop it earlier.

A configuration specifies a planning algorithm, an idle policy, and whether
predictive planning is enabled.

### From Python

```python
from mrta import make_instance, run

inst = make_instance(seed=0)
res = run(inst, m=4, lam=0.5, algorithm="greedy")
print(res.objective, res.mean_wait, res.energy)

from mrta import PseudoDepot
res = run(inst, m=4, lam=0.5, algorithm="greedy", idle=PseudoDepot(alpha=0.25))
```

The default scenario is an 80 × 40 area with the depot in the middle of the
shore (bottom edge) and 10 high-level tasks spread along the coast. Each high-level task may hide
a cluster of 1–6 low-level tasks within 6 moves of it.

## Parameters

Defaults below are shown as collector / Python where they differ. Collection
flags can select multiple values; see the [workflow](experiments.md) for examples.

### Scenario (`make_instance`)

| Parameter | `collect` flag | Python | Default | What it does |
|---|---|---|---|---|
| High-level tasks | `--high` | `n_high` | 30 / 10 | The coast is split into this many equal sections, each with one high-level task near its middle. |
| Cluster probability | `--reveal-prob` | `reveal_prob` | 0.6 | Chance that a high-level task hides a cluster of low-level tasks, revealed when a robot visits it. |
| Max cluster size | `--max-cluster-size` | `max_cluster_size` | 6 | Each cluster has a random size from 1 to this (fewer if there aren't enough free cells nearby). |
| Cluster radius | `--cluster-radius` | `cluster_radius` | 6 | Low-level tasks lie within this many moves of their high-level task, inside its section of the coast. |
| Width | `--width` | `width` | 80 | Length of the coast in cells. |
| Height | `--height` | `height` | 40 | Distance inland in cells. |
| Seed | `--seeds N` (runs seeds 0 to N−1) | `seed` | 100 seeds / 0 | Which random layout to generate. |
| Obstacles | – | `obstacles` | none | Set of blocked cells; only cells reachable from the depot are used. |
| Depot | – | `depot` | middle of the shore | Where every robot starts and ends. |

### Mission (`run`)

| Parameter | `collect` flag | Python | Default | What it does |
|---|---|---|---|---|
| Robots | `--robots` | `m` | 4 8 / 4 | Fleet size. All robots start at the depot. |
| λ | `--lam` | `lam` | 0, 0.5, 0.8, 0.9, 0.95, 0.99 / 0.5 | Weight on tour length in J; 1 − λ weights summed task completion times. |
| Horizon | `--horizon` | `horizon` | 1000 | Time step at which the simulation stops. Tasks not served by then are left out of `tasks.csv`. |
| L service duration | `--service-time` | `service_time` | 0 | Integer time units per low-level task. Started service is non-preemptive; high-level task service remains zero. |
| Algorithm | `--algorithm` | `algorithm` | all / `greedy` | Task allocation method (see below). |
| Predictive planning | `--predictive` | `predictive=True` | off | Score candidate routes using expected hidden work at unvisited sensors. |
| Idle policy | `--idle` | `idle` | `home pseudo_depot` / `home` | Where a robot with no tasks goes (see below). |
| Pseudo-depot α | `--alpha` | `idle=PseudoDepot(alpha=...)` | 0.5 | How far the pseudo-depots sit from the depot: 0 at the depot, 1 in the middle of their side's high-level tasks. Both pseudo-depot policies. |

In the viewer (`scripts.gui`) you can also change high-level task count and low-level
service duration. Other scenario parameters keep their defaults.

## How it works

Robots choose tours $\Pi = \{\pi_1, \dots, \pi_m\}$ over the known tasks
$\mathcal{T} = T_H \cup T_L$ to minimise

$$J = (1 - \lambda) \sum_{t \in \mathcal{T}} w(t, \pi) + \lambda \sum_{i=1}^{m} e(\pi_i), \qquad 0 \le \lambda \le 1,$$

Here, $w$ is a task's completion time from mission start, and $e$ is a robot's
travel, including its return to the depot. Waiting and service add no travel.
$\lambda = 0$ prioritizes completion time; $\lambda = 1$ prioritizes travel.
Because completion times are summed across tasks, the transition often occurs
near $\lambda = 1$.

Robots plan over known high-level tasks initially. The algorithm determines how
routes are updated when new tasks appear. Tasks already in service stay
assigned to their robot.

### Algorithms

| Algorithm | Initial sensor routes | On discovery |
| --- | --- | --- |
| Greedy (`greedy`) | Insert each sensor where it increases the route score least. | Insert the new tasks while keeping existing assignments and relative order. |
| Reassign (`greedy_reassign`) | Use the Greedy initial planner. | Rebuild the routes for all pending tasks using Greedy insertion, keeping tasks already in service fixed. |
| Local search (`greedy_ls`) | Start with Greedy, then move tasks within or between routes and reverse route sections when the changes lower the score. | Insert the new tasks, then run the same local improvements on the updated routes. |
| Offline Greedy (`offline_greedy`) | Use Greedy to fix each robot's sensor assignment and visit order. | The discovering robot uses ordinary Greedy to order the revealed tasks and serves them before resuming its sensor route. |
| Offline Local Search (`offline_ls`) | Use Local Search to fix each robot's sensor assignment and visit order. | Handle discoveries the same way as Offline Greedy. |

### Predictive planning

The simulator estimates hidden work once per sensor, before planning the
initial routes, and reuses those estimates throughout the mission. It uses
eligible cells in the sensor's section within the cluster radius, excluding
the sensor and depot. It averages shortest-path distances from the sensor to
those cells ($d_{\mathrm{first}}$) and between distinct pairs of cells
($d_{\mathrm{between}}$), assuming a random cluster visit order.

In the current study, 60% of visits reveal a cluster. Each cluster averages
3.5 tasks, one first leg and 2.5 legs between tasks. Including visits without a
cluster, the expected hidden work per sensor visit is

$$0.6\,d_{\mathrm{first}} + 1.5\,d_{\mathrm{between}} + 2.1\,s,$$

where $s$ is the service time per hidden task. The score also accounts for
when each hidden task finishes and for the onward trip from either the sensor
or the last task in the cluster.

All five algorithms use prediction for the initial sensor routes. On discovery,
**Greedy** uses the estimates when inserting new tasks, **Reassign** when
rebuilding pending routes, and **Local Search** when inserting tasks and
improving routes. **Offline Greedy** and **Offline Local Search** use prediction
only at the start. The discoverer serves the actual cluster and resumes its
fixed sensor route. Reported completion and travel use the actual mission.

[Estimator](../mrta/prediction.py) · [Route scoring](../mrta/objective.py) ·
[Simulator](../mrta/sim.py)

### Idle policies

| Policy | Where robots with no assigned tasks go |
| --- | --- |
| Home (`home`) | Return to the depot. |
| Pseudo-depot (`pseudo_depot`) | Keep one idle robot at a waiting point on each side while that side has unvisited high-level tasks. Assign free points to the nearest idle robots; others return home. |
| Pseudo-depot, used only (`pseudo_depot_used`) | The same policy, but only robots previously assigned tasks can occupy waiting points. Unused robots stay home. |

Waiting points lie partway between the depot and the center of each side's
high-level tasks, controlled by α. Policies use known task locations and pending
work; they do not know which visits will reveal hidden tasks.

## Code reference

- `mrta/`: simulation, allocation algorithms and idle policies.
- `scripts/`: viewer, collection, results and optional analyses.
- `studies/`: study settings; `tests/`: automated checks.

To add an algorithm, subclass `Algorithm` in `mrta/algorithms/`, implement
`initial` and `update`, and register it in `ALGORITHMS`. Candidate routes are
scored with `self.objective`.

To add an idle policy, subclass `IdlePolicy` in `mrta/idle.py`, implement `goals`,
and register it in `IDLE_POLICIES`. See existing implementations for examples.
