"""Shared display names and settings; raw dataset IDs remain unchanged."""
from dataclasses import dataclass, field
import json
from pathlib import Path

OFFLINE_BASELINE = ('offline_greedy', 'home')
KEYS = ['seed', 'service_time', 'robots', 'algorithm', 'idle', 'lam']
ALGORITHM_NAMES = {'greedy': 'Greedy', 'greedy_reassign': 'Reassign', 'greedy_ls': 'Local search',
                   'offline_greedy': 'Offline Greedy'}
POLICY_NAMES = {'home': 'home', 'pseudo_depot': 'pseudo-depot',
                'pseudo_depot_used': 'pseudo-depot (used only)'}
COLORS = {
    ('greedy', 'home'): '#7b8490',
    ('greedy', 'pseudo_depot'): '#42a3ad',
    ('greedy', 'pseudo_depot_used'): '#9c8b50',
    ('greedy_reassign', 'home'): '#2577bc',
    ('greedy_reassign', 'pseudo_depot'): '#269d87',
    ('greedy_reassign', 'pseudo_depot_used'): '#9865b4',
    ('greedy_ls', 'home'): '#d47933',
    ('greedy_ls', 'pseudo_depot'): '#bd5070',
    ('greedy_ls', 'pseudo_depot_used'): '#748f41',
    ('offline_greedy', 'home'): '#6342a6',
    ('offline_greedy', 'pseudo_depot'): '#33765e',
    ('offline_greedy', 'pseudo_depot_used'): '#ad5647',
}
STYLES = {'home': '-', 'pseudo_depot': '--', 'pseudo_depot_used': ':'}
MARKERS = {'greedy': 'o', 'greedy_reassign': 's', 'greedy_ls': '^', 'offline_greedy': 'D'}


def configuration_name(algorithm, idle):
    return f'{ALGORITHM_NAMES[algorithm]} + {POLICY_NAMES[idle]}'


ALL_SERIES = [(a, i, configuration_name(a, i), COLORS[a, i], STYLES[i], MARKERS[a])
              for a in ALGORITHM_NAMES for i in POLICY_NAMES]
SELECTED_PAIRS = [('greedy', 'home'), ('greedy_reassign', 'home'),
                  ('greedy_reassign', 'pseudo_depot'), ('greedy_reassign', 'pseudo_depot_used'),
                  ('greedy_ls', 'home'), ('greedy_ls', 'pseudo_depot')]
SERIES = [next(s for s in ALL_SERIES if s[:2] == pair) for pair in SELECTED_PAIRS]

MEAN_COMPLETION = 'Mean task completion time'
TOTAL_TRAVEL = 'Total fleet tour length (moves)'
PICKUP_RATE = 'Cross-robot pickup rate (%)'

ROOT = Path(__file__).resolve().parents[2]


def series_for(pairs):
    lookup = {s[:2]: s for s in ALL_SERIES}
    try:
        return [lookup[tuple(pair)] for pair in pairs]
    except KeyError as exc:
        raise ValueError(f'Unknown algorithm/policy combination: {exc.args[0]}') from exc


@dataclass
class Study:
    runs: Path
    tasks: Path
    robot_records: Path
    output: Path
    metadata: Path
    robots: int | None = None
    services: list | None = None
    lambdas: list | None = None
    seeds: list | None = None
    configurations: list | None = None
    detailed_configurations: list | None = None
    horizon: int | None = None
    alpha: float | None = None
    scenario: dict = field(default_factory=dict)
    allow_missing_alpha: bool = False
    name: str = 'Study'
    tradeoff_source: Path | None = None
    offline_baseline_source: Path | None = None

    @property
    def prepared(self):
        return self.output / 'prepared'

    @property
    def final(self):
        return self.output / 'final'


