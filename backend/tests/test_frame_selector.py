
import numpy as np

from backend.app.frame_selector import calculate_difference


def test_duplicate_frame_comparison():
    # Create a completely black image
    frame_a = np.zeros((120, 120, 3), dtype=np.uint8)

    # Create an identical copy
    frame_b = frame_a.copy()

    # Create a visibly different image
    frame_c = np.full((120, 120, 3), 100, dtype=np.uint8)

    # Identical images should have zero difference
    assert calculate_difference(frame_a, frame_b) == 0.0

    # Different images should have a higher score
    assert calculate_difference(frame_a, frame_c) == 100.0
