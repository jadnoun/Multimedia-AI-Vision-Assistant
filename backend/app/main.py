
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

import sqlite3

from backend.app.database import (
    initialize_database,
    save_session,
    delete_session_record,
    count_sessions
)



# Create the FastAPI application
app = FastAPI(
    title="Multimedia AI Vision Assistant Backend",
    version="1.0.0"
)


# Initialize the SQLite database
initialize_database()


# Health check endpoint
@app.get("/api/v1/health")
def health_check():
    return {
        "status": "ok",
        "service": "Multimedia AI Vision Assistant Backend"
    }


# Define the JSON Android sends
class CreateSessionRequest(BaseModel):
    language: Literal["en", "fr", "ar"]
    device_name: str | None = None


# Create and save a new session
@app.post("/api/v1/sessions", status_code=201)
def create_session(request: CreateSessionRequest):

    session_id = "session_" + uuid4().hex

    created_at = datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")

    # Save the session in SQLite
    save_session(
        session_id=session_id,
        device_name=request.device_name,
        language=request.language,
        created_at=created_at
    )

    return {
        "session_id": session_id,
        "language": request.language,
        "created_at": created_at
    }


@app.delete("/api/v1/sessions/{session_id}")
def delete_session(session_id: str):

    deleted = delete_session_record(session_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )

    return {
        "message": "Session deleted successfully",
        "session_id": session_id
    }


@app.get("/api/v1/status")
def get_status():

    try:
        active_sessions = count_sessions()
        database_status = "connected"

    except sqlite3.Error:
        active_sessions = None
        database_status = "disconnected"

    return {
        "backend": "running",
        "database": database_status,
        "retention_minutes": 30,
        "active_sessions": active_sessions
    }