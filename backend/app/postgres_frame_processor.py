
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2

from backend.app import postgres_database as database
from backend.app.clip_embeddings import embed_image
from backend.app.postgres_frame_storage import save_frame_from_file
from backend.app.object_detector import detect_objects
from backend.app.text_recognizer import extract_text


def process_frame(frame, session_id, yolo_model, ocr_reader):
    """
    Process a frame using YOLO11s, EasyOCR, and CLIP.
    Save the JPEG, analysis, and embedding in PostgreSQL.
    """

    if frame is None or frame.size == 0:
        raise ValueError("Cannot process an empty frame")

    # Verify the session exists.
    if database.get_session(session_id) is None:
        raise ValueError("Session not found")

    # Run YOLO object detection.
    objects = detect_objects(frame, yolo_model)

    # Run EasyOCR text recognition.
    ocr_text = extract_text(frame, ocr_reader)

    # Create a temporary JPEG.
    with TemporaryDirectory(prefix="vision_pg_frame_") as temp_dir:
        temporary_image = Path(temp_dir) / "frame.jpg"

        if not cv2.imwrite(str(temporary_image), frame):
            raise RuntimeError("Could not save temporary frame")

        # Save JPEG and metadata in PostgreSQL.
        # Obtain the saved JPEG path for error cleanup.
        frame_id, saved_image = save_frame_from_file(
            temporary_image,
            session_id,
            include_path=True,
        )

    try:
        # Save YOLO and OCR together in one transaction.
        database.update_frame_analysis(
            frame_id,
            objects,
            ocr_text,
        )

    except Exception:
        # Delete the JPEG using its known path.
        try:
            saved_image.unlink(missing_ok=True)

        except OSError as error:
            print(
                f"Frame {frame_id}: JPEG cleanup failed "
                f"({type(error).__name__})"
            )

        # Try to delete the incomplete PostgreSQL record.
        try:
            database.delete_frame_record(frame_id)

        except Exception as error:
            print(
                f"Frame {frame_id}: database cleanup failed "
                f"({type(error).__name__})"
            )

        raise

    # Generate and save a CLIP image embedding.
    # CLIP failures must not erase successful YOLO/OCR results.
    try:
        image_bytes = saved_image.read_bytes()

        clip_embedding = embed_image(image_bytes)

        database.update_frame_clip_embedding(
            frame_id,
            clip_embedding,
        )

    except Exception as error:
        print(
            f"Frame {frame_id}: CLIP embedding failed "
            f"({type(error).__name__}: {error})"
        )

    return {
        "frame_id": frame_id,
        "objects": objects,
        "ocr_text": ocr_text,
    }
