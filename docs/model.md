# Simulator model

[Back to the README](../README.md) · [Statistics](statistics.md) · [Experiments](experiments.md)

Configuration display names use **algorithm + idle policy**, for example
**Reassign + pseudo-depot (used only)**. The algorithm names are **Greedy**,
**Reassign**, and **Local search**. Idle policies are **home**, **pseudo-depot**,
and **pseudo-depot (used only)**. Saved IDs such as `greedy_reassign` and
`pseudo_depot_used` remain unchanged. The current figures and viewer share
their display names through `scripts/data/study_config.py`.

A simulator for multi-robot task allocation where tasks appear during the
mission. Robots leave a depot to visit high-level tasks along a coastline (high-level
tasks, `T_H`); completing a high-level task can reveal a cluster of nearby low-level tasks
(`T_L`), and the robots replan.

The simulator studies how task allocation and idle-robot positioning trade off
task completion time against tour length. Robots move on a four-connected grid at
one cell per time step. High-level task locations are known initially, but their hidden
tasks become available only when a robot visits the high-level task. Low-level tasks can
require a fixed service duration: a robot stays at the task until service ends,
and a task already in service cannot be reassigned. High-level service is zero.
All robots share discovered information; robot collisions are not modeled.

Three allocation algorithms (Greedy, Reassign and Local search) can each be
combined with three idle policies (home, pseudo-depot and pseudo-depot used
only), giving nine configurations. Algorithms plan over currently known tasks
using a weighted objective for summed task completion times and total tour length.
They update plans when new tasks are revealed. Idle policies decide where
robots with no assigned tasks wait or return. A completed mission ends after
all tasks are served and all robots return to the depot; a time horizon can
stop a mission earlier. The simulator counts grid moves as tour length rather than modeling battery consumption.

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

Each parameter can be set as a `scripts.collect` flag or as an argument in
Python. In `collect`, `--high`, `--robots`, `--lam`, `--algorithm`, `--idle`, `--alpha` and
`--service-time` accept multiple values. The collector evaluates the applicable
combinations on the same scenarios. Use `--configurations` to select exact
algorithm/idle-policy pairs, and separate output folders for separate studies.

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

On average a scenario has `n_high × reveal_prob × (1 + max_cluster_size) / 2`
low-level tasks: about 21 with the Python default of 10 high-level tasks, or about 63 with the
batch default of 30 high-level tasks, before reductions caused by limited nearby cells.

### Mission (`run`)

| Parameter | `collect` flag | Python | Default | What it does |
|---|---|---|---|---|
| Robots | `--robots` | `m` | 4 8 / 4 | Fleet size. All robots start at the depot. |
| λ | `--lam` | `lam` | 0, 0.5, 0.8, 0.9, 0.95, 0.99 / 0.5 | Weight on tour length in J; 1 − λ weights summed task completion times. |
| Horizon | `--horizon` | `horizon` | 1000 | Time step at which the simulation stops. Tasks not served by then are left out of `tasks.csv`. |
| L service duration | `--service-time` | `service_time` | 0 | Integer time units per low-level task. Started service is non-preemptive; high-level task service remains zero. |
| Algorithm | `--algorithm` | `algorithm` | all / `greedy` | Planner for steps 1a and 3a (see below). |
| Idle policy | `--idle` | `idle` | `home pseudo_depot` / `home` | Where a robot with no tasks goes (see below). |
| Pseudo-depot α | `--alpha` | `idle=PseudoDepot(alpha=...)` | 0.5 | How far the pseudo-depots sit from the depot: 0 at the depot, 1 in the middle of their side's high-level tasks. Both pseudo-depot policies. |

In the viewer (`scripts.gui`) you can also change high-level task count and low-level
service duration. Other scenario parameters keep their defaults.

## How it works

Robots choose tours $\Pi = \{\pi_1, \dots, \pi_m\}$ over the known tasks
$\mathcal{T} = T_H \cup T_L$ to minimise

$$J = (1 - \lambda) \sum_{t \in \mathcal{T}} w(t, \pi) + \lambda \sum_{i=1}^{m} e(\pi_i), \qquad 0 \le \lambda \le 1,$$

