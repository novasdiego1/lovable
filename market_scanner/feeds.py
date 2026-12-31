import threading
import time
from math import isfinite

import requests

from .analysis import PERIODS, closed

URL = {
    "spot": "https://api.binance.com/api/v3/",
    "usdm": "https://fapi.binance.com/fapi/v1/",
    "bybit": "https://api.bybit.com/v5/market/",
    "okx": "https://www.okx.com/api/v5/",
}
LOCAL = threading.local()
LOCK = threading.Lock()
NEXT = dict.fromkeys(URL, 0)
MANDATORY = [
    "BTC",
    "ETH",
    "SOL",
    "XRP",
    "NEAR",
    "PEPE",
    "DOGE",
    "SUI",
    "ADA",
    "LINK",
    "DOT",
    "POL",
    "LTC",
    "ETC",
    "ZEC",
]
EXCLUDE = {
    "USDT",
    "USDC",
    "BUSD",
    "TUSD",
    "FDUSD",
    "DAI",
    "USDE",
    "USD1",
    "USDP",
    "PYUSD",
    "USDS",
    "USDD",
    "USDG",
    "USDF",
    "USTC",
    "EUR",
    "TRY",
    "BRL",
    "GBP",
    "AUD",
    "AEUR",
    "XUSD",
    "RLUSD",
    "U",
    "USUALUSD",
}


def now():
    return time.time_ns() // 1000000


def get(src, path, **params):
    if not hasattr(LOCAL, "session"):
        LOCAL.session = requests.Session()
    for attempt in range(3):
        with LOCK:
            start = max(time.monotonic(), NEXT[src])
            NEXT[src] = start + (0.105 if src == "okx" else 0.085)
        time.sleep(max(0, start - time.monotonic()))
        try:
            res = LOCAL.session.get(URL[src] + path, params=params, timeout=(4, 7))
            if res.status_code in (418, 429):
                with LOCK:
                    NEXT[src] = max(
                        NEXT[src],
                        time.monotonic() + min(60, int(res.headers.get("Retry-After", 5))),
                    )
                raise ValueError(f"HTTP {res.status_code} rate limit")
            res.raise_for_status()
            data = res.json()
            if src == "bybit":
                if data["retCode"]:
                    raise ValueError(data["retMsg"])
                return data["result"].get("list", data["result"]), int(data["time"])
            if src == "okx":
                if data["code"] != "0":
                    raise ValueError(data["msg"])
                return data["data"]
            return data
        except requests.RequestException as exc:
            if attempt == 2 or (exc.response is not None and exc.response.status_code < 500):
                raise
            time.sleep(2**attempt)


def tickers(src):
    if src == "okx":
        rows = get(src, "market/tickers", instType="SPOT")
    elif src == "bybit":
        rows, ts = get(src, "tickers", category="linear")
    else:
        rows = get(src, "ticker/24hr")
    result = {}
    for r in rows:
        symbol = r.get("symbol") or r.get("instId", "")
        if not symbol.endswith("USDT") or "_" in symbol:
            continue
        asset = symbol[:-4].rstrip("-")
        if asset in EXCLUDE or not asset.isalnum():
            continue
        if asset in ("1000PEPE", "1000PEPEPERP"):
            asset = "PEPE"
        try:
            vol = float(r.get("quoteVolume") or r.get("turnover24h") or r.get("volCcy24h"))
            last = float(r.get("lastPrice") or r.get("last"))
            if not (0 < vol < float("inf") and 0 < last < float("inf")):
                continue
            row = {
                "symbol": symbol,
                "volume_usdt": vol,
                "last": last,
                "ts": ts if src == "bybit" else int(r.get("ts") or r["closeTime"]),
            }
            if src == "bybit" and r.get("fundingRate") and r.get("openInterest"):
                row.update(funding=float(r["fundingRate"]), oi=float(r["openInterest"]))
            result[asset] = row
        except (TypeError, KeyError, ValueError):
            continue
    if not result:
        raise ValueError("empty universe")
    return result


