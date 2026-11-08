
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from ultralytics import YOLO
from backend.app.object_detector import detect_objects

import cv2

from backend.app import database
from backend.app.frame_selector import (
    calculate_sharpness,
    calculate_difference,
)
from backend.app.frame_storage import save_frame_from_file

import easyocr

from backend.app.text_recognizer import extract_text


def import_test_video(video_path):
    video = cv2.VideoCapture(str(video_path))

    if not video.isOpened():
        raise RuntimeError("Could not open the video file")

    fps = video.get(cv2.CAP_PROP_FPS)

    if fps <= 0:
        video.release()
        raise RuntimeError("Could not determine video FPS")

    # Prepare SQLite
    database.initialize_database()

    # Create a session for this local video test
    session_id = f"session_{uuid4().hex}"

    timestamp = datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")

    database.save_session(
        session_id=session_id,
        device_name="OpenCV Test Video",
        language="en",
        created_at=timestamp,
    )
    # Load YOLO only once for the whole video
    model = YOLO("yolo11s.pt")

    print("Loading EasyOCR...")
    reader = easyocr.Reader(["en", "fr"], gpu=False)

    sample_interval = max(1, round(fps))
    duplicate_threshold = 5.0
    blur_threshold = 18.0

    frame_number = 0
    sampled_count = 0
    saved_count = 0
    duplicate_count = 0

    last_saved_frame = None

    try:
        # Temporary JPEG used by our existing storage function
        with TemporaryDirectory() as temporary_folder:
            temporary_image = (
                Path(temporary_folder) / "candidate.jpg"
            )

            while True:
                success, frame = video.read()

                if not success:
                    break

                current_number = frame_number
                frame_number += 1

                # Sample one frame every second
                if current_number % sample_interval != 0:
                    continue

                sampled_count += 1
                seconds = current_number / fps

                sharpness = calculate_sharpness(frame)

                # Check whether this resembles the last saved frame
                if last_saved_frame is not None:
                    difference = calculate_difference(
                        frame, last_saved_frame
                    )

                    if difference < duplicate_threshold:
                        duplicate_count += 1
                        print(
                            f"{seconds:.1f}s | SKIPPED DUPLICATE"
                        )
                        continue

                # Low sharpness is a warning, not a rejection
                quality = (
                    "LOW SHARPNESS"
                    if sharpness < blur_threshold
                    else "OK"
                )

                # Convert the selected frame into a JPEG
                if not cv2.imwrite(str(temporary_image), frame):
                    raise RuntimeError("Could not write JPEG")

                # Reuse our existing JPEG + SQLite storage
                frame_id = save_frame_from_file(
                    temporary_image,
                    session_id,
                )
                # Detect objects in this selected frame
                objects = detect_objects(frame, model)

                # Store detected objects in SQLite
                database.update_frame_objects(frame_id, objects)

                # Extract visible text from the same frame
                ocr_text = extract_text(frame, reader)

                # Store recognized text in SQLite
                database.update_frame_ocr_text(frame_id, ocr_text)

                print(f"OCR text: {ocr_text or 'No text detected'}")

                # Print objects for testing
                object_names = [obj["name"] for obj in objects]

                print(f"YOLO detected: {object_names}")



                saved_count += 1
                last_saved_frame = frame.copy()

                print(
                    f"{seconds:.1f}s | "
                    f"Frame ID: {frame_id} | "
                    f"Sharpness: {sharpness:.2f} | "
                    f"{quality} | SAVED"
                )

    finally:
        video.release()

    print("--------------------------------")
    print(f"Session ID: {session_id}")
    print(f"Sampled frames: {sampled_count}")
    print(f"Skipped duplicates: {duplicate_count}")
    print(f"Saved frames: {saved_count}")


if __name__ == "__main__":
    video_path = (
        Path(__file__).resolve().parents[1]
        / "data"
        / "test_video.mp4"
    )

    import_test_video(video_path)
