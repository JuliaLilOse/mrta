# MRTA

A simulator for multi-robot task allocation where tasks appear during the
mission. Robots leave a depot to visit sensors along a coastline (high-level
tasks, `T_H`); a sensor reading can reveal a cluster of nearby low-level tasks
(`T_L`), and the robots replan.

## Quick start

Requires **Python 3.10+**. Run commands from the repository root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m scripts.gui
```

On Windows, use `py -3 -m venv .venv` and activate with
`.venv\Scripts\Activate.ps1` in PowerShell.

The viewer prepares a mission and pauses at time zero. Press **▶** to watch the
robots work, or **⏭** to see the final allocation. Change a setting to recalculate.

| Goal | Where to start |
| --- | --- |
| Explore a mission | [Interactive viewer](#interactive-viewer) |
| Collect data and create figures | [Experiments](#experiments) |
| Use the simulator in your code | [From Python](#from-python) |
| Understand the model | [How it works](#how-it-works) and [assumptions](#assumptions) |
| Extend the simulator | [Adding an algorithm](#adding-an-algorithm) or [idle policy](#adding-an-idle-policy) |
| Study service duration | [Service-time experiment](#service-time-experiment) |

For a small first comparison (four runs), use a separate output folder:

```bash
python -m scripts.collect --seeds 1 --high 5 --robots 4 --algorithm greedy greedy_reassign --idle home --lam 0 0.5 --jobs 1 --out results/quickstart
python -m scripts.plot --results results/quickstart
python -m pytest -q
```

The full `python -m scripts.collect` command runs **10,800 missions** by default;
start with the small example before launching a full study. Collection writes
into the chosen folder and replaces its CSV files, so use a new `--out` folder
for results you want to keep. A single seed checks the workflow; use more seeds
for research comparisons.

### Setup troubleshooting

- **`No module named tkinter`**: the desktop viewer needs a Python installation
  with Tk support. Check it with `python -m tkinter`; it should open a small
  window. On Linux, install your distribution's Python Tk package (often
  `python3-tk`). On macOS, use a Python distribution that includes Tk support.
- **No display available**: the viewer needs a graphical desktop. Collection,
  plotting, and the Python API can run without one.
- **`No module named mrta`**: run the commands from the repository root, with
  the virtual environment activated. Use `python -m scripts.gui` rather than
  opening `scripts/gui.py` directly.

## Running

### Interactive Viewer

```bash
python -m scripts.gui
```

Settings share one compact row: Scenario, Algorithm, Idle policy, λ, Robots,
Sensors, and Service time. Table values are centered. Objective J (with its small
formula beneath it) and Clusters shared appear in native bordered boxes.
Status messages use a fixed place in the playback bar so recalculating does not
push the map down or change its size.

The viewer defaults to 30 sensors, matching the service-time experiments.
Viewer limits are 1–40 sensors and 0–40 service time units. Numeric inputs snap
to both bounds. Invalid text or fractional inputs show a red message naming the
setting and its allowed range. These UI limits
do not change batch experiments. Scenario seeds in the viewer similarly snap
to the range 0–999. On
launch it automatically prepares a mission in the background. The initial sensor,
depot and robot layout appears as soon as it is generated, before planning
finishes; hidden low-level tasks remain hidden. Once ready, it stays paused at
time zero until you press **▶**. Change algorithm, idle policy, λ, robot count,
scenario seed, sensor count, or low-level service duration to automatically
recalculate after a short 300 ms debounce. Numeric arrows step by 5 and apply
immediately; typed numeric values apply only on Enter. Uncommitted text does not
affect calculations, even when another dropdown changes. The mission is recalculated from the
beginning with the new settings, then displayed at the previous timestamp. It
resumes automatically only if playback was running before the change; otherwise
it stays paused. If the new mission ends earlier, its final frame is shown without
restarting. This is a recalculated replay, not a live intervention preserving the
old mission's history.

**▶ / ⏸** controls playback, **⏮** returns to time zero, and **⏭**
shows the finished allocation. The timeline stays compact, with the mission time beside it. Routine ready/applying
messages are omitted, with a brief indicator during calculation. Repeated edits
during the delay replace the pending update while retaining the original timestamp
and playback state; invalid numeric text is checked when Enter is pressed. One
background calculation runs at a time, with simulation settings disabled during
computation. The previous map stays visible until the new result is ready. Failed
calculations preserve it.
High-level service stays zero. The horizon is 10,000; incomplete runs are
explicitly marked in the results panel. Closing the window cancels UI timers
without waiting for background computation; workers never access Tk widgets.

Discovery circles and routes stay enabled, and task labels stay off: the faint fill color and R label identify the
robot that visited the parent sensor. Each circle includes the sensor and all its
revealed low-level tasks, including clusters containing just one low-level task. Completed tasks keep the completing robot's
color; unserved tasks are gray. Circles only appear after discovery, and hover
shows task identity, discovery, and completion details available at the playback
time. Overlapping circles are geometric enclosures, not reassignment of cluster
membership. Hover details stay inside the map edges; playback retains only one
scheduled timer. The legend
is grouped into depot/pseudo-depot, sensor/task symbols, discovery/completion
colors, planned/travelled routes, and robot colors. The pseudo-depot key appears
only for pseudo-depot policies.

Comparison is a collapsible **Compare** section beneath the overview, closed
by default. Expanding it captures the current complete mission as the reference.
Collapsing it preserves that reference; later setting changes update only the
current results. **Use current run as reference** replaces the reference. There
are no results tabs, and opening or closing comparison never reruns a mission.

The **Mission results** panel shows the entire selected mission, independently
of playback position. Performance includes total energy with mean/max per robot,
and total wait with mean/max per task. Wait means completion time measured from
mission start, including service; energy counts moves including return to depot.
J uses the two sums. Collaboration shows shared clusters as a count and percentage,
excluding single-task clusters from the denominator.

The robot table lists tour length, total completed tasks, high-level tasks,
low-level tasks from its own discoveries, low-level pickups from other robots'
discoveries, and last task completion time. A robot completing no tasks has a blank
finish value (—); its zero workload still contributes to mean energy. Finish is
not depot arrival time. Incomplete missions have no final performance summary;
robot rows still show completed work. The results panel scrolls with the mouse wheel, trackpad, or scrollbar. Only the selected mission is computed: the old
service-zero comparison and its extra simulation have been removed.
Keys: space = play/pause, ← / → = rewind/advance one time step and pause,
Home = reset. Arrow keys also work with the timeline focused; settings fields
keep their normal editing keys.

For example: `python -m scripts.gui --service-time 20 --high 30`.

Tasks are named by sensor: the high-level tasks are 1, 2, 3, … from the left of
the coast, the low-level tasks that sensor 1 reveals are 1a, 1b, …, and the
depot is D.

### Experiments

```bash
python -m scripts.collect
python -m scripts.plot
```

`collect` runs each algorithm with the `home` and `pseudo_depot` idle policies
(pseudo_depot at α = 0.5) for λ in
`0, 0.25, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99`, 30 sensors and 4 and 8 robots, on
100 random scenarios (every combination on the same seeds). It writes three CSVs to `results/`, linked by a
`run` id:

- `runs.csv`: one row per run (scenario, algorithm, idle policy and its α, λ, J,
  mean wait, energy)
- `robots.csv`: one row per robot per run (tour length)
- `tasks.csv`: one row per served task per run (level H/L, wait)

It also writes `meta.json` with the command, date, git commit, files with
uncommitted changes and every option, so each results folder can be traced back
to the code and settings that made it.

`plot` treats each algorithm + idle policy pair as one series, named in short
words: "Greedy" (`greedy` going home), "Reassign + pseudo-depot"
(`greedy_reassign` with `pseudo_depot`), and α is added, e.g. "(α = 0.25)",
only when several were collected. It prints the mean J, wait and energy per scenario,
series and λ, and writes four figures comparing the series, each covering
every robot count. Each panel is titled with its robot count, and a small
legend sits above the panel titles, one row per algorithm (in the trade-off
figure, inside the last panel at the top right, and in the wait figure, inside
the first panel at the top left, one series per line). `greedy` going home, the
reference, is gray; the other series follow in blue, teal, purple, pink and
amber. The high-level task count and the mean number of low-level tasks the
instances hide are left for the caption; `plot` prints them. To compare fewer
series, pick them, e.g. `python -m scripts.plot --algorithm greedy` (greedy
with each idle policy collected) or `--idle home pseudo_depot`.

- `tradeoff.png`: mean wait vs fleet energy as λ varies; one panel per robot
  count, one line per series. Each λ is written on the lower left of its point
  on the first series' (the gray reference) curve, and a thin gray line joins the series' points for
  the same λ, so you can follow each λ from curve to curve
- `wait.png`: box plots of task wait per λ, all tasks together; one panel per
  robot count, with the series side by side
- `tour_lengths.png`: mean tour length per λ, one stacked segment per robot
  ranked busiest first within each run (busiest at the bottom, segments
  separated by dark lines; a robot averaging under 1.5% of the panel's
  tallest bar is merged into the robot below it, so it doesn't show as a stray
  line), so each bar's height is the fleet energy; one panel per robot count,
  with the series side by side
- `objective.png`: the change in J from the reference series (`greedy` going
  home) on the same instance, in %, per λ; one panel per robot count, one line
  per other series with a 95% confidence band. The reference is the zero line,
  and below it is better. Raw J isn't comparable across λ (its scale changes
  with λ), which is why it is shown relative to the reference. `plot` also
  prints these changes as a table

The box and bar charts show λ = 0, 0.25, 0.5, 0.8, 0.9 and 0.99 only, to stay
readable; the tradeoff and objective curves use every λ.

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

from mrta import PseudoDepot
res = run(inst, m=4, lam=0.5, algorithm="greedy", idle=PseudoDepot(alpha=0.25))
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
| L service duration | `--service-time` | `service_time` | 0 | Integer time units per low-level task. Started service is non-preemptive; high-level sensor service remains zero. |
| Algorithm | `--algorithm` | `algorithm` | all / `greedy` | Planner for steps 1a and 3a (see below). |
| Idle policy | `--idle` | `idle` | `home pseudo_depot` / `home` | Where a robot with no tasks goes (see below). |
| Pseudo-depot α | `--alpha` | `idle=PseudoDepot(alpha=...)` | 0.5 | How far the pseudo-depots sit from the depot: 0 at the depot, 1 in the middle of their side's sensors. `pseudo_depot` only. |

In the viewer (`scripts.gui`) you can also change sensor count and low-level
service duration. Other scenario parameters keep their defaults.

## How it works

Robots choose tours $\Pi = \{\pi_1, \dots, \pi_m\}$ over the known tasks
$\mathcal{T} = T_H \cup T_L$ to minimise

$$J = (1 - \lambda) \sum_{t \in \mathcal{T}} w(t, \pi) + \lambda \sum_{i=1}^{m} e(\pi_i), \qquad 0 \le \lambda \le 1,$$

where $w(t, \pi)$ is the time at which task $t$ finishes service (counted from the start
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
- `greedy_ls`: improve Greedy's plan with task relocations within/between routes
  and route reversals, accepting only changes that lower J.

Idle policies decide where a robot with an empty tour goes (step 4). They are
chosen separately from the algorithm, so any policy works with any algorithm:

- `home`: head straight back to the depot.
- `pseudo_depot`: one pseudo-depot on each side of the depot, partway (α) between
  the depot and the middle of that side's sensors. One idle robot waits at each
  point while its side still has an unvisited sensor, so a helper is nearby when
  a cluster is revealed; free points go to the nearest idle robots, including
  robots that have not been used yet, and the other idle robots go home.
- `pseudo_depot_used`: as `pseudo_depot`, but only robots that have already had
  tasks may wait at a point; robots the algorithm never used stay home.

A policy only uses what the robots know: the sensor positions and which tasks
are still pending, never which sensors hide a cluster.

## Project structure

```
mrta/
  problem.py                     grid, tasks, instances (make_instance)
  objective.py                   scores tours under J
  algorithms/                    planner interface, greedy insertion, reassignment, local search
  idle.py                        idle policies for step 4: home, pseudo_depot, pseudo_depot_used
  sim.py                         the method loop and Result
