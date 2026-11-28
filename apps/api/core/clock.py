from datetime import date, datetime, time, timedelta, timezone

# India has no DST, so a fixed offset is exact and needs no tzdata (missing on Windows).
IST = timezone(timedelta(hours=5, minutes=30), "IST")


def now() -> datetime:
    return datetime.now(timezone.utc)


def today() -> date:
    """The shop's business date (Indian Standard Time)."""
    return datetime.now(IST).date()


def day_bounds(start: date, end: date | None = None) -> tuple[datetime, datetime]:
    """[start 00:00 IST, day after end 00:00 IST) for filtering timestamptz columns."""
    end = end or start
    return (
        datetime.combine(start, time.min, IST),
        datetime.combine(end + timedelta(days=1), time.min, IST),
    )
