from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from typing import TypeVar

T = TypeVar("T")


def bootstrap_interval(
    values: Sequence[T],
    statistic: Callable[[list[T]], float],
    iterations: int = 2_000,
    confidence: float = 0.95,
    seed: int = 42,
) -> tuple[float | None, float | None]:
    """Return a deterministic percentile bootstrap confidence interval."""
    if not values:
        return None, None
    if iterations < 1:
        raise ValueError("iterations must be positive")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between 0 and 1")
    rng = random.Random(seed)
    sample_size = len(values)
    estimates = sorted(
        statistic([values[rng.randrange(sample_size)] for _ in range(sample_size)])
        for _ in range(iterations)
    )
    tail = (1 - confidence) / 2
    lower_index = max(0, int(tail * iterations))
    upper_index = min(iterations - 1, int((1 - tail) * iterations) - 1)
    return estimates[lower_index], estimates[upper_index]
