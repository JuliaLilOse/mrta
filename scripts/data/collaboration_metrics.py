"""Shared export metrics. Completion percentiles use linear interpolation."""
from collections import defaultdict
from math import floor, ceil

from mrta import make_instance

# Columns of an exported run row that rebuild its scenario with make_instance.
INSTANCE_COLUMNS = ('seed', 'width', 'height', 'n_high', 'reveal_prob', 'max_cluster_size',
                    'cluster_radius')


def instance_of(row):
    """Rebuild the scenario an exported run row was made from."""
    return make_instance(**{k: row[k] if k == 'reveal_prob' else int(row[k])
                            for k in INSTANCE_COLUMNS})


def result_metrics(result, instance):
    """Final-run metrics shared by the viewer and CSV analysis; no GUI dependency."""
    row = dict(mean_wait=result.mean_wait, total_wait=result.total_wait,
               energy=result.energy, objective=result.objective,
               mean_energy=result.energy / len(result.tour_lengths) if result.tour_lengths else 0,
               max_energy=max(result.tour_lengths, default=0))
    robots = []
    for i, length in enumerate(result.tour_lengths):
        completed = [t for t, robot in result.served_by.items() if robot == i]
        robots.append(dict(robot=i + 1, tour_length=length,
                           high_tasks=sum(t.level == 'H' for t in completed),
                           completion_time=max((result.done_at[t] for t in completed), default=None)))
    tasks = [dict(task=t.id, level=t.level, wait=at, robot=result.served_by[t] + 1)
             for t, at in result.done_at.items()]
    enrich(row, robots, tasks, instance)
    lows = [t for t in tasks if t['level'] == 'L']
    row['handoff_rate'] = (sum(t['robot'] != t['discovered_by'] for t in lows) / len(lows)
                           if lows and row['metrics_complete'] else None)
    row['robot_work'] = robots
    row['mission_complete'] = row['metrics_complete'] and (
        not result.trajectories or all(path[-1] == instance.depot for path in result.trajectories))
    return row


def enrich(row, robots, tasks, instance):
    parents = {low.id: high.id for high in instance.high_tasks for low in high.cluster}
    by_id = {int(t['task']): t for t in tasks}
    complete = len(by_id) == len(instance.all_tasks)
    clusters = defaultdict(set)
    counts = defaultdict(lambda: [0, 0])
    for t in tasks:
        low = t['level'] == 'L'
        parent = parents[int(t['task'])] if low else None
        discoverer = int(by_id[parent]['robot']) if low else None
        t.update(cluster_id=parent, discovered_by=discoverer)
        if low:
            robot = int(t['robot'])
            clusters[parent].add(robot)
            counts[robot][int(robot != discoverer)] += 1
    eligible = [h for h in instance.high_tasks if len(h.cluster) >= 2]
    shared = sum(len(clusters[h.id]) >= 2 for h in eligible)
    times = sorted(float(t['wait']) for t in tasks)
    at = .9 * (len(times) - 1)
    p90 = times[floor(at)] + (at-floor(at))*(times[ceil(at)]-times[floor(at)]) if times else None
    row.update(metrics_complete=complete, eligible_clusters=len(eligible),
               shared_clusters=shared if complete else None,
               shared_cluster_rate=shared/len(eligible) if complete and eligible else None,
               p90_completion=p90 if complete else None,
               max_completion=max(times) if complete and times else None)
    for robot in robots:
        own, other = counts[int(robot['robot'])]
        robot.update(low_tasks=own+other, own_discovered_tasks=own, other_discovered_tasks=other)
