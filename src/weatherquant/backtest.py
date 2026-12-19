from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, date, datetime, time
from statistics import mean
from typing import Any

from .models import Forecast, Market, Price
from .settlement import round_madrid_temperature
from .statistics import bootstrap_interval


def run_backtest(
    forecasts: Iterable[Forecast],
    markets: Iterable[Market],
    prices: Iterable[Price],
    thresholds: tuple[float, ...] = (0.05, 0.10, 0.15),
    slippage_bps: float = 50,
    fee_bps: float = 0,
    minimum_trades: int = 30,
) -> dict[str, Any]:
    by_day_forecasts: dict[date, list[Forecast]] = defaultdict(list)
    by_day_markets: dict[date, list[Market]] = defaultdict(list)
    by_token_prices: dict[str, list[Price]] = defaultdict(list)
    quality = defaultdict(int)
    for row in forecasts:
        if math.isfinite(row.daily_max_c):
            by_day_forecasts[row.target_date].append(row)
        else:
            quality["invalid_forecast"] += 1
    for row in markets:
        if row.resolved and row.outcome in (0, 1):
            by_day_markets[row.date].append(row)
        else:
            quality["unresolved_market"] += 1
    for row in prices:
        if 0 <= row.price <= 1:
            by_token_prices[row.token_id].append(row)
        else:
            quality["invalid_price"] += 1
    for rows in by_token_prices.values():
        rows.sort(key=lambda x: x.timestamp)

    all_trades: list[dict[str, Any]] = []
    probability_rows: list[dict[str, Any]] = []
    eligible_days = 0
    model_errors: dict[str, list[float]] = defaultdict(list)

    for day in sorted(set(by_day_markets) | set(by_day_forecasts)):
        cutoff = datetime.combine(day, time(), UTC)
        available = [row for row in by_day_forecasts[day] if row.issued_at <= cutoff]
        if not available:
            quality["missing_pre_cutoff_forecast_day"] += 1
            continue
        day_markets = by_day_markets.get(day, [])
        if not day_markets:
            quality["missing_resolved_market_day"] += 1
            continue
        corrected = []
        for forecast in available:
            history = model_errors[forecast.model]
            bias = mean(history[-30:]) if history else 0.0
            corrected.append(round_madrid_temperature(forecast.daily_max_c - bias))
        if not corrected:
            continue
        eligible_days += 1
        for market in day_markets:
            probability = sum(market.contains(value) for value in corrected) / len(corrected)
            candidates = [
                p for p in by_token_prices.get(market.token_id, []) if p.timestamp <= cutoff
            ]
            if not candidates:
                quality["missing_pre_cutoff_price"] += 1
                continue
            market_price = candidates[-1].price
            probability_rows.append(
                {
                    "date": day,
                    "token_id": market.token_id,
                    "probability": probability,
                    "market_price": market_price,
                    "outcome": market.outcome,
                }
            )
            for threshold in thresholds:
                edge = probability - market_price
                if edge + 1e-12 < threshold:
                    continue
                entry = min(1.0, market_price * (1 + slippage_bps / 10_000))
                cost = entry + entry * fee_bps / 10_000
                pnl = float(market.outcome) - cost
                all_trades.append(
                    {
                        "date": day,
                        "threshold": threshold,
                        "market_id": market.market_id,
                        "token_id": market.token_id,
                        "bucket": market.bucket,
                        "model_probability": probability,
                        "market_price": market_price,
                        "edge": edge,
                        "entry_price": entry,
                        "execution_cost": cost - market_price,
                        "outcome": market.outcome,
                        "pnl": pnl,
                    }
                )
        # Calibrate only after the date has resolved, using the winning bucket midpoint as proxy.
        winner = next((m for m in day_markets if m.outcome == 1), None)
        if winner is not None and winner.lower_c is not None and winner.upper_c is not None:
            actual = (winner.lower_c + winner.upper_c) / 2
            for f in available:
                model_errors[f.model].append(f.daily_max_c - actual)

    metrics = []
    daily_rows = []
    for threshold in thresholds:
        trades = [t for t in all_trades if t["threshold"] == threshold]
        probs = probability_rows
        invested = sum(t["entry_price"] for t in trades)
        pnl = sum(t["pnl"] for t in trades)
        equity = 0.0
        peak = 0.0
        max_drawdown = 0.0
        by_day = defaultdict(float)
        for trade in trades:
            by_day[trade["date"]] += trade["pnl"]
        for day in sorted(by_day):
            equity += by_day[day]
            peak = max(peak, equity)
            drawdown = peak - equity
            max_drawdown = max(max_drawdown, drawdown)
            daily_rows.append(
                {
                    "date": day,
                    "threshold": threshold,
                    "daily_pnl": by_day[day],
                    "equity": equity,
                    "drawdown": drawdown,
                }
            )
        clipped = [
            (
                p["date"],
                max(1e-12, min(1 - 1e-12, p["probability"])),
                p["outcome"],
            )
            for p in probs
        ]
        brier = mean((p - y) ** 2 for _, p, y in clipped) if clipped else None
        log_loss = (
            mean(-(y * math.log(p) + (1 - y) * math.log(1 - p)) for _, p, y in clipped)
            if clipped
            else None
        )
        scores_by_day: dict[date, list[tuple[float, float]]] = defaultdict(list)
        for score_day, probability, outcome in clipped:
            scores_by_day[score_day].append(
                (
                    (probability - outcome) ** 2,
                    -(outcome * math.log(probability) + (1 - outcome) * math.log(1 - probability)),
                )
            )
        daily_scores = [
            (mean(score[0] for score in scores), mean(score[1] for score in scores))
            for scores in scores_by_day.values()
        ]
        brier_low, brier_high = bootstrap_interval(
            daily_scores, lambda sample: mean(score[0] for score in sample), seed=43
        )
        log_low, log_high = bootstrap_interval(
            daily_scores, lambda sample: mean(score[1] for score in sample), seed=44
        )
        roi_low, roi_high = bootstrap_interval(
            trades,
            lambda sample: (
                sum(item["pnl"] for item in sample) / sum(item["entry_price"] for item in sample)
            ),
            seed=45,
        )
        sample_adequate = len(trades) >= minimum_trades
        if not sample_adequate:
            verdict = "insufficient_sample"
        elif roi_low is not None and roi_low > 0:
            verdict = "positive_edge"
        elif roi_high is not None and roi_high < 0:
            verdict = "negative_edge"
        else:
            verdict = "inconclusive"
        metrics.append(
            {
                "threshold": threshold,
                "trades": len(trades),
                "invested": invested,
                "pnl": pnl,
                "roi": pnl / invested if invested else None,
                "roi_ci95_low": roi_low,
                "roi_ci95_high": roi_high,
                "max_drawdown": max_drawdown,
                "brier_score": brier,
                "brier_ci95_low": brier_low,
                "brier_ci95_high": brier_high,
                "log_loss": log_loss,
                "log_loss_ci95_low": log_low,
                "log_loss_ci95_high": log_high,
                "execution_costs": sum(t["execution_cost"] for t in trades),
                "minimum_trades": minimum_trades,
                "sample_adequate": sample_adequate,
                "verdict": verdict,
            }
        )

    return {
        "status": "ok" if eligible_days and probability_rows else "insufficient_data",
        "eligible_days": eligible_days,
        "probability_rows": probability_rows,
        "trades": all_trades,
        "metrics": metrics,
        "daily": daily_rows,
        "data_quality": dict(sorted(quality.items())),
    }
