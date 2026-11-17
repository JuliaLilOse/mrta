"""Build the four results with one preparation and one plotting workflow.

python -m scripts.results
Source records are preserved; no simulations are run by this command.
"""
import argparse
from scripts.data.prepare import prepare
from scripts.figures.plot import plot
from scripts.data.study_config import add_study_arguments, study_from_args


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_study_arguments(parser)
    parser.add_argument('--recover', action='store_true', help='Recover missing task/robot records by verified replay')
    parser.add_argument('--jobs', type=int, default=4, help='Recovery workers (only used with --recover)')
    args = parser.parse_args()
    try:
        study = study_from_args(args)
        prepare(args.recover, args.jobs, study)
        plot(study.prepared, study.final, study.tradeoff_source,
             budget_tradeoff_source=study.budget_tradeoff_source)
    except (ValueError, FileNotFoundError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
