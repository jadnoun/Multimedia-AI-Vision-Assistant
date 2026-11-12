
import asyncio

from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from threading import Lock
from typing import Literal
from uuid import uuid4

import cv2
import easyocr
import numpy as np
import psycopg

from fastapi import (
    FastAPI,
    File,
    Form,
    HTTPException,
    UploadFile,
)
from pydantic import BaseModel
from ultralytics import YOLO

# PostgreSQL session management
from backend.app.postgres_database import (
    save_session,
    get_session,
    delete_session_record,
    count_sessions,
)

# PostgreSQL AI processing
from backend.app.postgres_frame_processor import process_frame

# PostgreSQL 30-minute frame cleanup
from backend.app.postgres_frame_storage import (
    cleanup_expired_frames,
)

# Temporary support for cleaning old SQLite frames
from backend.app.frame_storage import (
    cleanup_expired_frames as cleanup_legacy_sqlite_frames,
)


# Maximum JPEG upload size: 10 MB
MAX_IMAGE_BYTES = 10 * 1024 * 1024

# Maximum decoded image size: 20 megapixels
MAX_IMAGE_PIXELS = 20_000_000

# Protect shared AI models from concurrent access
processing_lock = Lock()


# Automatically delete expired frames every 60 seconds
async def periodic_frame_cleanup():
    while True:

        # Clean PostgreSQL frames and old SQLite frames
        cleanup_jobs = (
            ("PostgreSQL", cleanup_expired_frames),
            ("Legacy SQLite", cleanup_legacy_sqlite_frames),
        )

        for database_name, cleanup_function in cleanup_jobs:
            try:
                # Run database/file cleanup outside the event loop
                deleted_count = await asyncio.to_thread(
                    cleanup_function
                )

                if deleted_count > 0:
                    print(
                        f"{database_name} cleanup: "
                        f"{deleted_count} expired frame(s) deleted."
                    )

            except Exception as error:
                print(
                    f"{database_name} cleanup error: {error}"
                )

        # Check again after 60 seconds
        await asyncio.sleep(60)


# Manage FastAPI startup and shutdown
@asynccontextmanager
async def lifespan(app: FastAPI):

    # Start automatic frame cleanup
    cleanup_task = asyncio.create_task(
        periodic_frame_cleanup()
    )

    try:
        yield

    finally:
        # Stop cleanup when FastAPI shuts down
        cleanup_task.cancel()

        with suppress(asyncio.CancelledError):
            await cleanup_task


# Create FastAPI application
app = FastAPI(
    title="Multimedia AI Vision Assistant Backend",
    version="1.0.0",
    lifespan=lifespan,
)


# Health check endpoint
@app.get("/api/v1/health")
def health_check():
    return {
        "status": "ok",
        "service": "Multimedia AI Vision Assistant Backend",
    }


# Define the session JSON structure
class CreateSessionRequest(BaseModel):
    language: Literal["en", "fr", "ar"]
    device_name: str | None = None


# Create a new PostgreSQL session
@app.post("/api/v1/sessions", status_code=201)
def create_session(request: CreateSessionRequest):

    # Generate a unique session ID
    session_id = "session_" + uuid4().hex

    # PostgreSQL supports timezone-aware datetime objects
    created_at = datetime.now(timezone.utc)

    # Save session in PostgreSQL
    save_session(
        session_id=session_id,
        device_name=request.device_name,
        language=request.language,
        created_at=created_at,
    )

    # Return a consistent ISO 8601 UTC timestamp
    created_at_text = created_at.isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")

    return {
        "session_id": session_id,
        "language": request.language,
        "created_at": created_at_text,
    }


# Upload and process an Android camera frame
@app.post("/api/v1/frames", status_code=201)
def upload_frame(
    session_id: str = Form(...),
    image: UploadFile = File(...),
):

    # Step 1: Verify that the session exists in PostgreSQL
    if get_session(session_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Session not found",
        )

    # Step 2: Accept JPEG uploads only
    if image.content_type not in (
        "image/jpeg",
        "image/jpg",
    ):
        raise HTTPException(
            status_code=415,
            detail="Only JPEG images are supported",
        )

    # Step 3: Read the image with a 10 MB limit
    image_bytes = image.file.read(MAX_IMAGE_BYTES + 1)

    if not image_bytes:
        raise HTTPException(
            status_code=400,
            detail="Uploaded image is empty",
        )

    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Image exceeds the 10 MB limit",
        )

    # Check the JPEG file signature
    if not image_bytes.startswith(b"\xff\xd8\xff"):
        raise HTTPException(
            status_code=415,
            detail="Uploaded file is not a valid JPEG",
        )

    # Step 4: Decode the uploaded JPEG using OpenCV
    image_array = np.frombuffer(
        image_bytes,
        dtype=np.uint8,
    )

    try:
        frame = cv2.imdecode(
            image_array,
            cv2.IMREAD_COLOR,
        )
    except cv2.error:
        frame = None

    if frame is None or frame.size == 0:
        raise HTTPException(
            status_code=400,
            detail="Could not decode JPEG image",
        )

    # Check image resolution
    height, width = frame.shape[:2]

    if height * width > MAX_IMAGE_PIXELS:
        raise HTTPException(
            status_code=413,
            detail="Image resolution is too large",
        )

    # Step 5: Load AI models only once and reuse them
    # This endpoint is synchronous, so FastAPI runs it
    # in its thread pool.
    with processing_lock:

        if not hasattr(app.state, "ai_models"):

            print("Loading YOLO11s and EasyOCR...")

            # Load YOLO11s
            yolo_model = YOLO("yolo11s.pt")

            # Load EasyOCR
            ocr_reader = easyocr.Reader(
                ["en", "fr"],
                gpu=False,
            )

            # Save models for future requests
            app.state.ai_models = (
                yolo_model,
                ocr_reader,
            )

            print("AI models loaded successfully.")

        # Retrieve already loaded models
        yolo_model, ocr_reader = app.state.ai_models

        # Step 6: Process image and save to PostgreSQL
        result = process_frame(
            frame=frame,
            session_id=session_id,
            yolo_model=yolo_model,
            ocr_reader=ocr_reader,
        )

    # Step 7: Return processing results to Android
    return {
        "frame_id": result["frame_id"],
        "session_id": session_id,
        "objects": result["objects"],
        "ocr_text": result["ocr_text"],
    }


# Delete a session from PostgreSQL
@app.delete("/api/v1/sessions/{session_id}")
def delete_session(session_id: str):

    deleted = delete_session_record(session_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Session not found",
        )

    return {
        "message": "Session deleted successfully",
        "session_id": session_id,
    }


# PostgreSQL backend status
@app.get("/api/v1/status")
def get_status():

    try:
        # Count sessions stored in PostgreSQL
        active_sessions = count_sessions()
        database_status = "connected"

    except psycopg.Error:
        active_sessions = None
        database_status = "disconnected"

    return {
        "backend": "running",
        "database": database_status,
        "retention_minutes": 30,
        "active_sessions": active_sessions,
    }