where $w(t, \pi)$ is the time at which task $t$ finishes service (counted from the start
of the mission) and $e(\pi_i)$ is robot $i$'s moves, including the return to the
depot. $\lambda = 0$ weights completion times only and $\lambda = 1$ weights tour length only. Because
completion time is summed over every task, the trade-off happens close to $\lambda = 1$.

An algorithm plans tours over $T_H$ at the start (step 1a). Robots then move one
cell per time step; when a high-level task reveals a cluster, the algorithm updates the
tours over all unserved tasks (step 3a). Each planning step is a multi-vehicle
traveling repairman problem (MVTRP). The full method is in `mrta/sim.py`.

Algorithms:

- `greedy`: repeatedly insert the task, robot and position that raises J the
  least. On a reveal, keep the tours and insert only the new tasks.
- `greedy_reassign`: the same insertion, but on a reveal drop the tours and
  reassign every unserved task from scratch. Comparing it with `greedy` shows
  what never moving a placed task costs.
- `greedy_ls`: improve Greedy's plan with task relocations within/between routes
  and route reversals, accepting only changes that lower J.

Idle policies decide where a robot with an empty tour goes (step 4). They are
chosen separately from the algorithm, so any policy works with any algorithm:

- `home`: head straight back to the depot.
- `pseudo_depot`: one pseudo-depot on each side of the depot, partway (α) between
  the depot and the middle of that side's high-level tasks. One idle robot waits at each
  point while its side still has an unvisited high-level task, so a helper is nearby when
  a cluster is revealed; free points go to the nearest idle robots, including
  robots that have not been used yet, and the other idle robots go home.
- `pseudo_depot_used`: as `pseudo_depot`, but only robots that have already had
  tasks may wait at a point; robots the algorithm never used stay home.

A policy only uses what the robots know: the high-level task positions and which tasks
are still pending, never which high-level tasks hide a cluster.

## Project structure

```
mrta/                           simulator model and allocation algorithms
scripts/
  gui.py                        open the simulator viewer
  collect.py                    collect experiment data
  results.py                    prepare saved data and generate results
  figures/plot.py               figures and supporting tables
  data/prepare.py               one validation/preparation workflow, with recovery
  data/                         shared metrics, settings and background viewer jobs
  analysis/research_summary.py  optional tables from prepared records
  analysis/depot_usage.py       optional service-time repositioning experiments
results/
  final/                        ordered current figures (PNG and SVG)
  prepared/                     validated run, task and robot tables
  archive/                      preserved older plots
  ...                           preserved study data, metadata and checkpoints
tests/                          simulator, viewer and analysis checks
studies/                        study JSON settings (current.json is the default)
docs/                           model, statistics and experiment reference
```

Run the three top-level commands with `python -m scripts.gui`,
`python -m scripts.collect`, and `python -m scripts.results`. Supporting modules
can still be invoked directly through their package paths when needed; see
[workflow](experiments.md).

## Adding an algorithm

Create `mrta/algorithms/my_algo.py` with a subclass of `Algorithm` that
implements both steps:

```python
from .base import Algorithm

class MyAlgo(Algorithm):
    name = "my_algo"

    def initial(self, positions, step, tasks):                     # step 1a
        ...                                                        # return one tour per robot
    def update(self, positions, step, tours, pending, revealed):   # step 3a
        ...                                                        # tours covering all of pending
```

Then add it to `ALGORITHMS` in `mrta/algorithms/__init__.py`. Inside an
algorithm, `self.objective` scores candidate tours.

## Adding an idle policy

Add a subclass of `IdlePolicy` to `mrta/idle.py` and add it to
`IDLE_POLICIES`:

```python
class MyPolicy(IdlePolicy):
    name = "my_policy"

    def start(self, instance):                       # once per mission (optional)
        super().start(instance)                      # sets self.grid and self.depot
    def goals(self, positions, tours, pending):      # every time step
        ...                                          # {robot index: cell} for each robot with an empty tour
```

## Assumptions

- 4-connected grid, one move per time step, no collisions.
- Service duration defaults to zero. With positive `service_time`, a robot stays
  at an L task until its fixed service duration elapses. Every planner includes
  service in predicted completion times; tasks in progress remain at their
  robot's route head, and only their remaining duration is charged at replans.
- A robot only serves tasks in its own tour; an idle robot goes where the idle
  policy sends it (the depot by default). Waiting and service cost no movement tour length.
- The mission ends when all known tasks are served and robots are home, or at the horizon.
