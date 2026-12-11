from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class Forecast:
    target_date: date
    issued_at: datetime
    model: str
    member: str
    daily_max_c: float


@dataclass(frozen=True)
class Market:
    date: date
    market_id: str
    token_id: str
    bucket: str
    lower_c: float | None
    upper_c: float | None
    lower_inclusive: bool
    upper_inclusive: bool
    resolved: bool
    outcome: int | None
    question: str

    def contains(self, value: float) -> bool:
        lower_ok = (
            self.lower_c is None
            or value > self.lower_c
            or (self.lower_inclusive and value == self.lower_c)
        )
        upper_ok = (
            self.upper_c is None
            or value < self.upper_c
            or (self.upper_inclusive and value == self.upper_c)
        )
        return lower_ok and upper_ok


@dataclass(frozen=True)
class Price:
    token_id: str
    timestamp: datetime
    price: float
