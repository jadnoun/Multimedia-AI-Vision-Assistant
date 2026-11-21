"""First Step 3 increment: current-scene selection without changing the REST API.

All Gemini, JPEG, and database interactions are mocked. The existing
38-test suite and its test-database guard must also pass on the laptop.
"""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import backend.app.main as main
import backend.app.gemini_vision as gemini_vision
from backend.app.question_intent import is_current_scene_question


@pytest.mark.parametrize(
    "question",
    [
        "What is in front of me?",
        "What's in front of me right now?",
        "What am I looking at now?",
        "What can I see right now?",
        "Qu’est-ce qu’il y a devant moi maintenant ?",
        "ماذا يوجد أمامي الآن؟",
    ],
)
def test_explicit_current_phrases(question):
    assert is_current_scene_question(question)


@pytest.mark.parametrize(
    "question",
    [
        "Where did I see a bottle?",
        "What was in front of me two minutes ago?",
        "Describe the computer setup",
        "What is on the table?",
        "What was written on the door I passed?",
    ],
)
def test_other_questions_keep_existing_semantic_path(question):
    assert not is_current_scene_question(question)


def _request(question="What is in front of me?", language="en"):
    return main.AskQuestionRequest(
        session_id="session_current_test",
        question=question,
        language=language,
    )


def _fail_if_clip_is_used(request):
    raise AssertionError("A current-scene request must not use CLIP search")


def test_current_question_uses_newest_frame_and_its_own_evidence(
    monkeypatch, tmp_path,
):
    current_jpeg = tmp_path / "new.jpg"
    current_jpeg.write_bytes(b"\xff\xd8\xffNEW_JPEG")
    old_jpeg = tmp_path / "old.jpg"
    old_jpeg.write_bytes(b"\xff\xd8\xffOLD_JPEG")

    requested = []

    def fake_retrieve_frames(session_id, start_time, end_time, limit):
        assert session_id == "session_current_test"
        assert limit == 3
        assert start_time.tzinfo is not None
        assert end_time.tzinfo is not None
        assert (end_time - start_time) == timedelta(
            seconds=main.CURRENT_SCENE_MAX_AGE_SECONDS
        )
        assert abs((datetime.now(timezone.utc) - end_time).total_seconds()) < 2
        return {"items": [
            {"frame_id": 102, "objects": [{"name": "chair", "confidence": 0.82}], "ocr_text": "NEW SIGN"},
            {"frame_id": 101, "objects": [{"name": "bottle", "confidence": 0.95}], "ocr_text": "OLD SIGN"},
        ]}

    def fake_get_image(frame_id, session_id):
        assert session_id == "session_current_test"
        requested.append(frame_id)
        return SimpleNamespace(path=str(current_jpeg if frame_id == 102 else old_jpeg))

    def fake_gemini(image_bytes, question):
        assert image_bytes == current_jpeg.read_bytes()
        assert "chair" in question
        assert "NEW SIGN" in question
        assert "OLD SIGN" not in question
        return "STATUS: KNOWN\nANSWER: A chair is in front of you."

    monkeypatch.setattr(main, "retrieve_frames", fake_retrieve_frames)
    monkeypatch.setattr(main, "search_frames", _fail_if_clip_is_used)
    monkeypatch.setattr(main, "get_frame_image", fake_get_image)
    monkeypatch.setattr(gemini_vision, "answer_image_question", fake_gemini)

    result = main.ask_question(_request())
    assert requested == [102]
    assert result["frame_ids"] == [102]
    assert result["uncertain"] is False
    assert result["answer"] == "A chair is in front of you."
    assert result["language"] == "en"


def test_no_fresh_frame_returns_uncertainty_without_clip_or_gemini(monkeypatch):
    # Simulates get_frames_by_time finding no rows within the 15-second window,
    # even when older retained frames might exist outside that window.
    def fake_retrieve_frames(session_id, start_time, end_time, limit):
        assert session_id == "session_current_test"
        assert end_time - start_time == timedelta(
            seconds=main.CURRENT_SCENE_MAX_AGE_SECONDS
        )
        return {"items": []}

    def fail_gemini(**kwargs):
        raise AssertionError("Gemini must not run without fresh JPEG evidence")

    monkeypatch.setattr(main, "retrieve_frames", fake_retrieve_frames)
    monkeypatch.setattr(main, "search_frames", _fail_if_clip_is_used)
    monkeypatch.setattr(gemini_vision, "answer_image_question", fail_gemini)

    result = main.ask_question(_request())
    assert result["uncertain"] is True
    assert result["frame_ids"] == []
    assert result["answer"] == "I don't have a recent camera image to check."


def test_missing_newest_jpeg_uses_next_fresh_jpeg_with_matching_metadata(
    monkeypatch, tmp_path,
):
    second_jpeg = tmp_path / "second.jpg"
    second_jpeg.write_bytes(b"\xff\xd8\xffSECOND_JPEG")

    monkeypatch.setattr(
        main, "retrieve_frames", lambda **kwargs: {"items": [
            {"frame_id": 31, "objects": [{"name": "cup", "confidence": 0.9}], "ocr_text": "MISSING"},
            {"frame_id": 30, "objects": [{"name": "door", "confidence": 0.8}], "ocr_text": "PUSH"},
        ]},
    )
    monkeypatch.setattr(main, "search_frames", _fail_if_clip_is_used)

    def fake_get_image(frame_id, session_id):
        assert session_id == "session_current_test"
        if frame_id == 31:
            raise HTTPException(404, detail="Frame image not found")
        assert frame_id == 30
        return SimpleNamespace(path=str(second_jpeg))

    def fake_gemini(image_bytes, question):
        assert image_bytes == second_jpeg.read_bytes()
        assert "door" in question and "PUSH" in question
        assert "MISSING" not in question
        return "STATUS: KNOWN\nANSWER: A door with a PUSH sign."

    monkeypatch.setattr(main, "get_frame_image", fake_get_image)
    monkeypatch.setattr(gemini_vision, "answer_image_question", fake_gemini)

    result = main.ask_question(_request())
    assert result["frame_ids"] == [30]
    assert result["answer"] == "A door with a PUSH sign."


def test_current_question_propagates_unknown_session(monkeypatch):
    def fake_retrieve_frames(**kwargs):
        assert kwargs["session_id"] == "session_current_test"
        raise HTTPException(status_code=404, detail="Session not found")

    monkeypatch.setattr(main, "retrieve_frames", fake_retrieve_frames)
    monkeypatch.setattr(main, "search_frames", _fail_if_clip_is_used)

    with pytest.raises(HTTPException) as exc:
        main.ask_question(_request())
    assert exc.value.status_code == 404


def test_french_current_question_reuses_localized_uncertainty(monkeypatch):
    monkeypatch.setattr(main, "retrieve_frames", lambda **kwargs: {"items": []})
    monkeypatch.setattr(main, "search_frames", _fail_if_clip_is_used)
    result = main.ask_question(_request(
        question="Qu'est-ce qu'il y a devant moi maintenant ?", language="fr"
    ))
    assert result["frame_ids"] == []
    assert result["uncertain"] is True
    assert result["answer"] == "Je n'ai pas d'image récente de la caméra à vérifier."
