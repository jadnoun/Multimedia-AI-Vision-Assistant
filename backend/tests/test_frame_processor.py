
from pathlib import Path
from unittest.mock import Mock

import numpy as np

from backend.app import postgres_frame_processor


def test_process_frame(monkeypatch):
    # Create a dummy image
    frame = np.zeros(
        (100, 100, 3),
        dtype=np.uint8,
    )

    session_id = "session_test_123"

    # Fake preloaded AI models
    yolo_model = object()
    ocr_reader = object()

    # Fake YOLO results
    objects = [
        {
            "name": "laptop",
            "confidence": 0.95,
        }
    ]

    # Fake EasyOCR results
    ocr_text = "Lenovo"

    # Mock all external operations
    mock_session = Mock(
        return_value={"session_id": session_id}
    )

    mock_detector = Mock(return_value=objects)
    mock_ocr = Mock(return_value=ocr_text)

    def fake_save_frame(source_image, saved_session_id):
        # The temporary JPEG must exist when saving
        assert Path(source_image).is_file()
        assert saved_session_id == session_id

        return 123

    mock_save = Mock(side_effect=fake_save_frame)

    mock_update_objects = Mock()
    mock_update_ocr = Mock()

    # Replace PostgreSQL session lookup
    monkeypatch.setattr(
        postgres_frame_processor.database,
        "get_session",
        mock_session,
    )

    # Replace actual YOLO processing
    monkeypatch.setattr(
        postgres_frame_processor,
        "detect_objects",
        mock_detector,
    )

    # Replace actual OCR processing
    monkeypatch.setattr(
        postgres_frame_processor,
        "extract_text",
        mock_ocr,
    )

    # Replace PostgreSQL frame storage
    monkeypatch.setattr(
        postgres_frame_processor,
        "save_frame_from_file",
        mock_save,
    )

    # Replace PostgreSQL metadata updates
    monkeypatch.setattr(
        postgres_frame_processor.database,
        "update_frame_objects",
        mock_update_objects,
    )

    monkeypatch.setattr(
        postgres_frame_processor.database,
        "update_frame_ocr_text",
        mock_update_ocr,
    )

    # Execute our PostgreSQL frame processor
    result = postgres_frame_processor.process_frame(
        frame=frame,
        session_id=session_id,
        yolo_model=yolo_model,
        ocr_reader=ocr_reader,
    )

    # Verify returned results
    assert result["frame_id"] == 123
    assert result["objects"] == objects
    assert result["ocr_text"] == "Lenovo"

    # Verify session validation
    mock_session.assert_called_once_with(session_id)

    # Verify YOLO and OCR were called
    mock_detector.assert_called_once_with(
        frame,
        yolo_model,
    )

    mock_ocr.assert_called_once_with(
        frame,
        ocr_reader,
    )

    # Verify JPEG was saved
    mock_save.assert_called_once()

    # Verify PostgreSQL metadata updates
    mock_update_objects.assert_called_once_with(
        123,
        objects,
    )

    mock_update_ocr.assert_called_once_with(
        123,
        "Lenovo",
    )
