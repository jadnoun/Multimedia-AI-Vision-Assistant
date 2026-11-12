
from pathlib import Path
from unittest.mock import Mock

import numpy as np

from backend.app import postgres_frame_processor


def test_process_frame(monkeypatch, tmp_path):
    # Create a dummy image
    frame = np.zeros(
        (100, 100, 3),
        dtype=np.uint8,
    )

    session_id = "session_test_123"

    # Fake AI models
    yolo_model = object()
    ocr_reader = object()

    objects = [
        {
            "name": "laptop",
            "confidence": 0.95,
        }
    ]

    ocr_text = "Lenovo"

    # Mock session validation
    mock_session = Mock(
        return_value={"session_id": session_id}
    )

    # Mock YOLO and OCR
    mock_detector = Mock(return_value=objects)
    mock_ocr = Mock(return_value=ocr_text)

    # Mock JPEG storage
    saved_image = tmp_path / "frame_123.jpg"

    def fake_save_frame(
        source_image,
        saved_session_id,
        *,
        include_path=False,
    ):
        assert Path(source_image).is_file()
        assert saved_session_id == session_id
        assert include_path is True

        # Simulate a saved JPEG
        saved_image.write_bytes(
            Path(source_image).read_bytes()
        )

        return 123, saved_image

    mock_save = Mock(side_effect=fake_save_frame)

    # Mock the combined database update
    mock_update_analysis = Mock()

    monkeypatch.setattr(
        postgres_frame_processor.database,
        "get_session",
        mock_session,
    )

    monkeypatch.setattr(
        postgres_frame_processor,
        "detect_objects",
        mock_detector,
    )

    monkeypatch.setattr(
        postgres_frame_processor,
        "extract_text",
        mock_ocr,
    )

    monkeypatch.setattr(
        postgres_frame_processor,
        "save_frame_from_file",
        mock_save,
    )

    monkeypatch.setattr(
        postgres_frame_processor.database,
        "update_frame_analysis",
        mock_update_analysis,
    )

    # Run the processor
    result = postgres_frame_processor.process_frame(
        frame=frame,
        session_id=session_id,
        yolo_model=yolo_model,
        ocr_reader=ocr_reader,
    )

    # Verify results
    assert result["frame_id"] == 123
    assert result["objects"] == objects
    assert result["ocr_text"] == "Lenovo"

    # Verify saved JPEG
    assert saved_image.is_file()

    # Verify session validation
    mock_session.assert_called_once_with(session_id)

    # Verify YOLO and OCR
    mock_detector.assert_called_once_with(
        frame,
        yolo_model,
    )

    mock_ocr.assert_called_once_with(
        frame,
        ocr_reader,
    )

    # Verify storage
    mock_save.assert_called_once()

    # Verify combined PostgreSQL update
    mock_update_analysis.assert_called_once_with(
        123,
        objects,
        "Lenovo",
    )
