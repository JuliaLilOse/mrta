import dataclasses
import itertools

import pytest

from mrta import ALGORITHMS, Algorithm, Grid, Instance, Objective, Task, make_instance, run
from mrta.algorithms import Greedy, GreedyReassign
from mrta.idle import IDLE_POLICIES, PseudoDepot, PseudoDepotUsed, pseudo_depots


def brute_force_cost(objective, positions, tasks):
    """Optimal J over every assignment + ordering (tiny instances only)."""
    m = len(positions)
    best = float("inf")
    for perm in itertools.permutations(tasks):
        for cuts in itertools.combinations_with_replacement(range(len(tasks) + 1), m - 1):
            bounds = (0, *cuts, len(tasks))
            tours = [list(perm[bounds[i]:bounds[i + 1]]) for i in range(m)]
            best = min(best, objective.total_cost(positions, 0, tours))
    return best


def served_ids(tours):
    return sorted(task.id for tour in tours for task in tour)


# ---- problem -----------------------------------------------------------------

def test_grid_distance_respects_obstacles():
    wall = {(1, y) for y in range(4)}            # wall with a gap at y = 4
    g = Grid(5, 5, wall)
    assert g.dist((0, 0), (2, 0)) == 10
    assert g.dist((2, 0), (0, 0)) == 10


def test_next_step_follows_shortest_path():
    g = Grid(5, 5)
    cur, goal = (0, 0), (3, 2)
    steps = 0
    while cur != goal:
        cur = g.next_step(cur, goal)
        steps += 1
    assert steps == g.dist((0, 0), goal)


def test_make_instance_is_reproducible_and_uses_distinct_cells_within_each_cluster():
    a = make_instance(n_high=8, reveal_prob=1.0, max_cluster_size=3, seed=7)
    b = make_instance(n_high=8, reveal_prob=1.0, max_cluster_size=3, seed=7)
    assert [t.pos for t in a.all_tasks] == [t.pos for t in b.all_tasks]
    cells = [t.pos for t in a.all_tasks]
    assert all(len({t.pos for t in h.cluster}) == len(h.cluster) for h in a.high_tasks)
    assert a.depot not in cells
    assert len({t.id for t in a.all_tasks}) == len(a.all_tasks)


def test_high_level_tasks_are_spread_along_the_coast_with_diamond_clusters():
    inst = make_instance(width=80, height=16, n_high=10, reveal_prob=1.0,
                         max_cluster_size=100, cluster_radius=6, seed=3)
    crosses = False
    for i, high in enumerate(inst.high_tasks):
        lo, hi = i * 8, (i + 1) * 8
        assert lo + 2 <= high.pos[0] < hi - 2
        assert high.cluster
        for low in high.cluster:
            assert 0 < inst.grid.dist(high.pos, low.pos) <= 6
            crosses |= not lo <= low.pos[0] < hi
    assert crosses


def test_cluster_is_within_radius_by_path_not_straight_line():
    # Cells just across a wall are close in a straight line but far by path.
    # max_cluster_size is large so clusters are big.
    wall = {(x, 8) for x in range(79)}                 # wall with a gap at x = 79
    inst = make_instance(width=80, height=16, obstacles=wall, depot=(0, 0), n_high=10,
                         reveal_prob=1.0, max_cluster_size=100, cluster_radius=6, seed=0)
    for high in inst.high_tasks:
        for low in high.cluster:
            assert inst.grid.dist(high.pos, low.pos) <= 6


def test_task_rejects_bad_level_and_low_level_cluster():
    with pytest.raises(ValueError, match="level"):
        Task(0, (0, 0), "h")
    with pytest.raises(ValueError, match="cluster"):
        Task(0, (0, 0), "L", cluster=(Task(1, (1, 0), "L"),))


def test_instance_cannot_be_modified():
    inst = make_instance(n_high=3, seed=0)
    assert isinstance(inst.high_tasks, tuple)
    with pytest.raises(dataclasses.FrozenInstanceError):
        inst.depot = (0, 0)
    with pytest.raises(dataclasses.FrozenInstanceError):
        inst.high_tasks[0].pos = (0, 0)


def test_make_instance_rejects_depot_on_obstacle():
    with pytest.raises(ValueError, match="depot"):
        make_instance(obstacles={(10, 0)}, depot=(10, 0))


