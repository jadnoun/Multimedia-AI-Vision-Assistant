from fastapi import FastAPI

from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel


# Create the FastAPI application
app = FastAPI(
    title="Multimedia AI Vision Assistant Backend",
    version="1.0.0"
)


# Define our first endpoint
@app.get("/api/v1/health")
def health_check():
    return {
        "status": "ok",
        "service": "Multimedia AI Vision Assistant Backend"
    }

# Describes the JSON data Android must send
class CreateSessionRequest(BaseModel):
    language: Literal["en", "fr", "ar"]
    device_name: str | None = None


# Create a new session
@app.post("/api/v1/sessions", status_code=201)
def create_session(request: CreateSessionRequest):

    # Generate a unique session identifier
    session_id = "session_" + uuid4().hex

    # Generate the current UTC timestamp
    created_at = datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")

    return {
        "session_id": session_id,
        "language": request.language,
        "created_at": created_at
    }