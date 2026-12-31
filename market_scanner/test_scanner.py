import unittest

from market_scanner.analysis import closed, indicators, setups, structure
from market_scanner.feeds import MANDATORY, universe


class Scanner(unittest.TestCase):
    def setUp(self):
        self.bars = [[i * 300000, 100 + i, 101 + i, 99 + i, 100 + i, 10] for i in range(100)]

    def test_closed(self):
        self.assertEqual(len(closed(self.bars, "5m", 29999999)), 99)
        with self.assertRaises(ValueError):
            closed(self.bars, "5m", 30300000)

    def test_indicators(self):
        ind = indicators(self.bars)
        for key, v in {
            "rsi14": 100,
            "adx14": 100,
            "macd": 7,
            "atr14": 2,
            "sma50": 174.5,
            "ema20": 189.5,
            "rvol20": 1,
        }.items():
            self.assertAlmostEqual(ind[key], v)

    def test_breakout(self):
        self.bars[-1][4] = 200
        self.assertEqual(
            structure(self.bars, indicators(self.bars))["events"][0]["event"], "breakout"
        )

    def test_universe(self):
        assets = universe({"spot": {str(i): {"volume_usdt": i} for i in range(100)}})
        self.assertEqual(len(assets), 50)
        self.assertTrue(set(MANDATORY) <= set(assets))
        self.assertEqual(assets[-1], "65")

    def test_cost_and_age(self):
        frame = {
            "indicators": indicators(self.bars),
            "bars": self.bars,
            "events": [{"side": "LONG"}],
        }
        frames = dict.fromkeys(["5m", "15m", "1h"], frame)
        quote = {"age_s": 60, "ask": 199, "bid": 198.9}
        candidate = setups("BTC", frames, quote, "scalp")[0]
        self.assertLess(candidate["tp2"]["rr_net"], 2)
        quote["age_s"] = 60.001
        self.assertFalse(setups("BTC", frames, quote, "scalp"))