def test_make_instance_rejects_more_sections_than_columns():
    with pytest.raises(ValueError, match="sections"):
        make_instance(width=5, n_high=6)


def test_cluster_sizes_are_random_up_to_the_maximum():
    inst = make_instance(n_high=40, width=200, reveal_prob=1.0, max_cluster_size=5, seed=0)
    sizes = {len(high.cluster) for high in inst.high_tasks}
    assert sizes <= {1, 2, 3, 4, 5}
    assert len(sizes) > 1


def test_make_instance_rejects_empty_clusters():
    with pytest.raises(ValueError, match="max_cluster_size"):
        make_instance(max_cluster_size=0)


@pytest.mark.parametrize("n_high", [0, -3])
def test_make_instance_rejects_nonpositive_high_level_task_counts(n_high):
    with pytest.raises(ValueError, match="n_high"):
        make_instance(n_high=n_high)


# ---- objective ---------------------------------------------------------------

def test_tour_cost_hand_computed():
    a = Task(0, (3, 0), "H")
    b = Task(1, (3, 4), "H")
    # C(a, Π) + C(b, Π) = 3 + 7 = 10 and ℓ(π₁) = 7 + 7 = 14.
    for lam in (0, 0.25, 1):
        p = Objective(Grid(10, 10), depot=(0, 0), lam=lam)
        assert p.tour_cost((0, 0), 0, [a, b]) == pytest.approx((1 - lam) * 10 + lam * 14)


def test_completion_time_counts_from_mission_start_when_replanning():
    p = Objective(Grid(10, 10), depot=(0, 0), lam=0)
    task = Task(0, (3, 0), "L")
    # Replanning at step 5 gives a completion time of 5 + 3 = 8.
    assert p.tour_cost((0, 0), 5, [task]) == 8


def test_insertion_delta_matches_full_recompute():
    p = Objective(Grid(8, 8), depot=(0, 0), lam=0.7)
    tour = [Task(i, c, "H") for i, c in enumerate([(2, 1), (5, 5), (1, 6)])]
    new = Task(9, (4, 2), "L")
    position, step0 = (1, 1), 3
    arr = p.arrivals(position, step0, tour)
    base = p.tour_cost(position, step0, tour)
    for k in range(len(tour) + 1):
        full = p.tour_cost(position, step0, tour[:k] + [new] + tour[k:]) - base
        assert p.insertion_delta(position, step0, tour, arr, new, k) == pytest.approx(full)


@pytest.mark.parametrize('duration', [5, 20])
def test_service_completion_cost_and_insertion_do_not_charge_service_as_movement(duration):
    obj = Objective(Grid(8, 8), (0, 0), 0.7, service_time=duration)
    a, b = Task(0, (3, 0), 'L'), Task(1, (3, 4), 'H')
    assert obj.arrivals((0, 0), 0, [a, b]) == [3 + duration, 7 + duration]
    assert obj.tour_cost((0, 0), 0, [a, b]) == pytest.approx(0.3*(10 + 2*duration) + 0.7*14)
    obj.remaining = {a: 2}
    tour = [a, b, Task(2, (1, 5), 'L')]
    arr = obj.arrivals(a.pos, 10, tour)
    assert arr[0] == 12  # service already performed is not charged again
    new = Task(3, (4, 2), 'L')
    for k in range(1, len(tour) + 1):
        full = obj.tour_cost(a.pos, 10, tour[:k] + [new] + tour[k:]) - obj.tour_cost(a.pos, 10, tour)
        assert obj.insertion_delta(a.pos, 10, tour, arr, new, k) == pytest.approx(full)


@pytest.mark.parametrize('algorithm', list(ALGORITHMS))
def test_positive_service_duration_matches_hand_computed_single_robot_mission(algorithm):
    a, b = Task(1, (1, 0), 'L'), Task(2, (3, 0), 'L')
    high = Task(0, (1, 0), 'H', cluster=(a, b))
    inst = Instance(Grid(8, 1), (0, 0), [high])
    result = run(inst, m=1, lam=0.5, algorithm=algorithm, service_time=5, record=True)
    assert result.started_at == {high: 1, a: 1, b: 8}
    assert result.done_at == {high: 1, a: 6, b: 13}
    assert result.fleet_travel == 6
    assert result.total_completion_time == 20
    assert result.total_service_start_time == 10
    assert result.mission_end == 16
    assert result.trajectories[0][1:7] == [(1, 0)]*6


