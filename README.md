# MRTA

Discrete-time simulation of `m` robots on a 2D grid serving **high-level tasks**
`T_H` (known up front), whose completion may reveal clusters of **low-level tasks**
`T_L`. Robots replan online when tasks are revealed.

**Use case: environmental monitoring.** Robots leave a hub (the depot, on the
edge of the area), visit points of interest / sensors (`T_H`), and return to
the hub. Inspired by adaptive monitoring, a measurement at a point of interest
may call for denser sampling around it, which reveals nearby `T_L` tasks. The
task list therefore starts as `T = T_H` at `t = 0` and grows dynamically:
`T(t) = T_H ∪ {T_L tasks revealed by time t}`.

Objective (lower is better):

```
J = Σ_t w(t) + λ Σ_i e(π_i)
```

| Symbol | Definition in the code |
|---|---|
| `w(t)` | service time − release time (release = 0 for `T_H`, reveal time for `T_L`) |
| `e(π_i)` | grid moves made by robot `i`, including its return to the depot |
| `λ` | cost of one cell of travel, in time steps of waiting; any value ≥ 0 (0 = only waiting matters) |
| unserved | known tasks not served by the horizon `T` count as waiting until `T` |

Waiting dominates for small λ: one cell of detour delays every later task in a
tour, so it costs about (tasks left in the tour) steps of waiting but only one
cell of travel. The wait/distance trade-off therefore spans roughly λ = 1 … 30,
and the sweep uses λ = 0, 1, 3, 10, 30, 100. Compare J only between runs with the
same λ; J always grows with λ.

## Method (`mrta/sim.py`)

1. Plan initial tours over `T_H` from the depot.
2. For `t = 0 … T`:
   3. A robot standing on the first task of its tour services it. Completed `T_H` tasks reveal their hidden `T_L` cluster.
   3a. If tasks were revealed, update the tours over **all unserved tasks**, starting from the robots' **current** cells at time `t`.
   4. Every robot moves one cell along a shortest path towards the first task of its tour, or back to the depot if its tour is empty.
3. The mission ends when every known task is served and every robot is back at the depot (or at the horizon `T`).

Algorithms for steps 1a and 3a:

- `greedy`: repeatedly place the (task, robot, position) that raises `J` the least, anywhere in a tour, never moving a task once placed; on a reveal, keep the tours and insert only the new tasks.

### Adding an algorithm (`mrta/algorithms.py`)

Steps 1a and 3a are delegated to an `Algorithm`. Subclass it and register a name;
the name then works as `run(..., algorithm="my_algo")` and appears in the sweep and GUI.
You can also pass an unregistered class directly: `run(..., algorithm=MyAlgo)`.

```python
from mrta import Algorithm, register

@register("my_algo")
class MyAlgo(Algorithm):
    def initial(self, starts, t0, tasks):                    # step 1a (default: planner.plan)
        ...
    def update(self, starts, t, tours, pending, revealed):   # step 3a, T_L just revealed
        ...                                                  # return one tour per robot
```

`self.planner` exposes the objective (`tour_cost`, `total_cost`) and the
existing heuristics (`insert_all`, `relocate`, `best_insertion`). The simulator
checks that the returned tours cover every pending task exactly once.
Register algorithms before importing `scripts.sweep_lambda` or `scripts.gui`
(e.g. add them to `mrta/algorithms.py`) so they show up there.

## Planner (`mrta/planner.py`)

Minimising the sum of arrival times makes this a multi-vehicle *traveling
repairman* (minimum-latency) problem, not a distance-minimising mTSP. Order
within a tour matters, so the planner evaluates the full objective:

- **Cheapest insertion** with O(1) incremental insertion cost (a detour delays every later task in the tour).
- **Relocate** local search: move single tasks within or between tours while `J` decreases.

Tests check the planner stays within 10% of brute-force optimal on tiny instances.

## Usage

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -q
python -m scripts.sweep_lambda --seeds 10 --robots 4   # → results/sweep.csv, results/tradeoff.png
python -m scripts.gui                                  # interactive viewer
python -m scripts.gui --algorithm greedy               # viewer with a fixed algorithm
python -m scripts.sweep_lambda --algorithm greedy         # sweep only these algorithms
```

```python
from mrta import make_instance, run
inst = make_instance(width=20, height=20, depot=(10, 10), n_high=12,
                     reveal_prob=0.6, cluster_size=4, cluster_radius=3, seed=0)
res = run(inst, m=4, lam=1, T=1000, algorithm="greedy", record=True)
print(res.objective, res.mean_wait, res.energy, res.served, res.known)
```

## Modelling assumptions

- 4-connected grid, unit moves, one move per time step, no service time.
- Robots are points (no inter-robot collisions).
- Robots with an empty tour wait where they are rather than returning to the depot.
- A robot only services tasks in its own tour, even if it passes over another task's cell.
- Replanning may reassign a robot's current target task.
- Hidden clusters are fixed when the instance is generated and are invisible to the planner until revealed.
