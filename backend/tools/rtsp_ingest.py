"""Manual RTSP → existing AI pipeline integration worker.

Run from the project root after creating a REAL session with FastAPI:

    .\\.venv\\Scripts\\python.exe -m backend.tools.rtsp_ingest \
        --url rtsp://127.0.0.1:8554/camera --session-id session_REAL_ID

Stop using Ctrl+C. This is not launched automatically by FastAPI.
"""

import argparse
import sys
import time

from backend.app.rtsp_receiver import LatestRTSPFrameReader


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Ingest a MediaMTX RTSP video stream")
    parser.add_argument("--url", required=True, help="RTSP URL from MediaMTX")
    parser.add_argument("--session-id", required=True, help="Actual FastAPI session ID")
    parser.add_argument(
        "--interval", type=float, default=1.0,
        help="Seconds between processing attempts (default: 1)",
    )
    parser.add_argument(
        "--max-age", type=float, default=3.0,
        help="Reject frames older than this many seconds on the backend",
    )
    parser.add_argument(
        "--startup-timeout", type=float, default=30.0,
        help="Exit if no live frame arrives within this many seconds",
    )
    args = parser.parse_args(argv)

    if args.interval <= 0 or args.max_age <= 0 or args.startup_timeout <= 0:
        parser.error("--interval, --max-age and --startup-timeout must be positive")
    if not args.url.startswith("rtsp://") and not args.url.startswith("rtsps://"):
        parser.error("--url must be an RTSP/RTSPS URL")

    # Deferred imports: importing the reader never touches the live DB or AI.
    from backend.app.postgres_database import get_session
    from backend.app.main import process_incoming_frame

    if get_session(args.session_id) is None:
        print("RTSP ingest: session not found. Create a session first using FastAPI.")
        return 1

    reader = LatestRTSPFrameReader(args.url)
    reader.start()
    print("RTSP ingest: waiting for frames; press Ctrl+C to stop")
    last_processed_sequence = 0
    startup_deadline = time.monotonic() + args.startup_timeout
    seen_first_frame = False

    try:
        while True:
            item = reader.get_latest(max_age_seconds=args.max_age)
            if item is None or item.sequence == last_processed_sequence:
                if not seen_first_frame and time.monotonic() > startup_deadline:
                    print("RTSP ingest: no frames received before startup timeout")
                    return 1
                time.sleep(0.1)
                continue

            seen_first_frame = True
            last_processed_sequence = item.sequence
            try:
                result = process_incoming_frame(item.image, args.session_id)
            except Exception as exc:
                print(f"RTSP ingest: processing failed: {type(exc).__name__}: {exc}")
                return 1

            print(
                f"RTSP ingest: saved frame {result['frame_id']} "
                f"(source sequence {item.sequence}; "
                f"objects {len(result['objects'])})"
            )
            # Don't enqueue intermediate frames. The reader keeps only the
            # newest one while YOLO/OCR/CLIP are busy.
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nRTSP ingest: stopped by user")
        return 0
    finally:
        reader.stop()


if __name__ == "__main__":
    sys.exit(main())
