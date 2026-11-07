
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from backend.app.object_detector import detect_objects


def test_detect_objects():
    # Create a small dummy image
    frame = np.zeros((100, 100, 3), dtype=np.uint8)

    # Simulate YOLO detecting two objects
    fake_result = SimpleNamespace(
        names={
            0: "mouse",
            1: "bottle"
        },
        boxes=[
            SimpleNamespace(
                cls=np.array([0]),
                conf=np.array([0.93])
            ),
            SimpleNamespace(
                cls=np.array([1]),
                conf=np.array([0.81])
            )
        ]
    )

    # Create a fake YOLO model
    model = Mock()
    model.predict.return_value = [fake_result]

    # Run our actual detection function
    objects = detect_objects(frame, model)

    # Check the detected names and confidence scores
    assert objects == [
        {"name": "mouse", "confidence": 0.93},
        {"name": "bottle", "confidence": 0.81}
    ]

    # Verify the model was called correctly
    model.predict.assert_called_once_with(
        source=frame,
        conf=0.25,
        verbose=False
    )
