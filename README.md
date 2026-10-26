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
python -m scripts.collect      # run the experiments, write results/*.csv
python -m scripts.plot         # summary table and plots from results/
```

## Running

### Interactive Viewer

```bash
python -m scripts.gui
```

Shows the map with each robot's path travelled so far (solid, kept for the
whole mission) and planned tour (dashed); on the right, the remaining tours,
each robot's final tour over the whole mission (the set of tasks it served and
tour length) and the mission stats; and the settings (algorithm, λ, robots, scenario)
below. Keys: space = play/pause, ← / → = step, Home = reset.

Tasks are named by sensor: the high-level tasks are 1, 2, 3, … from the left of
the coast, the low-level tasks that sensor 1 reveals are 1a, 1b, …, and the
depot is D.

### Experiments

```bash
python -m scripts.collect
python -m scripts.plot
```

`collect` runs each algorithm for λ in `0, 0.25, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99`,
30 sensors and 4 and 8 robots, on 100 random scenarios (every
combination on the same seeds). It writes three CSVs to `results/`, linked by a
`run` id:

- `runs.csv`: one row per run (scenario, algorithm, λ, J, mean wait, energy)
- `robots.csv`: one row per robot per run (tour length)
- `tasks.csv`: one row per served task per run (level H/L, wait)

It also writes `meta.json` with the command, date, git commit, files with
uncommitted changes and every option, so each results folder can be traced back
to the code and settings that made it.

`plot` prints the mean J, wait and energy per scenario, algorithm and λ, and
writes three figures comparing the algorithms, each covering every robot count.
Each panel is titled with its robot count, and a small legend sits in one
line above the panel titles. Each algorithm keeps one color and a plain name:
`greedy`, the reference, is gray, "Greedy, keep tours"; `greedy_reassign` is
blue, "Greedy, reassign all". The high-level task count and the mean number of low-level
tasks the instances hide are left for the caption; `plot` prints them.

- `tradeoff.png`: mean wait vs fleet energy as λ varies; one panel per robot
  count, one line per algorithm. Each λ is written on the right of its point on
  the `greedy_reassign` curve, and a thin gray line joins the algorithms' points
  for the same λ, so you can follow each λ back to `greedy`
- `wait.png`: box plots of task wait per λ, all tasks together; one panel per
  robot count, with the algorithms side by side
- `tour_lengths.png`: mean tour length per λ, one stacked segment per robot
  ranked busiest first within each run (busiest at the bottom, segments
  separated by dark lines; a robot averaging under 1.5% of the panel's
  tallest bar is merged into the robot below it, so it doesn't show as a stray
  line), so each bar's height is the fleet energy; one panel per robot count,
  with the algorithms side by side

The box and bar charts show λ = 0, 0.5, 0.8, 0.9 and 0.99 only, to stay
readable; the tradeoff curves use every λ.

If several high-level task counts were collected, each gets its own set, e.g.
`tradeoff_30.png`. To run a smaller set, give fewer values, e.g.
`python -m scripts.collect --robots 4 --algorithm greedy`. See `--help` on either script
for all options.

### From Python

```python
from mrta import make_instance, run

