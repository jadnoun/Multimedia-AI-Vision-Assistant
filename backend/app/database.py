
import sqlite3
from pathlib import Path
import json

# Location of our SQLite database file
DB_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "vision_assistant.sqlite3"
)



def initialize_database():
    # Create the data folder if it does not exist
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DB_PATH)

    try:
        # Table for Android sessions
        connection.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                device_name TEXT,
                language TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        # Table for stored camera frames
        connection.execute("""
            CREATE TABLE IF NOT EXISTS frames (
                frame_id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                image_path TEXT NOT NULL,
                captured_at TEXT NOT NULL,
                saved_at TEXT NOT NULL,
                ocr_text TEXT NOT NULL DEFAULT '',
                objects_json TEXT NOT NULL DEFAULT '[]'
            )
        """)

        connection.commit()

    finally:
        connection.close()



def save_session(session_id, device_name, language, created_at):
    connection = sqlite3.connect(DB_PATH)

    try:
        connection.execute(
            """
            INSERT INTO sessions (
                session_id,
                device_name,
                language,
                created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (session_id, device_name, language, created_at)
        )

        connection.commit()

    finally:
        connection.close()


def get_session(session_id):
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row

    try:
        cursor = connection.execute(
            """
            SELECT session_id, device_name, language, created_at
            FROM sessions
            WHERE session_id = ?
            """,
            (session_id,)
        )

        row = cursor.fetchone()
        return dict(row) if row else None


    finally:

        connection.close()


def delete_session_record(session_id):
    connection = sqlite3.connect(DB_PATH)

    try:

        cursor = connection.execute(

            "DELETE FROM sessions WHERE session_id = ?",

            (session_id,)

        )

        connection.commit()

        return cursor.rowcount > 0


    finally:

        connection.close()

def count_sessions():
    connection = sqlite3.connect(DB_PATH)

    try:
        cursor = connection.execute(
            "SELECT COUNT(*) FROM sessions"
        )

        return cursor.fetchone()[0]

    finally:
        connection.close()

def insert_frame(session_id, image_path, captured_at, saved_at):
    connection = sqlite3.connect(DB_PATH)

    try:
        cursor = connection.execute(
            """
            INSERT INTO frames (
                session_id,
                image_path,
                captured_at,
                saved_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (session_id, image_path, captured_at, saved_at)
        )

        connection.commit()
        return cursor.lastrowid

    finally:
        connection.close()

def get_expired_frames(cutoff_timestamp):
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row

    try:
        cursor = connection.execute(
            """
            SELECT frame_id, image_path
            FROM frames
            WHERE saved_at <= ?
            """,
            (cutoff_timestamp,)
        )

        return [dict(row) for row in cursor.fetchall()]

    finally:
        connection.close()


def delete_frame_record(frame_id):
    connection = sqlite3.connect(DB_PATH)

    try:
        connection.execute(
            "DELETE FROM frames WHERE frame_id = ?",
            (frame_id,)
        )

        connection.commit()

    finally:
        connection.close()


def update_frame_objects(frame_id, objects):
    connection = sqlite3.connect(DB_PATH)

    try:
        connection.execute(
            """
            UPDATE frames
            SET objects_json = ?
            WHERE frame_id = ?
            """,
            (json.dumps(objects), frame_id)
        )

        connection.commit()

    finally:
        connection.close()



def update_frame_ocr_text(frame_id: int, text: str):
    """
    Save recognized OCR text for an existing frame.
    """
    connection = sqlite3.connect(DB_PATH)

    try:
        cursor = connection.execute(
            """
            UPDATE frames
            SET ocr_text = ?
            WHERE frame_id = ?
            """,
            (text, frame_id)
        )

        if cursor.rowcount == 0:
            raise ValueError(f"Frame {frame_id} not found")

        connection.commit()

    finally:
        connection.close()

