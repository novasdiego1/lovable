from datetime import UTC, date, datetime

import pytest

from weatherquant.backtest import run_backtest
from weatherquant.models import Forecast, Market, Price

DAY = date(2026, 1, 2)
CUTOFF = datetime(2026, 1, 2, tzinfo=UTC)


def test_thresholds_metrics_and_costs() -> None:
    forecasts = [
        Forecast(DAY, datetime(2026, 1, 1, tzinfo=UTC), "ECMWF", str(i), value)
        for i, value in enumerate((10, 10, 11, 20))
    ]
    market = Market(DAY, "m1", "t1", "10-11", 10, 11, True, True, True, 1, "Madrid 10-11")
    result = run_backtest(forecasts, [market], [Price("t1", CUTOFF, 0.50)], slippage_bps=50)
    assert result["status"] == "ok"
    assert len(result["trades"]) == 3
    assert result["trades"][0]["model_probability"] == 0.75
    assert result["trades"][0]["pnl"] == 0.49750000000000005
    assert result["metrics"][0]["brier_score"] == 0.0625
    assert result["metrics"][0]["roi_ci95_low"] == pytest.approx(0.9900497512)
    assert result["metrics"][0]["sample_adequate"] is False
    assert result["metrics"][0]["verdict"] == "insufficient_sample"


def test_rejects_lookahead_forecast_and_price() -> None:
    forecast = Forecast(DAY, datetime(2026, 1, 3, tzinfo=UTC), "GFS", "0", 10)
    market = Market(DAY, "m1", "t1", "10", 10, 10, True, True, True, 1, "Madrid 10")
    price = Price("t1", datetime(2026, 1, 3, tzinfo=UTC), 0.1)
    result = run_backtest([forecast], [market], [price])
    assert result["status"] == "insufficient_data"
    assert result["trades"] == []
    assert result["data_quality"]["missing_pre_cutoff_forecast_day"] == 1


def test_rounds_decimal_forecast_into_exact_bucket() -> None:
    forecast = Forecast(DAY, datetime(2026, 1, 1, tzinfo=UTC), "ECMWF", "0", 14.8)
    market = Market(DAY, "m2", "t2", "15", 15, 15, True, True, True, 1, "Madrid 15")

    result = run_backtest([forecast], [market], [Price("t2", CUTOFF, 0.20)])

    assert result["probability_rows"][0]["probability"] == 1.0
    assert result["trades"][0]["bucket"] == "15"