inst = make_instance(seed=0)
res = run(inst, m=4, lam=0.5, algorithm="greedy")
print(res.objective, res.mean_wait, res.energy)
```

The default scenario is an 80 × 40 area with the depot in the middle of the
shore (bottom edge) and 10 sensors spread along the coast. Each sensor may hide
a cluster of 1–6 low-level tasks within 6 moves of it.

## Parameters

Each parameter can be set as a `scripts.collect` flag or as an argument in
Python. In `collect`, `--high`, `--robots`, `--lam` and `--algorithm` take
several values and every combination is run; the rest take one value, so to
compare those, run `collect` once per value with a different `--out` folder.

### Scenario (`make_instance`)

| Parameter | `collect` flag | Python | Default | What it does |
|---|---|---|---|---|
| Sensors (high-level tasks) | `--high` | `n_high` | 30 / 10 | The coast is split into this many equal sections, each with one sensor near its middle. |
| Cluster probability | `--reveal-prob` | `reveal_prob` | 0.6 | Chance that a sensor hides a cluster of low-level tasks, revealed when a robot visits it. |
| Max cluster size | `--max-cluster-size` | `max_cluster_size` | 6 | Each cluster has a random size from 1 to this (fewer if there aren't enough free cells nearby). |
| Cluster radius | `--cluster-radius` | `cluster_radius` | 6 | Low-level tasks lie within this many moves of their sensor, inside its section of the coast. |
| Width | `--width` | `width` | 80 | Length of the coast in cells. |
| Height | `--height` | `height` | 40 | Distance inland in cells. |
| Seed | `--seeds N` (runs seeds 0 to N−1) | `seed` | 100 seeds / 0 | Which random layout to generate. |
| Obstacles | – | `obstacles` | none | Set of blocked cells; only cells reachable from the depot are used. |
| Depot | – | `depot` | middle of the shore | Where every robot starts and ends. |

On average a scenario has `n_high × reveal_prob × (1 + max_cluster_size) / 2`
low-level tasks: about 21 with the defaults, so about 31 tasks in all.

### Mission (`run`)

| Parameter | `collect` flag | Python | Default | What it does |
|---|---|---|---|---|
| Robots | `--robots` | `m` | 4 8 / 4 | Fleet size. All robots start at the depot. |
| λ | `--lam` | `lam` | all nine values / 0.5 | Weight on energy in J; 1 − λ is the weight on waiting. |
| Horizon | `--horizon` | `horizon` | 1000 | Time step at which the simulation stops. Tasks not served by then are left out of `tasks.csv`. |
| Algorithm | `--algorithm` | `algorithm` | all / `greedy` | Planner for steps 1a and 3a (see below). |

In the viewer (`scripts.gui`) you can change the algorithm, λ, robots (1–8) and
scenario (seed). The other parameters stay at their defaults.

## How it works

Robots choose tours $\Pi = \{\pi_1, \dots, \pi_m\}$ over the known tasks
$\mathcal{T} = T_H \cup T_L$ to minimise

$$J = (1 - \lambda) \sum_{t \in \mathcal{T}} w(t, \pi) + \lambda \sum_{i=1}^{m} e(\pi_i), \qquad 0 \le \lambda \le 1,$$

where $w(t, \pi)$ is the time at which task $t$ is served (counted from the start
of the mission) and $e(\pi_i)$ is robot $i$'s moves, including the return to the
depot. $\lambda = 0$ minimises waiting only and $\lambda = 1$ energy only. Because
waiting sums over every task, the trade-off happens close to $\lambda = 1$.

An algorithm plans tours over $T_H$ at the start (step 1a). Robots then move one
cell per time step; when a sensor reveals a cluster, the algorithm updates the
tours over all unserved tasks (step 3a). Each planning step is a multi-vehicle
traveling repairman problem (MVTRP). The full method is in `mrta/sim.py`.

Algorithms:

- `greedy`: repeatedly insert the task, robot and position that raises J the
  least. On a reveal, keep the tours and insert only the new tasks.
- `greedy_reassign`: the same insertion, but on a reveal drop the tours and
  reassign every unserved task from scratch. Comparing it with `greedy` shows
  what never moving a placed task costs.

## Project structure

```
mrta/
  problem.py         grid, tasks, instances (make_instance)
  objective.py       scores tours under J
  algorithms/        steps 1a and 3a: base.py (interface), greedy.py, greedy_reassign.py
  sim.py             the method loop and Result
scripts/
  gui.py             viewer
  collect.py         runs the experiments, writes the CSVs
  plot.py            summary table and plots from those CSVs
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

    def initial(self, positions, step, tasks):                     # step 1a
        ...                                                        # return one tour per robot
    def update(self, positions, step, tours, pending, revealed):   # step 3a
        ...                                                        # tours covering all of pending
```

Then add it to `ALGORITHMS` in `mrta/algorithms/__init__.py`. Inside an
algorithm, `self.objective` scores candidate tours.

## Assumptions

- 4-connected grid, one move per time step, no service time, no collisions.
- A robot only serves tasks in its own tour; an idle robot returns to the depot.
- The mission ends when all known tasks are served and robots are home, or at the horizon.
