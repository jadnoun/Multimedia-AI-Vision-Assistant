
import sqlite3
from unittest.mock import Mock

import numpy as np
import pytest

from backend.app import database
from backend.app.text_recognizer import extract_text


def test_extract_text_filters_low_confidence():
    """
    OCR should keep reliable text and reject
    predictions below 50% confidence.
    """

    frame = np.zeros((100, 100, 3), dtype=np.uint8)

    # Simulate EasyOCR results without loading the model
    reader = Mock()
    reader.readtext.return_value = [
        ([], "Wuon", 0.01),
        ([], "1", 0.21),
        ([], "", 0.00),
        ([], "NAJIAR", 0.78),
        ([], "Gold", 0.70),
    ]

    result = extract_text(frame, reader)

    assert result == "NAJIAR Gold"

    reader.readtext.assert_called_once_with(
        frame,
        detail=1
    )


def test_extract_text_rejects_empty_frame():
    """
    OCR should reject an empty image.
    """

    reader = Mock()

    with pytest.raises(ValueError):
        extract_text(None, reader)

    reader.readtext.assert_not_called()


def test_update_frame_ocr_text(tmp_path, monkeypatch):
    """
    Verify that OCR text is correctly saved
    to SQLite without modifying the real database.
    """

    test_db = tmp_path / "test_ocr.sqlite3"

    # Use a temporary database for this test
    monkeypatch.setattr(database, "DB_PATH", test_db)

    with sqlite3.connect(test_db) as connection:
        connection.execute(
            """
            CREATE TABLE frames (
                frame_id INTEGER PRIMARY KEY,
                ocr_text TEXT NOT NULL DEFAULT ''
            )
            """
        )

        connection.execute(
            "INSERT INTO frames (frame_id) VALUES (?)",
            (1,)
        )

    # Save OCR text using our real database function
    database.update_frame_ocr_text(
        frame_id=1,
        text="NAJIAR Gold"
    )

    # Verify that SQLite contains the text
    with sqlite3.connect(test_db) as connection:
        result = connection.execute(
            """
            SELECT ocr_text
            FROM frames
            WHERE frame_id = ?
            """,
            (1,)
        ).fetchone()

    assert result is not None
    assert result[0] == "NAJIAR Gold"
