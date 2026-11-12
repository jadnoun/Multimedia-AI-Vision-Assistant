
from datetime import datetime, timezone, timedelta
from uuid import uuid4

import cv2
import numpy as np
import pytest

from backend.app import postgres_database as pg
from backend.app import postgres_frame_storage as storage


@pytest.fixture
def test_setup(tmp_path, monkeypatch):
    """
    Use PostgreSQL test database and
    temporary JPEG storage.
    """

    # Safety: verify database before writing anything
    with pg.get_postgres_connection() as connection:
        database_name = connection.execute(
            "SELECT current_database() AS name"
        ).fetchone()["name"]

    if database_name != "vision_assistant_test":
        raise RuntimeError(
            "Refusing to use the main PostgreSQL database"
        )

    # Save test JPEGs in a temporary folder,
    # not in backend/data/frames/
    test_frames_dir = tmp_path / "frames"

    monkeypatch.setattr(
        storage,
        "FRAMES_DIR",
        test_frames_dir
    )

    # Create a test session
    session_id = f"session_{uuid4().hex}"

    pg.save_session(
        session_id=session_id,
        device_name="PostgreSQL Frame Test",
        language="en",
        created_at=datetime.now(timezone.utc),
    )

    created_frame_ids = []

    try:
        yield (
            session_id,
            test_frames_dir,
            created_frame_ids,
            tmp_path,
        )

    finally:
        # Remove only records created by this test
        for frame_id in created_frame_ids:
            pg.delete_frame_record(frame_id)

        pg.delete_session_record(session_id)


def create_test_image(tmp_path):
    """Create a real JPEG image for testing."""

    image_path = tmp_path / "test_image.jpg"

    frame = np.zeros(
        (100, 100, 3),
        dtype=np.uint8,
    )

    success = cv2.imwrite(
        str(image_path),
        frame,
    )

    assert success

    return image_path


def test_save_frame(test_setup):
    (
        session_id,
        test_frames_dir,
        created_frame_ids,
        tmp_path,
    ) = test_setup

    # Create a JPEG image
    source_image = create_test_image(tmp_path)

    # Save through PostgreSQL storage
    frame_id = storage.save_frame_from_file(
        source_image,
        session_id,
    )

    created_frame_ids.append(frame_id)

    # Read saved metadata from PostgreSQL
    with pg.get_postgres_connection() as connection:
        row = connection.execute(
            """
            SELECT
                frame_id,
                session_id,
                image_path,
                captured_at,
                saved_at
            FROM frames
            WHERE frame_id = %s
            """,
            (frame_id,),
        ).fetchone()

    assert row is not None
    assert row["frame_id"] == frame_id
    assert row["session_id"] == session_id
    assert row["image_path"].startswith("frames/")

    # Verify a real JPEG exists
    saved_image = (
        test_frames_dir
        / row["image_path"].split("/")[-1]
    )

    assert saved_image.is_file()

    # Verify timestamps were saved
    assert row["captured_at"] is not None
    assert row["saved_at"] is not None


def test_cleanup_expired_frames(test_setup):
    (
        session_id,
        test_frames_dir,
        created_frame_ids,
        tmp_path,
    ) = test_setup

    # Create and save a real JPEG
    source_image = create_test_image(tmp_path)

    frame_id = storage.save_frame_from_file(
        source_image,
        session_id,
    )

    created_frame_ids.append(frame_id)

    # Retrieve the stored image path
    with pg.get_postgres_connection() as connection:
        row = connection.execute(
            """
            SELECT image_path
            FROM frames
            WHERE frame_id = %s
            """,
            (frame_id,),
        ).fetchone()

    saved_image = (
        test_frames_dir
        / row["image_path"].split("/")[-1]
    )

    assert saved_image.is_file()

    # Make the frame 31 minutes old
    old_timestamp = (
        datetime.now(timezone.utc)
        - timedelta(minutes=31)
    )

    with pg.get_postgres_connection() as connection:
        connection.execute(
            """
            UPDATE frames
            SET saved_at = %s
            WHERE frame_id = %s
            """,
            (old_timestamp, frame_id),
        )

    # Run the real PostgreSQL cleanup
    deleted_count = storage.cleanup_expired_frames()

    assert deleted_count >= 1

    # Verify record was deleted
    with pg.get_postgres_connection() as connection:
        remaining = connection.execute(
            """
            SELECT frame_id
            FROM frames
            WHERE frame_id = %s
            """,
            (frame_id,),
        ).fetchone()

    assert remaining is None

    # Verify JPEG was deleted
    assert not saved_image.exists()