def study_definition(study=None, out=None, robots=None, services=None, lambdas=None, alpha=None):
    """A folder uses collector exports; a JSON file can map historical sources.

    JSON paths are relative to the JSON file. Explicit CLI paths are relative to
    the working directory. Default selection lives in studies/current.json.
    """
    path = Path(study).resolve() if study else ROOT / 'studies/current.json'
    if path.is_dir():
        spec, base = {}, path
        defaults = dict(runs='runs.csv', tasks='tasks.csv', robot_records='robots.csv',
                        metadata='meta.json', output='analysis')
    else:
        spec = json.loads(path.read_text())
        allowed = set(Study.__dataclass_fields__)
        if set(spec) - allowed:
            raise ValueError(f'Unknown study settings: {sorted(set(spec)-allowed)}')
        base = path.parent
        defaults = dict(runs='runs.csv', tasks='tasks.csv', robot_records='robots.csv',
                        metadata='meta.json', output='analysis')
    values = dict(spec)
    for key, default in defaults.items():
        values[key] = (base / values.get(key, default)).resolve()
    for key in ('tradeoff_source', 'offline_baseline_source'):
        if values.get(key) is not None:
            values[key] = (base / values[key]).resolve()
    values.setdefault('name', path.stem if path.is_file() else path.name)
    result = Study(**values)
    if out is not None:
        result.output = Path(out).resolve()
    for key, value in [('robots', robots), ('services', services), ('lambdas', lambdas), ('alpha', alpha)]:
        if value is not None:
            setattr(result, key, value)
    if result.robots is not None and (not isinstance(result.robots, int) or result.robots < 1):
        raise ValueError('robots must be a positive integer')
    if result.horizon is not None and (not isinstance(result.horizon, int) or result.horizon < 1):
        raise ValueError('horizon must be a positive integer')
    if result.alpha is not None and not 0 <= result.alpha <= 1:
        raise ValueError('alpha must be between 0 and 1')
    for key in ['configurations', 'detailed_configurations']:
        pairs = getattr(result, key)
        if pairs is not None:
            if not pairs or any(len(p) != 2 for p in pairs) or len({tuple(p) for p in pairs}) != len(pairs):
                raise ValueError(f'{key} must contain distinct algorithm/policy pairs')
            series_for(pairs)
    for key in ['services', 'lambdas', 'seeds']:
        values = getattr(result, key)
        if values is not None:
            if not values or len(set(values)) != len(values):
                raise ValueError(f'{key} must contain distinct values')
            if key == 'lambdas' and not all(isinstance(v, (int,float)) and 0 <= v <= 1 for v in values):
                raise ValueError('lambda values must be between 0 and 1')
            if key != 'lambdas' and not all(isinstance(v, int) and v >= 0 for v in values):
                raise ValueError(f'{key} must contain nonnegative integers')
    if lambdas is not None or alpha is not None:
        result.tradeoff_source = None
    sources = {result.runs, result.tasks, result.robot_records, result.metadata}
    outputs = {result.prepared / n for n in ['runs.csv','tasks.csv','robots.csv','meta.json']}
    outputs |= {result.final / n for n in ['tradeoff_values.csv','boxplot_values.csv',
                                         'collaboration_values.csv','manifest.json','README.md']}
    if sources & outputs:
        raise ValueError('Output paths overlap source records; choose another --out directory')
    return result


def add_study_arguments(parser, filters=True):
    parser.add_argument('--study', help='Collector output folder or study JSON file; defaults to studies/current.json')
    parser.add_argument('--out', help='Analysis output folder (contains prepared/ and final/)')
    if filters:
        parser.add_argument('--robots', type=int, help='Select one fleet size when the input contains several')
        parser.add_argument('--services', type=int, nargs='+', help='Select service durations; defaults to all in the study')
        parser.add_argument('--lambdas', type=float, nargs='+', help='Select lambda values; defaults to all in the study')
        parser.add_argument('--alpha', type=float, help='Select one pseudo-depot alpha when the input contains several')


def study_from_args(args):
    return study_definition(args.study, args.out, getattr(args,'robots',None),
                            getattr(args,'services',None), getattr(args,'lambdas',None), getattr(args,'alpha',None))
