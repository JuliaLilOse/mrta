import dataclasses
import itertools

import pytest

from mrta import ALGORITHMS, Algorithm, Grid, Instance, Objective, Task, make_instance, run
from mrta.algorithms import Greedy, GreedyReassign
from mrta.idle import IDLE_POLICIES, HalfwayHome, PseudoDepot, PseudoDepotUsed, pseudo_depots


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


def test_make_instance_is_reproducible_and_uses_distinct_cells():
    a = make_instance(n_high=8, reveal_prob=1.0, max_cluster_size=3, seed=7)
    b = make_instance(n_high=8, reveal_prob=1.0, max_cluster_size=3, seed=7)
    assert [t.pos for t in a.all_tasks] == [t.pos for t in b.all_tasks]
    cells = [t.pos for t in a.all_tasks]
    assert len(cells) == len(set(cells))
    assert a.depot not in cells
    assert len({t.id for t in a.all_tasks}) == len(a.all_tasks)


def test_sensors_are_spread_along_the_coast_with_clusters_in_their_own_section():
    inst = make_instance(width=80, height=16, n_high=10, reveal_prob=1.0,
                         max_cluster_size=100, cluster_radius=6, seed=3)
    for i, high in enumerate(inst.high_tasks):
        lo, hi = i * 8, (i + 1) * 8                     # 80 columns / 10 sections
        assert lo + 2 <= high.pos[0] < hi - 2            # near the middle of its section
        assert high.cluster                              # reveal_prob = 1
        for low in high.cluster:
            assert lo <= low.pos[0] < hi
            assert inst.grid.dist(high.pos, low.pos) <= 6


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
def test_make_instance_rejects_no_sensors(n_high):
    with pytest.raises(ValueError, match="n_high"):
        make_instance(n_high=n_high)


# ---- objective ---------------------------------------------------------------

def test_tour_cost_hand_computed():
    a = Task(0, (3, 0), "H")
    b = Task(1, (3, 4), "H")
    # arrivals 3 and 7 -> wait 10; energy 7 out + 7 back = 14
    for lam in (0, 0.25, 1):
        p = Objective(Grid(10, 10), depot=(0, 0), lam=lam)
        assert p.tour_cost((0, 0), 0, [a, b]) == pytest.approx((1 - lam) * 10 + lam * 14)


def test_wait_counts_from_time_zero_when_planning_later():
    p = Objective(Grid(10, 10), depot=(0, 0), lam=0)
    task = Task(0, (3, 0), "L")
    # planned at time 5 from the depot: reached at 5 + 3 = 8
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
    assert result.energy == 6
    assert result.total_wait == 20
    assert result.total_start_wait == 10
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
    assert result.energy == 0 and result.total_wait == 3


# ---- greedy ------------------------------------------------------------------

def test_greedy_update_keeps_existing_tours_and_adds_each_task_once():
    greedy = Greedy(Objective(Grid(8, 8), depot=(0, 0), lam=0.5))
    existing = [[Task(0, (2, 2), "H")], []]
    new = [Task(1, (5, 5), "L"), Task(2, (1, 6), "L")]
    tours = greedy.update([(0, 0), (0, 0)], 0, existing, existing[0] + new, new)
    assert served_ids(tours) == [0, 1, 2]
    assert existing == [[existing[0][0]], []]          # input tours are not modified


def test_greedy_reassign_update_replans_all_pending_from_scratch():
    objective = Objective(Grid(8, 8), depot=(0, 0), lam=0.5)
    positions = [(0, 0), (0, 0)]
    old = Task(0, (2, 2), "H")
    new = [Task(1, (5, 5), "L"), Task(2, (1, 6), "L")]
    existing = [[], [old]]                            # a placement greedy would not choose
    tours = GreedyReassign(objective).update(positions, 0, existing, [old] + new, new)
    assert tours == GreedyReassign(objective).initial(positions, 0, [old] + new)
    assert existing == [[], [old]]                    # input tours are not modified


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
    assert res.objective == 0.5 * res.total_wait + 0.5 * res.energy
    assert res.total_wait == sum(res.done_at.values())


def test_low_level_task_waits_from_time_zero():
    # Robot 2 idles at the depot; the child revealed at time 2 is on its cell.
    child = Task(1, (0, 0), "L")
    parent = Task(0, (2, 0), "H", cluster=(child,))
    inst = Instance(Grid(5, 5), depot=(0, 0), high_tasks=[parent])
    res = run(inst, m=2, lam=0.5)
    assert res.done_at == {parent: 2, child: 2}
    assert res.total_wait == 4                       # both wait 2, counted from time 0


