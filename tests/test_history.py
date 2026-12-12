from weatherquant.history import merge_history


def test_merge_history_deduplicates_and_prefers_current() -> None:
    previous = [{"target_date": "2026-12-12", "member": "m1", "daily_max_c": "10.0"}]
    current = [
        {"target_date": "2026-12-12", "member": "m1", "daily_max_c": 11.0},
        {"target_date": "2026-12-12", "member": "m2", "daily_max_c": 12.0},
    ]

    merged = merge_history(previous, current, ("target_date", "member"))

    assert len(merged) == 2
    assert merged[0]["daily_max_c"] == 11.0
