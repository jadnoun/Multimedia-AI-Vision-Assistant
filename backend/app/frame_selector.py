
from pathlib import Path

import cv2


def calculate_sharpness(frame):
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    height, width = gray.shape

    if width > 640:
        new_height = round(height * 640 / width)
        gray = cv2.resize(
            gray,
            (640, new_height),
            interpolation=cv2.INTER_AREA
        )

    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def calculate_difference(frame_a, frame_b):
    # Resize both frames for faster comparison
    small_a = cv2.resize(
        frame_a, (160, 160),
        interpolation=cv2.INTER_AREA
    )

    small_b = cv2.resize(
        frame_b, (160, 160),
        interpolation=cv2.INTER_AREA
    )

    # Calculate pixel differences
    difference = cv2.absdiff(small_a, small_b)

    # Return the average difference
    return float(difference.mean())


def inspect_video(video_path):
    video = cv2.VideoCapture(str(video_path))

    if not video.isOpened():
        raise RuntimeError("Could not open the video file")

    fps = video.get(cv2.CAP_PROP_FPS)

    if fps <= 0:
        video.release()
        raise RuntimeError("Could not determine video FPS")

    sample_interval = max(1, round(fps))

    # Initial thresholds for testing
    blur_threshold = 18.0
    duplicate_threshold = 5.0

    frame_count = 0
    sampled_count = 0
    duplicate_count = 0
    low_sharpness_count = 0

    # Remember the last visually different frame
    last_distinct_frame = None

    try:
        while True:
            success, frame = video.read()

            if not success:
                break

            if frame_count % sample_interval == 0:
                sampled_count += 1
                timestamp = frame_count / fps

                sharpness = calculate_sharpness(frame)

                if sharpness < blur_threshold:
                    quality = "LOW SHARPNESS"
                    low_sharpness_count += 1
                else:
                    quality = "OK"

                if last_distinct_frame is None:
                    # The first frame has nothing to compare with
                    difference_text = "N/A"
                    status = "FIRST FRAME"
                    last_distinct_frame = frame.copy()

                else:
                    difference = calculate_difference(
                        frame, last_distinct_frame
                    )

                    difference_text = f"{difference:.2f}"

                    if difference < duplicate_threshold:
                        status = "POSSIBLE DUPLICATE"
                        duplicate_count += 1
                    else:
                        status = "DIFFERENT"
                        last_distinct_frame = frame.copy()

                print(
                    f"Time: {timestamp:.1f}s | "
                    f"Sharpness: {sharpness:.2f} | "
                    f"Difference: {difference_text} | "
                    f"{quality} | {status}"
                )

            frame_count += 1

    finally:
        video.release()

    print("--------------------------------")
    print(f"Total frames read: {frame_count}")
    print(f"Sampled frames: {sampled_count}")
    print(f"Low-sharpness frames: {low_sharpness_count}")
    print(f"Possible duplicates: {duplicate_count}")
    print(f"Other candidate frames: {sampled_count - duplicate_count}")


if __name__ == "__main__":
    video_path = (
        Path(__file__).resolve().parents[1]
        / "data"
        / "test_video.mp4"
    )

    inspect_video(video_path)
