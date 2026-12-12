from __future__ import annotations

import argparse
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .backtest import run_backtest
from .history import merge_history, read_history_rows
from .io import dataclass_rows, read_forecasts, read_markets, read_prices, write_csv, write_json
from .polymarket import PolymarketClient
from .weather import OpenMeteoClient


def _write_results(output: Path, result: dict, metadata: dict) -> None:
    trade_fields = [
        "date",
        "threshold",
        "market_id",
        "token_id",
        "bucket",
        "model_probability",
        "market_price",
        "edge",
        "entry_price",
        "execution_cost",
        "outcome",
        "pnl",
    ]
    metric_fields = [
        "threshold",
        "trades",
        "invested",
        "pnl",
        "roi",
        "roi_ci95_low",
        "roi_ci95_high",
        "max_drawdown",
        "brier_score",
        "brier_ci95_low",
        "brier_ci95_high",
        "log_loss",
        "log_loss_ci95_low",
        "log_loss_ci95_high",
        "execution_costs",
        "minimum_trades",
        "sample_adequate",
        "verdict",
    ]
    daily_fields = ["date", "threshold", "daily_pnl", "equity", "drawdown"]
    write_csv(output / "trades.csv", result["trades"], trade_fields)
    write_csv(output / "metrics.csv", result["metrics"], metric_fields)
    write_csv(output / "daily.csv", result["daily"], daily_fields)
    write_json(output / "data_quality.json", result["data_quality"])
    write_json(
        output / "summary.json",
        {
            **metadata,
            **{k: result[k] for k in ("status", "eligible_days", "metrics", "data_quality")},
        },
    )


def online_run(days: int, output: Path, previous_results: Path | None = None) -> int:
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    weather = OpenMeteoClient()
    poly = PolymarketClient()
    forecasts = weather.historical_daily_max_forecasts(start, end)
    madrid_timezone = ZoneInfo("Europe/Madrid")
    madrid_now = datetime.now(madrid_timezone)
    prospective_date = madrid_now.date() + timedelta(days=1)
    captured_at = datetime.now(UTC)
    target_start = datetime.combine(prospective_date, time(), madrid_timezone).astimezone(UTC)
    lead_hours = (target_start - captured_at).total_seconds() / 3600
    prospective_ensembles = weather.current_ensembles(prospective_date)
    prospective_markets = poly.madrid_markets(prospective_date)
    prospective_prices = []
    for market in prospective_markets:
        snapshots = poly.price_history(
            market.token_id, captured_at - timedelta(days=7), captured_at
        )
        for snapshot in snapshots:
            prospective_prices.append(
                {
                    "target_date": prospective_date,
                    "captured_at": captured_at,
                    "market_id": market.market_id,
                    "token_id": market.token_id,
                    "bucket": market.bucket,
                    "observed_at": snapshot.timestamp,
                    "price": snapshot.price,
                    "lead_hours": lead_hours,
                }
            )
    markets = poly.madrid_resolved_markets(start, end)
    prices = []
    for market in markets:
        cutoff = datetime.combine(market.date, time(), UTC)
        prices.extend(poly.price_history(market.token_id, cutoff - timedelta(days=3), cutoff))
    result = run_backtest(forecasts, markets, prices)
    write_csv(
        output / "forecasts.csv",
        dataclass_rows(forecasts),
        ["target_date", "issued_at", "model", "member", "daily_max_c"],
    )
    ensemble_fields = ["target_date", "issued_at", "model", "member", "daily_max_c", "lead_hours"]
    current_ensemble_rows = dataclass_rows(prospective_ensembles)
    for row in current_ensemble_rows:
        row["lead_hours"] = lead_hours
    ensemble_history = merge_history(
        read_history_rows(previous_results, "ensemble_history.csv", "prospective_ensembles.csv"),
        current_ensemble_rows,
        ("target_date", "issued_at", "model", "member"),
    )
    price_snapshot_fields = [
        "target_date",
        "captured_at",
        "market_id",
        "token_id",
        "bucket",
        "observed_at",
        "price",
        "lead_hours",
    ]
    price_snapshot_history = merge_history(
        read_history_rows(previous_results, "price_snapshot_history.csv"),
        prospective_prices,
        ("target_date", "captured_at", "token_id"),
    )
    write_csv(output / "prospective_ensembles.csv", current_ensemble_rows, ensemble_fields)
    write_csv(output / "ensemble_history.csv", ensemble_history, ensemble_fields)
    write_csv(output / "price_snapshot_history.csv", price_snapshot_history, price_snapshot_fields)
    write_csv(
        output / "markets.csv",
        dataclass_rows(markets),
        [
            "date",
            "market_id",
            "token_id",
            "bucket",
            "lower_c",
            "upper_c",
            "lower_inclusive",
            "upper_inclusive",
            "resolved",
            "outcome",
            "question",
        ],
    )
    write_csv(output / "prices.csv", dataclass_rows(prices), ["token_id", "timestamp", "price"])
    _write_results(
        output,
        result,
        {
            "window": {"start": start, "end": end, "days": days},
            "station": "LEMD",
            "mode": "public-apis-read-only",
            "slippage_bps": 50,
            "fee_bps": 0,
            "history": {
                "ensemble_rows": len(ensemble_history),
                "price_snapshot_rows": len(price_snapshot_history),
                "previous_artifact_loaded": bool(previous_results and previous_results.exists()),
                "capture_lead_hours": lead_hours,
            },
            "minimum_trades_for_conclusion": 30,
        },
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="weatherquant")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="download public data and run the 45-day study")
    run.add_argument("--days", type=int, default=45)
    run.add_argument("--output", type=Path, default=Path("results"))
    run.add_argument("--previous-results", type=Path)
    backtest = sub.add_parser("backtest", help="run against captured, immutable CSV inputs")
    backtest.add_argument("--forecasts", type=Path, required=True)
    backtest.add_argument("--markets", type=Path, required=True)
    backtest.add_argument("--prices", type=Path, required=True)
    backtest.add_argument("--output", type=Path, default=Path("results"))
    args = parser.parse_args(argv)
    if args.command == "run":
        return online_run(args.days, args.output, args.previous_results)
    result = run_backtest(
        read_forecasts(args.forecasts), read_markets(args.markets), read_prices(args.prices)
    )
    _write_results(args.output, result, {"mode": "captured-csv-read-only", "station": "LEMD"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