@pytest.mark.parametrize('base', list(ALGORITHMS.values()))
def test_replanning_during_service_keeps_task_and_uses_remaining_duration(base):
    a, b = Task(2, (0, 0), 'L'), Task(3, (2, 0), 'L')
    h0, h1 = Task(0, (0, 0), 'H', cluster=(a,)), Task(1, (2, 0), 'H', cluster=(b,))
    seen = []
    class Observed(base):
        def initial(self, positions, step, tasks):
            return [[h0], [h1]]
        def update(self, positions, step, tours, pending, revealed):
            if step == 0:
                return Greedy.update(self, positions, step, tours, pending, revealed)
            assert self.objective.active == {0: a}
            assert self.objective.remaining == {a: 3}
            new = super().update(positions, step, tours, pending, revealed)
            assert new[0][0] is a
            seen.append(step)
            return new
    result = run(Instance(Grid(5, 1), (0, 0), [h0, h1]), m=2,
                 algorithm=Observed, service_time=5)
    assert seen == [2]
    assert result.started_at[a] == 0 and result.done_at[a] == 5
    assert result.served_by[a] == 0
    assert result.served == 4


def test_service_in_progress_at_horizon_is_not_completed_early():
    child = Task(1, (0, 0), 'L')
    inst = Instance(Grid(2, 1), (0, 0), [Task(0, (0, 0), 'H', cluster=(child,))])
    result = run(inst, m=1, service_time=5, horizon=3)
    assert result.started_at[child] == 0
    assert child not in result.done_at
    assert result.served == 1 and result.known == 2
    assert result.fleet_travel == 0 and result.total_completion_time == 3


# ---- Greedy and Reassign -----------------------------------------------------

def test_greedy_keeps_assignments_and_order_while_reassign_rebuilds_tours():
    objective = Objective(Grid(7, 4), depot=(3, 0), lam=0.5)
    positions = [(1, 0), (5, 0)]
    left = Task(0, (1, 1), "H")
    right = Task(1, (5, 1), "H")
    far_left = Task(2, (1, 2), "H")
    far_right = Task(3, (5, 2), "H")
    a, b = Task(4, (1, 3), "L"), Task(5, (4, 2), "L")
    # Both robots currently have to cross the grid to reach their second task.
    existing = [[left, far_right], [right, far_left]]
    pending = [left, right, far_left, far_right, a, b]

    greedy = Greedy(objective)
    inserted = greedy.update(positions, 2, existing, pending, [a, b])
    assert inserted == [[left, a, far_right], [right, b, far_left]]
    assert existing == [[left, far_right], [right, far_left]]

    rebuilt = GreedyReassign(objective).update(positions, 2, existing, pending, [a, b])
    assert rebuilt == greedy.initial(positions, 2, pending)
    assert rebuilt == [[left, far_left, a], [right, far_right, b]]
    assert existing == [[left, far_right], [right, far_left]]


@pytest.mark.parametrize("lam", [0.5, 0.9])
@pytest.mark.parametrize("seed", range(5))
def test_greedy_is_near_optimal_on_tiny_instances(seed, lam):
    inst = make_instance(width=6, height=6, n_high=5, reveal_prob=0, seed=seed)
    objective = Objective(inst.grid, inst.depot, lam)
    positions = [inst.depot, inst.depot]
    tours = Greedy(objective).initial(positions, 0, inst.high_tasks)
    assert served_ids(tours) == sorted(t.id for t in inst.high_tasks)
    optimum = brute_force_cost(objective, positions, inst.high_tasks)
    assert objective.total_cost(positions, 0, tours) <= 1.20 * optimum


# ---- Local Search ------------------------------------------------------------

@pytest.mark.parametrize("lam", [0, 0.5, 0.99, 1])
def test_local_search_improves_initial_tours_at_different_travel_weights(lam):
    # On this instance Greedy leaves room for improvement at every tested weight.
    inst = make_instance(n_high=12, seed=3)
    objective = Objective(inst.grid, inst.depot, lam)
    positions = [inst.depot] * 3
    tasks = list(inst.high_tasks)
    greedy = Greedy(objective).initial(positions, 0, tasks)
    improved = ALGORITHMS["greedy_ls"](objective).initial(positions, 0, tasks)
    assert served_ids(improved) == sorted(t.id for t in tasks)
    assert objective.total_cost(positions, 0, improved) < objective.total_cost(positions, 0, greedy)


