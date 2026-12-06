"""Country generation CLI orchestration for Germany."""
from __future__ import annotations

import os
import sys
import argparse
from common.config import load_rename_map
from common.io import ROOT, add_cache_flag
from countries.germany.decisions import load_board_groups, load_reconciled_stations
from countries.germany.operators import build_operator_catalogue
from countries.germany.line_styles import build_line_styles
from countries.germany.nodes import convert_from_json, load_station_identifiers
from countries.germany.sources import ensure_station_cache


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description="Generate German DB stations")
    add_cache_flag(parser)
    parser.add_argument("--operators-only", action="store_true",
                        help="Build only the IRIS operator-code catalogue (DELFI GTFS) and db.info line styles")
    args = parser.parse_args(argv)

    build_operator_catalogue(use_cache=args.cache)
    build_line_styles(use_cache=args.cache)
    if args.operators_only:
        return 0

    input_file = ensure_station_cache(use_cache=args.cache)
    output_file = os.path.join(ROOT, "nodes", "nodes-germany.json")

    print("Loading rename mapping...")
    rename_map = load_rename_map("germany")
    print(f"Loaded {len(rename_map)} rename rules")

    board_groups = load_board_groups()
    print(f"Loaded {len(board_groups)} reviewed multi-EVA board groups")
    reconciled_stations = load_reconciled_stations()
    print(f"Loaded {len(reconciled_stations)} reviewed Germany station additions")
    station_identifiers = load_station_identifiers()
    print(f"Loaded {len(station_identifiers[0])} Trainline DB station identifier rows")
    convert_from_json(input_file, output_file, rename_map, board_groups, reconciled_stations,
                      station_identifiers)
    print(f"Conversion complete. Output written to {output_file}")
    return 0
