"""Conservative question-intent detection for the first current-scene increment.

Unrecognized questions continue through the existing semantic search path.
Historical/combined-time routing is deliberately not implemented here.
"""

CURRENT_SCENE_QUESTIONS = frozenset({
    # English: explicit requests about what is visible right now.
    "what is in front of me",
    "what's in front of me",
    "what is in front of me now",
    "what's in front of me now",
    "what is in front of me right now",
    "what's in front of me right now",
    "what am i looking at now",
    "what am i looking at right now",
    "what can i see now",
    "what can i see right now",
    "describe what i can see now",
    "describe what i can see right now",
    "describe my surroundings right now",
    # French: deliberately narrow, explicit present-scene questions.
    "qu'est-ce qu'il y a devant moi",
    "qu'est-ce qu'il y a devant moi maintenant",
    "qu'est-ce que je vois maintenant",
    "que vois-je maintenant",
    # Arabic: explicit 'in front of me right now' wording.
    "ماذا يوجد أمامي الآن",
    "ماذا أمامي الآن",
    "ما الذي أمامي الآن",
})


def is_current_scene_question(question: str) -> bool:
    """True only for clearly current-scene phrasings we have reviewed."""
    normalized = " ".join(
        question.strip().lower().replace("’", "'").rstrip("?.!؟ ").split()
    )
    return normalized in CURRENT_SCENE_QUESTIONS




# ============================================================
# Step 3B — Explicit historical-time question detection
# English and French only
# ============================================================

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class HistoricalTimeQuestion:
    minutes_ago: int
    search_query: str | None = None


_HISTORICAL_PATTERNS = (
    # English: time-only question
    (
        re.compile(
            r"^what did i see (?P<minutes>[0-9]+) minutes? ago$"
        ),
        False,
    ),

    # English: time + object
    (
        re.compile(
            r"^did i see (?P<object>.+?) "
            r"(?P<minutes>[0-9]+) minutes? ago$"
        ),
        True,
    ),

    # French: time-only question
    (
        re.compile(
            r"^qu'est-ce que j'ai vu il y a "
            r"(?P<minutes>[0-9]+) minutes?$"
        ),
        False,
    ),

    # French: time + object
    (
        re.compile(
            r"^est-ce que j'ai vu (?P<object>.+?) "
            r"il y a (?P<minutes>[0-9]+) minutes?$"
        ),
        True,
    ),
)


def parse_historical_time_question(
    question: str,
) -> HistoricalTimeQuestion | None:
    """
    Recognize reviewed English/French historical-time questions.

    Return the time offset and optional semantic-search text.
    Do not calculate timestamps or query the database here.
    """
    normalized = " ".join(
        question.strip()
        .lower()
        .replace("’", "'")
        .rstrip("?.! ")
        .split()
    )

    for pattern, has_object in _HISTORICAL_PATTERNS:
        match = pattern.fullmatch(normalized)

        if match is None:
            continue

        minutes_ago = int(match.group("minutes"))

        search_query = (
            match.group("object").strip()
            if has_object
            else None
        )

        return HistoricalTimeQuestion(
            minutes_ago=minutes_ago,
            search_query=search_query,
        )

    return None