def compare_replanning(instance, robots):
    """Compare the same initial tours before and after a single discovery."""
    greedy = run(instance, m=robots, lam=0.5, algorithm="greedy", record=True)
    improved = run(instance, m=robots, lam=0.5, algorithm="greedy_ls", record=True)
    assert greedy.plans[0] == improved.plans[0]
    assert greedy.replans == improved.replans == 1
    return greedy, improved


def test_local_search_relocates_a_high_level_task_to_another_robot_after_discovery():
    low = Task(3, (1, 4), "L")
    parent = Task(0, (1, 0), "H", (low,))
    a, b = Task(1, (1, 1), "H"), Task(2, (3, 0), "H")
    instance = Instance(Grid(4, 5), (0, 0), [parent, a, b])
    greedy, improved = compare_replanning(instance, robots=2)

    # Robot 1 can complete a on the way to the newly revealed task.
    assert greedy.plans[1] == (1, [[a, b], [low]])
    assert improved.plans[1] == (1, [[b], [a, low]])
    assert (greedy.fleet_travel, improved.fleet_travel) == (18, 16)
    assert (greedy.objective, improved.objective) == (16, 14.5)


def test_local_search_two_opt_removes_a_zigzag_after_discovery():
    low = Task(5, (1, 4), "L")
    parent = Task(0, (0, 1), "H", (low,))
    a, b = Task(1, (0, 3), "H"), Task(2, (2, 3), "H")
    c, d = Task(3, (2, 4), "H"), Task(4, (3, 2), "H")
    instance = Instance(Grid(4, 5), (0, 0), [parent, a, b, c, d])
    greedy, improved = compare_replanning(instance, robots=1)

    # No single relocation helps. Reversing [b, c, low] saves two moves.
    assert greedy.plans[1] == (1, [[a, b, c, low, d]])
    assert improved.plans[1] == (1, [[a, low, c, b, d]])
    assert (greedy.fleet_travel, improved.fleet_travel) == (16, 14)
    assert (greedy.objective, improved.objective) == (24.5, 22.5)


# ---- simulation --------------------------------------------------------------

@pytest.mark.parametrize("idle", list(IDLE_POLICIES))
@pytest.mark.parametrize("algorithm", list(ALGORITHMS))
def test_simulation_serves_everything_and_reveals_clusters(algorithm, idle):
    inst = make_instance(n_high=8, reveal_prob=1.0, max_cluster_size=3, seed=1)
    res = run(inst, m=3, lam=0.5, algorithm=algorithm, idle=idle)
    assert res.known == len(inst.all_tasks)          # every cluster was revealed
    assert res.served == res.known
    assert res.mission_end < 1000                    # everyone made it home before the horizon
    assert 1 <= res.replans <= 8                     # simultaneous reveals share one replan
    assert res.objective == 0.5 * res.total_completion_time + 0.5 * res.fleet_travel
    assert res.total_completion_time == sum(res.done_at.values())


def test_handoff_at_the_depot_counts_completion_time_from_mission_start():
    # Robot 1 is idle at the depot when the low-level task appears there at step 2.
    child = Task(1, (0, 0), "L")
    parent = Task(0, (2, 0), "H", cluster=(child,))
    inst = Instance(Grid(5, 5), depot=(0, 0), high_tasks=[parent])
    res = run(inst, m=2, lam=0.5)
    assert res.done_at == {parent: 2, child: 2}
    assert res.total_completion_time == 4  # Both tasks complete at step 2.
    assert res.served_by == {parent: 0, child: 1}
    assert res.discovered_by == {child: 0}
    assert res.revealed_at == {child: 2}             # served the same step it was revealed
    assert res.handoffs == 1


def test_single_robot_completes_its_own_discoveries():
    solo = run(make_instance(n_high=6, reveal_prob=1.0, seed=2), m=1)
    assert len(solo.discovered_by) == solo.known - 6 and solo.handoffs == 0


def test_run_does_not_mutate_instance_and_is_repeatable():
    inst = make_instance(n_high=5, reveal_prob=1.0, seed=2)
    first = run(inst, m=2)
    second = run(inst, m=2)
    assert first.objective == second.objective
    assert first.done_at == second.done_at


