
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


# Find the project's root folder
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Load local PostgreSQL credentials
load_dotenv(PROJECT_ROOT / ".env.local")


def get_postgres_connection():
    """
    Create a connection to our PostgreSQL database.
    """

    required_settings = [
        "POSTGRES_HOST",
        "POSTGRES_PORT",
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
    ]

    missing = [
        name
        for name in required_settings
        if not os.getenv(name)
    ]

    if missing:
        raise RuntimeError(
            "Missing PostgreSQL settings: "
            + ", ".join(missing)
        )

    connection = psycopg.connect(
        host=os.getenv("POSTGRES_HOST"),
        port=int(os.getenv("POSTGRES_PORT")),
        dbname=os.getenv("POSTGRES_DB"),
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
        row_factory=dict_row,
        connect_timeout=5,
    )

    return connection


def save_session(session_id, device_name, language, created_at):
    """Save a session in PostgreSQL."""

    with get_postgres_connection() as connection:
        connection.execute(
            """
            INSERT INTO sessions (
                session_id,
                device_name,
                language,
                created_at
            )
            VALUES (%s, %s, %s, %s)
            """,
            (session_id, device_name, language, created_at),
        )


def get_session(session_id):
    """Find a session by its ID."""

    with get_postgres_connection() as connection:
        cursor = connection.execute(
            """
            SELECT session_id, device_name, language, created_at
            FROM sessions
            WHERE session_id = %s
            """,
            (session_id,),
        )

        return cursor.fetchone()


def delete_session_record(session_id):
    """Delete a session from PostgreSQL."""

    with get_postgres_connection() as connection:
        cursor = connection.execute(
            "DELETE FROM sessions WHERE session_id = %s",
            (session_id,),
        )

        return cursor.rowcount > 0


def count_sessions():
    """Count all stored sessions."""

    with get_postgres_connection() as connection:
        cursor = connection.execute(
            "SELECT COUNT(*) AS total FROM sessions"
        )

        return cursor.fetchone()["total"]


def insert_frame(session_id, image_path, captured_at, saved_at):
    """Save frame metadata and return its new ID."""

    with get_postgres_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO frames (
                session_id,
                image_path,
                captured_at,
                saved_at
            )
            VALUES (%s, %s, %s, %s)
            RETURNING frame_id
            """,
            (session_id, image_path, captured_at, saved_at),
        )

        return cursor.fetchone()["frame_id"]


def update_frame_objects(frame_id, objects):
    """Save YOLO detections in PostgreSQL JSONB format."""

    with get_postgres_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE frames
            SET objects_json = %s
            WHERE frame_id = %s
            """,
            (Jsonb(objects), frame_id),
        )

        if cursor.rowcount == 0:
            raise ValueError(f"Frame {frame_id} not found")


def update_frame_ocr_text(frame_id, text):
    """Save recognized OCR text for a frame."""

    with get_postgres_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE frames
            SET ocr_text = %s
            WHERE frame_id = %s
            """,
            (text, frame_id),
        )

        if cursor.rowcount == 0:
            raise ValueError(f"Frame {frame_id} not found")


def update_frame_analysis(frame_id, objects, ocr_text):
    """
    Save YOLO objects and OCR text together
    in one PostgreSQL transaction.
    """

    with get_postgres_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE frames
            SET
                objects_json = %s,
                ocr_text = %s
            WHERE frame_id = %s
            """,
            (Jsonb(objects), ocr_text, frame_id),
        )

        if cursor.rowcount == 0:
            raise ValueError(f"Frame {frame_id} not found")


def get_expired_frames(cutoff_timestamp):
    """Find frames older than the retention cutoff."""

    with get_postgres_connection() as connection:
        cursor = connection.execute(
            """
            SELECT frame_id, image_path
            FROM frames
            WHERE saved_at <= %s
            """,
            (cutoff_timestamp,),
        )

        return cursor.fetchall()


def delete_frame_record(frame_id):
    """Delete a frame's database record."""

    with get_postgres_connection() as connection:
        connection.execute(
            "DELETE FROM frames WHERE frame_id = %s",
            (frame_id,),
        )



