from fastapi.testclient import TestClient
from backend.app.main import app

# Simulates a client communicating with FastAPI
client = TestClient(app)


def test_health_check():
    # Send a GET request
    response = client.get("/api/v1/health")

    # Verify successful HTTP response
    assert response.status_code == 200

    # Verify the returned JSON
    assert response.json() == {
        "status": "ok",
        "service": "Multimedia AI Vision Assistant Backend"
    }