from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

from .http import PublicHttpClient
from .models import Market, Price


class PolymarketClient:
    gamma_url = "https://gamma-api.polymarket.com/markets"
    event_slug_url = "https://gamma-api.polymarket.com/events/slug/{slug}"
    history_url = "https://data-api.polymarket.com/v2/prices-history"

    def __init__(self, http: PublicHttpClient | None = None) -> None:
        self.http = http or PublicHttpClient()

    def madrid_resolved_markets(self, start: date, end: date) -> list[Market]:
        raw: list[dict[str, Any]] = []
        day = start
        month_names = (
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        )
        while day <= end:
            slug = (
                f"highest-temperature-in-madrid-on-{month_names[day.month - 1]}-"
                f"{day.day}-{day.year}"
            )
            page = self.http.get_json(
                self.event_slug_url.format(slug=slug),
                {},
            )
            for item in page.get("markets", []):
                item["_weatherquant_date"] = day.isoformat()
                raw.append(item)
            day += timedelta(days=1)
        markets: list[Market] = []
        for item in raw:
            question = str(item.get("question", ""))
            if not re.search(r"madrid|barajas", question, re.IGNORECASE):
                continue
            market_date = date.fromisoformat(item["_weatherquant_date"])
            if market_date is None or not start <= market_date <= end:
                continue
            outcomes = _json_list(item.get("outcomes"))
            prices = _json_list(item.get("outcomePrices"))
            tokens = _json_list(item.get("clobTokenIds"))
            if len(outcomes) != 2 or len(tokens) != 2 or len(prices) != 2:
                continue
            yes_index = next(
                (i for i, value in enumerate(outcomes) if str(value).lower() == "yes"), 0
            )
            final_price = float(prices[yes_index])
            if final_price not in (0.0, 1.0):
                continue
            bounds = parse_temperature_bucket(question)
            if bounds is None:
                continue
            lower, upper, lower_inc, upper_inc, label = bounds
            markets.append(
                Market(
                    date=market_date,
                    market_id=str(item.get("id", "")),
                    token_id=str(tokens[yes_index]),
                    bucket=label,
                    lower_c=lower,
                    upper_c=upper,
                    lower_inclusive=lower_inc,
                    upper_inclusive=upper_inc,
                    resolved=True,
                    outcome=int(final_price),
                    question=question,
                )
            )
        return markets

    def price_history(self, token_id: str, start: datetime, end: datetime) -> list[Price]:
        payload = self.http.get_json(
            self.history_url,
            {
                "token_id": token_id,
                "as_of": int(end.timestamp()),
            },
        )
        return [
            Price(
                token_id,
                datetime.fromtimestamp(int(row["timestamp"]), UTC),
                float(row["price"]),
            )
            for row in payload.get("data", [])
            if start <= datetime.fromtimestamp(int(row["timestamp"]), UTC) <= end
            and 0 <= float(row.get("price", -1)) <= 1
        ]


def _json_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            return []
    return []


def _market_date(item: dict[str, Any], question: str) -> date | None:
    for key in ("endDate", "endDateIso", "closedTime"):
        if item.get(key):
            try:
                return datetime.fromisoformat(str(item[key])).date()
            except ValueError:
                pass
    match = re.search(r"(20\d{2}-\d{2}-\d{2})", question)
    return date.fromisoformat(match.group(1)) if match else None


def parse_temperature_bucket(
    question: str,
) -> tuple[float | None, float | None, bool, bool, str] | None:
    text = question.replace("°C", "").replace("degrees Celsius", "")
    between = re.search(
        r"(?:between|from)\s*(-?\d+(?:\.\d+)?)\s*(?:and|to|-)\s*(-?\d+(?:\.\d+)?)",
        text,
        re.IGNORECASE,
    )
    if between:
        lo, hi = map(float, between.groups())
        return lo, hi, True, True, f"{lo:g}-{hi:g}"
    lower = re.search(
        r"(-?\d+(?:\.\d+)?)\s*(?:or higher|or more|and above|\+)", text, re.IGNORECASE
    )
    if lower:
        value = float(lower.group(1))
        return value, None, True, False, f">={value:g}"
    upper = re.search(
        r"(-?\d+(?:\.\d+)?)\s*(?:or lower|or less|or below|and below)",
        text,
        re.IGNORECASE,
    )
    if upper:
        value = float(upper.group(1))
        return None, value, False, True, f"<={value:g}"
    exact = re.search(r"(?:be|of|is)\s*(-?\d+(?:\.\d+)?)\s*(?:or exactly)?", text, re.IGNORECASE)
    if exact:
        value = float(exact.group(1))
        return value, value, True, True, f"{value:g}"
    return None
