
import shutil
from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import uuid4

from backend.app import postgres_database as database


# Directory for saved JPEG frames
FRAMES_DIR = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "frames"
)


def save_frame_from_file(
    source_image,
    session_id,
    *,
    include_path=False,
):
    """
    Save a JPEG and its metadata in PostgreSQL.

    By default, return the frame ID.
    Optionally return both frame ID and saved image path.
    """

    source = Path(source_image)

    if not source.is_file():
        raise FileNotFoundError("Image file not found")

    if source.suffix.lower() not in (".jpg", ".jpeg"):
        raise ValueError("Only JPEG images are supported")

    if database.get_session(session_id) is None:
        raise ValueError("Session not found")

    FRAMES_DIR.mkdir(parents=True, exist_ok=True)

    filename = f"frame_{uuid4().hex}.jpg"
    destination = FRAMES_DIR / filename

    # Save the actual JPEG
    shutil.copyfile(source, destination)

    timestamp = datetime.now(timezone.utc)

    try:
        frame_id = database.insert_frame(
            session_id=session_id,
            image_path=f"frames/{filename}",
            captured_at=timestamp,
            saved_at=timestamp,
        )

    except Exception:
        # Remove the JPEG if metadata insertion fails
        destination.unlink(missing_ok=True)
        raise

    if include_path:
        return frame_id, destination

    return frame_id


def cleanup_expired_frames():
    """
    Delete JPEG files and PostgreSQL records
    older than 30 minutes.
    """

    cutoff = datetime.now(timezone.utc) - timedelta(
        minutes=30
    )

    expired_frames = database.get_expired_frames(cutoff)

    deleted_count = 0

    for frame in expired_frames:
        relative_path = Path(frame["image_path"])

        # Only allow files in our frames directory
        if (
            len(relative_path.parts) != 2
            or relative_path.parts[0] != "frames"
            or not relative_path.name.startswith("frame_")
            or relative_path.suffix.lower() != ".jpg"
        ):
            continue

        image_file = FRAMES_DIR / relative_path.name

        image_file.unlink(missing_ok=True)

        database.delete_frame_record(
            frame["frame_id"]
        )

        deleted_count += 1

    return deleted_count
