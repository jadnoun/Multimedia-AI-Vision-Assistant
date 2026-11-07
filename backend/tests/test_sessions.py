import pytest
from fastapi.testclient import TestClient

from backend.app import database
from backend.app.main import app


client = TestClient(app)


# Each test uses its own temporary SQLite database
@pytest.fixture(autouse=True)
def temporary_database(tmp_path, monkeypatch):
    test_db = tmp_path / "test_sessions.sqlite3"

    monkeypatch.setattr(database, "DB_PATH", test_db)
    database.initialize_database()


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

    # Verify the session was actually saved in SQLite
    saved_session = database.get_session(data["session_id"])

    assert saved_session is not None
    assert saved_session["device_name"] == "Test Android Phone"
    assert saved_session["language"] == "en"
    assert saved_session["created_at"] == data["created_at"]


def test_invalid_language():
    response = client.post(
        "/api/v1/sessions",
        json={
            "device_name": "Test Android Phone",
            "language": "xx"
        }
    )

    assert response.status_code == 422





def test_delete_existing_session():
    # First, create a session
    create_response = client.post(
        "/api/v1/sessions",
        json={
            "device_name": "Test Android Phone",
            "language": "en"
        }
    )

    assert create_response.status_code == 201

    session_id = create_response.json()["session_id"]

    # Verify the session exists in SQLite
    assert database.get_session(session_id) is not None

    # Delete the session using our API
    delete_response = client.delete(
        f"/api/v1/sessions/{session_id}"
    )

    assert delete_response.status_code == 200

    assert delete_response.json() == {
        "message": "Session deleted successfully",
        "session_id": session_id
    }

    # Verify it was actually removed from SQLite
    assert database.get_session(session_id) is None


def test_delete_nonexistent_session():
    response = client.delete(
        "/api/v1/sessions/session_does_not_exist"
    )

    assert response.status_code == 404

    assert response.json() == {
        "detail": "Session not found"
    }

def test_status_counts_sessions():

    # At first, the temporary database is empty
    response = client.get("/api/v1/status")

    assert response.status_code == 200

    assert response.json() == {
        "backend": "running",
        "database": "connected",
        "retention_minutes": 30,
        "active_sessions": 0
    }

    # Create a session
    create_response = client.post(
        "/api/v1/sessions",
        json={
            "device_name": "Test Phone",
            "language": "en"
        }
    )

    assert create_response.status_code == 201

    session_id = create_response.json()["session_id"]

    # Check the count increased
    response = client.get("/api/v1/status")
    assert response.json()["active_sessions"] == 1

    # Delete the session
    delete_response = client.delete(
        f"/api/v1/sessions/{session_id}"
    )

    assert delete_response.status_code == 200

    # Check the count decreased
    response = client.get("/api/v1/status")
    assert response.json()["active_sessions"] == 0