def test_handoff_when_another_robot_serves_a_revealed_task():
    # Same setup: robot 0 reveals the child at the sensor, idle robot 1 serves it.
    child = Task(1, (0, 0), "L")
    parent = Task(0, (2, 0), "H", cluster=(child,))
    res = run(Instance(Grid(5, 5), depot=(0, 0), high_tasks=[parent]), m=2, lam=0.5)
    assert res.served_by == {parent: 0, child: 1}
    assert res.discovered_by == {child: 0}
    assert res.revealed_at == {child: 2}             # served the same step it was revealed
    assert res.handoffs == 1
    # With one robot, whoever reveals a task also serves it.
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
    assert sorted(task.id for tour in first_tours for task in tour) == list(range(6))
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
    assert res.energy == sum(sum(a != b for a, b in zip(tr, tr[1:])) for tr in res.trajectories)
    assert res.tour_lengths == [sum(a != b for a, b in zip(tr, tr[1:])) for tr in res.trajectories]


def test_horizon_charges_unserved_tasks_and_the_way_home():
    inst = make_instance(n_high=10, reveal_prob=0, seed=4)
    res = run(inst, m=1, horizon=5, record=True)
    assert res.mission_end == 5
    assert res.served < res.known
    assert res.total_wait >= (res.known - res.served) * 5
    final = res.trajectories[0][-1]
    assert res.energy == 5 + inst.grid.dist(final, inst.depot)   # 5 moves made + the way back
    assert res.tour_lengths == [res.energy]


def test_empty_instance_and_zero_horizon():
    empty = Instance(Grid(3, 3), depot=(0, 0), high_tasks=[])
    res = run(empty, m=2)
    assert (res.objective, res.mission_end, res.served, res.known) == (0, 0, 0, 0)

    res = run(make_instance(n_high=3, seed=0), m=1, horizon=0)
    assert res.served == 0 and res.energy == 0 and res.mission_end == 0


# ---- idle policies -----------------------------------------------------------

def test_loitering_robot_waits_until_every_sensor_is_visited():
    # Depot in the middle of a corridor: robot 0 serves the near sensor at time 2,
    # robot 1 the far one at time 5.
    near, far = Task(0, (3, 0), "H"), Task(1, (10, 0), "H")
    inst = Instance(Grid(11, 1), depot=(5, 0), high_tasks=[near, far])
    loiter = run(inst, m=2, lam=0, idle="loiter", record=True)
    assert loiter.idle == "loiter"
    assert loiter.served_by == {near: 0, far: 1}
    assert loiter.trajectories[0][2:6] == [(3, 0)] * 4      # waits at the sensor until time 5
    assert loiter.trajectories[0][6] == (4, 0)              # then heads home
    assert loiter.trajectories[0][-1] == (5, 0)
    home = run(inst, m=2, lam=0, record=True)
    assert home.idle == "home"
    assert home.trajectories[0][3] == (4, 0)                # heads home straight away


def test_halfway_home_waits_at_fixed_stop_without_extra_return_travel():
    near, far = Task(0, (3, 0), "H"), Task(1, (10, 0), "H")
    inst = Instance(Grid(11, 1), depot=(5, 0), high_tasks=[near, far])
    half = run(inst, m=2, lam=0, idle="halfway_home", record=True)
    home = run(inst, m=2, lam=0, idle="home")
    assert half.done_at == home.done_at
    assert half.energy == home.energy
    assert half.trajectories[0][3:6] == [(4, 0)] * 3
    assert half.trajectories[0][6] == inst.depot


@pytest.mark.parametrize('start', [(0, 0), (0, 1), (5, 0)])
def test_halfway_stop_is_on_shortest_path_even_with_obstacles(start):
    inst = Instance(Grid(6, 4, {(2, 0), (2, 1)}), (5, 0), [Task(0, (0, 3), 'H')])
    policy = HalfwayHome()
    policy.start(inst)
    stop = policy.goals([start], [[]], list(inst.high_tasks))[0]
    d = inst.grid.dist(start, inst.depot)
    assert inst.grid.dist(start, stop) == (d + 1) // 2
    assert inst.grid.dist(start, stop) + inst.grid.dist(stop, inst.depot) == d
    # Repeated calls do not move the target halfway closer each time.
    assert policy.goals([stop], [[]], list(inst.high_tasks))[0] == stop


