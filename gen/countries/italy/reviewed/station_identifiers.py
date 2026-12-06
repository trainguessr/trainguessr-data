"""Exact Italian provider identifiers published together by Trainline.

Names and coordinates are descriptive only. An existing RFI node's reviewed
ViaggiaTreno ID selects a unique station row; no IDs are constructed from digits.
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from common.trainline import SOURCE_PATH, load_rows

TAG_FIELDS = {"uic": "trainline_uic_ref", "obb_id": "oebb_station_id", "db_id": "db_station_id"}


def load_station_identifiers(path: Path = SOURCE_PATH) -> tuple[dict[str, dict], str]:
    """Read the pinned cached source; a missing snapshot leaves seed data intact."""
    rows, revision = load_rows(path)
    return index_station_identifiers(rows), revision


# Trainline rows whose ViaggiaTreno ID is swapped with another row's. Every other field
# of each row agrees with its name: Perca 22602 (UIC/trenitalia 8302018, ÖBB 8372315)
# carries S02060, Brunico Nord 23108 (8302060, ÖBB 8303941) carries S02018. ViaggiaTreno
# names S02018 "PERCA-PLAN DE CORONES", and ÖBB HAFAS names 8372315 Perca and 8303941
# Brunico Nord with matching crd (SAD 16719, 2026-12-06).
REVIEWED_RTVT_CORRECTIONS = {"22602": ("S02060", "S02018"), "23108": ("S02018", "S02060")}


def index_station_identifiers(rows) -> dict[str, dict]:
    """Keep only unique Italian station records and unique foreign station IDs."""
    candidates = defaultdict(list)
    foreign = defaultdict(set)
    corrected = []
    for row in rows:
        fix = REVIEWED_RTVT_CORRECTIONS.get(str(row.get("id") or ""))
        if fix is not None:
            if row.get("trenitalia_rtvt_id") != fix[0]:
                raise ValueError(f"Trainline row {row['id']} changed; review its ViaggiaTreno ID again")
            row = {**row, "trenitalia_rtvt_id": fix[1]}
        corrected.append(row)
    for row in corrected:
        vt = str(row.get("trenitalia_rtvt_id") or "").strip()
        if (row.get("country") != "IT" or row.get("is_city") != "f" or row.get("same_as")
                or not re.fullmatch(r"S\d{5}", vt) or not str(row.get("id") or "").isdigit()):
            continue
        if any(value and not re.fullmatch(r"\d{7}", value)
               for value in (str(row.get(field) or "") for field in TAG_FIELDS)):
            continue
        candidates[vt].append(dict(row))
        for field in TAG_FIELDS:
            value = row.get(field)
            if value:
                foreign[(field, value)].add(vt)
    return {vt: records[0] for vt, records in candidates.items()
            if len(records) == 1 and all(len(foreign[(field, records[0][field])]) == 1
                                         for field in TAG_FIELDS if records[0].get(field))}


def apply_station_identifiers(nodes: list[dict], index: dict[str, dict], revision: str) -> int:
    """Enrich every exactly linked RFI node; retain established UIC aliases."""
    applied = 0
    vt_counts = defaultdict(int)
    for node in nodes:
        vt_counts[str(node.get("tags", {}).get("viaggiatreno_station_id") or "")] += 1
    for node in nodes:
        tags = node.get("tags") or {}
        vt = str(tags.get("viaggiatreno_station_id") or "")
        record = index.get(vt)
        if record is None or vt_counts[vt] != 1 or node.get("category") != "italy_rfi":
            continue
        updates = {tag: record[field] for field, tag in TAG_FIELDS.items() if record.get(field)}
        if record["id"] in REVIEWED_RTVT_CORRECTIONS and tags.get("trainline_station_id") != record["id"]:
            # Tags copied from the swapped row before the review are replaced, not kept.
            for tag in TAG_FIELDS.values():
                tags.pop(tag, None)
        for tag, value in updates.items():
            if tags.get(tag) and tags[tag] != value:
                raise ValueError(f"RFI {node['id']}: conflicting explicit {tag}; review source change")
        updates.update(trainline_station_id=record["id"],
                       station_identity_source=f"trainline-stations:{revision}:{record['id']}")
        # Existing reviewed UIC aliases (including historical HAFAS aliases)
        # remain unchanged; the independently published code stays explicit.
        # An OSM uic_ref that is the DB/ÖBB HAFAS number Trainline publishes on this same row,
        # next to a different UIC, is a HAFAS ID rather than a UIC (Dobbiaco: OSM 8300104, the
        # ÖBB extId whose own gid is U×8302113). Kept, it made the stop resolve to two UICs and
        # match nothing (SAD 16719, 2026-12-06). Reviewed UIC sources are left alone.
        hafas_ids = {record.get("obb_id"), record.get("db_id")} - {None, ""}
        if (tags.get("uic_ref") in hafas_ids and record.get("uic") and tags["uic_ref"] != record["uic"]
                and not tags.get("uic_crosswalk_source")):
            tags.pop("uic_ref")
        if not tags.get("uic_ref") and record.get("uic"):
            updates.update(uic_ref=record["uic"], uic_granularity="stop",
                           uic_crosswalk_source=updates["station_identity_source"])
        tags.update(updates)
        node["tags"] = tags
        applied += 1
    return applied
