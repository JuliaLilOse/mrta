# Simulator model

[Back to the README](../README.md) · [Statistics](statistics.md) · [Experiments](experiments.md)

Robots leave a depot to visit known **high-level tasks** along a coastline.
Each visit may reveal nearby **low-level tasks**, prompting the robots to replan.
The study compares task completion time with total fleet travel.

Robots move one grid cell per time step. Low-level tasks may require a fixed service time; once service starts, it stays with that robot. High-level service is instantaneous. Robots share discoveries, and collisions are not modeled. A complete mission ends when all tasks are finished and every robot is home; the time horizon can stop it earlier.

A configuration specifies a planning algorithm, an idle policy, and whether predictive planning is enabled.

## Scenario

One seeded random stream places one sensor per coastal section, draws which
visits reveal clusters, and samples follow-up sites. Each sensor has a 60% chance
of revealing a cluster. The requested size is uniform from one to six and is
capped by the number of available cells. Each cluster samples eligible cells
uniformly without replacement.

Follow-ups can cross section boundaries. The default radius is six shortest-path
grid moves from the parent sensor, giving a diamond on the open grid. Map edges
and obstacles can limit the eligible area. The generator excludes the parent
sensor and depot from the cluster.

```python
from mrta import make_instance, run

instance = make_instance(seed=0)
result = run(instance, m=4, lam=0.5, algorithm="greedy")
```

Use `python -m scripts.collect --help` for experiment parameters and defaults.

## How it works

Robots choose tours $\Pi = \{\pi_1, \dots, \pi_m\}$ over the known tasks
$\mathcal{T} = T_H \cup T_L$ to minimise

$$J = (1 - \lambda) \sum_{t \in \mathcal{T}} w(t, \pi) + \lambda \sum_{i=1}^{m} e(\pi_i), \qquad 0 \le \lambda \le 1,$$

Here, $w$ is a task's completion time from mission start, and $e$ is a robot's travel, including its return to the depot. Waiting and service add no travel. $\lambda = 0$ prioritizes completion time; $\lambda = 1$ prioritizes travel.
Because completion times are summed across tasks, the transition often occurs near $\lambda = 1$.

Robots plan over known high-level tasks initially. The algorithm determines how routes are updated when new tasks appear. Tasks already in service stay assigned to their robot.

### Algorithms

| Algorithm | Initial sensor routes | On discovery |
| --- | --- | --- |
| Greedy (`greedy`) | Insert each sensor where it increases the route score least. | Insert the new tasks while keeping existing assignments and relative order. |
| Reassign (`greedy_reassign`) | Use the Greedy initial planner. | Rebuild the routes for all pending tasks using Greedy insertion, keeping tasks already in service fixed. |
| Local search (`greedy_ls`) | Start with Greedy, then move tasks within or between routes and reverse route sections when the changes lower the score. | Insert the new tasks, then run the same local improvements on the updated routes. |
| Offline Greedy (`offline_greedy`) | Use Greedy to fix each robot's sensor assignment and visit order. | The discovering robot uses ordinary Greedy to order the revealed tasks and serves them before resuming its sensor route. |
| Offline Local Search (`offline_ls`) | Use Local Search to fix each robot's sensor assignment and visit order. | Handle discoveries the same way as Offline Greedy. |

### Predictive planning

When prediction is enabled, the planner estimates hidden work from the same
eligible cells as the generator. It assumes a random cluster visit order. With
enough eligible cells for the full size range, expected hidden travel and service
per sensor visit are

$$0.6\,d_{\mathrm{first}} + 1.5\,d_{\mathrm{between}} + 2.1\,s,$$

where the first two terms use mean sensor-to-cell and cell-to-cell distances,
and $s$ is service time per follow-up. The score also accounts for expected
completion times and the onward leg. Online planners reuse prediction when
updating routes. Offline planners use it in the initial plan.

[Estimator](../mrta/prediction.py) · [Route scoring](../mrta/objective.py) ·
[Simulator](../mrta/sim.py)

### Idle policies

| Policy | Where robots with no assigned tasks go |
| --- | --- |
| Home (`home`) | Return to the depot. |
| Pseudo-depot (`pseudo_depot`) | Keep one idle robot at a waiting point on each side while that side has unvisited high-level tasks. Assign free points to the nearest idle robots; others return home. |
| Pseudo-depot, used only (`pseudo_depot_used`) | The same policy, but only robots previously assigned tasks can occupy waiting points. Unused robots stay home. |

Waiting points lie partway between the depot and the center of each side's high-level tasks, controlled by α. Policies use known task locations and pending work; they do not know which visits will reveal hidden tasks.
