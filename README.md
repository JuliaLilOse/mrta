# MRTA

A simulator for multi-robot task allocation where tasks appear during the
mission. Robots leave a depot to visit sensors along a coastline (high-level
tasks, `T_H`); a sensor reading can reveal a cluster of nearby low-level tasks
(`T_L`), and the robots replan.

## Quick start

Requires Python 3.10+. Run commands from the repository root.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

pytest -q                      # run the tests
python -m scripts.gui          # interactive viewer
python -m scripts.sweep_lambda # wait vs energy across λ
```

## Running

### Interactive Viewer

```bash
python -m scripts.gui
```

Shows the map with each robot's planned tour (dashed), the remaining tours and
mission stats on the right, and the settings (algorithm, λ, robots, scenario)
below. Keys: space = play/pause, ← / → = step, Home = reset.

### λ sweep

```bash
python -m scripts.sweep_lambda --seeds 10 --robots 4
```

Runs each algorithm for λ in `0, 1, 3, 10, 30, 100` on random scenarios and
writes `results/sweep.csv` (one row per run) and `results/tradeoff.png` (energy
vs wait). See `--help` for all options.

### From Python

```python
from mrta import make_instance, run

inst = make_instance(seed=0)
res = run(inst, m=4, lam=1, algorithm="greedy")
print(res.objective, res.mean_wait, res.energy)
```

The default scenario is an 80 × 40 area with the depot in the middle of the
shore (bottom edge) and 10 sensors spread along the coast. Each sensor may hide
a cluster of 1–6 low-level tasks within 6 moves of it.

## How it works

Robots choose tours $\Pi = \{\pi_1, \dots, \pi_m\}$ over the known tasks
$\mathcal{T} = T_H \cup T_L$ to minimise

$$J = \sum_{t \in \mathcal{T}} w(t, \pi) + \lambda \sum_{i=1}^{m} e(\pi_i), \qquad \lambda \ge 0,$$

where $w(t, \pi)$ is the time at which task $t$ is served (counted from the start
of the mission) and $e(\pi_i)$ is robot $i$'s moves, including the return to the
depot.

An algorithm plans tours over $T_H$ at the start (step 1a). Robots then move one
cell per time step; when a sensor reveals a cluster, the algorithm updates the
tours over all unserved tasks (step 3a). Each planning step is a multi-vehicle
traveling repairman problem (MVTRP). The full method is in `mrta/sim.py`.

Algorithms:

- `greedy`: repeatedly insert the task, robot and position that raises J the
  least. On a reveal, keep the tours and insert only the new tasks.

## Project structure

```
mrta/
  problem.py         grid, tasks, instances (make_instance)
  objective.py       scores tours under J
  algorithms/        steps 1a and 3a: base.py (interface), greedy.py
  sim.py             the method loop and Result
scripts/
  gui.py             viewer
  sweep_lambda.py    λ sweep
tests/
  test_mrta.py
```

## Adding an algorithm

Create `mrta/algorithms/my_algo.py` with a subclass of `Algorithm` that
implements both steps:

```python
from .base import Algorithm

class MyAlgo(Algorithm):
    name = "my_algo"

    def initial(self, starts, step, tasks):                     # step 1a
        ...                                                     # return one tour per robot
    def update(self, starts, step, tours, pending, revealed):   # step 3a
        ...                                                     # tours covering all of pending
```

Then add it to `ALGORITHMS` in `mrta/algorithms/__init__.py`. Inside an
algorithm, `self.objective` scores candidate tours.

## Assumptions

- 4-connected grid, one move per time step, no service time, no collisions.
- A robot only serves tasks in its own tour; an idle robot returns to the depot.
- The mission ends when all known tasks are served and robots are home, or at the horizon.
