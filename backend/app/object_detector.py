
from pathlib import Path

import cv2
from ultralytics import YOLO


def detect_objects(frame, model):
    results = model.predict(
        source=frame,
        conf=0.25,
        verbose=False
    )

    result = results[0]
    objects = []

    for box in result.boxes:
        class_id = int(box.cls[0].item())
        confidence = float(box.conf[0].item())

        objects.append({
            "name": result.names[class_id],
            "confidence": round(confidence, 3)
        })

    return objects





def test_object_detection():
    data_dir = Path(__file__).resolve().parents[1] / "data"
    video_path = data_dir / "test_video.mp4"

    # Open our iPhone test video
    video = cv2.VideoCapture(str(video_path))

    if not video.isOpened():
        raise RuntimeError("Could not open test video")

    try:
        success, frame = video.read()
    finally:
        video.release()

    if not success:
        raise RuntimeError("Could not read first frame")

    # Load pretrained YOLO model
    model = YOLO("yolo11s.pt")

    # Detect objects in the first frame
    results = model.predict(
        source=frame,
        conf=0.25,
        verbose=False
    )

    result = results[0]

    print("Detected objects:")
    print("-----------------------")

    if len(result.boxes) == 0:
        print("No objects detected")

    for box in result.boxes:
        class_id = int(box.cls[0].item())
        confidence = float(box.conf[0].item())

        object_name = result.names[class_id]

        print(
            f"{object_name} | "
            f"Confidence: {confidence:.2f}"
        )

    # Draw bounding boxes around detected objects
    annotated_frame = result.plot()

    output_path = data_dir / "yolo_preview.jpg"

    if not cv2.imwrite(str(output_path), annotated_frame):
        raise RuntimeError("Could not save preview image")

    print("-----------------------")
    print(f"Preview saved to: {output_path}")


if __name__ == "__main__":
    test_object_detection()
