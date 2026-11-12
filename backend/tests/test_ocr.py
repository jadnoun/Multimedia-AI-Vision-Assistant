
from datetime import datetime, timezone
from uuid import uuid4

import numpy as np
import pytest

from backend.app.text_recognizer import extract_text
from backend.app import postgres_database as pg


class FakeOCRReader:
    """
    Fake EasyOCR reader for automated tests.
    No real AI model is loaded.
    """

    def __init__(self, results):
        self.results = results

    def readtext(self, frame, detail=1):
        return self.results


def test_extract_text_filters_low_confidence():
    # Create a dummy image
    frame = np.zeros(
        (100, 100, 3),
        dtype=np.uint8,
    )

    reader = FakeOCRReader([
        (None, "Hello", 0.95),
        (None, "Wrong", 0.20),
        (None, "World", 0.85),
    ])

    result = extract_text(frame, reader)

    # Low-confidence text should be excluded
    assert result == "Hello World"


def test_extract_text_rejects_empty_frame():
    reader = FakeOCRReader([])

    with pytest.raises(ValueError):
        extract_text(None, reader)

    empty_frame = np.zeros(
        (0, 0, 3),
        dtype=np.uint8,
    )

    with pytest.raises(ValueError):
        extract_text(empty_frame, reader)


def test_update_frame_ocr_text():
    """
    Verify OCR text is saved in PostgreSQL.
    """

    # Safety: use only our test database
    with pg.get_postgres_connection() as connection:
        database_name = connection.execute(
            "SELECT current_database() AS name"
        ).fetchone()["name"]

    if database_name != "vision_assistant_test":
        raise RuntimeError(
            "Refusing to modify the main database"
        )

    session_id = f"session_{uuid4().hex}"
    timestamp = datetime.now(timezone.utc)
    frame_id = None

    try:
        # Create a temporary PostgreSQL session
        pg.save_session(
            session_id=session_id,
            device_name="OCR PostgreSQL Test",
            language="en",
            created_at=timestamp,
        )

        # Insert temporary frame metadata
        frame_id = pg.insert_frame(
            session_id=session_id,
            image_path="frames/ocr_test_metadata.jpg",
            captured_at=timestamp,
            saved_at=timestamp,
        )

        # Save recognized text
        pg.update_frame_ocr_text(
            frame_id,
            "Hello World",
        )

        # Read it back from PostgreSQL
        with pg.get_postgres_connection() as connection:
            row = connection.execute(
                """
                SELECT ocr_text
                FROM frames
                WHERE frame_id = %s
                """,
                (frame_id,),
            ).fetchone()

        assert row is not None
        assert row["ocr_text"] == "Hello World"

    finally:
        # Clean up only the test records
        if frame_id is not None:
            pg.delete_frame_record(frame_id)

        pg.delete_session_record(session_id)
