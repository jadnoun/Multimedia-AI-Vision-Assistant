"""Read a live RTSP stream and profile the EXISTING backend processing pipeline.

Run from the repository root (with your normal configured PostgreSQL environment):

    .\\.venv\\Scripts\\python.exe -m backend.tools.profile_rtsp_pipeline \
        --url rtsp://127.0.0.1:8554/camera --session-id session_REAL_ID \
        --samples 12 --warmup 2 --interval 1

This is a separate diagnostic worker, NOT an app change. It runs the actual
YOLO -> EasyOCR -> JPEG/DB -> CLIP -> pgvector storage implementation and
SAVES normal frames to the selected session. Use a throwaway session.

Stop any other RTSP ingestion worker before running this profiler, to avoid
CPU contention and duplicate frame processing. It does not expose new APIs.
"""

import argparse
from contextlib import ExitStack
from functools import wraps
import math
import statistics
import sys
import time
from unittest.mock import patch


def _percentile(values, percentile):
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * percentile) - 1)]


def _print_report(samples, *, interval):
    print("\n--- STEADY-STATE PROCESSING REPORT (warmup excluded) ---")
    print(f"Measured frames: {len(samples)}; sleep after each frame: {interval:.2f} s")
    stage_names = [
        "YOLO detection",
        "EasyOCR recognition",
        "JPEG file + frame insert",
        "Metadata SQL update",
        "CLIP image embedding",
        "Embedding SQL update",
        "Uninstrumented overhead",
        "TOTAL processing",
    ]
    print(f"{'Stage':<29} {'Mean ms':>10} {'Median ms':>11} {'P95 ms':>10} {'Max ms':>10}")
    print("-" * 74)
    for name in stage_names:
        values = [item[name] * 1000 for item in samples]
        print(
            f"{name:<29} {statistics.mean(values):>10.1f} "
            f"{statistics.median(values):>11.1f} "
            f"{_percentile(values, .95):>10.1f} {max(values):>10.1f}"
        )
    avg_total = statistics.mean(item["TOTAL processing"] for item in samples)
    print(f"\nEstimated steady-state cycle: {avg_total + interval:.2f} seconds")
    print("Cycle includes configured sleep; actual save-to-save gaps may vary.")
    print("'Uninstrumented overhead' includes session checks, temporary JPEG encoding, ")
    print("JPEG file reads, Python bookkeeping, and other processing not timed separately.")
    print("The first warmup calls include model initialization and are excluded.")
    print("Timings reflect this machine, these frames, and any other load during the test.")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Profile YOLO/OCR/CLIP/storage on the actual RTSP ingestion path"
    )
    parser.add_argument("--url", required=True, help="MediaMTX RTSP URL")
    parser.add_argument("--session-id", required=True, help="A REAL, disposable FastAPI session ID")
    parser.add_argument("--samples", type=int, default=12, help="Measured frames (default 12)")
    parser.add_argument("--warmup", type=int, default=2, help="Unmeasured warmup frames (default 2)")
    parser.add_argument("--interval", type=float, default=1.0, help="Sleep after each saved frame")
    parser.add_argument("--max-age", type=float, default=3.0, help="Reject stale RTSP reader frames")
    parser.add_argument("--startup-timeout", type=float, default=30.0)
    args = parser.parse_args(argv)

    if args.samples < 2 or args.warmup < 1:
        parser.error("--samples must be >= 2 and --warmup must be >= 1")
    if args.interval < 0 or args.max_age <= 0 or args.startup_timeout <= 0:
        parser.error("--interval must be >= 0, other timeouts must be > 0")
    if not args.url.startswith(("rtsp://", "rtsps://")):
        parser.error("--url must start with rtsp:// or rtsps://")

    # Import only after argument validation. No modifications to production code.
    from backend.app import postgres_frame_processor as processor
    from backend.app.postgres_database import get_session
    from backend.app.main import process_incoming_frame
    from backend.app.rtsp_receiver import LatestRTSPFrameReader

    if get_session(args.session_id) is None:
        print("Unknown session ID. Create a disposable session using POST /api/v1/sessions.")
        return 1

    # Patch only this diagnostic process, restoring all functions on exit.
    frame_timings = {}

    def timed(name, original):
        @wraps(original)
        def wrapper(*a, **kw):
            started = time.perf_counter()
            try:
                return original(*a, **kw)
            finally:
                frame_timings[name] = frame_timings.get(name, 0.0) + (
                    time.perf_counter() - started
                )
        return wrapper

    targets = [
        (processor, "detect_objects", "YOLO detection"),
        (processor, "extract_text", "EasyOCR recognition"),
        (processor, "save_frame_from_file", "JPEG file + frame insert"),
        (processor.database, "update_frame_analysis", "Metadata SQL update"),
        (processor, "embed_image", "CLIP image embedding"),
        (processor.database, "update_frame_clip_embedding", "Embedding SQL update"),
    ]
    stage_names = [stage for _, _, stage in targets]

    reader = LatestRTSPFrameReader(args.url)
    results = []
    last_sequence = 0
    deadline = time.monotonic() + args.startup_timeout
    total_runs = args.warmup + args.samples

    with ExitStack() as stack:
        for module, attr, label in targets:
            stack.enter_context(patch.object(module, attr, timed(label, getattr(module, attr))))

        reader.start()
        print(f"Profiling {total_runs} frames ({args.warmup} warmup + {args.samples} measured).")
        print("This test saves JPEGs and DB records to the supplied session.")
        try:
            completed = 0
            while completed < total_runs:
                item = reader.get_latest(max_age_seconds=args.max_age)
                if item is None or item.sequence == last_sequence:
                    if completed == 0 and time.monotonic() > deadline:
                        print("No frames received before startup timeout.")
                        return 1
                    time.sleep(0.1)
                    continue

                last_sequence = item.sequence
                frame_timings.clear()
                source_age = time.monotonic() - item.received_at
                started = time.perf_counter()
                result = process_incoming_frame(item.image, args.session_id)
                total = time.perf_counter() - started
                completed += 1
                phase = "WARMUP" if completed <= args.warmup else "MEASURE"
                timings = {name: frame_timings.get(name, 0.0) for name in stage_names}
                measured_sum = sum(timings.values())
                timings["Uninstrumented overhead"] = max(0.0, total - measured_sum)
                timings["TOTAL processing"] = total
                if phase == "MEASURE":
                    results.append(timings)

                print(
                    f"{phase:7} {completed:2d}/{total_runs}: "
                    f"frame={result['frame_id']} RTSP-age={source_age:.2f}s "
                    f"total={total:.2f}s YOLO={timings['YOLO detection']:.2f}s "
                    f"OCR={timings['EasyOCR recognition']:.2f}s "
                    f"CLIP={timings['CLIP image embedding']:.2f}s "
                    f"storage={(timings['JPEG file + frame insert'] + timings['Metadata SQL update'] + timings['Embedding SQL update']):.2f}s"
                )
                if "Embedding SQL update" not in frame_timings:
                    print("  NOTE: CLIP embedding was not stored; check preceding CLIP error logs.")
                if completed < total_runs:
                    time.sleep(args.interval)

        except KeyboardInterrupt:
            print("\nInterrupted by user.")
            return 130
        except Exception as exc:
            print(f"Profiling failed: {type(exc).__name__}: {exc}")
            return 1
        finally:
            reader.stop()

    _print_report(results, interval=args.interval)
    return 0


if __name__ == "__main__":
    sys.exit(main())
