
import shutil
from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import uuid4

from backend.app import postgres_database as database


# Store JPEGs in our existing backend data folder
FRAMES_DIR = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "frames"
)


def save_frame_from_file(source_image, session_id):
    """
    Save a JPEG file and its metadata in PostgreSQL.
    """

    source = Path(source_image)

    # Check that the source file exists
    if not source.is_file():
        raise FileNotFoundError("Image file not found")

    # Accept JPEG filenames
    if source.suffix.lower() not in (".jpg", ".jpeg"):
        raise ValueError("Only JPEG images are supported")

    # Verify the PostgreSQL session
    if database.get_session(session_id) is None:
        raise ValueError("Session not found")

    # Prepare the storage folder
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)

    # Generate a unique filename
    filename = f"frame_{uuid4().hex}.jpg"
    destination = FRAMES_DIR / filename

    # Copy the JPEG into permanent storage
    shutil.copyfile(source, destination)

    # PostgreSQL accepts timezone-aware datetime values
    timestamp = datetime.now(timezone.utc)

    try:
        frame_id = database.insert_frame(
            session_id=session_id,
            image_path=f"frames/{filename}",
            captured_at=timestamp,
            saved_at=timestamp,
        )

    except Exception:
        # Avoid leaving a JPEG without a database record
        destination.unlink(missing_ok=True)
        raise

    return frame_id


def cleanup_expired_frames():
    """
    Delete JPEG files and PostgreSQL records
    that are older than 30 minutes.
    """

    # Calculate the expiration cutoff
    cutoff = datetime.now(timezone.utc) - timedelta(
        minutes=30
    )

    # Find expired frames in PostgreSQL
    expired_frames = database.get_expired_frames(cutoff)

    deleted_count = 0

    for frame in expired_frames:
        relative_path = Path(frame["image_path"])

        # Only permit files in our frames directory
        if (
            len(relative_path.parts) != 2
            or relative_path.parts[0] != "frames"
            or not relative_path.name.startswith("frame_")
            or relative_path.suffix.lower() != ".jpg"
        ):
            continue

        image_file = FRAMES_DIR / relative_path.name

        # Delete the JPEG (safe if already missing)
        image_file.unlink(missing_ok=True)

        # Delete the PostgreSQL metadata
        database.delete_frame_record(
            frame["frame_id"]
        )

        deleted_count += 1

    return deleted_count
