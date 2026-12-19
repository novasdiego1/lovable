from __future__ import annotations

import math


def round_madrid_temperature(value_c: float) -> int:
    """Apply Polymarket Madrid's whole-Celsius settlement rule.

    Values exactly halfway between integers round toward the next higher
    integer, including negative values (for example, -8.5 becomes -8).
    """
    return math.floor(value_c + 0.5)
