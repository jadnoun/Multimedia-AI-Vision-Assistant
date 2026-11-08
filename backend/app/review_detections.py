
from pathlib import Path

import cv2
from ultralytics import YOLO


def review_video_detections():
    data_dir = Path(__file__).resolve().parents[1] / "data"

    video_path = data_dir / "test_video.mp4"
    review_dir = data_dir / "yolo_review"

    review_dir.mkdir(parents=True, exist_ok=True)

    # Load our chosen model
    model = YOLO("yolo11s.pt")

    # Open the original video
    video = cv2.VideoCapture(str(video_path))

    if not video.isOpened():
        raise RuntimeError("Could not open test video")

    fps = video.get(cv2.CAP_PROP_FPS)

    if fps <= 0:
        video.release()
        raise RuntimeError("Could not determine FPS")

    sample_interval = max(1, round(fps))

    frame_number = 0
    preview_count = 0

    try:
        while True:
            success, frame = video.read()

            if not success:
                break

            # Analyze one frame per second
            if frame_number % sample_interval == 0:
                second = frame_number / fps

                # Experimental YOLO parameters
                result = model.predict(
                    source=frame,
                    conf=0.25,
                    verbose=False
                )[0]

                # Draw bounding boxes
                annotated = result.plot()

                output_path = (
                    review_dir
                    / f"baseline_{preview_count:02d}s.jpg"
                )

                if not cv2.imwrite(str(output_path), annotated):
                    raise RuntimeError("Could not save preview")

                print(
                    f"Time: {second:.1f}s | "
                    f"Saved: {output_path.name}"
                )

                preview_count += 1

            frame_number += 1

    finally:
        video.release()

    print("-----------------------------")
    print(f"YOLO11s previews created: {preview_count}")
    print(f"Review folder: {review_dir}")


if __name__ == "__main__":
    review_video_detections()