scripts/
  gui.py                         desktop viewer and playback
  viewer_jobs.py                 background simulation jobs (no UI dependencies)
  collect.py                     runs the experiments, writes the CSVs
  plot.py                        summary table and plots from those CSVs
  depot_usage.py                 logs each pseudo-depot parking trip and whether the robot was called
  service_study.py               checkpointed service-time experiments
  collaboration_metrics.py       shared metrics for exports and viewer
  collaboration_analysis.py      collaboration and workload analysis
  discovery_map.py               discovery-map figures
  workload_views.py              workload figures
  research_summary.py            research summary figures
tests/
  test_mrta.py                   simulation, planners, and idle policies
  test_viewer.py                 viewer behavior and map semantics
  test_collaboration_metrics.py  exported metrics and analysis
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
  policy sends it (the depot by default). Waiting and service cost no movement energy.
- The mission ends when all known tasks are served and robots are home, or at the horizon.

## Service-time experiment

```bash
python -m scripts.service_study --seeds 30 --service-times 0 5 20 --jobs 8
python -m scripts.plot --results results/service_times_30 --service-time 5 --out results/service_times_30/service_5
```

The study compares Greedy + home, local search + home, and Reassign + the original pseudo-depot (α = 0.5). Each duration uses the
same seeds and λ values, with 4 and 8 robots. A horizon of 10,000 prevents lengthy
service from being cut off, and incomplete missions fail the study explicitly.
Per-seed checkpoints support resuming an interrupted run with unchanged settings.
`tasks.csv` retains `wait` as completion time from mission start, and adds
`start_time`, `revealed_at`, `response_time` (discovery to service start), and
`service_duration`. `runs.csv` includes mean start time and mean L response time.
The objective remains completion-based; service time is never counted as travel.
Select a single duration when plotting, to avoid mixing different service regimes.
To collect only an additional configuration, pass an exact pair, for example
`--configurations greedy_reassign:home --out results/reassign_service_home_30_new`.
This avoids rerunning the other configurations when adding a control.

