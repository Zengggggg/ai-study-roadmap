from datetime import UTC, datetime, timedelta

from app.domain.policies import valid_interval


def test_booking_interval_must_be_ordered_and_timezone_aware() -> None:
    start = datetime.now(UTC)
    assert valid_interval(start, start + timedelta(minutes=30))
    assert not valid_interval(start, start)
    assert not valid_interval(start.replace(tzinfo=None), start + timedelta(minutes=30))
