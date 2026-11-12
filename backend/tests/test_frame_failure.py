
from datetime import datetime, timezone
from uuid import uuid4

import numpy as np
import pytest

from backend.app import postgres_database as pg
from backend.app import postgres_frame_processor as processor
from backend.app import postgres_frame_storage as storage


def test_failed_analysis_removes_frame(tmp_path, monkeypatch):
    """
    Verify that an analysis failure removes
    the saved JPEG and its PostgreSQL record.
    """

    # Safety: use only the PostgreSQL test database
    with pg.get_postgres_connection() as connection:
        database_name = connection.execute(
            "SELECT current_database() AS name"
        ).fetchone()["name"]

    if database_name != "vision_assistant_test":
        raise RuntimeError("Unsafe test database")

    session_id = f"session_{uuid4().hex}"
    test_frames_dir = tmp_path / "frames"

    # Isolate JPEG storage from real application files
    monkeypatch.setattr(
        storage,
        "FRAMES_DIR",
        test_frames_dir,
    )

    # Mock YOLO so no real model is loaded
    monkeypatch.setattr(
        processor,
        "detect_objects",
        lambda frame, model: [
            {"name": "laptop", "confidence": 0.95}
        ],
    )

    # Mock EasyOCR
    monkeypatch.setattr(
        processor,
        "extract_text",
        lambda frame, reader: "Lenovo",
    )

    # Simulate a failure after saving the JPEG
    def failed_update(frame_id, objects, ocr_text):
        saved_images = list(
            test_frames_dir.glob("frame_*.jpg")
        )

        assert len(saved_images) == 1

        raise RuntimeError(
            "Simulated analysis failure"
        )

    monkeypatch.setattr(
        pg,
        "update_frame_analysis",
        failed_update,
    )

    # Create a temporary session
    pg.save_session(
        session_id=session_id,
        device_name="Failure Test",
        language="en",
        created_at=datetime.now(timezone.utc),
    )

    try:
        frame = np.zeros(
            (100, 100, 3),
            dtype=np.uint8,
        )

        # Processing should raise our simulated error
        with pytest.raises(
            RuntimeError,
            match="Simulated analysis failure",
        ):
            processor.process_frame(
                frame=frame,
                session_id=session_id,
                yolo_model=object(),
                ocr_reader=object(),
            )

        # Verify no incomplete frame remains in PostgreSQL
        with pg.get_postgres_connection() as connection:
            remaining = connection.execute(
                """
                SELECT COUNT(*) AS total
                FROM frames
                WHERE session_id = %s
                """,
                (session_id,),
            ).fetchone()["total"]

        assert remaining == 0

        # Verify the saved JPEG was removed
        saved_images = list(
            test_frames_dir.glob("frame_*.jpg")
        )

        assert saved_images == []

    finally:
        # Clean up test records if an assertion fails
        with pg.get_postgres_connection() as connection:
            rows = connection.execute(
                """
                SELECT frame_id
                FROM frames
                WHERE session_id = %s
                """,
                (session_id,),
            ).fetchall()

        for row in rows:
            pg.delete_frame_record(row["frame_id"])

        pg.delete_session_record(session_id)
