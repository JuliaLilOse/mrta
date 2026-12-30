"""Draw the three paper figures, using saved averages unless --refresh is requested."""
import argparse

import pandas as pd

from scripts.data.study_config import ROOT
from scripts.data.tradeoffs import FINAL, write_tradeoffs
from scripts.figures.local_search_deployment import draw_deployment
from scripts.figures.paper_tradeoffs import draw_paper_tradeoffs


def refresh(data):
    """Recompute the summaries and evidence CSVs and export vector copies for the paper."""
    from scripts.figures.local_search_evidence import build_local_search_evidence
    from scripts.figures.reassign_evidence import build_reassign_evidence

    points = write_tradeoffs(out=data)
    build_reassign_evidence(data)
    build_local_search_evidence(data)
    draw_paper_tradeoffs(points, data)


def main(data=FINAL, out=None, *, rebuild=False, pdf=False):
    if rebuild:
        refresh(data)
    if out is None:
        out = data if pdf else ROOT / 'docs/figures'
    formats = ('pdf',) if pdf else ('png',)
    points = pd.read_csv(data / 'tradeoff_values.csv')
    deployment = pd.read_csv(data / 'deployment_values.csv')
    draw_paper_tradeoffs(points, out, formats=formats)
    draw_deployment(deployment, out, formats=formats)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true',
                        help='Read the five run collections and replay the supplementary experiments')
    parser.add_argument('--pdf', action='store_true',
                        help='Export the three paper PDFs to results/final instead of the documentation PNGs')
    args = parser.parse_args()
    main(rebuild=args.refresh, pdf=args.pdf)
