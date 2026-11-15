
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import cv2
import numpy as np
import pytest

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app import postgres_database as database
from backend.app import postgres_frame_storage as storage


client = TestClient(app)


@pytest.fixture
def saved_test_frame(tmp_path, monkeypatch):
    """
    Create a real frame in the PostgreSQL TEST database.

    Use a temporary folder for the JPEG.
    Delete all test records afterward.
    """

    # Keep test JPEGs separate from real backend frames
    monkeypatch.setattr(storage, "FRAMES_DIR", tmp_path)

    session_id = "session_" + uuid4().hex
    frame_id = None

    now = datetime.now(timezone.utc)

    database.save_session(
        session_id=session_id,
        device_name="Retrieval Test",
        language="en",
        created_at=now,
    )

    try:
        # Create a small, valid JPEG
        image = np.full(
            (100, 100, 3),
            255,
            dtype=np.uint8,
        )

        success, encoded = cv2.imencode(".jpg", image)
        assert success

        filename = f"frame_{uuid4().hex}.jpg"
        image_file = tmp_path / filename
        image_file.write_bytes(encoded.tobytes())

        # Insert its metadata into PostgreSQL
        frame_id = database.insert_frame(
            session_id=session_id,
            image_path=f"frames/{filename}",
            captured_at=now,
            saved_at=now,
        )

        database.update_frame_analysis(
            frame_id=frame_id,
            objects=[
                {
                    "name": "cup",
                    "confidence": 0.91,
                }
            ],
            ocr_text="TEST",
        )

        yield {
            "session_id": session_id,
            "frame_id": frame_id,
            "captured_at": now,
            "image_bytes": encoded.tobytes(),
        }

    finally:
        # Remove only records belonging to this test
        with database.get_postgres_connection() as connection:
            connection.execute(
                "DELETE FROM frames WHERE session_id = %s",
                (session_id,),
            )

            connection.execute(
                "DELETE FROM sessions WHERE session_id = %s",
                (session_id,),
            )


def test_retrieve_frames_success(saved_test_frame):
    """Retrieve frame metadata for the correct session."""

    response = client.get(
        "/api/v1/frames",
        params={
            "session_id": saved_test_frame["session_id"],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["retention_minutes"] == 30
    assert len(data["items"]) == 1

    frame = data["items"][0]

    assert frame["frame_id"] == saved_test_frame["frame_id"]
    assert frame["ocr_text"] == "TEST"
    assert frame["objects"][0]["name"] == "cup"
    assert frame["timestamp"].endswith("Z")


def test_retrieve_frames_time_filter(saved_test_frame):
    """Return a frame only when it matches the time range."""

    captured_at = saved_test_frame["captured_at"]

    # Range containing the frame
    response = client.get(
        "/api/v1/frames",
        params={
            "session_id": saved_test_frame["session_id"],
            "start_time": (
                captured_at - timedelta(minutes=1)
            ).isoformat(),
            "end_time": (
                captured_at + timedelta(minutes=1)
            ).isoformat(),
        },
    )

    assert response.status_code == 200
    assert len(response.json()["items"]) == 1

    # Range excluding the frame
    response = client.get(
        "/api/v1/frames",
        params={
            "session_id": saved_test_frame["session_id"],
            "start_time": (
                captured_at + timedelta(minutes=1)
            ).isoformat(),
            "end_time": (
                captured_at + timedelta(minutes=2)
            ).isoformat(),
        },
    )

    assert response.status_code == 200
    assert response.json()["items"] == []


def test_retrieve_jpeg_success(saved_test_frame):
    """Return the actual JPEG for the correct session."""

    response = client.get(
        f"/api/v1/frames/{saved_test_frame['frame_id']}/image",
        params={
            "session_id": saved_test_frame["session_id"],
        },
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"

    # Verify the returned file matches the saved JPEG
    assert response.content == saved_test_frame["image_bytes"]


def test_retrieve_jpeg_wrong_session(saved_test_frame):
    """A different session must not retrieve the JPEG."""

    response = client.get(
        f"/api/v1/frames/{saved_test_frame['frame_id']}/image",
        params={
            "session_id": "session_wrong_test",
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Frame not found or expired"
    )


def test_expired_frame_is_not_retrievable(saved_test_frame):
    """Expired frames must not be returned by either endpoint."""

    expired_time = (
        datetime.now(timezone.utc) - timedelta(minutes=31)
    )

    with database.get_postgres_connection() as connection:
        connection.execute(
            """
            UPDATE frames
            SET saved_at = %s
            WHERE frame_id = %s
            """,
            (
                expired_time,
                saved_test_frame["frame_id"],
            ),
        )

    # Expired frame must not appear in frame history
    response = client.get(
        "/api/v1/frames",
        params={
            "session_id": saved_test_frame["session_id"],
        },
    )

    assert response.status_code == 200
    assert response.json()["items"] == []

    # Expired JPEG must not be accessible
    response = client.get(
        f"/api/v1/frames/{saved_test_frame['frame_id']}/image",
        params={
            "session_id": saved_test_frame["session_id"],
        },
    )

    assert response.status_code == 404
