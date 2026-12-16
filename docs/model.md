# Simulator model

[README](../README.md) · [Statistics](statistics.md) · [Experiments](experiments.md)

## Problem formulation

A fleet of $m$ robots starts at depot $D$ on a grid
$G = \lbrace 1,\dots,X\rbrace \times \lbrace 1,\dots,Y\rbrace$.
Each move takes one time step and carries a robot one cell horizontally
or vertically. Robots follow shortest paths and can share a cell.

Before departure, the planner assigns the known high-level tasks $T_H$
to robots and determines their visiting order. A robot completes its next
high-level task on arrival. This may reveal a cluster of nearby low-level
tasks from $T_L$. The fleet updates its remaining tours before moving again.

All low-level tasks in a mission have the same service time $s \geq 0$.
Tasks can share a cell. The simulator records each completion separately,
and each low-level task requires its own uninterrupted service interval.
The mission ends when all tasks are complete and all robots are back at $D$.

### Objective

Let $\Pi = \lbrace\pi_1,\dots,\pi_m\rbrace$ denote the robot tours and
$\mathcal{T} = T_H \cup T_L$ the full task set. For $\lambda \in [0,1]$,
the planner seeks to minimize

$$
J(\Pi) = (1-\lambda)\sum_{t \in \mathcal{T}} C(t,\Pi) + \lambda\sum_{i=1}^{m} \ell(\pi_i).
$$

$C(t,\Pi)$ measures time from mission start through completion of task $t$,
including service. $\ell(\pi_i)$ counts robot $i$'s moves, including idle
repositioning and return to $D$. At $\lambda = 0$, only completion times
matter. At $\lambda = 1$, only travel matters.

## Scenario generation

The generator places one high-level task per coastal section. Each has
probability $p$ of revealing a cluster within a given travel radius.
On an open grid, this radius defines a diamond that can cross section
boundaries. The parent cell and $D$ are excluded.

The generator draws a cluster size uniformly from one to the configured
maximum, then caps it at the number of eligible cells. It samples cells
without replacement within each cluster. Different clusters can overlap.

## Planning algorithms

Replanning starts from the robots' current positions. A task in service
stays first in its robot's remaining tour.

### Greedy insertion

**GreedyInsert** tries each unassigned task at every feasible position in
every tour. It selects the insertion that increases the objective the least
and repeats until all tasks are assigned.

### Greedy

Greedy (`greedy`) starts with empty tours and adds $T_H$ using GreedyInsert.
Upon discovery, it inserts only the new tasks. Previously assigned tasks
keep their robot and relative order.

### Reassign

Reassign (`greedy_reassign`) starts with the same tours as Greedy. Upon
discovery, it uses GreedyInsert to rebuild the tours from all known,
unfinished tasks except those in service. Both assignments and visiting
order can change.

### Local Search

GreedyInsert accounts for delays to tasks already in the tours, but it
does not look ahead to later insertions. As more tasks are added, a tour
can zigzag between locations, adding travel and delaying subsequent tasks.

Local Search (`greedy_ls`) revisits these choices after Greedy builds the
initial tours and after GreedyInsert adds newly revealed tasks.

- **Relocation** tries each movable task at its cheapest position in the
  same tour or another robot's tour.
- **2-opt** reverses a consecutive sequence of tasks within a tour and
  can remove unnecessary zigzags.

The planner keeps only changes that lower the objective. After each
relocation pass, it applies 2-opt to each tour until no reversal helps.
It repeats both steps until neither improves the tours.

### Offline baselines

Offline Greedy (`offline_greedy`) and Offline Local Search (`offline_ls`)
use their respective planners before departure. Both fix the high-level
assignments and visiting order. The discovering robot uses GreedyInsert
to order its cluster and serves it before resuming its high-level tour.

## Predictive planning

For each unvisited high-level task, the planner estimates how much work
a discovery could add to the assigned robot's tour. It assumes the robot
would serve the cluster in random order.

Let $\bar{k}$ be the mean size of a revealed cluster after capping. The
expected number of low-level tasks per high-level task is $\mu=p\bar{k}$.
A cluster of size $k$ requires one trip to the first task, $k-1$ trips
between tasks and $k$ service intervals. The expected time spent reaching
and serving these tasks is

$$
p\,d_{\mathrm{first}} + (\mu-p)\,d_{\mathrm{between}} + \mu\,s.
$$

Here $d_{\mathrm{first}}$ is the mean distance from the parent to an eligible
cell and $d_{\mathrm{between}}$ is the mean distance between distinct eligible
cells. A single eligible cell requires no travel between tasks. With no
eligible cells, the predicted work is zero.

The planner adds this time to the predicted start of the next leg. It
also estimates when each low-level task will finish and how far the robot
will travel to its next task or the depot.

Online planners replace estimates with actual tasks as they are revealed.
Offline planners use prediction only before departure. The simulator
reports actual completion times and travel.

[Prediction in the experiments](experiments.md#experimental-setup) ·
[Estimator](../mrta/prediction.py) · [Tour scoring](../mrta/objective.py)

## Idle policies

A robot with an empty tour may receive more work after a discovery.

- **Home** (`home`) sends idle robots back to $D$.
- **Pseudo-depot** (`pseudo_depot`) keeps up to one idle robot on each
  side of $D$ while that side has unvisited high-level tasks. This can
  shorten the trip to newly revealed tasks.
- **Pseudo-depot, used only** (`pseudo_depot_used`) limits waiting points
  to robots that have already received an assignment. Unused robots
  stay at the depot.

For each side of $D$, let $M$ be the location given by the median $x$ and
$y$ coordinates of that side's high-level tasks. The waiting point is the
reachable cell closest to $D+\alpha(M-D)$. As $\alpha$ increases from
0 to 1, the point shifts from the depot toward $M$. The policy assigns
free points to eligible idle robots, closest pair first. Other idle robots
return to $D$.
