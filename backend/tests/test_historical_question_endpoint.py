
"""Endpoint-level tests for Step 3B historical questions."""

from types import SimpleNamespace

import pytest

import backend.app.main as main
import backend.app.gemini_vision as gemini


SESSION_ID = "session_historical_test"


def make_request(question, language="en"):
    return main.AskQuestionRequest(
        session_id=SESSION_ID,
        question=question,
        language=language,
    )


def forbid_semantic_search(request):
    raise AssertionError(
        "Historical questions must not use unrestricted CLIP search"
    )


def test_historical_question_uses_selected_jpeg(
    monkeypatch, tmp_path,
):
    image = tmp_path / "historical.jpg"
    image.write_bytes(b"\xff\xd8\xffHISTORICAL")

    def fake_candidates(session_id, historical, now=None):
        assert session_id == SESSION_ID
        assert historical.minutes_ago == 5
        assert historical.search_query is None

        return {
            "items": [{
                "frame_id": 501,
                "objects": [],
                "ocr_text": "BOOK TITLE",
            }]
        }

    def fake_image(frame_id, session_id):
        assert frame_id == 501
        assert session_id == SESSION_ID
        return SimpleNamespace(path=str(image))

    def fake_gemini(image_bytes, question):
        assert image_bytes == image.read_bytes()
        assert "BOOK TITLE" in question
        assert "IMPORTANT HISTORICAL EVIDENCE RULES" in question

        return (
            "STATUS: KNOWN\n"
            "ANSWER: A book was visible."
        )

    monkeypatch.setattr(
        main, "retrieve_historical_candidates", fake_candidates
    )
    monkeypatch.setattr(
        main, "search_frames", forbid_semantic_search
    )
    monkeypatch.setattr(main, "get_frame_image", fake_image)
    monkeypatch.setattr(
        gemini, "answer_image_question", fake_gemini
    )

    result = main.ask_question(
        make_request("What did I see 5 minutes ago?")
    )

    assert result["frame_ids"] == [501]
    assert result["uncertain"] is False
    assert result["answer"] == "A book was visible."


def test_combined_question_preserves_uncertainty(
    monkeypatch, tmp_path,
):
    image = tmp_path / "historical_bottle.jpg"
    image.write_bytes(b"\xff\xd8\xffBOTTLE_TEST")

    def fake_candidates(session_id, historical, now=None):
        assert session_id == SESSION_ID
        assert historical.minutes_ago == 5
        assert historical.search_query == "a bottle"

        return {
            "items": [{
                "frame_id": 601,
                "objects": [],
                "ocr_text": "",
                "cosine_similarity": 0.7,
            }]
        }

    def fake_gemini(image_bytes, question):
        assert image_bytes == image.read_bytes()
        assert "not a continuous recording" in question
        assert "If the requested object is not visible" in question

        return (
            "STATUS: UNKNOWN\n"
            "ANSWER: I cannot confirm whether a bottle was seen."
        )

    monkeypatch.setattr(
        main, "retrieve_historical_candidates", fake_candidates
    )
    monkeypatch.setattr(
        main, "search_frames", forbid_semantic_search
    )
    monkeypatch.setattr(
        main,
        "get_frame_image",
        lambda **kwargs: SimpleNamespace(path=str(image)),
    )
    monkeypatch.setattr(
        gemini, "answer_image_question", fake_gemini
    )

    result = main.ask_question(
        make_request("Did I see a bottle 5 minutes ago?")
    )

    assert result["frame_ids"] == [601]
    assert result["uncertain"] is True
    assert "cannot confirm" in result["answer"]


@pytest.mark.parametrize(
    "question,language,expected",
    [
        (
            "What did I see 5 minutes ago?",
            "en",
            "I couldn't find a saved image near that time.",
        ),
        (
            "Qu'est-ce que j'ai vu il y a 5 minutes ?",
            "fr",
            "Je n'ai pas trouvé d'image enregistrée "
            "proche du moment demandé.",
        ),
    ],
)
def test_no_historical_evidence_returns_uncertainty(
    monkeypatch, question, language, expected,
):
    monkeypatch.setattr(
        main,
        "retrieve_historical_candidates",
        lambda **kwargs: {"items": []},
    )
    monkeypatch.setattr(
        main, "search_frames", forbid_semantic_search
    )

    def forbidden_gemini(**kwargs):
        raise AssertionError(
            "Gemini must not run without historical evidence"
        )

    monkeypatch.setattr(
        gemini, "answer_image_question", forbidden_gemini
    )

    result = main.ask_question(
        make_request(question, language)
    )

    assert result["uncertain"] is True
    assert result["frame_ids"] == []
    assert result["answer"] == expected


def test_question_outside_retention_never_searches(monkeypatch):
    monkeypatch.setattr(
        main, "get_session", lambda sid: {"id": sid}
    )

    def forbidden(*args, **kwargs):
        pytest.fail("Expired historical request must not use frames")

    monkeypatch.setattr(main, "retrieve_frames", forbidden)
    monkeypatch.setattr(main, "search_frames", forbidden)
    monkeypatch.setattr(main, "get_frame_image", forbidden)
    monkeypatch.setattr(
        gemini, "answer_image_question", forbidden
    )

    result = main.ask_question(
        make_request("What did I see 40 minutes ago?")
    )

    assert result["uncertain"] is True
    assert result["frame_ids"] == []


def test_missing_historical_jpeg_returns_uncertainty(monkeypatch):
    monkeypatch.setattr(
        main,
        "retrieve_historical_candidates",
        lambda **kwargs: {
            "items": [{
                "frame_id": 701,
                "objects": [],
                "ocr_text": "",
            }]
        },
    )

    def missing_image(**kwargs):
        raise main.HTTPException(
            status_code=404,
            detail="Frame not found",
        )

    def forbidden(*args, **kwargs):
        pytest.fail("Must not fall back or invoke Gemini")

    monkeypatch.setattr(main, "get_frame_image", missing_image)
    monkeypatch.setattr(main, "search_frames", forbidden)
    monkeypatch.setattr(
        gemini, "answer_image_question", forbidden
    )

    result = main.ask_question(
        make_request("What did I see 5 minutes ago?")
    )

    assert result["uncertain"] is True
    assert result["frame_ids"] == []
