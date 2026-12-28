"""Draw the three paper figures, using saved averages unless --refresh is requested."""
import argparse

import pandas as pd

from scripts.data.study_config import ROOT
from scripts.data.tradeoffs import FINAL, write_tradeoffs
from scripts.figures.local_search_deployment import draw_deployment
from scripts.figures.paper_tradeoffs import draw_paper_tradeoffs


def refresh(data):
    """Recompute the summaries and tables and export vector copies for the paper."""
    from scripts.figures.local_search_evidence import build_local_search_evidence
    from scripts.figures.reassign_evidence import build_reassign_evidence

    points = write_tradeoffs(out=data)
    build_reassign_evidence(data)
    build_local_search_evidence(data)
    draw_paper_tradeoffs(points, data)


def main(data=FINAL, out=ROOT / 'docs/figures', *, rebuild=False):
    if rebuild:
        refresh(data)
    points = pd.read_csv(data / 'tradeoff_values.csv')
    deployment = pd.read_csv(data / 'deployment_values.csv')
    draw_paper_tradeoffs(points, out, formats=('png',))
    draw_deployment(deployment, out, formats=('png',))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true',
                        help='Read the five run collections and replay the table experiments')
    main(rebuild=parser.parse_args().refresh)
