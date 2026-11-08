
import asyncio
import sqlite3

from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from threading import Lock
from typing import Literal
from uuid import uuid4

import cv2
import easyocr
import numpy as np

from fastapi import (
    FastAPI,
    File,
    Form,
    HTTPException,
    UploadFile,
)
from pydantic import BaseModel
from ultralytics import YOLO

from backend.app.database import (
    initialize_database,
    save_session,
    get_session,
    delete_session_record,
    count_sessions,
)
from backend.app.frame_processor import process_frame
from backend.app.frame_storage import cleanup_expired_frames


# Maximum JPEG upload size: 10 MB
MAX_IMAGE_BYTES = 10 * 1024 * 1024

# Maximum decoded image size: 20 megapixels
MAX_IMAGE_PIXELS = 20_000_000

# Protect shared AI models from concurrent access
processing_lock = Lock()


async def periodic_frame_cleanup():
    while True:
        try:
            deleted_count = cleanup_expired_frames()

            if deleted_count > 0:
                print(
                    f"Automatic cleanup: "
                    f"{deleted_count} expired frame(s) deleted."
                )

        except Exception as error:
            print(f"Frame cleanup error: {error}")

        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    cleanup_task = asyncio.create_task(
        periodic_frame_cleanup()
    )

    try:
        yield

    finally:
        cleanup_task.cancel()

        with suppress(asyncio.CancelledError):
            await cleanup_task


# Create FastAPI application
app = FastAPI(
    title="Multimedia AI Vision Assistant Backend",
    version="1.0.0",
    lifespan=lifespan,
)


# Initialize SQLite
initialize_database()


# Health check
@app.get("/api/v1/health")
def health_check():
    return {
        "status": "ok",
        "service": "Multimedia AI Vision Assistant Backend",
    }


# Session request structure
class CreateSessionRequest(BaseModel):
    language: Literal["en", "fr", "ar"]
    device_name: str | None = None


# Create a new session
@app.post("/api/v1/sessions", status_code=201)
def create_session(request: CreateSessionRequest):
    session_id = "session_" + uuid4().hex

    created_at = datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")

    save_session(
        session_id=session_id,
        device_name=request.device_name,
        language=request.language,
        created_at=created_at,
    )

    return {
        "session_id": session_id,
        "language": request.language,
        "created_at": created_at,
    }


# Upload and process an Android camera frame
@app.post("/api/v1/frames", status_code=201)
def upload_frame(
    session_id: str = Form(...),
    image: UploadFile = File(...),
):
    # Step 1: Verify the session exists
    if get_session(session_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Session not found",
        )

    # Step 2: Accept only JPEG uploads
    if image.content_type not in (
        "image/jpeg",
        "image/jpg",
    ):
        raise HTTPException(
            status_code=415,
            detail="Only JPEG images are supported",
        )

    # Step 3: Read only up to the allowed size + 1 byte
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

    # Confirm that the actual data starts like a JPEG
    if not image_bytes.startswith(b"\xff\xd8\xff"):
        raise HTTPException(
            status_code=415,
            detail="Uploaded file is not a valid JPEG",
        )

    # Step 4: Decode the JPEG using OpenCV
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

    height, width = frame.shape[:2]

    if height * width > MAX_IMAGE_PIXELS:
        raise HTTPException(
            status_code=413,
            detail="Image resolution is too large",
        )

    # Step 5: Load AI models once and reuse them
    # Synchronous endpoint runs in FastAPI's thread pool.
    # The lock prevents simultaneous access to shared models.
    with processing_lock:
        if not hasattr(app.state, "ai_models"):
            print("Loading YOLO11s and EasyOCR...")

            yolo_model = YOLO("yolo11s.pt")
            ocr_reader = easyocr.Reader(
                ["en", "fr"],
                gpu=False,
            )

            app.state.ai_models = (
                yolo_model,
                ocr_reader,
            )

            print("AI models loaded successfully.")

        yolo_model, ocr_reader = app.state.ai_models

        # Step 6: Process and save the image
        result = process_frame(
            frame=frame,
            session_id=session_id,
            yolo_model=yolo_model,
            ocr_reader=ocr_reader,
        )

    # Step 7: Return the processing results
    return {
        "frame_id": result["frame_id"],
        "session_id": session_id,
        "objects": result["objects"],
        "ocr_text": result["ocr_text"],
    }


# Delete a session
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


# Backend status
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
        "active_sessions": active_sessions,
    }
