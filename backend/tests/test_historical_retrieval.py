
"""Tests for Step 3B historical frame retrieval."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

import backend.app.main as main
import backend.app.clip_embeddings as clip
import backend.app.postgres_database as db

from backend.app.question_intent import HistoricalTimeQuestion


NOW = datetime(2026, 11, 21, 12, 0, tzinfo=timezone.utc)
TARGET = NOW - timedelta(minutes=5)


def make_item(frame_id, offset_seconds):
    timestamp = TARGET + timedelta(seconds=offset_seconds)

    return {
        "frame_id": frame_id,
        "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
        "objects": [],
        "ocr_text": "",
    }


def test_time_only_selects_nearest_frame(monkeypatch):
    monkeypatch.setattr(main, "get_session", lambda sid: {"id": sid})

    def fake_retrieve_frames(**kwargs):
        assert kwargs["session_id"] == "session_test"
        assert kwargs["start_time"] == TARGET - timedelta(seconds=5)
        assert kwargs["end_time"] == TARGET + timedelta(seconds=5)

        return {
            "items": [
                make_item(101, -3),
                make_item(102, 1),
                make_item(103, 4),
                make_item(104, 9),
            ]
        }

    monkeypatch.setattr(main, "retrieve_frames", fake_retrieve_frames)

    historical = HistoricalTimeQuestion(minutes_ago=5)

    result = main.retrieve_historical_candidates(
        "session_test", historical, now=NOW
    )

    assert [item["frame_id"] for item in result["items"]] == [
        102, 101, 103
    ]


def test_combined_question_uses_time_filtered_clip(monkeypatch):
    monkeypatch.setattr(main, "get_session", lambda sid: {"id": sid})

    def fake_embed(text):
        assert text == "a bottle"
        return [0.0] * 512

    monkeypatch.setattr(clip, "embed_text", fake_embed)

    def fake_search(**kwargs):
        assert kwargs["session_id"] == "session_test"
        assert kwargs["limit"] == 3
        assert kwargs["start_time"] == TARGET - timedelta(seconds=5)
        assert kwargs["end_time"] == TARGET + timedelta(seconds=5)
        assert len(kwargs["embedding"]) == 512

        return [{
            "frame_id": 205,
            "captured_at": TARGET,
            "objects_json": [{"name": "bottle"}],
            "ocr_text": "",
            "cosine_distance": 0.1,
        }]

    monkeypatch.setattr(db, "search_frames_by_embedding", fake_search)

    historical = HistoricalTimeQuestion(
        minutes_ago=5,
        search_query="a bottle",
    )

    result = main.retrieve_historical_candidates(
        "session_test", historical, now=NOW
    )

    assert result["items"][0]["frame_id"] == 205
    assert result["items"][0]["cosine_similarity"] == 0.9


def test_outside_retention_returns_no_evidence(monkeypatch):
    monkeypatch.setattr(main, "get_session", lambda sid: {"id": sid})

    def forbidden_retrieval(**kwargs):
        pytest.fail("Must not retrieve unrelated frames")

    monkeypatch.setattr(main, "retrieve_frames", forbidden_retrieval)
    monkeypatch.setattr(
        db, "search_frames_by_embedding", forbidden_retrieval
    )

    historical = HistoricalTimeQuestion(minutes_ago=31)

    result = main.retrieve_historical_candidates(
        "session_test", historical, now=NOW
    )

    assert result == {"items": []}


def test_missing_session_is_rejected(monkeypatch):
    monkeypatch.setattr(main, "get_session", lambda sid: None)

    historical = HistoricalTimeQuestion(minutes_ago=5)

    with pytest.raises(HTTPException) as error:
        main.retrieve_historical_candidates(
            "missing_session", historical, now=NOW
        )

    assert error.value.status_code == 404
