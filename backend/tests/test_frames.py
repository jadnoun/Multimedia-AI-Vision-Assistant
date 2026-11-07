import sqlite3
from datetime import datetime, timezone, timedelta

from backend.app import database
from backend.app.frame_storage import (
    save_frame_from_file,
    cleanup_expired_frames
)

def test_save_frame(tmp_path, monkeypatch):
    # Use a temporary database, not our real database
    test_db = tmp_path / "test_vision.sqlite3"
    monkeypatch.setattr(database, "DB_PATH", test_db)

    database.initialize_database()

    # Create a test session
    database.save_session(
        session_id="session_test",
        device_name="Test Phone",
        language="en",
        created_at="2026-11-07T12:00:00Z"
    )

    # Create a small sample file for testing the copy operation
    source = tmp_path / "test.jpg"
    source.write_bytes(b"test image bytes")

    # Save the frame using our existing function
    frame_id = save_frame_from_file(
        source,
        "session_test"
    )

    # Verify the SQLite record
    connection = sqlite3.connect(test_db)

    try:
        row = connection.execute(
            "SELECT session_id, image_path FROM frames WHERE frame_id = ?",
            (frame_id,)
        ).fetchone()
    finally:
        connection.close()

    assert row is not None
    assert row[0] == "session_test"

    # Verify the copied file exists and contains the same bytes
    saved_image = test_db.parent / row[1]

    assert saved_image.exists()
    assert saved_image.read_bytes() == source.read_bytes()



def test_cleanup_expired_frames(tmp_path, monkeypatch):
    # Create a temporary test database
    test_db = tmp_path / "test_cleanup.sqlite3"
    monkeypatch.setattr(database, "DB_PATH", test_db)

    database.initialize_database()

    # Create a test session
    database.save_session(
        session_id="session_cleanup_test",
        device_name="Test Phone",
        language="en",
        created_at="2026-11-07T12:00:00Z"
    )

    # Create a sample file
    source = tmp_path / "sample.jpg"
    source.write_bytes(b"test image bytes")

    # Save two frames
    old_id = save_frame_from_file(source, "session_cleanup_test")
    recent_id = save_frame_from_file(source, "session_cleanup_test")

    # Make the first frame appear 35 minutes old
    old_timestamp = (
        datetime.now(timezone.utc) - timedelta(minutes=35)
    ).isoformat(timespec="seconds").replace("+00:00", "Z")

    with sqlite3.connect(test_db) as connection:
        connection.execute(
            "UPDATE frames SET saved_at = ? WHERE frame_id = ?",
            (old_timestamp, old_id)
        )

        rows = connection.execute(
            "SELECT frame_id, image_path FROM frames"
        ).fetchall()

    image_paths = {
        frame_id: test_db.parent / image_path
        for frame_id, image_path in rows
    }

    # Both files exist before cleanup
    assert image_paths[old_id].exists()
    assert image_paths[recent_id].exists()

    # Run our cleanup function
    deleted_count = cleanup_expired_frames()

    assert deleted_count == 1

    # Old image deleted; recent image kept
    assert not image_paths[old_id].exists()
    assert image_paths[recent_id].exists()

    # Verify SQLite records
    with sqlite3.connect(test_db) as connection:
        remaining_ids = [
            row[0] for row in connection.execute(
                "SELECT frame_id FROM frames"
            ).fetchall()
        ]

    assert old_id not in remaining_ids
    assert recent_id in remaining_ids

    # The Android session must remain untouched
    assert database.get_session("session_cleanup_test") is not None
