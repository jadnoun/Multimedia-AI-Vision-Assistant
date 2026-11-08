
import cv2
import numpy as np
import pytest

from fastapi.testclient import TestClient
from unittest.mock import Mock

from backend.app import database, main


@pytest.fixture
def test_setup(tmp_path, monkeypatch):
    # Use a separate temporary database for testing
    monkeypatch.setattr(
        database,
        "DB_PATH",
        tmp_path / "test_vision.sqlite3"
    )

    database.initialize_database()

    # Pretend the AI models are already loaded
    monkeypatch.setattr(
        main.app.state,
        "ai_models",
        (object(), object()),
        raising=False
    )

    # Mock processing to avoid loading real AI models
    mock_processor = Mock(return_value={
        "frame_id": 123,
        "objects": [
            {"name": "laptop", "confidence": 0.95}
        ],
        "ocr_text": "Lenovo"
    })

    monkeypatch.setattr(
        main,
        "process_frame",
        mock_processor
    )

    client = TestClient(main.app)

    # Create a valid session
    response = client.post(
        "/api/v1/sessions",
        json={
            "language": "en",
            "device_name": "Automated Test"
        }
    )

    assert response.status_code == 201

    session_id = response.json()["session_id"]

    return client, session_id, mock_processor


def make_test_jpeg():
    # Generate a small valid JPEG in memory
    frame = np.zeros((100, 100, 3), dtype=np.uint8)

    success, encoded = cv2.imencode(".jpg", frame)

    assert success

    return encoded.tobytes()


def test_valid_frame_upload(test_setup):
    client, session_id, mock_processor = test_setup

    response = client.post(
        "/api/v1/frames",
        data={"session_id": session_id},
        files={
            "image": (
                "test.jpg",
                make_test_jpeg(),
                "image/jpeg"
            )
        }
    )

    assert response.status_code == 201

    data = response.json()

    assert data["frame_id"] == 123
    assert data["session_id"] == session_id
    assert data["objects"][0]["name"] == "laptop"
    assert data["ocr_text"] == "Lenovo"

    mock_processor.assert_called_once()


def test_invalid_session(test_setup):
    client, _, mock_processor = test_setup

    response = client.post(
        "/api/v1/frames",
        data={"session_id": "invalid_session"},
        files={
            "image": (
                "test.jpg",
                make_test_jpeg(),
                "image/jpeg"
            )
        }
    )

    assert response.status_code == 404
    mock_processor.assert_not_called()


def test_non_jpeg_upload(test_setup):
    client, session_id, mock_processor = test_setup

    response = client.post(
        "/api/v1/frames",
        data={"session_id": session_id},
        files={
            "image": (
                "test.txt",
                b"hello world",
                "text/plain"
            )
        }
    )

    assert response.status_code == 415
    mock_processor.assert_not_called()


def test_empty_image(test_setup):
    client, session_id, mock_processor = test_setup

    response = client.post(
        "/api/v1/frames",
        data={"session_id": session_id},
        files={
            "image": (
                "empty.jpg",
                b"",
                "image/jpeg"
            )
        }
    )

    assert response.status_code == 400
    mock_processor.assert_not_called()


def test_corrupted_jpeg(test_setup):
    client, session_id, mock_processor = test_setup

    response = client.post(
        "/api/v1/frames",
        data={"session_id": session_id},
        files={
            "image": (
                "broken.jpg",
                b"\xff\xd8\xffNOT_A_REAL_IMAGE",
                "image/jpeg"
            )
        }
    )

    assert response.status_code == 400
    mock_processor.assert_not_called()


def test_oversized_image(test_setup):
    client, session_id, mock_processor = test_setup

    oversized_data = (
        b"\xff\xd8\xff"
        + b"A" * (main.MAX_IMAGE_BYTES + 1)
    )

    response = client.post(
        "/api/v1/frames",
        data={"session_id": session_id},
        files={
            "image": (
                "large.jpg",
                oversized_data,
                "image/jpeg"
            )
        }
    )

    assert response.status_code == 413
    mock_processor.assert_not_called()