def test_record_keeps_every_plan():
    inst = make_instance(n_high=6, reveal_prob=1.0, max_cluster_size=3, seed=2)
    res = run(inst, m=2, record=True)
    assert len(res.plans) == res.replans + 1               # initial plan + every replan
    assert res.plans[0][0] == 0
    assert [made for made, _ in res.plans] == sorted(made for made, _ in res.plans)
    first_tours = res.plans[0][1]
    assert served_ids(first_tours) == list(range(6))
    assert run(inst, m=2).plans == []                      # nothing kept without record


def test_trajectories_are_unit_moves():
    res = run(make_instance(n_high=6, reveal_prob=0.5, seed=3), m=2, record=True)
    for traj in res.trajectories:
        for a, b in zip(traj, traj[1:]):
            assert abs(a[0] - b[0]) + abs(a[1] - b[1]) <= 1


def test_robots_return_to_depot_and_every_move_is_charged():
    inst = make_instance(n_high=8, reveal_prob=1.0, max_cluster_size=3, seed=5)
    res = run(inst, m=3, record=True)
    assert res.served == res.known
    assert all(traj[-1] == inst.depot for traj in res.trajectories)
    assert res.mission_end >= res.makespan
    moves = [sum(a != b for a, b in zip(tr, tr[1:])) for tr in res.trajectories]
    assert res.fleet_travel == sum(moves)
    assert res.tour_lengths == moves


def test_horizon_charges_unserved_tasks_and_the_way_home():
    inst = make_instance(n_high=10, reveal_prob=0, seed=4)
    res = run(inst, m=1, horizon=5, record=True)
    assert res.mission_end == 5
    assert res.served < res.known
    assert res.total_completion_time >= (res.known - res.served) * 5
    final = res.trajectories[0][-1]
    assert res.fleet_travel == 5 + inst.grid.dist(final, inst.depot)   # 5 moves made + the way back
    assert res.tour_lengths == [res.fleet_travel]


def test_empty_instance_and_zero_horizon():
    empty = Instance(Grid(3, 3), depot=(0, 0), high_tasks=[])
    res = run(empty, m=2)
    assert (res.objective, res.mission_end, res.served, res.known) == (0, 0, 0, 0)

    res = run(make_instance(n_high=3, seed=0), m=1, horizon=0)
    assert res.served == 0 and res.fleet_travel == 0 and res.mission_end == 0


# ---- idle policies -----------------------------------------------------------

def test_idle_robot_heads_home_after_finishing_its_tasks():
    near, far = Task(0, (3, 0), "H"), Task(1, (10, 0), "H")
    inst = Instance(Grid(11, 1), depot=(5, 0), high_tasks=[near, far])
    home = run(inst, m=2, lam=0, record=True)
    assert home.idle == "home"
    assert home.trajectories[0][3] == (4, 0)                # heads home straight away


def pseudo_depot_instance():
    """A depot in the middle of the shore with two high-level tasks on each side."""
    left = (Task(0, (2, 8), "H"), Task(1, (4, 6), "H"))
    right = (Task(2, (16, 8), "H"), Task(3, (20, 10), "H"))
    return Instance(Grid(21, 11), depot=(10, 0), high_tasks=left + right), left, right


def test_pseudo_depots_sit_partway_between_the_depot_and_each_side():
    inst, left, right = pseudo_depot_instance()
    # middles (3, 7) and (18, 9); alpha = 0.5 gives (6.5, 3.5) and (14, 4.5), ties to the lower cell
    assert pseudo_depots(inst, 0.5) == ([(6, 3), (14, 4)], [left, right])
    assert pseudo_depots(inst, 1)[0] == [(3, 7), (18, 9)]
    assert pseudo_depots(inst, 0)[0] == [(10, 0), (10, 0)]
    only_left = Instance(inst.grid, inst.depot, left)
    assert pseudo_depots(only_left, 0.5) == ([(6, 3)], [left])
    with pytest.raises(ValueError, match="alpha"):
        PseudoDepot(alpha=1.5)