def test_halfway_home_cancels_and_recomputes_stop_after_work_and_returns_after_exploration():
    sensor = Task(0, (0, 4), 'H')
    inst = Instance(Grid(7, 5), (6, 0), [sensor])
    policy = HalfwayHome()
    policy.start(inst)
    assert policy.goals([(0, 0)], [[]], [sensor]) == {0: (3, 0)}
    assert policy.goals([(3, 0)], [[sensor]], [sensor]) == {}
    assert not policy.stops
    assert policy.goals([(6, 4)], [[]], [sensor]) == {0: (6, 2)}
    low = Task(1, (0, 0), 'L')
    assert policy.goals([(6, 2)], [[]], [low]) == {0: inst.depot}
    policy.start(inst)
    assert not policy.stops


def pseudo_depot_instance():
    """Depot in the middle of the shore, two sensors on each side."""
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


def test_pseudo_depot_keeps_one_robot_per_point_while_its_side_has_unvisited_sensors():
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
    # The left sensors are visited: nothing more can appear there, so its robot goes home.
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


# ---- algorithms --------------------------------------------------------------

class AllOnOne(Algorithm):
    """Trivial custom algorithm: every task goes to robot 0 in list order."""
    name = "all_on_one"

    def initial(self, positions, step, tasks):
        return [list(tasks)] + [[] for _ in positions[1:]]

    def update(self, positions, step, tours, pending, revealed):
        return self.initial(positions, step, pending)


@pytest.mark.parametrize("lam", [0, 0.5, 0.99])
def test_local_search_never_plans_worse_than_greedy(lam):
    inst = make_instance(n_high=12, seed=3)
    objective = Objective(inst.grid, inst.depot, lam)
    positions = [inst.depot, (5, 5), (30, 8)]
    tasks = list(inst.high_tasks)
    greedy = ALGORITHMS["greedy"](objective).initial(positions, 0, tasks)
    improved = ALGORITHMS["greedy_ls"](objective).initial(positions, 0, tasks)
    assert sorted(t.id for tour in improved for t in tour) == sorted(t.id for t in tasks)
    assert objective.total_cost(positions, 0, improved) <= objective.total_cost(positions, 0, greedy)


@pytest.mark.parametrize("lam", [0, 0.5, 1])
def test_extended_local_search_preserves_tasks_and_improves_original_plan(lam):
    inst = make_instance(n_high=8, seed=7)
    obj = Objective(inst.grid, inst.depot, lam)
    pos = [inst.depot, (5, 5), (30, 8)]
    original = ALGORITHMS['greedy_ls'](obj).initial(pos, 12, list(inst.high_tasks))
    before = [list(t) for t in original]
    extended = ALGORITHMS['greedy_ls_extended'](obj)
    improved = extended.improve(pos, 12, original)
    assert original == before  # caller's plan is not mutated
    assert served_ids(improved) == served_ids(original)
    assert obj.total_cost(pos, 12, improved) <= obj.total_cost(pos, 12, original) + 1e-9
    # Stopping means no improving move remains, including the original moves.
    for move in (extended.relocate, extended.two_opt, extended.swap, extended.move_pair):
        trial = [list(t) for t in improved]
        assert not move(pos, 12, trial)
        assert trial == improved


def test_swap_can_exchange_tasks_between_robots():
    obj = Objective(Grid(12, 2), (0, 0), 0.5)
    algo = ALGORITHMS['greedy_ls_extended'](obj)
    near, far = Task(0, (0, 0), 'H'), Task(1, (10, 0), 'L')
    tours = [[far], [near]]
    pos = [(0, 0), (10, 0)]
    before = obj.total_cost(pos, 7, tours)
    assert algo.swap(pos, 7, tours)
    assert tours == [[near], [far]]
    assert obj.total_cost(pos, 7, tours) < before


def test_pair_move_can_escape_a_single_task_local_optimum():
    obj = Objective(Grid(12, 2), (0, 0), 1)
    algo = ALGORITHMS['greedy_ls_extended'](obj)
    tasks = [Task(i, (10, 0), 'L') for i in range(2)]
    pos = [(0, 0), (10, 0)]
    tours = [list(tasks), []]
    # Moving one leaves the source robot's entire detour in place.
    assert not algo.relocate(pos, 0, tours)
    before = obj.total_cost(pos, 0, tours)
    assert algo.move_pair(pos, 0, tours)
    assert tours == [[], tasks]
    assert obj.total_cost(pos, 0, tours) < before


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