def crypto_symbols(src):
    if src == "usdm":
        return {
            r["symbol"]
            for r in get(src, "exchangeInfo")["symbols"]
            if r["underlyingType"] == "COIN"
            and r["contractType"] == "PERPETUAL"
            and r["status"] == "TRADING"
        }
    return {
        r["instId"]
        for r in get(src, "public/instruments", instType="SPOT")
        if r.get("instCategory", "1") == "1" and r["state"] == "live"
    }


def universe(markets):
    volumes = {}
    for src in ("spot", "okx", "usdm", "bybit"):
        if len(set(volumes) - set(MANDATORY)) >= 35:
            break
        for asset, r in markets.get(src, {}).items():
            if src == "spot" and "usdm" in markets and asset not in markets["usdm"]:
                continue
            volumes.setdefault(asset, r["volume_usdt"])
    return list(dict.fromkeys(MANDATORY + sorted(volumes, key=volumes.get, reverse=True)))[:50]


def history(src, symbol, tf):
    if src == "okx":
        bar = dict(zip(PERIODS, ["5m", "15m", "1H", "4H", "1Dutc", "1Wutc"]))[tf]
        data = get(src, "market/candles", instId=symbol, bar=bar, limit=150)
        data = [x for x in data if x[8] == "1"]
    elif src == "bybit":
        interval = dict(zip(PERIODS, ["5", "15", "60", "240", "D", "W"]))[tf]
        data, _ = get(src, "kline", category="linear", symbol=symbol, interval=interval, limit=150)
    else:
        data = get(src, "klines", symbol=symbol, interval=tf, limit=150)
    return closed([[int(x[0]), *map(float, x[1:6])] for x in data], tf, now())


def book(src, symbol):
    ts = now()
    if src == "okx":
        data = get(src, "market/books", instId=symbol, sz=10)[0]
        ts = int(data["ts"])
    elif src == "bybit":
        data = get(src, "orderbook", category="linear", symbol=symbol, limit=10)[0]
        ts = int(data["ts"])
    else:
        data = get(src, "depth", symbol=symbol, limit=10)
        ts = int(data.get("E", ts))
    bids, asks = (
        [[float(p), float(q)] for p, q, *_ in data.get(k, data.get(k[0]))] for k in ("bids", "asks")
    )
    bid, ask = bids[0][0], asks[0][0]
    if not 0 < bid <= ask or not isfinite(ask):
        raise ValueError("invalid spread")
    return {"bids": bids, "asks": asks, "bid": bid, "ask": ask, "book_ts": ts}


def derivatives(asset, markets, premiums, oi):
    if asset in markets.get("usdm", {}):
        sym = markets["usdm"][asset]["symbol"]
        if sym in premiums:
            row = get("usdm", "openInterest", symbol=sym)
            return {
                "source": "usdm",
                "symbol": sym,
                "oi": float(row["openInterest"]),
                "oi_ts": row["time"],
                "funding": float(premiums[sym]["lastFundingRate"]),
                "funding_ts": premiums[sym]["time"],
            }
    row = markets.get("bybit", {}).get(asset, {})
    if "oi" in row:
        return {
            "source": "bybit",
            "symbol": row["symbol"],
            "oi": row["oi"],
            "funding": row["funding"],
            "oi_ts": row["ts"],
            "funding_ts": row["ts"],
        }
    sym = asset + "-USDT-SWAP"
    if sym in oi:
        r = get("okx", "public/funding-rate", instId=sym)[0]
        return {
            "source": "okx",
            "symbol": sym,
            "oi": float(oi[sym]["oi"]),
            "oi_ts": int(oi[sym]["ts"]),
            "funding": float(r["fundingRate"]),
            "funding_ts": int(r["ts"]),
        }
    raise ValueError("no perpetual data")
