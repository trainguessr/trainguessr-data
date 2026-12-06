# Germany

## Current providers

- **Category:** `germany_all`
- **Current nodes:** 6,652
- **Runtime:** Deutsche Bahn Timetables and bahnhof.de
- **Runtime ID:** DB EVA
- **Station source:** `db-stations`, plus reviewed additions

## Generate

```bash
python3 -m gen.countries germany
```

Use `--cache` to build from the saved `db-stations` files without downloading.

The same command also builds `cache/germany-db-operators.json`, the operator names for the codes on
DB boards, from the agency lists of the GTFS.de/DELFI free feeds (`fv_free`, `rv_free`). Only
agency names that start with the board code are used. Use `--operators-only` to build just this
file; `--cache` reuses the saved agency lists.

Reviewed board groups and mappings are in `trainguessr-data/overrides/germany-board-groups.json` and `trainguessr-data/overrides/germany-station-mappings.json`.

## Audit

```bash
python3 -m gen.bootstrap germany --help
```

The one-time research report is written under `cache/germany/`. Reviewed additions are in `trainguessr-data/overrides/germany-stations.csv`. Keep DB IDs from DB sources; do not guess them from names, maps, or coordinates.

U-Bahn, tram, and separate heritage/private systems are outside this heavy-rail category unless they have a verified DB identity.

## Other providers

U-Bahn, tram, and separate heritage/private systems need their own provider unless they have a verified DB identity.

## Terms

DB open station data requires Deutsche Bahn attribution. The Timetables API needs an API subscription and its request limits must be respected. See `../ACKNOWLEDGMENTS.md`.
