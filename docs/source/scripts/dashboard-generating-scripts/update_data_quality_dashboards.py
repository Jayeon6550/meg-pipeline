"""
Entry point for refreshing the empty-room data quality dashboards.

Normal (Box) run, used by the GitHub Action:

    python update_data_quality_dashboards.py

Offline test run against a local BIDS tree (no Box credentials needed):

    python update_data_quality_dashboards.py --local-dir /path/to/sub-emptyroom/..

The script computes per recording and per sensor noise metrics, writes the
metrics CSVs under docs/source/data/data-quality-dashboards/, and regenerates
the figures (time series, sensor-by-session heatmap, sensor-topography maps)
under docs/source/_static/2-data-quality-dashboards/.
"""

import argparse
import logging
import sys

from config import SYSTEMS
from utilities import authenticate_box, process_system, setup_logging


def main():
    parser = argparse.ArgumentParser(description="Update empty-room data quality dashboards")
    parser.add_argument(
        "--local-dir",
        default=None,
        help="Process a local BIDS tree instead of downloading from Box (testing).",
    )
    parser.add_argument(
        "--systems",
        default="kit,opm",
        help="Comma separated systems to process (default: kit,opm).",
    )
    args = parser.parse_args()

    setup_logging()
    systems = [s.strip() for s in args.systems.split(",") if s.strip() in SYSTEMS]

    client = None
    if not args.local_dir:
        client = authenticate_box()
        if client is None:
            logging.error("Box authentication failed; aborting.")
            sys.exit(1)

    for system_key in systems:
        logging.info("=== Processing %s system ===", SYSTEMS[system_key]["label"])
        try:
            process_system(client, system_key, local_only_dir=args.local_dir)
        except Exception as exc:  # noqa: BLE001
            logging.exception("Processing %s failed: %s", system_key, exc)

    logging.info("Dashboard update complete.")


if __name__ == "__main__":
    main()
