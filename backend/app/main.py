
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
    Query,
    UploadFile,
)
from pydantic import BaseModel
from ultralytics import YOLO

# PostgreSQL session and frame management
from backend.app.postgres_database import (
    save_session,
    get_session,
    delete_session_record,
    count_sessions,
    get_frames_by_time,
)

# PostgreSQL AI processing
from backend.app.postgres_frame_processor import process_frame

# PostgreSQL 30-minute frame cleanup
from backend.app.postgres_frame_storage import (
    cleanup_expired_frames,
)


# Maximum JPEG upload size: 10 MB
MAX_IMAGE_BYTES = 10 * 1024 * 1024

# Maximum decoded image size: 20 megapixels
MAX_IMAGE_PIXELS = 20_000_000

# Protect shared AI models from concurrent access
processing_lock = Lock()


# Convert timestamps to consistent UTC strings
def format_utc_timestamp(value):
    return (
        value.astimezone(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


# Automatically delete expired PostgreSQL frames every 60 seconds
async def periodic_frame_cleanup():
    while True:
        try:
            deleted_count = await asyncio.to_thread(
                cleanup_expired_frames
            )

            if deleted_count > 0:
                print(
                    f"PostgreSQL cleanup: "
                    f"{deleted_count} expired frame(s) deleted."
                )

        except Exception as error:
            print(
                f"PostgreSQL cleanup error: {error}"
            )

        await asyncio.sleep(60)


# Manage FastAPI startup and shutdown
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
    session_id = "session_" + uuid4().hex

    created_at = datetime.now(timezone.utc)

    save_session(
        session_id=session_id,
        device_name=request.device_name,
        language=request.language,
        created_at=created_at,
    )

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
    # Step 1: Verify the session exists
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

    # Step 3: Read image with 10 MB limit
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

    if not image_bytes.startswith(b"\xff\xd8\xff"):
        raise HTTPException(
            status_code=415,
            detail="Uploaded file is not a valid JPEG",
        )

    # Step 4: Decode JPEG using OpenCV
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

    # Step 5: Load and reuse AI models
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

        # Step 6: Process and save frame
        result = process_frame(
            frame=frame,
            session_id=session_id,
            yolo_model=yolo_model,
            ocr_reader=ocr_reader,
        )

    return {
        "frame_id": result["frame_id"],
        "session_id": session_id,
        "objects": result["objects"],
        "ocr_text": result["ocr_text"],
    }


# ============================================================
# NEW ENDPOINT: Retrieve frames by session and time
# ============================================================

@app.get("/api/v1/frames")
def retrieve_frames(
    session_id: str = Query(...),
    start_time: datetime | None = Query(default=None),
    end_time: datetime | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=100),
):
    """
    Retrieve frames stored within the 30-minute retention window.

    Optional timestamps must include timezone information,
    such as 2026-11-15T18:00:00Z.
    """

    # Verify that the session exists
    if get_session(session_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Session not found",
        )

    # Require timezone-aware input timestamps
    if start_time is not None:
        if start_time.tzinfo is None or start_time.utcoffset() is None:
            raise HTTPException(
                status_code=422,
                detail="start_time must include a timezone",
            )

    if end_time is not None:
        if end_time.tzinfo is None or end_time.utcoffset() is None:
            raise HTTPException(
                status_code=422,
                detail="end_time must include a timezone",
            )

    # Validate the requested time range
    if (
        start_time is not None
        and end_time is not None
        and start_time > end_time
    ):
        raise HTTPException(
            status_code=422,
            detail="start_time cannot be after end_time",
        )

    # Retrieve matching frames from PostgreSQL
    frames = get_frames_by_time(
        session_id=session_id,
        start_time=start_time,
        end_time=end_time,
        limit=limit,
    )

    # Prepare JSON-safe response
    items = []

    for frame in frames:
        items.append(
            {
                "frame_id": frame["frame_id"],
                "timestamp": format_utc_timestamp(
                    frame["captured_at"]
                ),
                "ocr_text": frame["ocr_text"] or "",
                "objects": frame["objects_json"] or [],
            }
        )

    return {
        "session_id": session_id,
        "retention_minutes": 30,
        "items": items,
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



# Retrieve a saved JPEG frame
@app.get("/api/v1/frames/{frame_id}/image")
def get_frame_image(
    frame_id: int,
    session_id: str = Query(...),
):
    """
    Return a saved JPEG only if:
    - The frame belongs to the requested session.
    - The frame has not expired.
    - The JPEG exists in our frames directory.
    """
    import re

    from fastapi.responses import FileResponse

    from backend.app.postgres_database import get_frame_by_id
    from backend.app.postgres_frame_storage import FRAMES_DIR

    # Step 1: Find the frame in PostgreSQL
    frame = get_frame_by_id(
        frame_id=frame_id,
        session_id=session_id,
    )

    if frame is None:
        raise HTTPException(
            status_code=404,
            detail="Frame not found or expired",
        )

    # Step 2: Validate the stored image path
    # Our storage system generates frame_<32 hex digits>.jpg
    relative_path = frame["image_path"]

    if not isinstance(relative_path, str):
        raise HTTPException(
            status_code=404,
            detail="Frame image not found",
        )

    match = re.fullmatch(
        r"frames/(frame_[0-9a-f]{32}\.jpg)",
        relative_path,
    )

    if match is None:
        raise HTTPException(
            status_code=404,
            detail="Frame image not found",
        )

    # Step 3: Resolve the JPEG inside our frames folder
    frames_directory = FRAMES_DIR.resolve()
    image_path = (frames_directory / match.group(1)).resolve()

    if not image_path.is_relative_to(frames_directory):
        raise HTTPException(
            status_code=404,
            detail="Frame image not found",
        )

    if not image_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Frame image not found",
        )

    # Step 4: Return the real JPEG image
    return FileResponse(
        path=image_path,
        media_type="image/jpeg",
        filename=image_path.name,
        content_disposition_type="inline",
    )


# ============================================================
# Semantic frame search using CLIP + PostgreSQL pgvector
# ============================================================

class SearchFramesRequest(BaseModel):
    session_id: str
    query: str
    limit: int = 5


@app.post("/api/v1/frames/search")
def search_frames(request: SearchFramesRequest):
    """
    Search recent frames using a natural-language description.

    CLIP converts the text into a 512-dimensional embedding.
    PostgreSQL pgvector returns the most similar frames.
    """

    from backend.app.clip_embeddings import embed_text
    from backend.app.postgres_database import (
        search_frames_by_embedding,
    )

    # Validate the search description.
    query_text = request.query.strip()

    if not query_text or len(query_text) > 500:
        raise HTTPException(
            status_code=422,
            detail="query must contain 1 to 500 characters",
        )

    if not 1 <= request.limit <= 20:
        raise HTTPException(
            status_code=422,
            detail="limit must be between 1 and 20",
        )

    # Verify the session exists.
    if get_session(request.session_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Session not found",
        )

    # Generate a CLIP text embedding.
    # Reuse the existing lock to protect shared AI models.
    with processing_lock:
        query_embedding = embed_text(query_text)

    # Search PostgreSQL for matching, unexpired frames.
    frames = search_frames_by_embedding(
        session_id=request.session_id,
        embedding=query_embedding,
        limit=request.limit,
    )

    items = []

    for frame in frames:
        distance = float(frame["cosine_distance"])

        items.append(
            {
                "frame_id": frame["frame_id"],
                "timestamp": format_utc_timestamp(
                    frame["captured_at"]
                ),
                "cosine_distance": round(distance, 4),
                "cosine_similarity": round(1.0 - distance, 4),
                "objects": frame["objects_json"] or [],
                "ocr_text": frame["ocr_text"] or "",
            }
        )

    return {
        "session_id": request.session_id,
        "query": query_text,
        "retention_minutes": 30,
        "items": items,
    }
