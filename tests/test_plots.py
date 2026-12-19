"""Check the data and visual encodings in the main and supplementary figures."""
from itertools import product

from matplotlib.axes import Axes
from matplotlib.figure import Figure
import numpy as np
import pandas as pd
import pytest

from scripts.data.study_config import ALGORITHM_COLORS, PREDICTION_COLORS, series_for
from scripts.figures import presentation_tradeoffs as paper
from scripts.figures.mission_collaboration import collaboration_values, draw_planner
from scripts.figures.plot import (
    draw_boxes,
    draw_collaboration,
    draw_tradeoff,
    paired_service_comparisons,
    ranked_task_values,
    ranked_travel_values,
)

SERVICES = (0, 20, 60)
POLICIES = ('home', 'pseudo_depot', 'pseudo_depot_used')
BASELINES = {
    'greedy': 'offline_greedy',
    'greedy_ls': 'offline_ls',
    'greedy_reassign': 'offline_greedy',
}


def robot_work(*missions):
    return pd.DataFrame([
        dict(seed=seed, service_time=service, robots=len(work), algorithm='greedy',
             idle='home', lam=.5, robot=robot, solid=solid, pickups=pickups, travel=travel)
        for seed, service, work in missions
        for robot, solid, pickups, travel in work
    ])


@pytest.fixture
def ranked_work():
    # In seed 0, robots 1 and 2 tie on task count and arrive in reverse ID order.
    return robot_work(
        (0, 20, [(2, 1, 2, 90), (1, 3, 0, 10), (3, 0, 0, 0)]),
        (1, 20, [(3, 0, 0, 0), (2, 2, 0, 40), (1, 0, 4, 60)]),
    )


def test_ranked_task_counts_keep_idle_robots_ties_and_pickups(ranked_work):
    values = ranked_task_values(ranked_work.drop(columns='travel')).sort_values('rank')
    np.testing.assert_allclose(values.solid, [1.5, 1.5, 0])
    np.testing.assert_allclose(values.pickups, [2, 1, 0])
    assert values.scenarios.eq(2).all()
    assert (values.solid + values.pickups).sum() == 6


def test_aligned_travel_follows_task_identity(ranked_work):
    values = ranked_task_values(ranked_work).sort_values('rank')
    # Robot 1 wins the tie in seed 0 despite travelling less.
    np.testing.assert_allclose(values.travel, [35, 65, 0])
    assert values.travel.sum() == 100


def test_mission_collaboration_averages_rates_before_plotting(ranked_work, tmp_path, saved_figures):
    runs = ranked_work.drop_duplicates('seed').assign(known=6, n_high=[3, 2])
    values = collaboration_values(runs, ranked_work)
    # Mean of 2/3 and 4/4, rather than 6/7 across pooled tasks.
    np.testing.assert_allclose(values.pickup_rate_pct, 100 * (2/3 + 1) / 2)
    assert values.mean_robots_used.eq(2).all()
    draw_planner(values, 'Greedy', (10, 100), tmp_path)
    stem = '02_mission_collaboration_greedy'
    fig = saved_figures[f'{stem}.pdf']
    assert saved_figures[f'{stem}.svg'] is saved_figures[f'{stem}.png'] is fig
    assert fig.get_suptitle() == 'Greedy Mission Collaboration'
    tasks, travel = fig.axes
    assert [t.get_text() for t in tasks.texts] == ['83%', 'pickup rate']
    assert [t.get_text() for t in travel.texts] == ['2.0', 'mean robots used']
    assert sum(p.get_height() for p in tasks.patches if p.get_hatch()) == 3
    assert [p.get_height() for p in travel.patches] == [35, 65]
    assert tasks.patches[0].get_facecolor() == travel.patches[0].get_facecolor()


@pytest.mark.parametrize('rank', [ranked_task_values, ranked_travel_values])
def test_participation_averages_active_robots_across_scenarios(rank):
    data = robot_work(
        (0, 20, [(1, 0, 1, 10), (2, 0, 0, 10), (3, 0, 0, 10)]),
        (1, 20, [(1, 0, 1, 10), (2, 0, 1, 10), (3, 0, 1, 10)]),
    )
    values = rank(data).sort_values('rank')
    np.testing.assert_allclose(values.used_fraction, [1, .5, .5])
    assert values.used_fraction.sum() == 2


