# Planning for Tasks Discovered During a Mission

This multi-robot task allocation (MRTA) simulator models a fleet of $m$ robots
deployed from a common depot $D$ on a two-dimensional grid $G$. Each move
takes one time step and carries a robot one cell horizontally or vertically.

Before departure, the planner constructs a tour for each robot over the known
high-level tasks $T_H$. A robot completes a high-level task upon arrival and
may discover a cluster of nearby low-level tasks from $T_L$. The planner
immediately updates the remaining tours to assign the newly revealed tasks.
Only low-level tasks have a service time, which is fixed within each mission
and may be zero. The mission ends when all tasks are complete and all robots
have returned to $D$.

For tours $\Pi = \lbrace\pi_1,\ldots,\pi_m\rbrace$ and tasks
$\mathcal{T} = T_H \cup T_L$, the objective is to minimize the weighted sum
of task completion times and total fleet travel.

$$
\min_{\Pi}\; (1-\lambda)\sum_{t \in \mathcal{T}} C(t,\Pi) + \lambda\sum_{i=1}^{m} \ell(\pi_i)
$$

$C(t,\Pi)$ measures the time from mission start until task $t$ is complete,
including any service time. $\ell(\pi_i)$ counts robot $i$'s grid moves,
including its return to the depot. The weight $\lambda \in [0,1]$ controls
the trade-off between completion time and travel.

The study compares Greedy, Reassign and Local Search with two offline baselines
and examines the effects of idle robot policies and predictive planning.

## Setup

Use Python 3.11 or later and run these commands from the repository root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, create the environment with `py -3 -m venv .venv` and activate it with
`.venv\Scripts\Activate.ps1`. The viewer requires Tk (`python -m tkinter`) and a
graphical desktop.

## Run it

| Task | Command |
| --- | --- |
| Open the simulator | `python -m scripts.gui` |
| Rebuild both figures from saved runs | `python -m scripts.figures.presentation_tradeoffs` |
| Run tests | `python -m pytest -q` |

The [main trade-off](docs/figures/01_tradeoff_five_algorithms.png) compares five
algorithms with Home and prediction off. The
[nine-panel trade-off](docs/figures/01_tradeoff_offline_baselines_slide.png)
shows how idle policy and prediction affect each online algorithm against its
offline baseline.

[Experiments](docs/experiments.md) · [Simulator model](docs/model.md) ·
[Metrics and figures](docs/statistics.md)

Git ignores `results/`. Keep a separate copy of any runs you want to retain.
