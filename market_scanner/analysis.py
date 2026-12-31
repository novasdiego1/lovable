import itertools
from math import isfinite
from statistics import fmean

PERIODS = {"5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400, "1w": 604800}


def smooth(values, n, wilder=False):
    a = 1 / n if wilder else 2 / (n + 1)
    out = [fmean(values[:n])]
    for v in values[n:]:
        out.append(out[-1] + a * (v - out[-1]))
    return out


def closed(rows, tf, now):
    step = PERIODS[tf] * 1000
    bars = sorted([r for r in rows if r[0] + step <= now])
    if not bars or now - bars[-1][0] >= 2 * step:
        raise ValueError("short or outdated history")
    for i, (t, o, h, l, c, v) in enumerate(bars):
        if not (
            all(map(isfinite, (o, h, l, c, v))) and 0 < l <= min(o, c) <= max(o, c) <= h and v >= 0
        ):
            raise ValueError("invalid OHLCV")
        if i and t - bars[i - 1][0] != step:
            raise ValueError("noncontinuous history")
    return bars


def indicators(bars):
    _, _o, h, l, c, v = zip(*bars)
    delta = [b - a for a, b in itertools.pairwise(c)]

    def wild(xs):
        return smooth(xs, 14, True)

    gain = wild([max(x, 0) for x in delta])[-1]
    loss = wild([max(-x, 0) for x in delta])[-1]
    fast = smooth(c, 12)[14:]
    macd = [x - y for x, y in zip(fast, smooth(c, 26))]
    signal = smooth(macd, 9)[-1]
    tr = []
    plus = []
    minus = []
    for i in range(1, len(c)):
        tr.append(max(h[i], c[i - 1]) - min(l[i], c[i - 1]))
        up, down = h[i] - h[i - 1], l[i - 1] - l[i]
        plus.append(up if up > max(0, down) else 0)
        minus.append(down if down > max(0, up) else 0)
    dx = [100 * abs(p - m) / (p + m) if p + m else 0 for p, m in zip(wild(plus), wild(minus))]
    avg = fmean(v[-21:-1])
    return {
        "rsi14": 100 * gain / (gain + loss) if gain + loss else 50,
        "macd": macd[-1],
        "signal": signal,
        "histogram": macd[-1] - signal,
        "ema20": smooth(c, 20)[-1],
        "sma50": fmean(c[-50:]),
        "atr14": wild(tr)[-1],
        "adx14": wild(dx)[-1],
        "rvol20": v[-1] / avg if avg else None,
        "return20": c[-1] / c[-21] - 1,
    }


def structure(bars, ind):
    _, o, h, l, c, _ = zip(*bars)
    s, r = min(l[-21:-1]), max(h[-21:-1])
    events = []

    def add(name, d, level):
        events.append({"event": name, "side": d, "level": level})

    for side, sign, highs, lows in [("LONG", 1, h, l), ("SHORT", -1, l, h)]:
        hi, lo, price = ([sign * x for x in seq] for seq in (highs, lows, c))

        def pivots(xs):
            return [
                xs[i]
                for i in range(2, len(xs) - 3)
                if xs[i] > max(xs[i - 2 : i] + xs[i + 1 : i + 3])
            ]

        tops = pivots(hi)
        bottoms = pivots([-x for x in lo])
        if len(tops) >= 2 and len(bottoms) >= 2 and price[-2] <= tops[-1] < price[-1]:
            if tops[-1] < tops[-2] and bottoms[-1] > bottoms[-2]:
                add("CHOCH", side, sign * tops[-1])
            elif tops[-1] > tops[-2] and bottoms[-1] < bottoms[-2]:
                add("BOS", side, sign * tops[-1])
        level = max(hi[-21:-1])
        if price[-1] > level:
            add("breakout", side, sign * level)
        floor = min(lo[-21:-1])
        if lo[-1] < floor < price[-1]:
            add("sweep", side, sign * floor)
        prev = max(hi[-22:-2])
        if price[-2] > prev and lo[-1] <= prev < price[-1]:
            add("retest", side, sign * prev)
        ema = sign * ind["ema20"]
        if (
            ema > sign * ind["sma50"]
            and price[-2] > ema
            and lo[-1] <= ema < price[-1]
            and price[-1] > sign * o[-1]
        ):
            add("pullback", side, ind["ema20"])
    return {"support": s, "resistance": r, "events": events}


def setups(asset, frames, quote, mode, cost_bps=12):
    if not -2 <= quote["age_s"] <= (60 if mode == "scalp" else 300):
        return []
    trigger, confirm, trend = ("5m", "15m", "1h") if mode == "scalp" else ("1h", "4h", "1d")
    if not all(frames.get(tf, {}).get("indicators") for tf in (trigger, confirm, trend)):
        return []
    f = frames[trigger]
    ind = f["indicators"]
    atr = ind["atr14"]
    if atr <= 0:
        return []
    last = f["bars"][-1]
    out = []
    for side, d in [("LONG", 1), ("SHORT", -1)]:
        evidence = [e for e in f["events"] if e["side"] == side]
        entry = quote["ask" if d == 1 else "bid"]
        if not evidence or abs(entry - last[4]) > atr:
            continue
        align = sum(
            d * (frames[t]["indicators"]["ema20"] - frames[t]["indicators"]["sma50"]) > 0
            for t in (confirm, trend)
        )
        if not align:
            continue
        risk = max(atr, d * (entry - last[3 if d == 1 else 2]) + 0.2 * atr)
        stop = entry - d * risk
        cost = cost_bps / 10000

        def fees(exit_price, cost=cost, entry=entry):
            return cost * (entry + exit_price)

        targets = {}
        for i, m in enumerate((1, 2, 3), 1):
            tp = entry + d * m * risk
            targets[f"tp{i}"] = {
                "price": tp,
                "rr_gross": m,
                "rr_net": (m * risk - fees(tp)) / (risk + fees(stop)),
            }
        if min(stop, tp) <= 0 or targets["tp2"]["rr_net"] < 1:
            continue
        score = (
            2 * align
            + len(evidence)
            + (ind["adx14"] >= 20)
            + ((ind["rvol20"] or 0) > 1)
            + (d * (ind.get("rs_btc20") or 0) > 0)
        )
        out.append(
            dict(
                asset=asset,
                mode=mode,
                side=side,
                score=score,
                tf=trigger,
                evidence=evidence,
                entry=entry,
                sl=stop,
                **targets,
            )
        )
    return out
