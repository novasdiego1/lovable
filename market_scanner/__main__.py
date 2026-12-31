import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import feeds
from .analysis import PERIODS, indicators, setups, structure


def scan(mode):
    started = feeds.now()
    errors = []

    def batch(tasks):
        with ThreadPoolExecutor(max_workers=12) as pool:
            jobs = {pool.submit(fn, *args): k for k, (fn, *args) in tasks.items()}
            results = {}
            for job in as_completed(jobs):
                key = jobs[job]
                try:
                    results[key] = job.result()
                except (OSError, ValueError, LookupError, TypeError) as e:
                    errors.append({"task": str(key), "message": str(e)[:240], "ts": feeds.now()})
            return results

    markets = batch({s: (feeds.tickers, s) for s in feeds.URL})
    allowed = batch({src: (feeds.crypto_symbols, src) for src in ("usdm", "okx") if src in markets})
    for src, symbols in allowed.items():
        markets[src] = {a: r for a, r in markets[src].items() if r["symbol"] in symbols}
    assets = feeds.universe(markets)
    records = {}
    for asset in assets:
        choices = {s: markets[s][asset] for s in feeds.URL if asset in markets.get(s, {})}
        if not choices:
            errors.append({"task": asset, "message": "missing market", "ts": feeds.now()})
            continue
        src = next(iter(choices))
        records[asset] = {
            "source": src,
            "symbol": choices[src]["symbol"],
            "markets": choices,
            "frames": {},
        }
    print("Markets", {k: len(v) for k, v in markets.items()}, flush=True)
    histories = batch(
        {
            (a, t): (feeds.history, r["source"], r["symbol"], t)
            for a, r in records.items()
            for t in PERIODS
        }
    )
    for (a, t), bars in histories.items():
        if len(bars) < 51:
            records[a]["frames"][t] = {
                "bars": bars,
                "indicators": None,
                "reason": "insufficient_history",
            }
            continue
        ind = indicators(bars)
        btc = histories.get(("BTC", t))
        if btc and len(btc) >= 21 and btc[-1][0] == bars[-1][0]:
            ind["rs_btc20"] = (1 + ind["return20"]) / (btc[-1][4] / btc[-21][4]) - 1
        records[a]["frames"][t] = dict(bars=bars, indicators=ind, **structure(bars, ind))
    meta = {}
    if "usdm" in markets:
        meta["premium"] = (feeds.get, "usdm", "premiumIndex")
    if "okx" in markets:
        meta["oi"] = (lambda: feeds.get("okx", "public/open-interest", instType="SWAP"),)
    if "bybit" in markets:
        meta["linear"] = (feeds.tickers, "bybit")
    aux = batch(meta)
    if "linear" in aux:
        markets["bybit"] = aux["linear"]
    premium = {r["symbol"]: r for r in aux.get("premium", [])}
    oi = {r["instId"]: r for r in aux.get("oi", [])}
    deriv = batch({a: (feeds.derivatives, a, markets, premium, oi) for a in records})
    books = batch({a: (feeds.book, r["source"], r["symbol"]) for a, r in records.items()})
    fresh = batch({s: (feeds.tickers, s) for s in {r["source"] for r in records.values()}})
    end = feeds.now()
    modes = ["scalp", "swing"] if mode == "ambos" else [mode]
    ranked = {m: [] for m in modes}
    ages = []
    for a, r in records.items():
        r["derivatives"] = deriv.get(a)
        tick = fresh.get(r["source"], {}).get(a)
        if not tick or a not in books:
            errors.append({"task": a, "message": "revalidation failed", "ts": end})
            continue
        q = {**tick, **books[a]}
        age = q["age_s"] = (end - min(q["ts"], q["book_ts"])) / 1000
        r["quote"] = q
        if max(q["ts"], q["book_ts"]) > end + 2000:
            errors.append({"task": a, "message": "future timestamp", "ts": end})
            continue
        ages.append(age)
        if age > 60:
            errors.append({"task": a, "message": "stale for scalp", "ts": end})
        for m in modes:
            ranked[m].extend(setups(a, r["frames"], q, m))
    for group in ranked.values():
        group.sort(key=lambda c: (-c["score"], c["asset"]))
    summary = {
        "start_ms": started,
        "end_ms": end,
        "mode": mode,
        "source_counts": {s: sum(r["source"] == s for r in records.values()) for s in markets},
        "assets": len(records),
        "frames": len(histories),
        "with_indicators": sum(
            bool(f["indicators"]) for r in records.values() for f in r["frames"].values()
        ),
        "complete": sum(len(r["frames"]) == 6 for r in records.values()),
        "derivatives": len(deriv),
        "quotes": len(ages),
        "fresh60": sum(x <= 60 for x in ages),
        "max_age_s": max(ages, default=None),
        "errors": len(errors),
        "candidates": {m: len(g) for m, g in ranked.items()},
        "top3": {m: g[:3] for m, g in ranked.items()},
    }
    return {
        "summary": summary,
        "assets": records,
        "candidates": ranked,
        "errors": errors,
        "cost_bps_per_side": 12,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["scalp", "swing", "ambos"], default="ambos")
    result = scan(parser.parse_args().mode)
    Path("market-scan.json").write_text(json.dumps(result, allow_nan=False, separators=(",", ":")))
    s = result["summary"]
    print("MARKET_SCAN_SUMMARY " + json.dumps(s))
    print("ERROR_SAMPLE " + json.dumps(result["errors"][:6]))
    if not s["frames"] or not s["quotes"] or (s["mode"] != "swing" and not s["fresh60"]):
        raise SystemExit(1)
