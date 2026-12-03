from datetime import datetime


def valid_interval(starts_at: datetime, ends_at: datetime) -> bool:
    return starts_at.tzinfo is not None and starts_at < ends_at
