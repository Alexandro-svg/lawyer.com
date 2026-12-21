"""Helpers for the resumable lawyer URL collection state.

The state file is intentionally local and is ignored by Git.  Keeping its
schema in one place lets the collectors read files produced by older scripts
without discarding already collected URLs or progress markers.
"""

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def _unique_strings(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return list(dict.fromkeys(item for item in value if isinstance(item, str) and item))


def normalize_url_state(data: Any) -> dict[str, Any]:
    """Return the current schema while accepting the old ``{"lawyers": ...}`` form."""
    if not isinstance(data, dict):
        raise ValueError("Файл URL должен содержать JSON-объект.")

    lawyers = data.get("lawyers", data)
    if not isinstance(lawyers, dict):
        raise ValueError("Поле lawyers должно быть JSON-объектом.")

    normalized_lawyers: dict[str, dict[str, Any]] = {}
    for slug, entry in lawyers.items():
        if not isinstance(slug, str) or not isinstance(entry, dict):
            continue
        url = entry.get("url")
        if not isinstance(url, str) or not url:
            continue
        record = dict(entry)
        record.setdefault("slug", slug)
        record.setdefault("locations", [])
        record.setdefault("practice_areas", [])
        normalized_lawyers[slug] = record

    return {
        "processed_locations": _unique_strings(data.get("processed_locations")),
        "processed_practice_urls": _unique_strings(data.get("processed_practice_urls")),
        "discovered_practices": _unique_strings(data.get("discovered_practices")),
        "lawyers": normalized_lawyers,
    }


def load_url_state(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    if not path.exists():
        return normalize_url_state({"lawyers": {}})
    with path.open("r", encoding="utf-8") as source:
        return normalize_url_state(json.load(source))


def save_json_atomically(path: str | Path, data: Any) -> None:
    """Write JSON beside its target and replace the target only after success."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent, prefix=f".{target.name}.", suffix=".tmp", delete=False
        ) as temporary:
            temp_name = temporary.name
            json.dump(data, temporary, ensure_ascii=False, indent=2)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temp_name, target)
    except Exception:
        if temp_name:
            Path(temp_name).unlink(missing_ok=True)
        raise


def save_url_state(path: str | Path, state: dict[str, Any]) -> None:
    save_json_atomically(path, normalize_url_state(state))