@pytest.fixture
def service_records():
    return robot_work(
        (0, 0,  [(1, 4, 0, 1), (2, 3, 0, 1), (3, 1, 2, 8)]),
        (0, 20, [(1, 6, 0, 2), (2, 2, 0, 2), (3, 0, 2, 6)]),
        (1, 0,  [(1, 5, 1, 6), (2, 3, 0, 3), (3, 1, 0, 1)]),
        (1, 20, [(1, 1, 2, 1), (2, 1, 2, 2), (3, 4, 0, 7)]),
    ).sample(frac=1, random_state=4)


def test_service_changes_pair_by_seed_and_follow_the_two_busiest_robots(service_records):
    _, pairs, summary = paired_service_comparisons(service_records, {'services': [0, 20]})
    metrics = ['work_concentration', 'travel_concentration', 'pickup_share']
    # The busiest robots' share of travel rises from 20% to 40% in seed 0
    # and falls from 90% to 80% in seed 1.
    changes = pairs.set_index('seed').sort_index()
    assert changes.index.tolist() == [0, 1]
    assert changes.baseline_service_time.eq(0).all()
    np.testing.assert_allclose(changes[metrics], [[10, 20, 0], [-20, -10, 30]])
    assert summary.valid_pairs.eq(2).all()
    np.testing.assert_allclose(summary.set_index('metric').loc[metrics, 'mean'], [-5, 5, 15])


@pytest.mark.parametrize('mismatch', ['missing', 'different_seed'])
def test_service_comparison_rejects_unmatched_scenarios(service_records, mismatch):
    scenario = service_records.service_time.eq(20) & service_records.seed.eq(1)
    if mismatch == 'missing':
        service_records = service_records[~scenario]
    else:
        service_records.loc[scenario, 'seed'] = 2
    with pytest.raises(ValueError, match='paired service'):
        paired_service_comparisons(service_records, {'services': [0, 20]})


def test_zero_travel_only_excludes_pairs_from_travel_concentration(service_records):
    data = service_records.assign(travel=0)
    _, _, summary = paired_service_comparisons(data, {'services': [0, 20]})
    assert summary.set_index('metric').valid_pairs.to_dict() == {
        'travel_concentration': 0, 'work_concentration': 2, 'pickup_share': 2,
    }


def test_single_service_has_empty_comparisons_with_headers(service_records):
    data = service_records[service_records.service_time.eq(20)]
    _, pairs, summary = paired_service_comparisons(data, {'services': [20]})
    assert pairs.empty and 'baseline_service_time' in pairs
    assert summary.empty and 'valid_pairs' in summary


@pytest.fixture
def saved_figures(monkeypatch):
    """Keep the figures for inspection after the plotting functions save and close them."""
    figures = {}
    save = Figure.savefig

    def capture(fig, path, **kwargs):
        save(fig, path, **kwargs)
        figures[path.name] = fig

    monkeypatch.setattr(Figure, 'savefig', capture)
    return figures


@pytest.fixture
def paper_points():
    """Give each of the 22 configurations a distinct curve at each service time."""
    rows = []
    algorithms = [*BASELINES, 'offline_greedy', 'offline_ls']
    # Shuffled λ values with both minima inside the curve.
    points = [(.8, 530, 66), (0, 560, 64), (.99, 550, 70), (.5, 540, 60)]
    for service, algorithm in product(SERVICES, algorithms):
        policies = POLICIES if algorithm in BASELINES else ('home',)
        for idle, predictive in product(policies, (False, True)):
            offset = len(rows)
            for lam, travel, completion in points:
                rows.append(dict(service_time=service, algorithm=algorithm, idle=idle,
                                 predictive=predictive, lam=lam, travel=travel + offset,
                                 completion=completion + service + offset / 10,
                                 travel_sd=3, completion_sd=2))
    return pd.DataFrame(rows)


