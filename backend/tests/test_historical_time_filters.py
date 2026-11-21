
"""Tests for historical CLIP search time filtering."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from backend.app import postgres_database as db


def test_search_passes_time_filters_to_postgres(monkeypatch):
    captured = {}

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def execute(self, sql, params):
            captured["sql"] = sql
            captured["params"] = params
            return SimpleNamespace(fetchall=lambda: [])

    monkeypatch.setattr(
        db,
        "get_postgres_connection",
        lambda: FakeConnection(),
    )

    now = datetime.now(timezone.utc)
    start = now - timedelta(minutes=5, seconds=5)
    end = now - timedelta(minutes=4, seconds=55)

    result = db.search_frames_by_embedding(
        session_id="test_session",
        embedding=[0.0] * 512,
        limit=3,
        start_time=start,
        end_time=end,
    )

    assert result == []
    assert "captured_at >= %s::timestamptz" in captured["sql"]
    assert "captured_at <= %s::timestamptz" in captured["sql"]
    assert "saved_at > %s" in captured["sql"]
    assert "session_id = %s" in captured["sql"]
    assert captured["params"][1] == "test_session"
    assert captured["params"][3:7] == (
        start, start, end, end
    )
    assert captured["params"][-1] == 3


@pytest.mark.parametrize(
    "start_time,end_time",
    [
        (
            datetime(2026, 11, 21, 12, 0),
            None,
        ),
        (
            None,
            datetime(2026, 11, 21, 12, 0),
        ),
        (
            datetime(2026, 11, 21, 12, 5, tzinfo=timezone.utc),
            datetime(2026, 11, 21, 12, 0, tzinfo=timezone.utc),
        ),
    ],
)
def test_invalid_time_ranges_are_rejected(start_time, end_time):
    with pytest.raises(ValueError):
        db.search_frames_by_embedding(
            session_id="test_session",
            embedding=[0.0] * 512,
            start_time=start_time,
            end_time=end_time,
        )
