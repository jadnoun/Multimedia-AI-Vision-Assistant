
import base64
import os
from pathlib import Path

import requests
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env.local")

GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/"
    f"models/{GEMINI_MODEL}:generateContent"
)


def answer_image_question(image_bytes: bytes, question: str) -> str:
    """Answer a user's question using one JPEG camera frame."""

    if not image_bytes:
        raise ValueError("Image cannot be empty.")

    question = question.strip()
    if not question:
        raise ValueError("Question cannot be empty.")

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    image_base64 = base64.b64encode(image_bytes).decode("utf-8")

    prompt = (
        "You are a visual assistant for a visually impaired person. "
        "Answer briefly and clearly using only what is visible in the image. "
        "If the answer cannot be determined, say so. "
        f"Question: {question}"
    )

    payload = {
        "contents": [{
            "parts": [
                {"text": prompt},
                {
                    "inline_data": {
                        "mime_type": "image/jpeg",
                        "data": image_base64,
                    }
                },
            ]
        }]
    }

    response = requests.post(
        GEMINI_URL,
        headers={"x-goog-api-key": api_key},
        json=payload,
        timeout=(5, 30),
    )
    response.raise_for_status()

    data = response.json()
    candidates = data.get("candidates", [])

    if not candidates:
        raise RuntimeError("Gemini returned no answer.")

    parts = candidates[0].get("content", {}).get("parts", [])
    answer = " ".join(
        part["text"]
        for part in parts
        if isinstance(part.get("text"), str)
    ).strip()

    if not answer:
        raise RuntimeError("Gemini returned no text.")

    return answer