def get_frames_by_time(session_id, start_time=None, end_time=None, limit=100):
    """
    Retrieve recent frames belonging to one session.

    Optional start_time and end_time filter by captured_at.
    Only frames saved within the 30-minute retention window
    are returned.
    """
    from datetime import datetime, timedelta, timezone

    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    if start_time is not None and start_time.tzinfo is None:
        raise ValueError("start_time must include a timezone")

    if end_time is not None and end_time.tzinfo is None:
        raise ValueError("end_time must include a timezone")

    if start_time is not None and end_time is not None:
        if start_time > end_time:
            raise ValueError("start_time cannot be after end_time")

    cutoff = datetime.now(timezone.utc) - timedelta(minutes=30)

    with get_postgres_connection() as connection:
        cursor = connection.execute(
            """
            SELECT
                frame_id,
                session_id,
                image_path,
                captured_at,
                saved_at,
                ocr_text,
                objects_json
            FROM frames
            WHERE session_id = %s
              AND saved_at > %s
              AND (%s::timestamptz IS NULL OR captured_at >= %s::timestamptz)
              AND (%s::timestamptz IS NULL OR captured_at <= %s::timestamptz)
            ORDER BY captured_at DESC, frame_id DESC
            LIMIT %s
            """,
            (
                session_id,
                cutoff,
                start_time,
                start_time,
                end_time,
                end_time,
                limit,
            ),
        )

        return cursor.fetchall()



def get_frame_by_id(frame_id, session_id):
    """
    Retrieve one unexpired frame belonging to a specific session.

    Return None if the frame doesn't exist, belongs to
    another session, or has expired.
    """
    from datetime import datetime, timedelta, timezone

    cutoff = datetime.now(timezone.utc) - timedelta(minutes=30)

    with get_postgres_connection() as connection:
        cursor = connection.execute(
            """
            SELECT
                frame_id,
                session_id,
                image_path,
                captured_at,
                saved_at,
                ocr_text,
                objects_json
            FROM frames
            WHERE frame_id = %s
              AND session_id = %s
              AND saved_at > %s
            """,
            (frame_id, session_id, cutoff),
        )

        return cursor.fetchone()


def update_frame_clip_embedding(frame_id, embedding):
    """
    Store a 512-dimensional CLIP embedding for an existing frame.

    The embedding is saved using PostgreSQL's pgvector type.
    """
    import math

    if len(embedding) != 512:
        raise ValueError(
            "CLIP embedding must contain exactly 512 values"
        )

    values = [float(value) for value in embedding]

    if not all(math.isfinite(value) for value in values):
        raise ValueError(
            "CLIP embedding contains invalid numeric values"
        )

    # Convert Python's list of floats to pgvector's text format.
    vector_value = "[" + ",".join(str(value) for value in values) + "]"

    with get_postgres_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE frames
            SET clip_embedding = %s::vector
            WHERE frame_id = %s
            """,
            (vector_value, frame_id),
        )

        if cursor.rowcount == 0:
            raise ValueError(f"Frame {frame_id} not found")




def search_frames_by_embedding(
    session_id,
    embedding,
    limit=5,
    start_time=None,
    end_time=None,
):
    """
    Find relevant, unexpired frames using CLIP cosine distance.

    Optional timezone-aware timestamps restrict the search
    to a particular captured_at time window.
    """
    import math
    from datetime import datetime, timedelta, timezone

    if not 1 <= limit <= 20:
        raise ValueError("limit must be between 1 and 20")

    if start_time is not None:
        if start_time.tzinfo is None or start_time.utcoffset() is None:
            raise ValueError("start_time must include a timezone")

    if end_time is not None:
        if end_time.tzinfo is None or end_time.utcoffset() is None:
            raise ValueError("end_time must include a timezone")

    if start_time is not None and end_time is not None:
        if start_time > end_time:
            raise ValueError("start_time cannot be after end_time")

    if len(embedding) != 512:
        raise ValueError("CLIP embedding must contain 512 values")

    values = [float(value) for value in embedding]

    if not all(math.isfinite(value) for value in values):
        raise ValueError("Embedding contains invalid values")

    vector_value = "[" + ",".join(str(value) for value in values) + "]"

    cutoff = datetime.now(timezone.utc) - timedelta(minutes=30)

    with get_postgres_connection() as connection:
        cursor = connection.execute(
            """
            SELECT
                frame_id,
                session_id,
                image_path,
                captured_at,
                saved_at,
                ocr_text,
                objects_json,
                clip_embedding <=> %s::vector AS cosine_distance
            FROM frames
            WHERE session_id = %s
              AND saved_at > %s
              AND clip_embedding IS NOT NULL
              AND (
                  %s::timestamptz IS NULL
                  OR captured_at >= %s::timestamptz
              )
              AND (
                  %s::timestamptz IS NULL
                  OR captured_at <= %s::timestamptz
              )
            ORDER BY cosine_distance ASC, frame_id DESC
            LIMIT %s
            """,
            (
                vector_value,
                session_id,
                cutoff,
                start_time,
                start_time,
                end_time,
                end_time,
                limit,
            ),
        )

        return cursor.fetchall()
