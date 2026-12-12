from __future__ import annotations

import csv
from collections.abc import Iterable
from pathlib import Path
from typing import Any


def read_history_rows(
    root: Path | None, filename: str, fallback: str | None = None
) -> list[dict[str, str]]:
    """Read the newest matching history file from a downloaded artifact tree."""
    if root is None or not root.exists():
        return []
    matches = sorted(root.rglob(filename), key=lambda path: path.stat().st_mtime, reverse=True)
    if not matches and fallback:
        matches = sorted(root.rglob(fallback), key=lambda path: path.stat().st_mtime, reverse=True)
    if not matches:
        return []
    with matches[0].open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def merge_history(
    previous: Iterable[dict[str, Any]],
    current: Iterable[dict[str, Any]],
    key_fields: tuple[str, ...],
) -> list[dict[str, Any]]:
    """Merge immutable observations, preferring the newly captured duplicate."""
    merged: dict[tuple[str, ...], dict[str, Any]] = {}
    for row in [*previous, *current]:
        key = tuple(str(row.get(field, "")) for field in key_fields)
        merged[key] = row
    return sorted(
        merged.values(), key=lambda row: tuple(str(row.get(field, "")) for field in key_fields)
    )
