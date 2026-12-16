"""Shared export metrics. Completion percentiles use linear interpolation."""
from collections import defaultdict
from math import floor, ceil


def result_metrics(result, instance):
    """Summarize completion times across tasks and tour lengths across robots."""
    row = dict(mean_completion_time=result.mean_completion_time,
               total_completion_time=result.total_completion_time,
               fleet_travel=result.fleet_travel, objective=result.objective,
               mean_tour_length=result.fleet_travel / len(result.tour_lengths) if result.tour_lengths else 0,
               max_tour_length=max(result.tour_lengths, default=0))
    robots = []
    for i, length in enumerate(result.tour_lengths):
        completed = [t for t, robot in result.served_by.items() if robot == i]
        robots.append(dict(robot=i + 1, tour_length=length,
                           high_tasks=sum(t.level == 'H' for t in completed),
                           completion_time=max((result.done_at[t] for t in completed), default=None)))
    tasks = [dict(task=t.id, level=t.level, completion_time=at, robot=result.served_by[t] + 1)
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
    times = sorted(float(t['completion_time']) for t in tasks)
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
