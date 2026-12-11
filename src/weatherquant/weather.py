from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta

from .http import PublicHttpClient
from .models import Forecast

MADRID_LAT = 40.4722
MADRID_LON = -3.5608


class OpenMeteoClient:
    previous_runs_url = "https://previous-runs-api.open-meteo.com/v1/forecast"
    ensemble_url = "https://ensemble-api.open-meteo.com/v1/ensemble"
    archive_url = "https://archive-api.open-meteo.com/v1/archive"

    def __init__(self, http: PublicHttpClient | None = None) -> None:
        self.http = http or PublicHttpClient()

    def historical_daily_max_forecasts(
        self, start: date, end: date, lead_days: int = 1
    ) -> list[Forecast]:
        """Fetch fixed-lead forecasts, avoiding stitched analyses and look-ahead."""
        variables = [f"temperature_2m_previous_day{lead_days}"]
        model_map = {"ecmwf_ifs025": "ECMWF_IFS", "gfs_seamless": "GFS"}
        rows: list[Forecast] = []
        for api_model, label in model_map.items():
            payload = self.http.get_json(
                self.previous_runs_url,
                {
                    "latitude": MADRID_LAT,
                    "longitude": MADRID_LON,
                    "start_date": start.isoformat(),
                    "end_date": end.isoformat(),
                    "hourly": variables,
                    "models": api_model,
                    "timezone": "Europe/Madrid",
                },
            )
            hourly = payload.get("hourly", {})
            times = hourly.get("time", [])
            values = hourly.get(variables[0], [])
            by_day: dict[date, list[float]] = {}
            for stamp, value in zip(times, values, strict=False):
                if value is not None:
                    day = datetime.fromisoformat(stamp).date()
                    by_day.setdefault(day, []).append(float(value))
            for day, temps in by_day.items():
                issued = datetime.combine(day - timedelta(days=lead_days), time(), UTC)
                rows.append(Forecast(day, issued, label, "control", max(temps)))
        return rows

    def current_ensembles(self, target_date: date) -> list[Forecast]:
        """Capture live ECMWF/GFS ensemble members for prospective validation."""
        issued = datetime.now(UTC)
        rows: list[Forecast] = []
        for model, label in (("ecmwf_ifs025", "ECMWF_ENS"), ("gfs025", "GFS_ENS")):
            payload = self.http.get_json(
                self.ensemble_url,
                {
                    "latitude": MADRID_LAT,
                    "longitude": MADRID_LON,
                    "hourly": "temperature_2m",
                    "models": model,
                    "timezone": "Europe/Madrid",
                    "start_date": target_date.isoformat(),
                    "end_date": target_date.isoformat(),
                },
            )
            hourly = payload.get("hourly", {})
            times = hourly.get("time", [])
            for key, values in hourly.items():
                if not key.startswith("temperature_2m"):
                    continue
                temps = [float(v) for stamp, v in zip(times, values, strict=False) if v is not None]
                if temps:
                    rows.append(Forecast(target_date, issued, label, key, max(temps)))
        return rows

    def observations(self, start: date, end: date) -> dict[date, float]:
        payload = self.http.get_json(
            self.archive_url,
            {
                "latitude": MADRID_LAT,
                "longitude": MADRID_LON,
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "daily": "temperature_2m_max",
                "timezone": "Europe/Madrid",
                "models": "ecmwf_ifs025",
            },
        )
        daily = payload.get("daily", {})
        return {
            date.fromisoformat(day): float(value)
            for day, value in zip(
                daily.get("time", []), daily.get("temperature_2m_max", []), strict=False
            )
            if value is not None
        }


def group_forecasts(rows: Iterable[Forecast]) -> dict[date, list[Forecast]]:
    grouped: dict[date, list[Forecast]] = {}
    for row in rows:
        grouped.setdefault(row.target_date, []).append(row)
    return grouped