### Collaboration and completion-time analysis

`python -m scripts.collaboration_analysis --results results/six_series_service_0_20`
creates enriched copies under `collaboration_analysis/`, preserving original exports.
It verifies the scenario-generator hash before reconstructing parent sensors.
Both collectors now export parent cluster and discovering robot IDs, per-robot
low-level counts split by own/other discoveries, shared-cluster rate, and P90/max
completion times. Single-task clusters are excluded from the sharing denominator;
no eligible clusters yields a blank rate. Incomplete runs have blank completion
and sharing metrics. P90 uses linear interpolation across all H/L completions
within each run, measured from mission start including service.
The analysis rejects incomplete runs, summarizes by configuration, fleet size,
lambda and duration, and writes paired 20-minus-0 changes by seed. Baseline plots
show means across seeds; robot bars use fixed robot IDs (including unused robots),
not workload ranks. Error variability and sample counts are in summary CSVs.
Longer service directly raises completion times, so duration comparisons do not
isolate the causal performance benefit of collaboration.


### Interpreting the service-time research

Run `python -m scripts.research_summary` after the collaboration analysis to
produce `research_service_effects.csv` and `research_matched_comparisons.csv` in
the same analysis folder. These summarize matched seeds separately for each λ,
fleet size, algorithm and service setting. Service effects are 20 minus 0 in
native units (sharing in percentage points). Performance contrasts are mean
per-seed percentage changes; they can differ from percentages calculated from
group means. The reference is explicit in each row. Each estimate includes a
reproducible 5,000-resample, pointwise 95% bootstrap interval across seeds. The
intervals are descriptive, without correction for multiple comparisons.

Keep the research organized around three questions:

1. Does service time increase sharing? Compare durations on matched seeds with
   algorithm, idle policy, λ and fleet fixed. Use the maps to explain examples,
   and per-run rates across all seeds to establish the broader pattern.
2. How does λ moderate that effect? Keep each λ separate. A high energy weight
   can discourage extra travel even when service creates queues.
3. What performance accompanies that behavior? Compare mean/P90 completion,
   energy and J within each duration and λ. For the main algorithm comparison,
   hold idle policy at home; analyze pseudo-depots separately with the algorithm
   fixed. More collaboration is not automatically better performance.

Changing duration adds work and can change discovery timing, so performance
changes from service 0 to 20 are effects of the complete system, not an isolated
causal benefit of sharing. To measure the benefit of allowing collaboration,
a future controlled experiment should compare unrestricted allocation with
allocation restricted to the discovering robot under identical durations,
scenarios, algorithms and λ. This restriction is not implemented here.