def assert_paper_panel(ax, panel, *, inset=False):
    groups = panel.sort_values('lam').groupby(['algorithm', 'idle', 'predictive'])
    expected = sorted(
        (tuple(curve.travel), tuple(curve.completion), '--' if predictive else '-',
         (PREDICTION_COLORS if predictive else ALGORITHM_COLORS)[algo] if idle == 'home'
         else paper.DEPOT_COLORS[idle])
        for (algo, idle, predictive), curve in groups
    )
    actual = sorted(
        (tuple(line.get_xdata()), tuple(line.get_ydata()), line.get_linestyle(), line.get_color())
        for line in ax.lines
    )
    assert actual == expected
    assert all(line.get_marker() == 'None' for line in ax.lines)
    if inset:
        return

    assert ax.get_yscale() == 'log'
    assert len(ax.containers) == groups.ngroups


def test_five_algorithms_use_home_without_prediction(paper_points, saved_figures, tmp_path):
    settings = dict(services=SERVICES, robots=8, seeds=[0, 1])
    paper.draw_five_algorithms(paper_points, settings, tmp_path)
    fig = saved_figures['01_tradeoff_five_algorithms.png']
    assert saved_figures['01_tradeoff_five_algorithms.svg'] is fig
    assert fig.axes[0].get_gridspec().get_geometry() == (1, 3)
    assert [text.get_text() for text in fig.legends[0].get_texts()] == [
        'Offline Greedy', 'Offline Local Search', 'Greedy', 'Local Search', 'Reassign',
    ]

    home = paper_points[paper_points.idle.eq('home') & ~paper_points.predictive]
    for ax, service in zip(fig.axes, SERVICES, strict=True):
        panel = home[home.service_time.eq(service)]
        assert_paper_panel(ax, panel)
        inset, = ax.child_axes
        assert_paper_panel(inset, panel, inset=True)


def test_six_configurations_show_full_home_curves(paper_points, saved_figures, tmp_path):
    settings = dict(services=SERVICES, robots=8, seeds=[0, 1])
    paper.draw_six_configurations(paper_points, settings, tmp_path)
    fig = saved_figures['01_tradeoff_six_configurations.png']
    assert saved_figures['01_tradeoff_six_configurations.svg'] is fig
    assert fig.axes[0].get_gridspec().get_geometry() == (1, 3)
    assert all('SD' not in text.get_text() for text in fig.texts)
    expected = {
        'Local Search': ('greedy_ls', False),
        'Local Search + prediction': ('greedy_ls', True),
        'Offline Local Search': ('offline_ls', False),
        'Greedy + prediction': ('greedy', True),
        'Reassign': ('greedy_reassign', False),
        'Reassign + prediction': ('greedy_reassign', True),
    }
    assert [text.get_text() for text in fig.legends[0].get_texts()] == list(expected)
    home = paper_points[paper_points.idle.eq('home')]
    for ax, service in zip(fig.axes, SERVICES, strict=True):
        assert ax.get_yscale() == 'log'
        assert not ax.child_axes and not ax.containers
        assert len({line.get_color() for line in ax.lines}) == 6
        panel = home[home.service_time.eq(service)]
        for line, (algo, predictive) in zip(ax.lines, expected.values(), strict=True):
            curve = panel[panel.algorithm.eq(algo) & panel.predictive.eq(predictive)].sort_values('lam')
            np.testing.assert_allclose(line.get_xydata(), curve[['travel', 'completion']])
            assert line.get_color() == (PREDICTION_COLORS if predictive else ALGORITHM_COLORS)[algo]
            assert line.is_dashed() == predictive
            assert line.get_marker() == 'None'


def test_nine_panels_use_the_matching_offline_baseline(paper_points, saved_figures, tmp_path):
    settings = dict(services=SERVICES, robots=8, seeds=[0, 1])
    paper.draw_nine_panels(paper_points, settings, tmp_path)
    fig = saved_figures['01_tradeoff_offline_baselines_slide.png']
    assert saved_figures['01_tradeoff_offline_baselines_slide.svg'] is fig
    assert fig.axes[0].get_gridspec().get_geometry() == (3, 3)
    labels = [text.get_text() for text in fig.legends[0].get_texts()]
    assert labels == ['Pseudo-depot', 'Prediction off', 'Prediction on']

    shown = paper_points[paper_points.idle.isin(['home', 'pseudo_depot'])]
    for ax, (planner, service) in zip(fig.axes, product(BASELINES, SERVICES), strict=True):
        algorithms = [planner, BASELINES[planner]]
        panel = shown[shown.service_time.eq(service)]
        assert_paper_panel(ax, panel[panel.algorithm.isin(algorithms)])


