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

    # English: time + object, with optional follow-up.
    (
        re.compile(
            r"^did i see (?P<object>.+?) "
            r"(?P<minutes>[0-9]+) minutes? ago"
            r"(?:\s*,?\s*and\s+.+)?$"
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
    Support spoken English minute numbers from one to thirty.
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

    # Convert spoken English minute numbers (1–30) to digits.
    spoken_numbers = {
        "one": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
        "six": 6,
        "seven": 7,
        "eight": 8,
        "nine": 9,
        "ten": 10,
        "eleven": 11,
        "twelve": 12,
        "thirteen": 13,
        "fourteen": 14,
        "fifteen": 15,
        "sixteen": 16,
        "seventeen": 17,
        "eighteen": 18,
        "nineteen": 19,
        "twenty": 20,
        "thirty": 30,
    }

    units = [
        "one", "two", "three", "four", "five",
        "six", "seven", "eight", "nine",
    ]

    for number, word in enumerate(units, start=1):
        spoken_numbers[f"twenty {word}"] = 20 + number
        spoken_numbers[f"twenty-{word}"] = 20 + number

    # Match longer phrases before shorter ones.
    alternatives = "|".join(
        re.escape(word)
        for word in sorted(spoken_numbers, key=len, reverse=True)
    )

    normalized = re.sub(
        rf"\b({alternatives})\s+minutes?\s+ago\b",
        lambda match: (
            f"{spoken_numbers[match.group(1)]} "
            f"{'minute' if spoken_numbers[match.group(1)] == 1 else 'minutes'} ago"
        ),
        normalized,
    )


    # Convert spoken French minute numbers (1–30) to digits.
    french_numbers = {
        "un": 1,
        "une": 1,
        "deux": 2,
        "trois": 3,
        "quatre": 4,
        "cinq": 5,
        "six": 6,
        "sept": 7,
        "huit": 8,
        "neuf": 9,
        "dix": 10,
        "onze": 11,
        "douze": 12,
        "treize": 13,
        "quatorze": 14,
        "quinze": 15,
        "seize": 16,
        "dix-sept": 17,
        "dix-huit": 18,
        "dix-neuf": 19,
        "vingt": 20,
        "vingt et un": 21,
        "vingt et une": 21,
        "trente": 30,
    }

    for number, word in enumerate(
        ["deux", "trois", "quatre", "cinq", "six",
         "sept", "huit", "neuf"],
        start=22,
    ):
        french_numbers[f"vingt-{word}"] = number
        french_numbers[f"vingt {word}"] = number

    # Also recognize alternative hyphenated spellings.
    french_numbers["vingt-et-un"] = 21
    french_numbers["vingt-et-une"] = 21

    french_alternatives = "|".join(
        re.escape(word)
        for word in sorted(french_numbers, key=len, reverse=True)
    )

    normalized = re.sub(
        rf"\bil y a ({french_alternatives})\s+minutes?\b",
        lambda match: (
            f"il y a {french_numbers[match.group(1)]} "
            f"{'minute' if french_numbers[match.group(1)] == 1 else 'minutes'}"
        ),
        normalized,
    )


    # Existing historical question routing — unchanged.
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

# ============================================================
# Step 3C — Semantic memory-search intent
# English and French
# ============================================================

_MEMORY_SEARCH_PATTERNS = (
    # English: questions about previously seen objects.
    re.compile(
        r"^(?:where|when) did i (?:last )?"
        r"(?:see|spot|notice) .+$"
    ),
    re.compile(
        r"^where have i (?:last )?seen .+$"
    ),
    re.compile(
        r"^have i (?:ever |previously )?seen .+$"
    ),
    re.compile(
        r"^did i (?:ever |previously )?see .+$"
    ),

    # French: questions about previously seen objects.

    # Natural spoken French
    re.compile(
        r"^(?:où|ou|quand) j'ai (?:déjà |deja )?vu .+$"
    ),

    # Existing French patterns (preserved)
    re.compile(
        r"^(?:où|ou) ai-je (?:déjà |deja )?vu .+$"
    ),
    re.compile(
        r"^(?:où|ou) est-ce que j'ai "
        r"(?:déjà |deja )?vu .+$"
    ),
    re.compile(
        r"^quand ai-je (?:déjà |deja )?vu .+$"
    ),
    re.compile(
        r"^est-ce que j'ai déjà vu .+$"
    ),
)


def is_memory_search_question(question: str) -> bool:
    """Recognize explicit English/French visual-memory requests."""

    normalized = " ".join(
        question.strip()
        .lower()
        .replace("’", "'")
        .rstrip("?.! ")
        .split()
    )

    return any(
        pattern.fullmatch(normalized) is not None
        for pattern in _MEMORY_SEARCH_PATTERNS
    )



# ============================================================
# Step 3C — Detect unsupported past-time questions
# Do not silently answer them using current frames.
# ============================================================

_UNSUPPORTED_PAST_TIME_MARKER = (
    r"(?:earlier|yesterday|last (?:night|week|month|year)|"
    r"(?:an?|one|\d+) "
    r"(?:minutes?|hours?|days?|weeks?|months?|years?) ago)"
)

_UNSUPPORTED_PAST_PATTERNS = (
    re.compile(
        rf"^(?:what|where|when|who|which|how) "
        rf"did i .*\b{_UNSUPPORTED_PAST_TIME_MARKER}\b$"
    ),
    re.compile(
        rf"^(?:did|have) i "
        rf".*\b{_UNSUPPORTED_PAST_TIME_MARKER}\b$"
    ),
    re.compile(
        rf"^where was i "
        rf".*\b{_UNSUPPORTED_PAST_TIME_MARKER}\b$"
    ),
)


def is_unsupported_past_question(question: str) -> bool:
    """Detect explicit past-time questions needing safe fallback."""

    normalized = " ".join(
        question.strip()
        .lower()
        .replace("’", "'")
        .rstrip("?.! ")
        .split()
    )

    return any(
        pattern.fullmatch(normalized) is not None
        for pattern in _UNSUPPORTED_PAST_PATTERNS
    )
