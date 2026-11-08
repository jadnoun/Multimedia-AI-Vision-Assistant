
from pathlib import Path
from unittest.mock import Mock

import numpy as np

from backend.app import frame_processor


def test_process_frame(monkeypatch):
    # Create a fake image
    frame = np.zeros((100, 100, 3), dtype=np.uint8)

    # Fake YOLO and OCR models
    yolo_model = Mock()
    ocr_reader = Mock()

    # Expected results
    objects = [
        {"name": "laptop", "confidence": 0.95}
    ]
    ocr_text = "Lenovo"

    # Mock object detection and OCR
    detect_mock = Mock(return_value=objects)
    ocr_mock = Mock(return_value=ocr_text)

    monkeypatch.setattr(
        frame_processor,
        "detect_objects",
        detect_mock
    )

    monkeypatch.setattr(
        frame_processor,
        "extract_text",
        ocr_mock
    )

    # Fake frame storage, but verify a JPEG was created
    def fake_save_frame(image_path, session_id):
        assert Path(image_path).exists()
        assert session_id == "session_test"
        return 42

    monkeypatch.setattr(
        frame_processor,
        "save_frame_from_file",
        fake_save_frame
    )

    # Mock database updates
    update_objects_mock = Mock()
    update_ocr_mock = Mock()

    monkeypatch.setattr(
        frame_processor.database,
        "update_frame_objects",
        update_objects_mock
    )

    monkeypatch.setattr(
        frame_processor.database,
        "update_frame_ocr_text",
        update_ocr_mock
    )

    # Run the processing pipeline
    result = frame_processor.process_frame(
        frame=frame,
        session_id="session_test",
        yolo_model=yolo_model,
        ocr_reader=ocr_reader
    )

    # Verify returned results
    assert result == {
        "frame_id": 42,
        "objects": objects,
        "ocr_text": "Lenovo"
    }

    # Verify detection functions were called
    detect_mock.assert_called_once()
    ocr_mock.assert_called_once()

    # Verify data was saved
    update_objects_mock.assert_called_once_with(
        42, objects
    )

    update_ocr_mock.assert_called_once_with(
        42, "Lenovo"
    )
