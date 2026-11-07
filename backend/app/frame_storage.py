import shutil
from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import uuid4

from backend.app import database


def save_frame_from_file(source_image, session_id):
    source = Path(source_image)

    # Make sure the image exists
    if not source.is_file():
        raise FileNotFoundError("Image file not found")

    # Check that the image is a JPEG
    if source.suffix.lower() not in [".jpg", ".jpeg"]:
        raise ValueError("Only JPEG images are supported for this test")

    # Check that the session exists
    if database.get_session(session_id) is None:
        raise ValueError("Session not found")

    # Create the frames folder
    frames_dir = database.DB_PATH.parent / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    # Give the stored image a unique filename
    filename = f"frame_{uuid4().hex}.jpg"
    destination = frames_dir / filename

    # Copy the image into our backend
    shutil.copyfile(source, destination)

    # Current UTC time (used for our local test)
    timestamp = datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")

    try:
        # Save metadata in SQLite
        frame_id = database.insert_frame(
            session_id=session_id,
            image_path=f"frames/{filename}",
            captured_at=timestamp,
            saved_at=timestamp
        )
    except Exception:
        destination.unlink(missing_ok=True)
        raise

    return frame_id


def cleanup_expired_frames():
    # Calculate the cutoff: 30 minutes ago
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=30)

    cutoff_timestamp = cutoff.isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")

    # Find expired frame records in SQLite
    expired_frames = database.get_expired_frames(cutoff_timestamp)

    deleted_count = 0

    for frame in expired_frames:
        # Only allow files inside our frames folder
        relative_path = Path(frame["image_path"])

        if (
            len(relative_path.parts) != 2
            or relative_path.parts[0] != "frames"
        ):
            continue

        image_file = database.DB_PATH.parent / relative_path

        # Delete the JPEG file
        image_file.unlink(missing_ok=True)

        # Delete its SQLite metadata
        database.delete_frame_record(frame["frame_id"])

        deleted_count += 1

    return deleted_count

