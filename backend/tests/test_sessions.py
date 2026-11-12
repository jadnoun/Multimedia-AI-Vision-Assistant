
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app import postgres_database as pg


@pytest.fixture
def test_setup():
    """
    Use the isolated PostgreSQL test database.
    Remove sessions created by each test afterward.
    """

    # Extra safety check
    with pg.get_postgres_connection() as connection:
        database_name = connection.execute(
            "SELECT current_database() AS name"
        ).fetchone()["name"]

    if database_name != "vision_assistant_test":
        raise RuntimeError(
            "Refusing to run against the main database"
        )

    client = TestClient(main.app)
    created_sessions = []

    try:
        yield client, created_sessions

    finally:
        for session_id in created_sessions:
            pg.delete_session_record(session_id)

        client.close()


def create_test_session(client, created_sessions):
    """Create a session and track it for cleanup."""

    response = client.post(
        "/api/v1/sessions",
        json={
            "language": "en",
            "device_name": "PostgreSQL Test Device",
        },
    )

    assert response.status_code == 201

    session_id = response.json()["session_id"]
    created_sessions.append(session_id)

    return response, session_id


def test_create_session(test_setup):
    client, created_sessions = test_setup

    response, session_id = create_test_session(
        client,
        created_sessions,
    )

    data = response.json()

    assert data["session_id"] == session_id
    assert data["language"] == "en"
    assert "created_at" in data

    # Verify session is actually in PostgreSQL
    stored_session = pg.get_session(session_id)

    assert stored_session is not None
    assert stored_session["language"] == "en"
    assert (
        stored_session["device_name"]
        == "PostgreSQL Test Device"
    )


def test_invalid_language(test_setup):
    client, _ = test_setup

    response = client.post(
        "/api/v1/sessions",
        json={
            "language": "es",
            "device_name": "Invalid Language Test",
        },
    )

    assert response.status_code == 422


def test_delete_existing_session(test_setup):
    client, created_sessions = test_setup

    _, session_id = create_test_session(
        client,
        created_sessions,
    )

    response = client.delete(
        f"/api/v1/sessions/{session_id}"
    )

    assert response.status_code == 200
    assert response.json()["session_id"] == session_id

    # Check PostgreSQL to confirm deletion
    assert pg.get_session(session_id) is None


def test_delete_nonexistent_session(test_setup):
    client, _ = test_setup

    missing_session = f"session_{uuid4().hex}"

    response = client.delete(
        f"/api/v1/sessions/{missing_session}"
    )

    assert response.status_code == 404


def test_status_counts_sessions(test_setup):
    client, created_sessions = test_setup

    # Count existing records before this test
    before_count = pg.count_sessions()

    create_test_session(
        client,
        created_sessions,
    )

    response = client.get("/api/v1/status")

    assert response.status_code == 200

    data = response.json()

    assert data["backend"] == "running"
    assert data["database"] == "connected"
    assert data["retention_minutes"] == 30
    assert data["active_sessions"] == before_count + 1
