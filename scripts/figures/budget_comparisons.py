"""Rebuild the travel-budget figures from the matched sweep exports."""

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')

from scripts.data.study_config import BUDGET_FOLDER, study_definition
from scripts.figures.algorithm_tradeoffs import OUTPUT as SWEEP_SOURCE
from scripts.figures.budget_boxplots import FIGURE_NAME as BOXPLOTS
from scripts.figures.budget_boxplots import draw_budget_boxplots
from scripts.figures.budget_collaboration import FIGURE_PREFIX, draw_budget_collaboration
from scripts.figures.budget_tradeoff import FIGURE_NAME as TRADEOFF
from scripts.figures.budget_tradeoff import TABLE_NAME, draw_budget_tradeoff, summarize_runs, write_budget_table


def build_budget_comparisons(source, out, study_settings=None):
    runs, points, settings = summarize_runs(source, study_settings)
    out.mkdir(parents=True, exist_ok=True)
    rankings = draw_budget_tradeoff(points, settings, out)
    write_budget_table(rankings, out)
    draw_budget_boxplots(runs, points, rankings, settings, out)
    collaboration, sources = draw_budget_collaboration(rankings, settings, out)
    points.to_csv(out / 'tradeoff_values.csv', index=False)
    rankings.to_csv(out / 'tradeoff_budget_rankings.csv', index=False)
    return settings, [TRADEOFF, BOXPLOTS, *collaboration], sources


def refresh_results_index(source, out, names, settings, collaboration_sources):
    """Refresh links and hashes for budget figures while preserving other entries."""
    parent = out.parent
    manifest = parent / 'manifest.json'
    if manifest.exists():
        records = json.loads(manifest.read_text())
        for record in records:
            prior = Path(record['file'])
            if prior.stem not in names or prior.parent not in (Path('.'), Path(out.name)):
                continue
            path = out / prior.name
            sources = settings['sources']
            if prior.stem.startswith(FIGURE_PREFIX):
                sources = [*sources, *collaboration_sources]
            record.update(file=str(path.relative_to(parent)), source=str(source), sources=sources,
                          sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        manifest.write_text(json.dumps(records, indent=2) + '\n')

    readme = parent / 'README.md'
    if readme.exists():
        original = readme.read_text()
        updated = original
        for stem in names:
            for ext in ('png', 'svg'):
                file = f'{stem}.{ext}'
                updated = updated.replace(f']({file})', f']({out.name}/{file})')
        file = 'tradeoff_budget_rankings.csv'
        updated = updated.replace(f']({file})', f']({out.name}/{file})')
        if TRADEOFF in names:
            csv_link = f'[Table values]({out.name}/{file})'
            table_link = f'[Winner and runner-up table]({out.name}/{TABLE_NAME})'
            updated = updated.replace(csv_link, f'{table_link} · [CSV]({out.name}/{file})')
        if updated != original:
            readme.write_text(updated)


def main():
    default_output = study_definition().final / BUDGET_FOLDER
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=SWEEP_SOURCE, help='Matched sweep directory')
    parser.add_argument('--out', type=Path, default=default_output, help='Output directory for the budget figures')
    args = parser.parse_args()
    source, out = args.source.resolve(), args.out.resolve()
    try:
        settings, names, collaboration_sources = build_budget_comparisons(source, out)
        if out == default_output:
            refresh_results_index(source, out, names, settings, collaboration_sources)
    except (FileNotFoundError, ValueError) as exc:
        parser.error(str(exc))
    print(f'Generated {len(names)} budget comparison figures in {args.out}')


if __name__ == '__main__':
    main()
