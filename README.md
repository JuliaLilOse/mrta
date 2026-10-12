# MRTA

A discrete-time simulator for **multi-robot task allocation with tasks that
appear during the mission**. Robots leave a depot, visit high-level tasks
(`T_H`) known in advance, and replan whenever completing one reveals a cluster
of nearby low-level tasks (`T_L`).

Motivating use case: monitoring a long coastline. Sensors (`T_H`) are placed
along the coast, and a reading at a sensor can call for a closer look in that
sensor's area (`T_L`).

## Quick start

Requires Python 3.10+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

pytest -q                      # run the tests
python -m scripts.gui          # watch a mission in the interactive viewer
python -m scripts.sweep_lambda # compare wait vs energy across λ
```

Run all commands from the repository root.

## Running

### Interactive viewer

```bash
python -m scripts.gui
python -m scripts.gui --algorithm greedy   # fix the algorithm instead of choosing in the window
```

Opens a window with the grid, the robots and their tasks. Use the controls to
pick the algorithm, λ, the number of robots and the scenario (random seed);
changing a setting reruns the mission. **Play** / **Reset** and the time slider
replay it step by step. The panel shows tasks visited, total wait, distance and
J up to the current time.

### λ sweep

```bash
python -m scripts.sweep_lambda --seeds 10 --robots 4
```

Runs every algorithm for each λ in `0, 1, 3, 10, 30, 100` on `--seeds` random
scenarios, prints a summary table, and writes:

- `results/sweep.csv`: one row per run, with the scenario settings and the results (J, wait, energy, tasks served, replans, …)
- `results/tradeoff.png`: mean energy vs mean wait, one point per λ

| Option | Default | Meaning |
|---|---|---|
| `--seeds` | 10 | number of random scenarios |
| `--robots` | 4 | number of robots `m` |
| `--width`, `--height` | 80, 40 | grid size (width = length of the coast) |
| `--high` | 10 | number of sensors (high-level tasks) |
| `--reveal-prob` | 0.6 | chance a sensor hides a cluster |
| `--max-cluster-size` | 6 | largest cluster; each cluster's size is random from 1 to this |
| `--cluster-radius` | 6 | max moves from a sensor to its low-level tasks |
| `--horizon` | 1000 | time at which the simulation stops |
| `--algorithm` | all | algorithm(s) to run |
| `--out` | `results` | output folder |

### From Python

```python
from mrta import make_instance, run

inst = make_instance(seed=0)          # the default coastline scenario
res = run(inst, m=4, lam=1, algorithm="greedy")
print(res.objective, res.mean_wait, res.energy, res.served, res.known)
```

`make_instance` builds a random coastline scenario: an 80 × 40 area whose
bottom edge is the shore, with the depot in the middle of the shore. The coast
is split into `n_high` equal sections (default 10), each with one sensor near
its middle. A sensor hides a cluster (`reveal_prob`, default 0.6) of low-level
tasks in its own section, within `cluster_radius` moves of it (default 6). Each
cluster's size is random, from 1 to `max_cluster_size` (default 6). `run` simulates one mission and returns a `Result`.
It never modifies the instance, so one instance can be reused across runs.

## Problem

$m$ robots start from a depot $D$ on a 2D grid $G = \{1, \dots, X\} \times \{1, \dots, Y\}$.
Each task $t$ is a cell that one robot must visit. The task set starts as the
high-level tasks $T_H$, known before deployment. Completing a task in $T_H$ may
reveal a cluster of low-level tasks $T_L$, so $\mathcal{T} = T_H \cup T_L$ grows
during the mission.

Given tours $\Pi = \{\pi_1, \dots, \pi_m\}$, with $w(t, \pi)$ the wait time of task
$t$ and $e(\pi_i)$ the energy of tour $\pi_i$, we solve

$$\min_{\Pi} \sum_{t \in \mathcal{T}} w(t, \pi) + \lambda \sum_{i=1}^{m} e(\pi_i), \qquad \lambda \ge 0.$$

In the code the objective is `J` (lower is better):

- $w(t, \pi)$ is the time at which $t$ is served, counted from time 0.
- $e(\pi_i)$ is robot $i$'s grid moves, including the return to the depot.
- Tasks still unserved at the horizon wait until the horizon.

Compare J only between runs with the same λ.

## Method

1. Get $T_H$  
   a. compute initial tours over $T_H$: $\pi_1, \dots, \pi_m$
2. for step = 0 to step = 1000
3. $T_L, T_H \leftarrow$ check if $T_H$ locations were reached  
   a. If $T_L \neq \emptyset$: assign $T_L \cup T_H$ and update tours $\pi_1, \dots, \pi_m$
4. Move all robots along $\pi_1, \dots, \pi_m$

At steps 1.a and 3.a we solve a multi-vehicle traveling repairman problem
(MVTRP) over $T_L \cup T_H$: because the objective sums wait times, the order of
tasks within a tour matters, not just which tasks a tour contains.

Available algorithms for steps 1.a and 3.a:

- `greedy`: repeatedly place the (task, robot, position) that raises J the least;
  once placed, a task is never moved. On a reveal, keep the tours and insert only
  the new tasks.

## Project structure

```
mrta/
  problem.py         grid, distances, Task, Instance, make_instance
  objective.py       scores tours under J (does not build them)
  algorithms/
    base.py          Algorithm: the interface for steps 1.a and 3.a
    greedy.py        greedy cheapest insertion
    __init__.py      ALGORITHMS: the algorithms available by name
  sim.py             the method loop (steps 2–4) and Result
scripts/
  gui.py             interactive viewer
  sweep_lambda.py    λ sweep → CSV + plot
tests/
  test_mrta.py
```

## Adding an algorithm

Each algorithm is a subclass of `Algorithm` in its own file, and must implement
both steps:

```python
# mrta/algorithms/my_algo.py
from .base import Algorithm

class MyAlgo(Algorithm):
    name = "my_algo"

    def initial(self, starts, step, tasks):                     # step 1.a
        ...                                                     # return one tour per robot
    def update(self, starts, step, tours, pending, revealed):   # step 3.a
        ...                                                     # tours covering all of pending
```

Then add it to `ALGORITHMS` in `mrta/algorithms/__init__.py`:

```python
from .my_algo import MyAlgo
ALGORITHMS = {Greedy.name: Greedy, MyAlgo.name: MyAlgo}
```

It is then available as `run(..., algorithm="my_algo")`, in the viewer and in
the sweep. Inside an algorithm, `self.objective` scores candidate tours
(`tour_cost`, `total_cost`, `insertion_delta`). The simulator raises an error if
the returned tours do not cover every pending task exactly once.

## Modelling assumptions

- 4-connected grid with obstacles; one move per unit of time; no service time.
- Robots are points (no collisions).
- A robot only serves tasks in its own tour, even if it passes over another task's cell.
- A robot with an empty tour heads back to the depot. The mission ends when every
  known task is served and every robot is back, or at the horizon.
- Replanning may reassign a robot's current target task.
- Clusters are fixed when the instance is generated and hidden from the algorithm until revealed.
