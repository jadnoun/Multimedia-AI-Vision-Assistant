"""Verify the shared frame entry point without running real AI inference."""

from unittest.mock import Mock

import numpy as np

from backend.app import main


def test_incoming_frame_reuses_loaded_models(monkeypatch):
    frame = np.zeros((10, 10, 3), dtype=np.uint8)
    yolo = object()
    ocr = object()
    monkeypatch.setattr(
        main.app.state, "ai_models", (yolo, ocr), raising=False
    )
    fake_processor = Mock(return_value={
        "frame_id": 123, "objects": [], "ocr_text": ""
    })
    monkeypatch.setattr(main, "process_frame", fake_processor)

    result = main.process_incoming_frame(frame, "session_example")

    assert result["frame_id"] == 123
    fake_processor.assert_called_once()
    kwargs = fake_processor.call_args.kwargs
    assert kwargs["frame"] is frame
    assert kwargs["session_id"] == "session_example"
    assert kwargs["yolo_model"] is yolo
    assert kwargs["ocr_reader"] is ocr


def test_incoming_frame_loads_models_only_once(monkeypatch):
    frame = np.zeros((10, 10, 3), dtype=np.uint8)
    monkeypatch.delattr(main.app.state, "ai_models", raising=False)
    yolo = object()
    ocr = object()
    make_yolo = Mock(return_value=yolo)
    make_ocr = Mock(return_value=ocr)
    fake_processor = Mock(return_value={
        "frame_id": 1, "objects": [], "ocr_text": ""
    })
    monkeypatch.setattr(main, "YOLO", make_yolo)
    monkeypatch.setattr(main.easyocr, "Reader", make_ocr)
    monkeypatch.setattr(main, "process_frame", fake_processor)

    main.process_incoming_frame(frame, "session_example")
    main.process_incoming_frame(frame, "session_example")

    make_yolo.assert_called_once_with("yolo11s.pt")
    make_ocr.assert_called_once_with(["en", "fr"], gpu=False)
    assert fake_processor.call_count == 2
