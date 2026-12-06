"""IRIS operator-code catalogue for Germany from the DELFI GTFS agency lists.

DB IRIS boards carry an operator code (`o="800158"`). DELFI's GTFS publishes
the same code as the prefix of `agency_name` (`800158 DB Regio AG Nordost`).
Only those exact prefixes are kept; nothing is inferred from names.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import zipfile
from datetime import datetime, timezone

import requests
from countries.germany.settings import GERMANY_CACHE, GERMANY_OPERATOR_FEEDS, GERMANY_OPERATORS_PATH

_CODE = re.compile(r"^([0-9A-Z]{2,8})\s+(.+)$")


def _agency_rows(payload: bytes) -> list[dict[str, str]]:
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        member = next((name for name in archive.namelist() if name.rsplit("/", 1)[-1] == "agency.txt"), None)
        if member is None:
            raise ValueError("DELFI GTFS archive has no agency.txt")
        text = archive.read(member).decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text)))


def operator_codes(rows: list[dict[str, str]]) -> dict[str, str]:
    """Return code -> agency name; a code named differently twice is dropped."""
    names: dict[str, set[str]] = {}
    for row in rows:
        match = _CODE.match(str(row.get("agency_name") or "").strip())
        if match and re.search(r"\d", match.group(1)):
            names.setdefault(match.group(1), set()).add(match.group(2).strip())
    return {code: next(iter(values)) for code, values in sorted(names.items()) if len(values) == 1}


def build_operator_catalogue(use_cache: bool = False, session=None) -> str:
    os.makedirs(GERMANY_CACHE, exist_ok=True)
    session = session or requests.Session()
    rows, sources = [], []
    for name, url in GERMANY_OPERATOR_FEEDS.items():
        cached = os.path.join(GERMANY_CACHE, f"delfi-{name}-agency.txt")
        if use_cache:
            if not os.path.isfile(cached):
                raise FileNotFoundError(f"{cached} is missing. Run again without --cache to download it.")
            text = open(cached, encoding="utf-8").read()
            digest = ""
        else:
            print(f"Downloading DELFI GTFS {name}...")
            response = session.get(url, timeout=300, headers={"User-Agent": "trainguessr-data"})
            response.raise_for_status()
            digest = hashlib.sha256(response.content).hexdigest()
            feed_rows = _agency_rows(response.content)
            buffer = io.StringIO()
            writer = csv.DictWriter(buffer, fieldnames=list(feed_rows[0]))
            writer.writeheader()
            writer.writerows(feed_rows)
            text = buffer.getvalue()
            with open(cached, "w", encoding="utf-8") as handle:
                handle.write(text)
        rows.extend(csv.DictReader(io.StringIO(text)))
        sources.append({"feed": name, "url": url, "sha256": digest})
    operators = operator_codes(rows)
    payload = {
        "provider": "delfi_gtfs_agency_codes",
        "license": "CC BY 4.0 (DELFI e.V., via gtfs.de)",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sources": sources,
        "operators": operators,
    }
    temp = GERMANY_OPERATORS_PATH + ".tmp"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
    os.replace(temp, GERMANY_OPERATORS_PATH)
    print(f"Germany operator catalogue: {len(operators)} codes -> {GERMANY_OPERATORS_PATH}")
    return GERMANY_OPERATORS_PATH
