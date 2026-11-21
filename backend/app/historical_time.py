
"""Time-window and nearest-frame helpers for historical questions."""

from datetime import datetime, timedelta, timezone


HISTORICAL_TOLERANCE_SECONDS = 5
RETENTION_MINUTES = 30


def historical_time_window(minutes_ago, now=None):
    """
    Return (target, start, end) for a historical question.

    Return None for unsupported times outside the allowed
    historical range. All timestamps must be timezone-aware.
    """
    if not 1 <= minutes_ago <= RETENTION_MINUTES:
        return None

    now = now if now is not None else datetime.now(timezone.utc)

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must include a timezone")

    target = now - timedelta(minutes=minutes_ago)
    tolerance = timedelta(seconds=HISTORICAL_TOLERANCE_SECONDS)
    retention_cutoff = now - timedelta(minutes=RETENTION_MINUTES)

    start = max(target - tolerance, retention_cutoff)
    end = min(target + tolerance, now)

    return target, start, end


def rank_frames_by_time(items, target):
    """
    Return frames ordered by closeness to the target time.

    Only frames within the configured tolerance are included.
    Newer frames win ties.
    """
    candidates = []

    for item in items:
        timestamp = datetime.fromisoformat(
            item["timestamp"].replace("Z", "+00:00")
        )

        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("frame timestamp must include a timezone")

        difference = abs((timestamp - target).total_seconds())

        if difference <= HISTORICAL_TOLERANCE_SECONDS:
            candidates.append(
                (difference, -timestamp.timestamp(), item)
            )

    candidates.sort(key=lambda entry: (entry[0], entry[1]))

    return [entry[2] for entry in candidates]
