"""DB line badge colours as db.info publishes them in its public JS build.

db.info colours a line badge from a per-transport-type default, overridden by the first
operator entry whose transport type matches and whose `administrationIDs` (full match on the
row's administrationID) or `postalCodes` (prefix match on "<country>-<postal code>" of the
station) matches; inside it, the first `lines` pattern matching the line name without spaces,
upper-cased. This module copies only that table (colours, patterns) into the data cache; the
API applies the same rule. Nothing is inferred from names or cities.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone

import requests
from common.io import ROOT

LINE_STYLES_PATH = os.path.join(ROOT, "cache", "germany-db-line-styles.json")
PAGE_URL = "https://db.info/muenchen-hbf/abfahrt"
_HEADERS = {"User-Agent": "Mozilla/5.0 (trainguessr-data line styles)"}
_COLOUR_KEYS = ("fill", "text", "stroke")


def js_literal_to_json(text: str):
    """Parse the small JS object-literal subset db.info uses (unquoted keys, \\x escapes)."""
    out, i, n = [], 0, len(text)
    while i < n:
        char = text[i]
        if char == '"':
            j, buf = i + 1, ['"']
            while text[j] != '"':
                if text[j] == "\\":
                    nxt = text[j + 1]
                    if nxt == "x":
                        buf.append("\\u00" + text[j + 2:j + 4])
                        j += 4
                        continue
                    buf.append(text[j:j + 2])
                    j += 2
                    continue
                buf.append(text[j])
                j += 1
            buf.append('"')
            out.append("".join(buf))
            i = j + 1
            continue
        match = re.match(r"[A-Za-z_$][A-Za-z0-9_$]*", text[i:])
        if match:
            word = match.group(0)
            end = i + len(word)
            rest = text[end:].lstrip()
            if rest.startswith(":"):
                out.append(json.dumps(word))
            elif word in ("true", "false", "null"):
                out.append(word)
            elif word == "void":
                raise ValueError("unsupported JS expression in line style table")
            else:
                raise ValueError(f"unexpected identifier {word!r} in line style table")
            i = end
            continue
        out.append(char)
        i += 1
    return json.loads("".join(out))


def _balanced(text: str, start: int) -> str:
    opener = text[start]
    closer = {"[": "]", "{": "}"}[opener]
    depth, in_string, k = 0, False, start
    while k < len(text):
        char = text[k]
        if in_string:
            if char == "\\":
                k += 2
                continue
            if char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char == opener:
            depth += 1
        elif char == closer:
            depth -= 1
            if depth == 0:
                return text[start:k + 1]
        k += 1
    raise ValueError("unbalanced line style table")


def extract_line_styles(chunk: str) -> dict:
    """Return {'defaults': {TYPE: colours}, 'operators': [...]} from the db.info chunk."""
    table_at = chunk.find('[{name:"')
    defaults_at = chunk.rfind("{HIGH_SPEED_TRAIN:", 0, table_at)
    if table_at < 0 or defaults_at < 0 or "administrationIDs:" not in chunk[table_at:table_at + 2000]:
        raise ValueError("db.info line style table not found")
    defaults = js_literal_to_json(_balanced(chunk, defaults_at))
    operators = js_literal_to_json(_balanced(chunk, table_at))

    def colours(item):
        values = (item or {}).get("colors") or {}
        return {key: values[key] for key in _COLOUR_KEYS if isinstance(values.get(key), str)}

    return {
        "defaults": {kind: colours(item) for kind, item in defaults.items() if colours(item)},
        "operators": [{
            "name": item.get("name", ""),
            "postal_codes": item.get("postalCodes"),
            "administration_ids": item.get("administrationIDs"),
            "transport_types": [t["transportType"] for t in item.get("transportTypes") or []],
            "lines": [{"lines": line["lines"], **colours(line)} for line in item.get("lines") or []
                      if colours(line)],
        } for item in operators],
    }


def build_line_styles(use_cache: bool = False, session=None) -> str:
    if use_cache:
        if not os.path.isfile(LINE_STYLES_PATH):
            raise FileNotFoundError(f"{LINE_STYLES_PATH} is missing. Run again without --cache.")
        return LINE_STYLES_PATH
    session = session or requests.Session()
    page = session.get(PAGE_URL, timeout=30, headers=_HEADERS)
    page.raise_for_status()
    chunks = sorted(set(re.findall(r'/_next/static/chunks/[^"\\]+\.js', page.text)))
    for path in chunks:
        response = session.get("https://db.info" + path, timeout=30, headers=_HEADERS)
        response.raise_for_status()
        if "administrationIDs:" not in response.text or "{HIGH_SPEED_TRAIN:" not in response.text:
            continue
        styles = extract_line_styles(response.text)
        payload = {
            "source": "https://db.info" + path,
            "sha256": hashlib.sha256(response.content).hexdigest(),
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **styles,
        }
        os.makedirs(os.path.dirname(LINE_STYLES_PATH), exist_ok=True)
        with open(LINE_STYLES_PATH, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=1)
        print(f"OK | germany | {len(styles['operators'])} db.info line style groups")
        return LINE_STYLES_PATH
    raise ValueError("No db.info JS chunk carries the line style table")