def test_paper_whiskers_span_one_standard_deviation_on_each_axis():
    ax = Figure().subplots()
    point = pd.DataFrame([dict(lam=.5, travel=500, completion=60, travel_sd=30, completion_sd=5)])
    paper.draw_line(ax, point, 'black')
    bars, = ax.containers
    horizontal, vertical = bars.lines[2]
    np.testing.assert_allclose(horizontal.get_segments(), [[[470, 60], [530, 60]]])
    np.testing.assert_allclose(vertical.get_segments(), [[[500, 55], [500, 65]]])


def test_service_axes_fit_their_own_ranges_without_clipping_whiskers(tmp_path, saved_figures):
    settings = dict(services=[0, 20], lambdas=[0, .5], robots=2, seeds=[0, 1])
    stats = pd.DataFrame([
        dict(service_time=service, algorithm='greedy', idle='home', lam=lam,
             travel=travel, completion=50, travel_sd=10, completion_sd=5)
        for service, choices in [(0, [100, 150]), (20, [1000, 1200])]
        for lam, travel in zip(settings['lambdas'], choices)
    ])
    draw_tradeoff(stats, series_for([('greedy', 'home')]), settings, tmp_path)
    axes = saved_figures['01_tradeoff.png'].axes
    for ax, service in zip(axes, settings['services'], strict=True):
        panel = stats[stats.service_time.eq(service)]
        left = (panel.travel - panel.travel_sd).min()
        right = (panel.travel + panel.travel_sd).max()
        low, high = ax.get_xlim()
        assert low < left and right < high
        assert high - low < 1.2 * (right - left)
    assert not axes[0].get_shared_x_axes().joined(*axes)


@pytest.mark.parametrize('values, mean, median, visible_max', [
    ([0, 0, 0, 0, 100], 20, 0, 20),
    ([0, 1, 2, 3, 4], 2, 2, 4),
], ids=['outlier', 'full-whiskers'])
def test_boxplots_show_means_and_whiskers_and_hide_medians(
        tmp_path, monkeypatch, values, mean, median, visible_max):
    captured = []
    boxplot = Axes.boxplot

    def capture(ax, *args, **kwargs):
        artists = boxplot(ax, *args, **kwargs)
        captured.append(artists)
        return artists

    monkeypatch.setattr(Axes, 'boxplot', capture)
    data = pd.DataFrame(dict(seed=0, service_time=0, algorithm='greedy',
                             idle='home', lam=.5, value=values))
    settings = dict(services=[0], lambdas=[.5], robots=1, seeds=[0])
    series = series_for([('greedy', 'home')])
    stats = draw_boxes(data, 'value', 'example', 'Example', 'Value', '', settings, series, tmp_path)
    artists, = captured
    assert stats[0]['mean'] == mean and stats[0]['median'] == median
    assert artists['means'][0].get_ydata()[0] == mean
    assert not artists['medians'][0].get_visible()
    assert not artists['fliers']

    low, high = artists['means'][0].axes.get_ylim()
    assert low <= 0 and visible_max < high <= visible_max + 1
    for line in artists['whiskers'] + artists['caps'] + artists['means']:
        assert all(low <= value <= high for value in line.get_ydata())


def test_single_setting_mean_can_lie_outside_middle_fifty_percent(tmp_path, saved_figures):
    summary = pd.DataFrame([dict(algorithm='greedy', idle='home', service_time=0, lam=.5,
                                 metric='collaboration', mean=20, median=0, q1=0, q3=0)])
    settings = dict(services=[0], lambdas=[.5], robots=2, seeds=list(range(5)))
    draw_collaboration(summary, 'collaboration', 'Pickups', '', 'Pickup rate (%)', settings,
                       series_for([('greedy', 'home')]), tmp_path)
    ax, = saved_figures['collaboration.png'].axes
    point, = ax.lines
    np.testing.assert_allclose(point.get_ydata(), [20])
