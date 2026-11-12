
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2

from backend.app import postgres_database as database
from backend.app.postgres_frame_storage import (
    save_frame_from_file,
    FRAMES_DIR,
)
from backend.app.object_detector import detect_objects
from backend.app.text_recognizer import extract_text


def process_frame(frame, session_id, yolo_model, ocr_reader):
    """
    Process a frame using YOLO11s and EasyOCR,
    then store the image and results in PostgreSQL.
    """

    if frame is None or frame.size == 0:
        raise ValueError("Cannot process an empty frame")

    # Validate the session before running AI models
    if database.get_session(session_id) is None:
        raise ValueError("Session not found")

    # Detect objects
    objects = detect_objects(frame, yolo_model)

    # Recognize text
    ocr_text = extract_text(frame, ocr_reader)

    # Save the JPEG and create a PostgreSQL frame record
    with TemporaryDirectory(prefix="vision_pg_frame_") as temp_dir:
        temporary_image = Path(temp_dir) / "frame.jpg"

        if not cv2.imwrite(str(temporary_image), frame):
            raise RuntimeError("Could not save temporary frame")

        frame_id = save_frame_from_file(
            temporary_image,
            session_id,
        )

    try:
        # Save analysis results
        database.update_frame_objects(frame_id, objects)
        database.update_frame_ocr_text(frame_id, ocr_text)

    except Exception:
        # If metadata updates fail, remove the saved frame
        with database.get_postgres_connection() as connection:
            row = connection.execute(
                "SELECT image_path FROM frames WHERE frame_id = %s",
                (frame_id,),
            ).fetchone()

        if row:
            relative_path = Path(row["image_path"])

            if (
                len(relative_path.parts) == 2
                and relative_path.parts[0] == "frames"
                and relative_path.name.startswith("frame_")
                and relative_path.suffix.lower() == ".jpg"
            ):
                saved_image = FRAMES_DIR / relative_path.name
                saved_image.unlink(missing_ok=True)

        database.delete_frame_record(frame_id)
        raise

    return {
        "frame_id": frame_id,
        "objects": objects,
        "ocr_text": ocr_text,
    }
