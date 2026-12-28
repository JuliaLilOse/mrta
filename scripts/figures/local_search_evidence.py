"""Replay the detailed Local Search study with Home and prediction off/on."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

import pandas as pd

from mrta import LAMBDAS, make_instance, run

FINAL = Path(__file__).resolve().parents[2] / 'results/final'
DEPLOYMENT = '04_initial_deployment'
COLLABORATION = '05_collaboration'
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


def table(caption, label, layout, rows):
    return '\n'.join([
        r'\begin{table}[t]',
        r'    \caption{' + caption + '}',
        r'    \label{tab:' + label + '}',
        r'    \centering',
        r'    \footnotesize',
        r'    \setlength{\tabcolsep}{3.5pt}',
        r'    \renewcommand{\arraystretch}{1.15}',
        r'    \begin{tabular}{@{}' + layout + '@{}}',
        r'        \hline',
        *('        ' + row for row in rows),
        r'        \hline',
        r'    \end{tabular}',
        r'\end{table}', '',
    ])


def deployment_table(values):
    rows = [r' & Prediction off & \multicolumn{3}{c@{}}{Prediction on} \\',
            r'$\lambda$ & All service times & $s=0$ & $s=20$ & $s=60$ \\',
            r'\hline']
    for lam, group in values.groupby('lam'):
        means = group.set_index(['prediction', 'service_time']).initially_assigned
        if means.loc[False].nunique() != 1:
            raise ValueError('Cannot combine service times without prediction')
        counts = [means.loc[False, 0], *(means.loc[True, s] for s in SERVICES)]
        rows.append(f'{lam:.2f} & ' + ' & '.join(f'{v:.2f}' for v in counts) + r' \\')
    return table(r'Mean number of robots initially assigned tasks by Local Search '
                 r'with Home over 30 scenarios. Service time $s$ is in steps.',
                 'initial-deployment', 'rrrrr', rows)


def collaboration_table(values):
    means = values.set_index('prediction')
    rows = [r'Measure & Prediction off & Prediction on \\', r'\hline']
    for label, key, digits in [
            ('Robots initially assigned', 'initially_assigned', 2),
            ('Robots completing tasks', 'robots_serving', 2),
            (r'Cross-robot pickups (\%)', 'pickup_pct', 1),
            (r'Shared clusters (\%)', 'shared_pct', 1),
            ('Mean completion time (steps)', 'mean_task_completion', 1),
            ('Fleet travel (moves)', 'fleet_travel', 1)]:
        cells = [f'{means.at[p, key]:.{digits}f}' for p in (False, True)]
        rows.append(label + ' & ' + ' & '.join(cells) + r' \\')
    return table(r'Local Search with Home at $\lambda=0.80$ and a service time '
                 r'of 60 steps. Values are means over 30 matched scenarios.',
                 'collaboration', 'lrr', rows)


def write_tables(missions, out):
    groups = missions.groupby(['lam', 'prediction', 'service_time'])
    values = groups.mean(numeric_only=True).drop(columns='seed')
    values.insert(0, 'n', groups.size())
    values = values.reset_index()
    deployment = values[['lam', 'prediction', 'service_time', 'n', 'initially_assigned']]
    collaboration = values[(values.lam == 0.8) & (values.service_time == 60)]
    out.mkdir(parents=True, exist_ok=True)
    for stem, data, render in [(DEPLOYMENT, deployment, deployment_table),
                               (COLLABORATION, collaboration, collaboration_table)]:
        latex = render(data)
        data.to_csv(out / f'{stem}.csv', index=False)
        (out / f'{stem}.tex').write_text(latex, encoding='utf-8')


def build_local_search_evidence(out=FINAL):
    # Keep Matplotlib out of the simulation workers.
    from scripts.figures.local_search_deployment import deployment_values, draw_deployment

    missions = replay()
    write_tables(missions, out)
    values = deployment_values(missions)
    values.to_csv(out / 'deployment_values.csv', index=False)
    draw_deployment(values, out)


if __name__ == '__main__':
    build_local_search_evidence()
