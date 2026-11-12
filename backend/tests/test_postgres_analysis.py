
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from backend.app import postgres_database as pg


def test_update_frame_analysis():
    # Verify that we are using only the test database
    with pg.get_postgres_connection() as connection:
        database_name = connection.execute(
            "SELECT current_database() AS name"
        ).fetchone()["name"]

    if database_name != "vision_assistant_test":
        raise RuntimeError("Unsafe database connection")

    session_id = f"session_{uuid4().hex}"
    timestamp = datetime.now(timezone.utc)
    frame_id = None

    objects = [
        {"name": "laptop", "confidence": 0.95},
        {"name": "keyboard", "confidence": 0.88},
    ]

    try:
        # Create test session
        pg.save_session(
            session_id=session_id,
            device_name="Frame Analysis Test",
            language="en",
            created_at=timestamp,
        )

        # Create test frame metadata
        frame_id = pg.insert_frame(
            session_id=session_id,
            image_path="frames/analysis_test_metadata.jpg",
            captured_at=timestamp,
            saved_at=timestamp,
        )

        # Save YOLO objects and OCR text together
        pg.update_frame_analysis(
            frame_id,
            objects,
            "Lenovo ThinkPad",
        )

        # Read the results from PostgreSQL
        with pg.get_postgres_connection() as connection:
            row = connection.execute(
                """
                SELECT objects_json, ocr_text
                FROM frames
                WHERE frame_id = %s
                """,
                (frame_id,),
            ).fetchone()

        assert row is not None
        assert row["objects_json"] == objects
        assert row["ocr_text"] == "Lenovo ThinkPad"

        # Deliberately try an invalid JSON object
        with pytest.raises(TypeError):
            pg.update_frame_analysis(
                frame_id,
                [{"invalid": object()}],
                "This update should fail",
            )

        # Verify the failed update changed neither field
        with pg.get_postgres_connection() as connection:
            row = connection.execute(
                """
                SELECT objects_json, ocr_text
                FROM frames
                WHERE frame_id = %s
                """,
                (frame_id,),
            ).fetchone()

        assert row["objects_json"] == objects
        assert row["ocr_text"] == "Lenovo ThinkPad"

    finally:
        # Delete only our temporary test records
        if frame_id is not None:
            pg.delete_frame_record(frame_id)

        pg.delete_session_record(session_id)
