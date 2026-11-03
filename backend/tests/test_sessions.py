from fastapi.testclient import TestClient
from backend.app.main import app

client = TestClient(app)


def test_create_session():
    response = client.post(
        "/api/v1/sessions",
        json={
            "device_name": "Test Android Phone",
            "language": "en"
        }
    )

    assert response.status_code == 201

    data = response.json()

    assert data["language"] == "en"
    assert data["session_id"].startswith("session_")
    assert "created_at" in data


def test_invalid_language():
    response = client.post(
        "/api/v1/sessions",
        json={
            "device_name": "Test Android Phone",
            "language": "xx"
        }
    )

    assert response.status_code == 422