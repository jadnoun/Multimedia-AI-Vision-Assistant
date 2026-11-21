
from types import SimpleNamespace

import pytest

import backend.app.main as main
import backend.app.gemini_vision as gemini_vision


SESSION_ID = "session_test"


def make_request(question):
    return main.AskQuestionRequest(
        session_id=SESSION_ID,
        question=question,
        language="en",
    )


def unexpected_route(*args, **kwargs):
    raise AssertionError(
        "The question used the wrong retrieval path"
    )


@pytest.fixture
def fake_evidence(monkeypatch, tmp_path):
    """Provide one saved JPEG and mocked Gemini response."""

    image_bytes = b"\xff\xd8\xffTEST_JPEG"
    image_path = tmp_path / "frame.jpg"
    image_path.write_bytes(image_bytes)

    frame = {
        "frame_id": 141,
        "objects": [
            {"name": "door", "confidence": 0.95},
        ],
        "ocr_text": "ROOM 101",
    }

    gemini_calls = []

    def fake_get_image(frame_id, session_id):
        assert frame_id == 141
        assert session_id == SESSION_ID
        return SimpleNamespace(path=str(image_path))

    def fake_gemini(image_bytes, question):
        assert image_bytes == image_path.read_bytes()
        assert "door" in question
        assert "ROOM 101" in question

        gemini_calls.append(question)

        return (
            "STATUS: KNOWN\n"
            "ANSWER: Test visual answer."
        )

    monkeypatch.setattr(
        main, "get_frame_image", fake_get_image
    )
    monkeypatch.setattr(
        gemini_vision,
        "answer_image_question",
        fake_gemini,
    )

    return frame, gemini_calls


# ------------------------------------------------------------
# Test 1: Unexpected natural questions use CURRENT scene.
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "question",
    [
        "Is the door open?",
        "What colur is this computr?",
        "Est-ce que la porte est ouverte ?",
    ],
)
def test_open_ended_questions_use_current_frame(
    monkeypatch,
    fake_evidence,
    question,
):
    frame, gemini_calls = fake_evidence

    def fake_retrieve(
        session_id,
        start_time=None,
        end_time=None,
        limit=20,
    ):
        assert session_id == SESSION_ID
        assert start_time is not None
        assert end_time is not None
        assert limit == 3

        assert (
            end_time - start_time
        ).total_seconds() == main.CURRENT_SCENE_MAX_AGE_SECONDS

        return {"items": [frame]}

    monkeypatch.setattr(
        main, "retrieve_frames", fake_retrieve
    )
    monkeypatch.setattr(
        main, "search_frames", unexpected_route
    )
    monkeypatch.setattr(
        main,
        "retrieve_historical_candidates",
        unexpected_route,
    )

    result = main.ask_question(make_request(question))

    assert result["frame_ids"] == [141]
    assert result["uncertain"] is False
    assert len(gemini_calls) == 1
    assert question in gemini_calls[0]


# ------------------------------------------------------------
# Test 2: Memory questions use CLIP, not current frames.
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "question",
    [
        "Where did I see my keys?",
        "Où ai-je vu mes clés ?",
    ],
)
def test_memory_questions_use_clip(
    monkeypatch,
    fake_evidence,
    question,
):
    frame, gemini_calls = fake_evidence

    def fake_search(request):
        assert request.session_id == SESSION_ID
        assert request.query == question
        assert request.limit == 3

        return {"items": [frame]}

    monkeypatch.setattr(
        main, "search_frames", fake_search
    )
    monkeypatch.setattr(
        main, "retrieve_frames", unexpected_route
    )
    monkeypatch.setattr(
        main,
        "retrieve_historical_candidates",
        unexpected_route,
    )

    result = main.ask_question(make_request(question))

    assert result["frame_ids"] == [141]
    assert result["uncertain"] is False
    assert len(gemini_calls) == 1


