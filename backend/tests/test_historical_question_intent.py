
"""Tests for Step 3B historical question detection."""

import pytest

from backend.app.question_intent import (
    parse_historical_time_question,
    is_current_scene_question,
)


@pytest.mark.parametrize(
    "question,minutes,object_query",
    [
        (
            "What did I see 5 minutes ago?",
            5,
            None,
        ),
        (
            "Did I see a bottle 5 minutes ago?",
            5,
            "a bottle",
        ),
        (
            "Qu'est-ce que j'ai vu il y a 5 minutes ?",
            5,
            None,
        ),
        (
            "Est-ce que j'ai vu une bouteille il y a 5 minutes ?",
            5,
            "une bouteille",
        ),
        (
            "What did I see 1 minute ago?",
            1,
            None,
        ),
        (
            "Qu’est-ce que j’ai vu il y a 3 minutes ?",
            3,
            None,
        ),
    ],
)
def test_historical_questions(question, minutes, object_query):
    result = parse_historical_time_question(question)

    assert result is not None
    assert result.minutes_ago == minutes
    assert result.search_query == object_query


@pytest.mark.parametrize(
    "question",
    [
        "What is in front of me?",
        "What can I see right now?",
        "Where did I see my keys?",
        "Describe this room.",
    ],
)
def test_unrecognized_questions(question):
    assert parse_historical_time_question(question) is None


def test_current_scene_routing_is_preserved():
    question = "What is in front of me?"

    assert is_current_scene_question(question) is True
    assert parse_historical_time_question(question) is None
