
"""Tests for historical time-window and frame selection."""

from datetime import datetime, timedelta, timezone

import pytest

from backend.app.historical_time import (
    historical_time_window,
    rank_frames_by_time,
    HISTORICAL_TOLERANCE_SECONDS,
)


NOW = datetime(2026, 11, 21, 12, 0, tzinfo=timezone.utc)


def make_frame(frame_id, timestamp):
    return {
        "frame_id": frame_id,
        "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
    }


def test_five_minute_window():
    result = historical_time_window(5, now=NOW)

    assert result is not None

    target, start, end = result

    assert target == NOW - timedelta(minutes=5)
    assert start == target - timedelta(seconds=5)
    assert end == target + timedelta(seconds=5)


@pytest.mark.parametrize("minutes", [-1, 0, 31])
def test_unsupported_historical_times(minutes):
    assert historical_time_window(minutes, now=NOW) is None


def test_window_respects_retention():
    target, start, end = historical_time_window(29, now=NOW)

    cutoff = NOW - timedelta(minutes=30)

    assert start >= cutoff
    assert end <= NOW


def test_selects_closest_frame():
    target = NOW - timedelta(minutes=5)

    frames = [
        make_frame(101, target - timedelta(seconds=3)),
        make_frame(102, target + timedelta(seconds=1)),
        make_frame(103, target + timedelta(seconds=4)),
        make_frame(104, target + timedelta(seconds=9)),
    ]

    results = rank_frames_by_time(frames, target)

    assert [item["frame_id"] for item in results] == [
        102, 101, 103
    ]


def test_newer_frame_wins_equal_distance():
    target = NOW - timedelta(minutes=5)

    frames = [
        make_frame(201, target - timedelta(seconds=2)),
        make_frame(202, target + timedelta(seconds=2)),
    ]

    results = rank_frames_by_time(frames, target)

    assert results[0]["frame_id"] == 202


def test_no_frames_within_tolerance():
    target = NOW - timedelta(minutes=5)

    frames = [
        make_frame(
            301,
            target + timedelta(
                seconds=HISTORICAL_TOLERANCE_SECONDS + 1
            ),
        ),
    ]

    assert rank_frames_by_time(frames, target) == []


def test_naive_now_is_rejected():
    naive_now = datetime(2026, 11, 21, 12, 0)

    with pytest.raises(ValueError):
        historical_time_window(5, now=naive_now)


def test_naive_frame_timestamp_is_rejected():
    frame = {
        "frame_id": 401,
        "timestamp": "2026-11-21T11:55:00",
    }

    target = NOW - timedelta(minutes=5)

    with pytest.raises(ValueError):
        rank_frames_by_time([frame], target)


def test_window_clamps_at_retention_boundary():
    result = historical_time_window(30, now=NOW)

    assert result is not None

    target, start, end = result

    cutoff = NOW - timedelta(minutes=30)

    assert target == cutoff
    assert start == cutoff
    assert end == cutoff + timedelta(seconds=5)