# ------------------------------------------------------------
# Test 3: Historical questions preserve Step 3B routing.
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "question, expected_object",
    [
        ("What did I see 3 minutes ago?", None),
        ("Did I see a bottle 3 minutes ago?", "a bottle"),
    ],
)
def test_historical_questions_use_time_retrieval(
    monkeypatch,
    fake_evidence,
    question,
    expected_object,
):
    frame, gemini_calls = fake_evidence

    def fake_historical(session_id, historical, now=None):
        assert session_id == SESSION_ID
        assert historical.minutes_ago == 3
        assert historical.search_query == expected_object

        return {"items": [frame]}

    monkeypatch.setattr(
        main,
        "retrieve_historical_candidates",
        fake_historical,
    )
    monkeypatch.setattr(
        main, "retrieve_frames", unexpected_route
    )
    monkeypatch.setattr(
        main, "search_frames", unexpected_route
    )

    result = main.ask_question(make_request(question))

    assert result["frame_ids"] == [141]
    assert result["uncertain"] is False
    assert len(gemini_calls) == 1


# ------------------------------------------------------------
# Test 4: No recent image means no Gemini call.
# ------------------------------------------------------------

def test_no_recent_frame_does_not_call_gemini(
    monkeypatch,
):
    def fake_retrieve(
        session_id,
        start_time=None,
        end_time=None,
        limit=20,
    ):
        assert session_id == SESSION_ID
        return {"items": []}

    def gemini_must_not_run(*args, **kwargs):
        raise AssertionError(
            "Gemini must not run without a fresh frame"
        )

    monkeypatch.setattr(
        main, "retrieve_frames", fake_retrieve
    )
    monkeypatch.setattr(
        main, "search_frames", unexpected_route
    )
    monkeypatch.setattr(
        main,
        "retrieve_historical_candidates",
        unexpected_route,
    )
    monkeypatch.setattr(
        gemini_vision,
        "answer_image_question",
        gemini_must_not_run,
    )

    result = main.ask_question(
        make_request("Is the door open?")
    )

    assert result["uncertain"] is True
    assert result["frame_ids"] == []
    assert result["answer"] == (
        "I don't have a recent camera image to check."
    )


# ------------------------------------------------------------
# Test 5: Compound historical questions must preserve time.
# ------------------------------------------------------------

def test_compound_historical_question_uses_time_filter(
    monkeypatch,
    fake_evidence,
):
    frame, gemini_calls = fake_evidence

    question = (
        "Did I see a book 4 minutes ago "
        "and what is its title?"
    )

    def fake_historical(session_id, historical, now=None):
        assert session_id == SESSION_ID
        assert historical.minutes_ago == 4
        assert historical.search_query == "a book"

        return {"items": [frame]}

    monkeypatch.setattr(
        main,
        "retrieve_historical_candidates",
        fake_historical,
    )
    monkeypatch.setattr(
        main, "search_frames", unexpected_route
    )
    monkeypatch.setattr(
        main, "retrieve_frames", unexpected_route
    )

    result = main.ask_question(make_request(question))

    assert result["frame_ids"] == [141]
    assert result["uncertain"] is False
    assert len(gemini_calls) == 1
    assert question in gemini_calls[0]


# ------------------------------------------------------------
# Test 6: Unsupported past-time questions must not
# accidentally use current or unrelated memory frames.
# ------------------------------------------------------------

@pytest.mark.parametrize(
    "question",
    [
        "What did I see earlier?",
        "What did I see yesterday?",
        "What did I see an hour ago?",
    ],
)
def test_unsupported_past_questions_do_not_use_current_frame(
    monkeypatch,
    question,
):
    # Simulate an existing session without accessing PostgreSQL.
    monkeypatch.setattr(
        main,
        "get_session",
        lambda session_id: {"session_id": session_id},
    )



    monkeypatch.setattr(
        main,
        "retrieve_frames",
        unexpected_route,
    )
    monkeypatch.setattr(
        main,
        "search_frames",
        unexpected_route,
    )
    monkeypatch.setattr(
        main,
        "retrieve_historical_candidates",
        unexpected_route,
    )
    monkeypatch.setattr(
        gemini_vision,
        "answer_image_question",
        unexpected_route,
    )

    result = main.ask_question(make_request(question))

    assert result["uncertain"] is True
    assert result["frame_ids"] == []
    assert result["answer"]
