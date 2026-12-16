"""Plot paired prediction effects for the separate algorithm trade-off study."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd

from scripts.data.prepare import normalize_run_columns
from scripts.figures.algorithm_tradeoffs import OUTPUT, REFERENCES
from scripts.data.study_config import ALGORITHM_COLORS, ALGORITHM_NAMES, KEYS, POLICY_NAMES, STYLES

METRICS = {'fleet_travel': 'Fleet travel (moves)', 'mean_completion_time': 'Mean completion time'}
SETTINGS = ['algorithm', 'idle', 'service_time', 'lam']


def paired_estimates(runs, seeds):
    runs = normalize_run_columns(runs)
    online = runs[runs.algorithm.isin(REFERENCES)]
    if online.duplicated([*KEYS, 'predictive']).any():
        raise ValueError('Duplicate scenario runs')
    on = online[online.predictive].set_index(KEYS)[list(METRICS)].sort_index()
    off = online[~online.predictive].set_index(KEYS)[list(METRICS)].sort_index()
    if not on.index.equals(off.index):
        raise ValueError('Prediction runs do not have matching controls')

    draws = np.random.default_rng(2026).integers(0, len(seeds), size=(10_000, len(seeds)))
    rows = []
    for setting, pairs in (on - off).groupby(level=SETTINGS):
        pairs = pairs.sort_index(level='seed')
        if pairs.index.get_level_values('seed').tolist() != seeds:
            raise ValueError(f'Unexpected seeds for {setting}')
        values = pairs.to_numpy()
        means = values.mean(axis=0)
        low, high = np.quantile(values[draws].mean(axis=1), [.025, .975], axis=0)
        for i, metric in enumerate(METRICS):
            rows.append(dict(zip(SETTINGS, setting), metric=metric, scenarios=len(seeds),
                             mean_change=means[i], ci_low=low[i], ci_high=high[i]))
    return pd.DataFrame(rows)


def draw(estimates, settings, output=OUTPUT):
    services = settings['services']
    fig, axes = plt.subplots(2 * len(services), len(REFERENCES), sharex=True,
                             sharey='row', figsize=(13, 3.3 * len(services) + 2))
    for i, service in enumerate(services):
        for j, metric in enumerate(METRICS):
            row = axes[2 * i + j]
            panel = estimates[estimates.service_time.eq(service) & estimates.metric.eq(metric)]
            for ax, algorithm in zip(row, REFERENCES):
                color = ALGORITHM_COLORS[algorithm]
                for idle in POLICY_NAMES:
                    curve = panel[panel.algorithm.eq(algorithm) & panel.idle.eq(idle)].sort_values('lam')
                    ax.fill_between(curve.lam, curve.ci_low, curve.ci_high, color=color, alpha=.15, linewidth=0)
                    ax.plot(curve.lam, curve.mean_change, color=color, linestyle=STYLES[idle], lw=1.7)
                ax.axhline(0, color='#555962', linewidth=.9, linestyle='--', zorder=0)
                ax.grid(axis='y', alpha=.2)
                ax.spines[['right', 'top']].set_visible(False)
                ax.tick_params(labelsize=9)
            row[0].set_ylabel(METRICS[metric], fontsize=9)
    for ax, algorithm in zip(axes[0], REFERENCES):
        ax.set_title(ALGORITHM_NAMES[algorithm], color=ALGORITHM_COLORS[algorithm], fontsize=12, fontweight='bold', pad=23)
    for ax in axes[-1]:
        ax.set_xlabel('λ (travel weight)')
        ax.set_xticks(settings['lambdas'] if len(settings['lambdas']) <= 6
                      else [0, .2, .4, .6, .8, .99])
    fig.suptitle('Effect of predictive planning', fontsize=18, fontweight='bold', y=.985)
    fig.text(.5, .95, f"Prediction on minus off · {len(settings['seeds'])} paired scenarios"
             " · Shading shows pointwise 95% bootstrap intervals · Below zero is better",
             ha='center', fontsize=10, color='#515963')
    handles = [Line2D([], [], color='#606670', linestyle=STYLES[idle], lw=2,
                      label=label.capitalize()) for idle, label in POLICY_NAMES.items()]
    fig.legend(handles=handles, loc='lower center', bbox_to_anchor=(.5, .012),
               ncol=len(handles), frameon=False, fontsize=10)
    fig.tight_layout(rect=(.02, .045, .99, .925), h_pad=1.4)
    for i, service in enumerate(services):
        panel_top = axes[2 * i, 1].get_position().y1
        fig.text(.51, panel_top + .005, f'Service time {service}', ha='center',
                 fontsize=10, fontweight='bold', color='#424957')
    for suffix in ('png', 'svg'):
        fig.savefig(output / f'prediction_paired_effects.{suffix}', dpi=180, facecolor='white')
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study', type=Path, default=OUTPUT, help='Folder with matched_runs.csv and study.json')
    output = parser.parse_args().study
    settings = json.loads((output / 'study.json').read_text())
    estimates = paired_estimates(pd.read_csv(output / 'matched_runs.csv'), sorted(settings['seeds']))
    estimates.to_csv(output / 'prediction_paired_values.csv', index=False)
    draw(estimates, settings, output)


if __name__ == '__main__':
    main()
