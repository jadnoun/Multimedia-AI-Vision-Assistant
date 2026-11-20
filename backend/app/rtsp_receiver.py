"""Threaded RTSP reader that keeps only the most recently decoded frame.

This module does NOT import FastAPI, access PostgreSQL, or start a worker
when imported. It is reusable for test RTSP streams and real MediaMTX.
"""

from dataclasses import dataclass
from threading import Event, Lock, Thread
import time

import cv2
import numpy as np


@dataclass(frozen=True)
class FrameSample:
    """One decoded BGR frame with a backend receive timestamp."""

    sequence: int
    image: np.ndarray
    received_at: float  # time.monotonic(), NOT original phone capture time


class LatestRTSPFrameReader:
    """Drain an RTSP stream continuously, discarding all but its newest frame.

    The reading thread prevents AI inference from creating an application-side
    frame queue. The media/decoder library can still buffer frames internally;
    actual end-to-end freshness must be measured with the real camera.
    """

    def __init__(
        self,
        url: str,
        *,
        reconnect_delay: float = 1.0,
        capture_factory=None,
        clock=None,
    ):
        if not url or not url.strip():
            raise ValueError("RTSP URL is required")
        if reconnect_delay <= 0:
            raise ValueError("reconnect_delay must be positive")

        self.url = url
        self.reconnect_delay = reconnect_delay
        self._capture_factory = capture_factory or (
            lambda stream_url: cv2.VideoCapture(stream_url, cv2.CAP_FFMPEG)
        )
        self._clock = clock or time.monotonic
        self._stop = Event()
        self._lock = Lock()
        self._latest: FrameSample | None = None
        self._sequence = 0
        self._thread: Thread | None = None

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            raise RuntimeError("RTSP reader is already running")
        self._stop.clear()
        self._thread = Thread(
            target=self._read_loop,
            name="vision-rtsp-reader",
            daemon=True,
        )
        self._thread.start()

    def stop(self, *, timeout: float = 3.0):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
        # If a native RTSP read is blocked, the daemon thread may outlive
        # this call. The standalone worker process will still exit.

    def get_latest(self, *, max_age_seconds: float = 3.0) -> FrameSample | None:
        """Return a copy of the newest frame, or None if missing/too old."""
        if max_age_seconds <= 0:
            raise ValueError("max_age_seconds must be positive")
        with self._lock:
            item = self._latest
            if item is None or self._clock() - item.received_at > max_age_seconds:
                return None
            return FrameSample(
                sequence=item.sequence,
                image=item.image.copy(),
                received_at=item.received_at,
            )

    def _read_loop(self):
        while not self._stop.is_set():
            capture = None
            try:
                capture = self._capture_factory(self.url)
                if not capture.isOpened():
                    print("RTSP reader: could not connect; retrying...")
                else:
                    print("RTSP reader: connected")
                    while not self._stop.is_set():
                        ok, frame = capture.read()
                        if not ok or frame is None or frame.size == 0:
                            print("RTSP reader: stream interrupted; reconnecting...")
                            break
                        with self._lock:
                            self._sequence += 1
                            self._latest = FrameSample(
                                sequence=self._sequence,
                                image=frame,
                                received_at=self._clock(),
                            )
            except Exception as exc:
                print(f"RTSP reader error: {type(exc).__name__}: {exc}")
            finally:
                if capture is not None:
                    try:
                        capture.release()
                    except Exception:
                        pass

            # Never return an old frame after a disconnect.
            with self._lock:
                self._latest = None
            if not self._stop.is_set():
                self._stop.wait(self.reconnect_delay)
