import itertools

import pytest

from mrta import ALGORITHMS, Algorithm, Grid, Planner, Task, make_instance, run


def brute_force_cost(planner, starts, tasks):
    """Optimal J over every assignment + ordering (tiny instances only)."""
    m = len(starts)
    best = float("inf")
    for perm in itertools.permutations(tasks):
        for cuts in itertools.combinations_with_replacement(range(len(tasks) + 1), m - 1):
            bounds = (0, *cuts, len(tasks))
            tours = [list(perm[bounds[i]:bounds[i + 1]]) for i in range(m)]
            best = min(best, planner.total_cost(starts, 0, tours))
    return best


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


def test_tour_cost_hand_computed():
    g = Grid(10, 10)
    p = Planner(g, depot=(0, 0), lam=1.0)
    a = Task(0, (3, 0), "H", release=0)
    b = Task(1, (3, 4), "H", release=0)
    # arrivals 3 and 7 -> wait 10; energy 7 out + 7 back = 14
    assert p.tour_cost((0, 0), 0, [a, b]) == 10 + 1.0 * 14


def test_insertion_delta_matches_full_recompute():
    g = Grid(8, 8)
    p = Planner(g, depot=(0, 0), lam=0.7)
    tour = [Task(i, c, "H", release=0) for i, c in enumerate([(2, 1), (5, 5), (1, 6)])]
    new = Task(9, (4, 2), "L", release=3)
    start, t0 = (1, 1), 3
    arr = p.arrivals(start, t0, tour)
    base = p.tour_cost(start, t0, tour)
    for k in range(len(tour) + 1):
        full = p.tour_cost(start, t0, tour[:k] + [new] + tour[k:]) - base
        assert p.insertion_delta(start, t0, tour, arr, new, k) == pytest.approx(full)


@pytest.mark.parametrize("seed", range(5))
def test_planner_near_optimal_on_tiny_instances(seed):
    inst = make_instance(width=6, height=6, n_high=5, reveal_prob=0, seed=seed)
    p = Planner(inst.grid, inst.depot, lam=0.5)
    starts = [inst.depot, inst.depot]
    tours = p.plan(starts, 0, inst.high_tasks)
    assert sorted(t.id for tour in tours for t in tour) == [t.id for t in inst.high_tasks]
    opt = brute_force_cost(p, starts, inst.high_tasks)
    assert p.total_cost(starts, 0, tours) <= 1.10 * opt


@pytest.mark.parametrize("policy", ["replan", "insert"])
def test_simulation_serves_everything_and_reveals_clusters(policy):
    inst = make_instance(n_high=8, reveal_prob=1.0, cluster_size=3, seed=1)
    res = run(inst, m=3, lam=0.5, policy=policy)
    assert res.known == len(inst.all_tasks)          # every cluster was revealed
    assert res.served == res.known
    assert 1 <= res.replans <= 8                     # simultaneous reveals share one replan
    assert res.objective == res.total_wait + 0.5 * res.energy


class AllOnOne(Algorithm):
    """Trivial custom algorithm: every task goes to robot 0 in list order."""
    name = "all_on_one"

    def initial(self, starts, t0, tasks):
        return [list(tasks)] + [[] for _ in starts[1:]]

    def update(self, starts, t, tours, pending, revealed):
        return self.initial(starts, t, pending)


def test_custom_algorithm_class_can_be_passed_to_run():
    inst = make_instance(n_high=5, reveal_prob=1.0, cluster_size=2, seed=4)
    res = run(inst, m=3, policy=AllOnOne)
    assert res.policy == "all_on_one"
    assert res.served == res.known == len(inst.all_tasks)
    assert "all_on_one" not in ALGORITHMS


def test_algorithm_that_drops_tasks_is_rejected():
    class Broken(Algorithm):
        def initial(self, starts, t0, tasks):
            return [[] for _ in starts]

    with pytest.raises(ValueError, match="cover"):
        run(make_instance(n_high=3, seed=0), m=2, policy=Broken)


def test_run_does_not_mutate_instance():
    inst = make_instance(n_high=5, reveal_prob=1.0, seed=2)
    first = run(inst, m=2, policy="replan")
    second = run(inst, m=2, policy="replan")
    assert first.objective == second.objective
    assert all(t.done_at is None for t in inst.all_tasks)


def test_trajectories_are_unit_moves():
    inst = make_instance(n_high=6, reveal_prob=0.5, seed=3)
    res = run(inst, m=2, record=True)
    for traj in res.trajectories:
        for a, b in zip(traj, traj[1:]):
            assert abs(a[0] - b[0]) + abs(a[1] - b[1]) <= 1


def test_horizon_charges_unserved_tasks():
    inst = make_instance(n_high=10, reveal_prob=0, seed=4)
    res = run(inst, m=1, T=5)
    assert res.served < res.known
    assert res.total_wait >= (res.known - res.served) * 5


def test_revealed_task_under_idle_robot_is_served_immediately():
    # Robot 2 idles at the depot; the child task revealed at t=2 is on its cell.
    from mrta import Instance
    child = Task(1, (0, 0), "L")
    parent = Task(0, (2, 0), "H", release=0, hidden_children=[child])
    inst = Instance(Grid(5, 5), depot=(0, 0), high_tasks=[parent])
    res = run(inst, m=2, lam=0.5)
    assert res.served == 2
    assert res.total_wait == 2                     # parent waits 2, child waits 0


def test_robots_return_to_depot_on_the_edge():
    inst = make_instance(n_high=8, reveal_prob=1.0, cluster_size=3, seed=5)
    assert inst.depot[1] == 0                        # depot on the bottom edge
    res = run(inst, m=3, record=True)
    assert res.served == res.known
    assert all(traj[-1] == inst.depot for traj in res.trajectories)
    assert res.mission_end >= res.makespan
    # every move is counted, and nothing extra is charged once robots are home
    assert res.energy == sum(sum(a != b for a, b in zip(tr, tr[1:])) for tr in res.trajectories)


@pytest.mark.parametrize("lam", [-0.1, 1.5])
def test_lambda_must_be_between_0_and_1(lam):
    with pytest.raises(ValueError):
        run(make_instance(n_high=3, seed=0), lam=lam)
