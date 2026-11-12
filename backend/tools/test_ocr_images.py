
from pathlib import Path
from time import perf_counter

import cv2
import easyocr

from backend.app.text_recognizer import extract_text


def test_ocr_images():
    data_dir = Path(__file__).resolve().parents[1] / "data"
    samples_dir = data_dir / "ocr_samples"

    if not samples_dir.exists():
        raise RuntimeError(
            f"OCR samples folder not found: {samples_dir}"
        )

    # Find all supported images
    image_paths = sorted(
        path
        for path in samples_dir.iterdir()
        if path.suffix.lower() in {".jpg", ".jpeg", ".png"}
    )

    if not image_paths:
        print("No images found in ocr_samples.")
        return

    print(f"Found {len(image_paths)} test images.")

    # Load EasyOCR only once
    print("Loading EasyOCR...")
    reader = easyocr.Reader(["en", "fr"], gpu=False)

    total_start = perf_counter()

    for image_path in image_paths:
        print("\n" + "=" * 55)
        print(f"IMAGE: {image_path.name}")
        print("=" * 55)

        frame = cv2.imread(str(image_path))

        if frame is None:
            print("ERROR: Could not read image.")
            continue

        start = perf_counter()

        # Reuse our existing OCR function
        detected_text = extract_text(frame, reader)

        elapsed = perf_counter() - start

        print("\nOCR RESULT:")
        print(detected_text if detected_text else "No text detected")

        print(f"\nProcessing time: {elapsed:.2f} seconds")

    total_elapsed = perf_counter() - total_start

    print("\n" + "=" * 55)
    print("OCR BATCH TEST COMPLETED")
    print(f"Images tested: {len(image_paths)}")
    print(f"Total processing time: {total_elapsed:.2f} seconds")
    print("=" * 55)


if __name__ == "__main__":
    test_ocr_images()
