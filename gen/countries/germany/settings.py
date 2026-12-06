"""Source locations and reviewed policy constants for Germany."""
from __future__ import annotations

import os
from common.io import ROOT


GERMANY_CACHE = os.path.join(ROOT, "cache", "germany")


# Read at runtime from DATA_CACHE_DIR, like the ÖBB operator index.
GERMANY_OPERATORS_PATH = os.path.join(ROOT, "cache", "germany-db-operators.json")


GERMANY_OPERATOR_FEEDS = {
    "fv_free": "https://download.gtfs.de/germany/fv_free/latest.zip",
    "rv_free": "https://download.gtfs.de/germany/rv_free/latest.zip",
}


NPM_REGISTRY_URL = "https://registry.npmjs.org/db-stations/latest"


BOARD_GROUPS_PATH = os.path.join(ROOT, "overrides", "germany-board-groups.json")


REVIEWED_STATIONS_PATH = os.path.join(ROOT, "overrides", "germany-stations.csv")
