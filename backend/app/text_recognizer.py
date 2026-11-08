
from pathlib import Path

import cv2
import easyocr


def extract_text(frame, reader):
    """
    Extract text from an image using EasyOCR.
    Ignore predictions with confidence below 50%.
    """
    if frame is None or frame.size == 0:
        raise ValueError("Cannot read text from an empty frame")

    results = reader.readtext(frame, detail=1)

    detected_words = []
    confidence_threshold = 0.50

    for box, text, confidence in results:
        text = text.strip()

        if not text:
            continue

        if confidence < confidence_threshold:
            print(
                f"Rejected: {text} | "
                f"Confidence: {confidence:.2f}"
            )
            continue

        print(
            f"Accepted: {text} | "
            f"Confidence: {confidence:.2f}"
        )

        detected_words.append(text)

    return " ".join(detected_words)


def test_ocr():
    data_dir = Path(__file__).resolve().parents[1] / "data"
    video_path = data_dir / "test_video.mp4"

    # Load EasyOCR once using CPU
    print("Loading EasyOCR...")
    reader = easyocr.Reader(["en", "fr"], gpu=False)

    # Open test video
    video = cv2.VideoCapture(str(video_path))

    if not video.isOpened():
        raise RuntimeError("Could not open test video")

    try:
        # Read the frame at 0 seconds
        video.set(cv2.CAP_PROP_POS_MSEC, 0)
        success, frame = video.read()
    finally:
        video.release()

    if not success:
        raise RuntimeError("Could not read video frame")

    # Save original image for inspection
    preview_path = data_dir / "ocr_test_frame.jpg"

    if not cv2.imwrite(str(preview_path), frame):
        raise RuntimeError("Could not save OCR test image")

    # Run OCR on original image
    print("\nReading text...")
    detected_text = extract_text(frame, reader)

    # Display results
    print("\n-------------------------")
    print("OCR RESULTS:")
    print(detected_text if detected_text else "No text detected")
    print("-------------------------")
    print(f"Test image: {preview_path}")


if __name__ == "__main__":
    test_ocr()
