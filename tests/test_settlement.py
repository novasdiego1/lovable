import pytest

from weatherquant.settlement import round_madrid_temperature


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (13.4, 13),
        (13.5, 14),
        (16.5, 17),
        (-1.7, -2),
        (-8.5, -8),
    ],
)
def test_madrid_contract_rounding(value: float, expected: int) -> None:
    assert round_madrid_temperature(value) == expected