def test_pseudo_depot_keeps_one_robot_per_point_while_its_side_has_unvisited_high_level_tasks():
    inst, left, right = pseudo_depot_instance()
    policy = PseudoDepot(alpha=0.5)
    policy.start(inst)
    points, depot = [(6, 3), (14, 4)], (10, 0)
    # Three idle robots: the nearest takes each point, the third goes home.
    positions = [(3, 7), (17, 8), (10, 0)]
    pending = list(left + right)
    assert policy.goals(positions, [[], [], []], pending) == {0: points[0], 1: points[1], 2: depot}
    # Robot 0 is given work: its point frees up and the idle robot 2 takes it.
    assert policy.goals(positions, [[left[0]], [], []], pending) == {1: points[1], 2: points[0]}
    # Robot 0 is idle again, but the point stays with robot 2.
    assert policy.goals(positions, [[], [], []], pending) == {0: depot, 1: points[1], 2: points[0]}
    # All high-level tasks on the left are complete, so the idle robot returns to D.
    assert policy.goals(positions, [[], [], []], list(right)) == {0: depot, 1: points[1], 2: depot}
    assert policy.goals(positions, [[], [], []], []) == {0: depot, 1: depot, 2: depot}


def test_pseudo_depot_used_keeps_robots_that_never_had_tasks_at_home():
    inst, left, right = pseudo_depot_instance()
    policy = PseudoDepotUsed(alpha=0.5)
    policy.start(inst)
    points, depot = [(6, 3), (14, 4)], (10, 0)
    positions = [(3, 7), (17, 8), (10, 0)]
    pending = list(left + right)
    # Only robot 0 has had tasks, so robots 1 and 2 stay home.
    assert policy.goals(positions, [[left[0]], [], []], pending) == {1: depot, 2: depot}
    assert policy.goals(positions, [[], [], []], pending) == {0: points[0], 1: depot, 2: depot}


def test_unknown_idle_policy_is_rejected():
    with pytest.raises(ValueError, match="idle"):
        run(make_instance(n_high=3, seed=0), idle="no_such_policy")


# ---- custom algorithms -------------------------------------------------------

class AllOnOne(Algorithm):
    """Trivial custom algorithm: every task goes to robot 0 in list order."""
    name = "all_on_one"

    def initial(self, positions, step, tasks):
        return [list(tasks)] + [[] for _ in positions[1:]]

    def update(self, positions, step, tours, pending, revealed):
        return self.initial(positions, step, pending)


def test_algorithm_names_match_their_keys():
    for key, cls in ALGORITHMS.items():
        assert cls.name == key


def test_custom_algorithm_class_can_be_passed_to_run():
    inst = make_instance(n_high=5, reveal_prob=1.0, max_cluster_size=2, seed=4)
    res = run(inst, m=3, algorithm=AllOnOne)
    assert res.algorithm == "all_on_one"
    assert res.served == res.known == len(inst.all_tasks)
    assert "all_on_one" not in ALGORITHMS


def test_algorithm_that_drops_tasks_is_rejected():
    class Broken(AllOnOne):
        def initial(self, positions, step, tasks):
            return [[] for _ in positions]

    with pytest.raises(ValueError, match="cover"):
        run(make_instance(n_high=3, seed=0), m=2, algorithm=Broken)


@pytest.mark.parametrize("missing", ["initial", "update"])
def test_algorithm_must_implement_both_steps(missing):
    methods = {name: AllOnOne.__dict__[name] for name in ("initial", "update") if name != missing}
    Incomplete = type("Incomplete", (Algorithm,), methods)
    with pytest.raises(TypeError, match=missing):
        run(make_instance(n_high=3, seed=0), algorithm=Incomplete)


# ---- input validation --------------------------------------------------------

@pytest.mark.parametrize("kwargs", [dict(lam=-0.1), dict(lam=1.1), dict(m=0), dict(horizon=-1),
                                    dict(algorithm="no_such_algorithm")])
def test_invalid_arguments_are_rejected(kwargs):
    with pytest.raises(ValueError):
        run(make_instance(n_high=3, seed=0), **kwargs)


def test_unreachable_task_is_rejected():
    wall = {(1, y) for y in range(5)}                 # cuts the grid in two
    inst = Instance(Grid(5, 5, wall), depot=(0, 0), high_tasks=[Task(0, (3, 3), "H")])
    with pytest.raises(ValueError, match="reachable"):
        run(inst)


# ---- offline planning --------------------------------------------------------

