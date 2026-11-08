
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2

from backend.app import database
from backend.app.frame_storage import save_frame_from_file
from backend.app.object_detector import detect_objects
from backend.app.text_recognizer import extract_text


def process_frame(frame, session_id, yolo_model, ocr_reader):
    """
    Process one selected frame.

    1. Detect objects using YOLO11s.
    2. Extract text using EasyOCR.
    3. Save the original frame as a JPEG.
    4. Save object detections and OCR text in SQLite.

    YOLO and EasyOCR models are provided by the caller,
    so they do not need to be loaded for every frame.
    """

    if frame is None or frame.size == 0:
        raise ValueError("Cannot process an empty frame")

    # Step 1: Detect objects
    objects = detect_objects(frame, yolo_model)

    # Step 2: Recognize text
    ocr_text = extract_text(frame, ocr_reader)

    # Step 3: Temporarily save the image
    with TemporaryDirectory(prefix="vision_frame_") as temp_dir:
        temporary_image = Path(temp_dir) / "frame.jpg"

        success = cv2.imwrite(str(temporary_image), frame)

        if not success:
            raise RuntimeError("Could not save temporary frame")

        # Save permanently and create SQLite frame record
        frame_id = save_frame_from_file(
            temporary_image,
            session_id
        )

    # Step 4: Save YOLO detections
    database.update_frame_objects(frame_id, objects)

    # Step 5: Save OCR text
    database.update_frame_ocr_text(frame_id, ocr_text)

    return {
        "frame_id": frame_id,
        "objects": objects,
        "ocr_text": ocr_text
    }
