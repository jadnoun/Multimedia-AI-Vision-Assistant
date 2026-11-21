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