def test_offline_greedy_serves_discoverers_cluster_before_next_high_level_task():
    low = Task(3, (1, 0), "L")
    highs = (Task(1, (0, 0), "H", (low,)), Task(2, (0, 0), "H"))
    instance = Instance(Grid(3, 1), (0, 0), highs)

    result = run(instance, m=1, lam=0, algorithm="offline_greedy", service_time=2, record=True)

    first, second = result.plans[0][1][0]
    # Equal-cost insertions put the last inserted high-level task first.
    assert (first, second) == highs[::-1]
    assert result.served_by[low] == result.discovered_by[low]
    assert result.done_at[low] == 3

    instance = Instance(instance.grid, instance.depot, highs[::-1])
    result = run(instance, m=1, lam=0, algorithm="offline_greedy", service_time=2, record=True)
    assert result.plans[0][1] == [list(highs)]
    assert result.done_at[highs[0]] == 0
    assert result.done_at[low] == 3
    assert result.done_at[highs[1]] == 4


def test_offline_local_search_keeps_the_improved_high_level_task_order():
    # Greedy and Local Search assign different initial tours on this instance.
    instance = make_instance(width=12, height=5, n_high=4, reveal_prob=1, seed=5)
    options = dict(m=2, lam=0.5, record=True, service_time=4)
    greedy = run(instance, algorithm="greedy", **options)
    online = run(instance, algorithm="greedy_ls", **options)
    offline = run(instance, algorithm="offline_ls", **options)

    assert offline.plans[0] == online.plans[0]
    assert offline.plans[0] != greedy.plans[0]
    for robot, tour in enumerate(offline.plans[0][1]):
        assigned = [task for task in instance.high_tasks if offline.served_by[task] == robot]
        assert tour == sorted(assigned, key=offline.done_at.get)
        for task, next_high in zip(tour, tour[1:]):
            assert all(offline.done_at[low] <= offline.started_at[next_high] for low in task.cluster)
    assert offline.served == len(instance.all_tasks)
    assert offline.handoffs == 0


# ---- prediction --------------------------------------------------------------

@pytest.mark.parametrize("algorithm", ALGORITHMS)
def test_prediction_preserves_reveal_semantics(algorithm):
    instance = make_instance(width=8, height=3, n_high=2, reveal_prob=1, max_cluster_size=2)
    result = run(instance, m=2, algorithm=algorithm, predictive=True, service_time=2, record=True)

    assert result.predictive
    assert set(itertools.chain.from_iterable(result.plans[0][1])) == set(instance.high_tasks)
    assert set(result.done_at) == set(instance.all_tasks)
    for high in instance.high_tasks:
        for low in high.cluster:
            assert result.revealed_at[low] == result.done_at[high]
            assert result.started_at[low] >= result.revealed_at[low]


def test_predictive_objective_prices_expected_service_and_departure():
    from mrta.prediction import Prediction
    from mrta.problem import ClusterPrior

    grid, depot = Grid(3, 1), (0, 0)
    high = Task(1, (1, 0), "H")
    prior = ClusterPrior(probability=0.5, max_size=1, radius=1)
    prediction = Prediction(grid, depot, prior, [high], service_time=2)

    completion_only = Objective(grid, depot, lam=0, service_time=2, prediction=prediction)
    travel_only = Objective(grid, depot, lam=1, service_time=2, prediction=prediction)
    assert completion_only.tour_cost(depot, 0, [high]) == 1 + 0.5 * 4
    assert travel_only.tour_cost(depot, 0, [high]) == 0.5 * 2 + 0.5 * 4


def test_predictive_insertion_delta_matches_complete_tour_scoring():
    from mrta.prediction import Prediction

    instance = make_instance(width=12, height=5, n_high=4, reveal_prob=1, seed=4)
    prediction = Prediction(instance.grid, instance.depot, instance.cluster_prior,
                            instance.high_tasks, service_time=4)
    objective = Objective(instance.grid, instance.depot, 0.7, service_time=4, prediction=prediction)
    first, inserted, last, _ = instance.high_tasks
    low = Task(100, instance.depot, "L")
    objective.remaining[low] = 2
    tour = [low, first, last]
    position, step = instance.depot, 8
    for candidate in (inserted, Task(101, first.pos, "L")):
        context = objective.insertion_context(position, step, tour)
        for k in range(1, len(tour) + 1):
            delta = objective.insertion_delta(position, step, tour, context, candidate, k)
            expected = (objective.tour_cost(position, step, tour[:k] + [candidate] + tour[k:])
                        - objective.tour_cost(position, step, tour))
            assert delta == pytest.approx(expected)
