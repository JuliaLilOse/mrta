"""Replay the detailed Local Search study with Home and prediction off/on."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

import pandas as pd

from mrta import LAMBDAS, make_instance, run

FINAL = Path(__file__).resolve().parents[2] / 'results/final'
COLLABORATION = 'collaboration_evidence'
SERVICES = (0, 20, 60)


def workload_shares(result):
    """Return each robot's workload and cross-robot pickups as percentages of all tasks."""
    tasks = Counter(result.served_by.values())
    pickups = Counter(result.served_by[task] for task, finder in result.discovered_by.items()
                      if result.served_by[task] != finder)
    robots = sorted(range(len(result.tour_lengths)), key=lambda i: (-tasks[i], i))
    return [(100 * tasks[i] / result.served, 100 * pickups[i] / result.served)
            for i in robots]


def mission(settings):
    seed, service, lam, predictive = settings
    instance = make_instance(seed=seed, n_high=30)
    result = run(instance, m=8, lam=lam, horizon=10000, algorithm='greedy_ls',
                 idle='home', record=True, service_time=service, predictive=predictive)
    if result.served != len(instance.all_tasks) or any(
            path[-1] != instance.depot for path in result.trajectories):
        raise ValueError(f'Incomplete mission: {settings}')
    eligible = [h.cluster for h in instance.high_tasks if len(h.cluster) >= 2]
    shared = sum(len({result.served_by[t] for t in cluster}) >= 2 for cluster in eligible)
    return dict(seed=seed, service_time=service, lam=lam, prediction=predictive,
                initially_assigned=sum(bool(tour) for tour in result.plans[0][1]),
                robots_serving=len(set(result.served_by.values())),
                workload=workload_shares(result),
                pickup_pct=100 * result.handoffs / len(result.discovered_by),
                shared_pct=100 * shared / len(eligible),
                mean_task_completion=result.mean_completion_time,
                fleet_travel=result.fleet_travel)


def replay():
    cases = product(range(30), SERVICES, LAMBDAS, (False, True))
    with ProcessPoolExecutor(max_workers=8) as pool:
        return pd.DataFrame(pool.map(mission, cases, chunksize=3))


def write_collaboration_evidence(missions, out):
    groups = missions.groupby(['lam', 'prediction', 'service_time'])
    values = groups.mean(numeric_only=True).drop(columns='seed')
    values.insert(0, 'n', groups.size())
    values = values.reset_index()
    collaboration = values[(values.lam == 0.8) & (values.service_time == 60)]
    out.mkdir(parents=True, exist_ok=True)
    collaboration.to_csv(out / f'{COLLABORATION}.csv', index=False)


def build_local_search_evidence(out=FINAL):
    # Keep Matplotlib out of the simulation workers.
    from scripts.figures.local_search_deployment import deployment_values, draw_deployment

    missions = replay()
    write_collaboration_evidence(missions, out)
    values = deployment_values(missions)
    values.to_csv(out / 'deployment_values.csv', index=False)
    draw_deployment(values, out)


if __name__ == '__main__':
    build_local_search_evidence()
