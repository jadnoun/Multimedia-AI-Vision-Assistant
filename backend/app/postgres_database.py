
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
