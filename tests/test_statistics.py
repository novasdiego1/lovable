import pytest

from weatherquant.statistics import bootstrap_interval


def test_bootstrap_interval_is_deterministic() -> None:
    values = [1.0, 2.0, 3.0, 4.0]

    first = bootstrap_interval(values, lambda sample: sum(sample) / len(sample), iterations=500)
    second = bootstrap_interval(values, lambda sample: sum(sample) / len(sample), iterations=500)

    assert first == second
    assert first[0] == pytest.approx(1.5)
    assert first[1] == pytest.approx(3.75)


def test_bootstrap_empty_input() -> None:
    assert bootstrap_interval([], lambda sample: 0.0) == (None, None)
