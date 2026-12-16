# Simulator model

[README](../README.md) · [Experiments](experiments.md) · [Statistics](statistics.md)

## Problem formulation

A fleet of $m$ robots starts at depot $D$ on a grid $G$. Each robot follows
a shortest path, moving one cell horizontally or vertically per time step.
Robots can share cells.

The planner assigns the known high-level tasks $T_H$ before departure.
A robot completes a high-level task on arrival and may discover a cluster
of low-level tasks from $T_L$. Each low-level task requires the same
uninterrupted service time $s \geq 0$, even when tasks share a cell.
The mission ends when all tasks are complete and all robots are back at $D$.

## Objective

For tours $\Pi = \lbrace\pi_1,\dots,\pi_m\rbrace$ and tasks
$\mathcal{T} = T_H \cup T_L$, the planners seek to minimize

$$
J(\Pi) = (1-\lambda)\sum_{t \in \mathcal{T}} C(t,\Pi) + \lambda\sum_{i=1}^{m} \ell(\pi_i).
$$

$C(t,\Pi)$ measures time from departure through task completion, including
service. $\ell(\pi_i)$ counts all moves by robot $i$, including repositioning
and the return to $D$. The weight $\lambda$ ranges from 0 (completion times
only) to 1 (travel only).

## Scenario generation

The generator places one high-level task per coastal section. With probability
$p$, it reveals a cluster within a specified travel radius, excluding the
parent cell and depot. Cluster size is uniform from one to the configured
maximum, capped by the number of eligible cells. Cells are sampled without
replacement within a cluster. Clusters can overlap and cross section boundaries.

## Planning algorithms

**Greedy insertion** tries every unassigned task at every feasible position
in every tour. It takes the insertion that increases $J$ the least and repeats
until all tasks are assigned.

Replanning starts from the robots' current positions. Each task already
in service stays with its robot until completion.

| Algorithm | Initial high-level tours | On discovery |
| --- | --- | --- |
| Greedy (`greedy`) | Build tours by greedy insertion. | Insert only new tasks. Existing tasks keep their robot and relative order. |
| Reassign (`greedy_reassign`) | Same as Greedy. | Rebuild tours by greedy insertion using all unfinished tasks except those in service. |
| Local Search (`greedy_ls`) | Improve Greedy's tours with relocation and 2-opt. | Insert new tasks as in Greedy, then improve the remaining tours again. |
| Offline Greedy (`offline_greedy`) | Fix assignments and visiting order using Greedy. | The discovering robot orders the cluster by greedy insertion and serves it before resuming its tour. |
| Offline Local Search (`offline_ls`) | Fix assignments and visiting order using Local Search. | Same as Offline Greedy. |

**Relocation** moves a task within or between tours. **2-opt** reverses a
segment within one tour. Local Search accepts only changes that lower $J$
and repeats both operations until neither improves the tours.

## Predictive planning

For each unvisited high-level task, the [estimator](../mrta/prediction.py)
assumes the assigned robot visits a potential cluster in random order.
With expected task count $\mu=p\bar{k}$, where $\bar{k}$ is the mean cluster
size after capping, the expected time to reach and serve the cluster is

$$
p\,d_{\mathrm{first}} + (\mu-p)\,d_{\mathrm{between}} + \mu\,s.
$$

Here $d_{\mathrm{first}}$ is the mean distance from the parent to an eligible
cell and $d_{\mathrm{between}}$ is the mean distance between distinct eligible
cells. [Tour scoring](../mrta/objective.py) also accounts for expected
completion times and travel to the next stop. Online planners replace
estimates with revealed tasks. Offline planners predict only before departure.

## Idle policies

| Policy | Where idle robots go |
| --- | --- |
| Home (`home`) | All idle robots return to the depot $D$. |
| Pseudo-depot (`pseudo_depot`) | Up to one idle robot waits on each side of $D$ while that side has unvisited high-level tasks. |
| Pseudo-depot, used only (`pseudo_depot_used`) | Only robots that have already received an assignment may use the waiting points. Unused robots stay at $D$. |

Each waiting point is the reachable cell nearest $D+\alpha(M-D)$, where $M$
is the coordinate-wise median of the high-level tasks on that side.
The policy matches free points to eligible robots, closest pair first.
Other idle robots return to $D$.
