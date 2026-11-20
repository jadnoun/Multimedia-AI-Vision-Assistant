"""RTSP reader unit tests: no network, models, or database writes."""

import time
from threading import Event

import numpy as np

from backend.app.rtsp_receiver import LatestRTSPFrameReader


class ControlledCapture:
    def __init__(self, frames, *, open_ok=True):
        self.frames = frames
        self.open_ok = open_ok
        self.released = False
        self._closed = Event()

    def isOpened(self):
        return self.open_ok

    def read(self):
        if self.frames:
            return True, self.frames.pop(0)
        self._closed.wait(timeout=0.05)
        return False, None

    def release(self):
        self.released = True
        self._closed.set()


def wait_for(predicate, timeout=2):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        result = predicate()
        if result:
            return result
        time.sleep(0.01)
    raise AssertionError("Reader did not produce expected frame")


def test_reader_keeps_newest_frame_and_returns_copy():
    cap = ControlledCapture([
        np.full((2, 2, 3), i, dtype=np.uint8) for i in (1, 2, 3)
    ])
    reader = LatestRTSPFrameReader("rtsp://test/camera", capture_factory=lambda _: cap, reconnect_delay=1)
    reader.start()
    try:
        sample = wait_for(lambda: reader.get_latest() if reader._sequence >= 3 else None)
        assert sample.sequence == 3
        assert sample.image[0, 0, 0] == 3
        sample.image[0, 0, 0] = 99
        assert reader.get_latest().image[0, 0, 0] == 3
    finally:
        reader.stop()
    assert cap.released


def test_reader_rejects_stale_frame():
    reader = LatestRTSPFrameReader("rtsp://test/camera", clock=lambda: 100.0)
    # Fixed clock permits deterministic freshness testing without network.
    from backend.app.rtsp_receiver import FrameSample
    reader._latest = FrameSample(
        sequence=1,
        image=np.zeros((2, 2, 3), dtype=np.uint8),
        received_at=90.0,
    )
    assert reader.get_latest(max_age_seconds=3) is None
    reader._latest = FrameSample(1, np.zeros((2, 2, 3), dtype=np.uint8), 99.0)
    assert reader.get_latest(max_age_seconds=3) is not None


def test_reader_recovers_from_initial_connection_failure():
    bad = ControlledCapture([], open_ok=False)
    good = ControlledCapture([np.ones((2, 2, 3), dtype=np.uint8)])
    captures = [bad, good]

    def factory(_url):
        return captures.pop(0) if captures else ControlledCapture([], open_ok=False)

    reader = LatestRTSPFrameReader("rtsp://test/camera", capture_factory=factory, reconnect_delay=0.05)
    reader.start()
    try:
        sample = wait_for(lambda: reader.get_latest())
        assert sample.image[0, 0, 0] == 1
    finally:
        reader.stop()
    assert bad.released
    assert good.released
