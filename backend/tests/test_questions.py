
from types import SimpleNamespace

import pytest
import requests
from fastapi import HTTPException

import backend.app.main as main
import backend.app.gemini_vision as gemini_vision


# ------------------------------------------------------------
# Shared test setup: simulate a stored camera frame.
# No real Gemini requests or frame uploads are performed.
# ------------------------------------------------------------

@pytest.fixture
def fake_camera_frame(monkeypatch, tmp_path):
    image_bytes = b"\xff\xd8\xffFAKE_TEST_JPEG"

    image_path = tmp_path / "test_frame.jpg"
    image_path.write_bytes(image_bytes)

    frame = {
        "frame_id": 45,
        "objects": [
            {"name": "bottle", "confidence": 0.932},
            {"name": "dining table", "confidence": 0.553},
        ],
        "ocr_text": "PURIFIED ADDED FOR TASTE",
    }

    def fake_retrieve(
            session_id,
            start_time=None,
            end_time=None,
            limit=20,
    ):
        assert session_id == "session_test"
        assert start_time is not None
        assert end_time is not None
        assert limit == 3

        return {"items": [frame]}

    def fake_get_image(frame_id, session_id):
        assert frame_id == 45
        assert session_id == "session_test"
        return SimpleNamespace(path=str(image_path))

    monkeypatch.setattr(
        main,
        "retrieve_frames",
        fake_retrieve,
    )

    monkeypatch.setattr(
        main,
        "get_frame_image",
        fake_get_image,
    )

    return image_bytes


def make_request(question="What is on the table?"):
    return main.AskQuestionRequest(
        session_id="session_test",
        question=question,
        language="en",
    )


# ------------------------------------------------------------
# Test 1: JPEG + YOLO + OCR reach Gemini together.
# ------------------------------------------------------------

def test_question_uses_image_yolo_and_ocr(
    monkeypatch,
    fake_camera_frame,
):
    def fake_gemini(image_bytes, question):
        assert image_bytes == fake_camera_frame

        # The stored YOLO evidence is included.
        assert "bottle" in question
        assert "0.932" in question
        assert "dining table" in question

        # The stored OCR evidence is included.
        assert "PURIFIED ADDED FOR TASTE" in question

        # The user's question is included.
        assert "What is on the table?" in question

        return (
            "STATUS: KNOWN\n"
            "ANSWER: A water bottle is on the table."
        )

    monkeypatch.setattr(
        gemini_vision,
        "answer_image_question",
        fake_gemini,
    )

    result = main.ask_question(make_request())

    assert result["answer"] == (
        "A water bottle is on the table."
    )
    assert result["uncertain"] is False
    assert result["frame_ids"] == [45]
    assert result["language"] == "en"
    assert "created_at" in result


# ------------------------------------------------------------
# Test 2: Gemini says the answer is unknown.
# ------------------------------------------------------------

def test_question_handles_uncertainty(
    monkeypatch,
    fake_camera_frame,
):
    def fake_gemini(image_bytes, question):
        return (
            "STATUS: UNKNOWN\n"
            "ANSWER: I cannot determine that from the image."
        )

    monkeypatch.setattr(
        gemini_vision,
        "answer_image_question",
        fake_gemini,
    )

    result = main.ask_question(
        make_request("What color is the car outside?")
    )

    assert result["uncertain"] is True
    assert result["answer"] == (
        "I cannot determine that from the image."
    )
    assert result["frame_ids"] == [45]


# ------------------------------------------------------------
# Test 3: No saved frames means Gemini is not called.
# ------------------------------------------------------------

def test_question_without_camera_frames(monkeypatch):
    monkeypatch.setattr(
        main,
        "retrieve_frames",
        lambda session_id, start_time=None,
               end_time=None, limit=20: {"items": []},
    )

    def gemini_must_not_run(image_bytes, question):
        raise AssertionError(
            "Gemini must not run when no frames exist"
        )

    monkeypatch.setattr(
        gemini_vision,
        "answer_image_question",
        gemini_must_not_run,
    )

    result = main.ask_question(make_request())

    assert result["uncertain"] is True
    assert result["frame_ids"] == []
    assert result["answer"] == (
        "I don't have a recent camera image to check."
    )


# ------------------------------------------------------------
# Test 4: A Gemini timeout returns HTTP 503.
# ------------------------------------------------------------

def test_question_handles_gemini_timeout(
    monkeypatch,
    fake_camera_frame,
):
    def fake_gemini(image_bytes, question):
        raise requests.exceptions.ReadTimeout(
            "Simulated Gemini timeout"
        )

    monkeypatch.setattr(
        gemini_vision,
        "answer_image_question",
        fake_gemini,
    )

    with pytest.raises(HTTPException) as error:
        main.ask_question(make_request())

    assert error.value.status_code == 503
    assert error.value.detail == (
        "Gemini Vision is temporarily unavailable"
    )


# ------------------------------------------------------------
# Test 5: Empty questions are rejected.
# ------------------------------------------------------------

def test_question_rejects_empty_text():
    with pytest.raises(HTTPException) as error:
        main.ask_question(
            make_request("   ")
        )

    assert error.value.status_code == 422


# ------------------------------------------------------------
# Test 6: If the best frame's JPEG is missing,
# try the next available frame and its own metadata.
# ------------------------------------------------------------

def test_question_falls_back_to_next_frame(
    monkeypatch,
    tmp_path,
):
    image_path = tmp_path / "second_frame.jpg"
    image_path.write_bytes(b"\xff\xd8\xffSECOND_IMAGE")

    frames = [
        {
            "frame_id": 45,
            "objects": [{"name": "bottle", "confidence": 0.9}],
            "ocr_text": "BOTTLE TEXT",
        },
        {
            "frame_id": 46,
            "objects": [{"name": "laptop", "confidence": 0.86}],
            "ocr_text": "COMPUTER TEXT",
        },
    ]

    monkeypatch.setattr(
        main,
        "retrieve_frames",
        lambda session_id, start_time=None,
               end_time=None, limit=20: {"items": frames},
    )

    def fake_get_image(frame_id, session_id):
        if frame_id == 45:
            raise HTTPException(
                status_code=404,
                detail="Frame image not found",
            )

        return SimpleNamespace(path=str(image_path))

    monkeypatch.setattr(
        main,
        "get_frame_image",
        fake_get_image,
    )

    def fake_gemini(image_bytes, question):
        assert image_bytes == image_path.read_bytes()
        assert "laptop" in question
        assert "COMPUTER TEXT" in question
        assert "BOTTLE TEXT" not in question

        return (
            "STATUS: KNOWN\n"
            "ANSWER: A laptop is visible."
        )

    monkeypatch.setattr(
        gemini_vision,
        "answer_image_question",
        fake_gemini,
    )

    result = main.ask_question(make_request())

    assert result["frame_ids"] == [46]
    assert result["answer"] == "A laptop is visible."
    assert result["uncertain"] is False
