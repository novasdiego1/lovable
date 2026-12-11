from __future__ import annotations

import csv
import json
from collections.abc import Iterable
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .models import Forecast, Market, Price


def _bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes"}


def read_forecasts(path: Path) -> list[Forecast]:
    with path.open(newline="", encoding="utf-8") as handle:
        return [
            Forecast(
                date.fromisoformat(r["target_date"]),
                datetime.fromisoformat(r["issued_at"]),
                r["model"],
                r["member"],
                float(r["daily_max_c"]),
            )
            for r in csv.DictReader(handle)
        ]


def read_markets(path: Path) -> list[Market]:
    with path.open(newline="", encoding="utf-8") as handle:
        rows = []
        for r in csv.DictReader(handle):
            rows.append(
                Market(
                    date.fromisoformat(r["date"]),
                    r["market_id"],
                    r["token_id"],
                    r["bucket"],
                    float(r["lower_c"]) if r["lower_c"] else None,
                    float(r["upper_c"]) if r["upper_c"] else None,
                    _bool(r["lower_inclusive"]),
                    _bool(r["upper_inclusive"]),
                    _bool(r["resolved"]),
                    int(r["outcome"]) if r["outcome"] else None,
                    r["question"],
                )
            )
        return rows


def read_prices(path: Path) -> list[Price]:
    with path.open(newline="", encoding="utf-8") as handle:
        return [
            Price(r["token_id"], datetime.fromisoformat(r["timestamp"]), float(r["price"]))
            for r in csv.DictReader(handle)
        ]


def write_csv(path: Path, rows: Iterable[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8"
    )


def dataclass_rows(rows: Iterable[Any]) -> list[dict[str, Any]]:
    return [asdict(row) for row in rows]
