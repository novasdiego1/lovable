from weatherquant.polymarket import parse_temperature_bucket


def test_bucket_parser() -> None:
    assert parse_temperature_bucket("Will Madrid be between 20 and 21 °C?")[:2] == (20.0, 21.0)
    assert parse_temperature_bucket("Will Madrid be 25 or higher °C?")[:2] == (25.0, None)
    assert parse_temperature_bucket("Will Madrid be 7 or lower °C?")[:2] == (None, 7.0)
