"""Reproduce the Reassign table from the 30 matched scenarios in the study."""
from itertools import pairwise
from statistics import mean

import pandas as pd

from mrta import make_instance, run
from scripts.data.prepare import choose_runs, source_metadata
from scripts.data.study_config import ROOT, study_definition

SERVICE = 60
WEIGHTS = [0.80, 0.50, 0.20]
STEM = 'reassign_evidence'


def mission_measures(result, depot):
    """Separate each robot's final trip home from its earlier travel."""
    if result.served != result.known or not result.trajectories:
        raise ValueError('Expected a completed mission with recorded positions')
    last = {}
    for task, finish in result.done_at.items():
        robot = result.served_by[task]
        last[robot] = max(last.get(robot, 0), finish)

    returns = 0
    for robot, path in enumerate(result.trajectories):
        if path[-1] != depot:
            raise ValueError('A robot did not return to the depot')
        if robot in last:
            # Count moves after the last completion, excluding stationary steps.
            returns += sum(a != b for a, b in pairwise(path[last[robot]:]))

    low = [task for task in result.done_at if task.level == 'L']
    if not low:
        raise ValueError('Low-level task times are undefined for an empty task set')
    return dict(
        other_moves=result.fleet_travel - returns,
        final_return_moves=returns,
        fleet_travel=result.fleet_travel,
        mean_low_discovery=mean(result.revealed_at[t] for t in low),
        mean_discovery_to_completion=mean(result.done_at[t] - result.revealed_at[t] for t in low),
        mean_low_completion=mean(result.done_at[t] for t in low),
        mean_task_completion=result.mean_completion_time,
    )


def replay_missions():
    """Replay only the selected settings, checking the original sweep if present."""
    study = study_definition(services=[SERVICE], lambdas=WEIGHTS)
    study.configurations = study.detailed_configurations = [('greedy_reassign', 'home')]
    study.seeds = list(range(30))
    saved = None
    if study.runs.exists():
        metadata = source_metadata(study)
        runs = choose_runs(pd.read_csv(study.runs), study, metadata)
        if metadata.get('args', {}).get('predictive') or ('predictive' in runs and runs.predictive.any()):
            raise ValueError('Reassign evidence requires prediction off')
        saved = runs.set_index(['seed', 'lam'])

    for seed in study.seeds:
        instance = make_instance(seed=seed, **study.scenario)
        for weight in WEIGHTS:
            result = run(instance, m=study.robots, algorithm='greedy_reassign', idle='home',
                         lam=weight, service_time=SERVICE, horizon=study.horizon,
                         predictive=False, record=True)
            if saved is not None:
                row = saved.loc[seed, weight]
                if (result.fleet_travel != row.fleet_travel or result.known != row.known
                        or result.total_completion_time != row.total_completion_time
                        or result.mission_end != row.mission_end):
                    raise ValueError(f'Replay differs from saved run for seed {seed}, lambda {weight}')
            yield dict(seed=seed, service_time=SERVICE, lam=weight,
                       **mission_measures(result, instance.depot))


def build_reassign_evidence(out):
    missions = pd.DataFrame(replay_missions())
    # Average within each mission first so each scenario has equal weight.
    groups = missions.groupby(['service_time', 'lam'], sort=False)
    values = groups.mean().drop(columns='seed')
    values.insert(0, 'n', groups.size())
    values = values.reset_index()
    out.mkdir(parents=True, exist_ok=True)
    values.to_csv(out / f'{STEM}.csv', index=False)


if __name__ == '__main__':
    build_reassign_evidence(ROOT / 'results/final')
