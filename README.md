# MRTA

Discrete-time simulation of `m` robots on a 2D grid serving **high-level tasks**
`T_H` (known up front), whose completion may reveal clusters of **low-level tasks**
`T_L`. Robots replan online when tasks are revealed.

Objective (lower is better):

```
J = Σ_t w(t) + λ Σ_i e(π_i)
```

| Symbol | Definition in the code |
|---|---|
| `w(t)` | service time − release time (release = 0 for `T_H`, reveal time for `T_L`) |
| `e(π_i)` | grid moves made by robot `i`, plus its return to the depot at the end |
| unserved | known tasks not served by the horizon `T` count as waiting until `T` |

## Method (`mrta/sim.py`)

1. Plan initial tours over `T_H` from the depot.
2. For `t = 0 … T`:
   3. A robot standing on the first task of its tour services it. Completed `T_H` tasks reveal their hidden `T_L` cluster.
   3a. If tasks were revealed, update the tours over **all unserved tasks**, starting from the robots' **current** cells at time `t`.
   4. Every robot with a non-empty tour moves one cell along a shortest path.

Policies for step 3a:

- `replan`: solve again from scratch (cheapest insertion followed by relocate local search).
- `insert`: keep the current tours and cheapest-insert only the new tasks (baseline).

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
```

```python
from mrta import make_instance, run
inst = make_instance(width=20, height=20, depot=(10, 10), n_high=12,
                     reveal_prob=0.6, cluster_size=4, cluster_radius=3, seed=0)
res = run(inst, m=4, lam=0.5, T=1000, policy="replan", record=True)
print(res.objective, res.mean_wait, res.energy, res.served, res.known)
```

## Modelling assumptions

- 4-connected grid, unit moves, one move per time step, no service time.
- Robots are points (no inter-robot collisions).
- Robots with an empty tour wait where they are rather than returning to the depot.
- A robot only services tasks in its own tour, even if it passes over another task's cell.
- Replanning may reassign a robot's current target task.
- Hidden clusters are fixed when the instance is generated and are invisible to the planner until revealed.
