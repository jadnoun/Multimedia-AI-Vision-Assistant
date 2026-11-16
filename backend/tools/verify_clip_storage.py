
from datetime import datetime, timezone
from io import BytesIO
from uuid import uuid4

from PIL import Image

from backend.app.clip_embeddings import embed_image
from backend.app.postgres_database import (
    get_postgres_connection,
    save_session,
    insert_frame,
    update_frame_clip_embedding,
    delete_frame_record,
    delete_session_record,
)


def main():
    # Safety check: never write test records into the main database.
    with get_postgres_connection() as connection:
        database_name = connection.execute(
            "SELECT current_database() AS name"
        ).fetchone()["name"]

    if database_name != "vision_assistant_test":
        raise RuntimeError(
            f"Expected vision_assistant_test, got {database_name}"
        )

    print("Connected database:", database_name)

    # Generate a real CLIP embedding from a temporary red image.
    image = Image.new("RGB", (224, 224), "red")
    buffer = BytesIO()
    image.save(buffer, format="JPEG")

    embedding = embed_image(buffer.getvalue())
    print("Generated embedding dimensions:", len(embedding))

    session_id = "session_clip_test_" + uuid4().hex
    frame_id = None
    session_created = False

    try:
        now = datetime.now(timezone.utc)

        save_session(
            session_id,
            "clip-storage-test",
            "en",
            now,
        )
        session_created = True

        frame_id = insert_frame(
            session_id,
            "frames/clip_test_" + uuid4().hex + ".jpg",
            now,
            now,
        )

        update_frame_clip_embedding(frame_id, embedding)

        with get_postgres_connection() as connection:
            result = connection.execute(
                """
                SELECT
                    vector_dims(clip_embedding) AS dimensions,
                    clip_embedding <=> clip_embedding AS cosine_distance
                FROM frames
                WHERE frame_id = %s
                """,
                (frame_id,),
            ).fetchone()

        if result is None or result["dimensions"] != 512:
            raise RuntimeError("Embedding verification failed")

        if abs(result["cosine_distance"]) > 0.00001:
            raise RuntimeError("Cosine distance verification failed")

        print("Stored embedding dimensions:", result["dimensions"])
        print("Self cosine distance:", result["cosine_distance"])
        print("CLIP + pgvector storage: SUCCESS")

    finally:
        # Remove only the temporary records created by this script.
        if frame_id is not None:
            delete_frame_record(frame_id)

        if session_created:
            delete_session_record(session_id)

        print("Temporary test records cleaned up.")


if __name__ == "__main__":
    main()
