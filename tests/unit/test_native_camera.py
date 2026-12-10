import sys
import threading

import pytest

from jarvis.native_camera import CameraUnavailable, PreviewSession, _open_camera


def test_missing_optional_component_does_not_open_camera(monkeypatch):
    monkeypatch.setitem(sys.modules, 'cv2', None)
    with pytest.raises(CameraUnavailable, match='optional OpenCV'):
        _open_camera()


def test_stopped_before_start_never_opens_camera():
    seen = []
    session = PreviewSession(lambda: seen.append('opened'))
    session.stop()
    session.start()
    session.thread.join(1)
    assert not session.thread.is_alive()
    assert not seen


def test_stop_discards_frame_in_progress_and_releases_capture():
    entered, finish_read, released = (threading.Event() for _ in range(3))

    def frame():
        entered.set()
        assert finish_read.wait(2)
        return b'local-frame'

    session = PreviewSession(lambda: (frame, released.set))
    session.start()
    try:
        assert entered.wait(1)
        session.stop()
        assert session.latest() is None
    finally:
        finish_read.set()
        session.thread.join(2)
    assert not session.thread.is_alive()
    assert released.is_set()
    assert session.latest() is None


def test_loses_camera_fails_closed_and_releases():
    seen = []
    session = PreviewSession(lambda: (lambda: None, lambda: seen.append('released')), idle_wait=0)
    session.start()
    session.thread.join(1)
    assert seen == ['released']
    assert session.failure == 'Camera stopped returning images.'
    assert session.latest() is None


def test_frame_buffer_retains_only_the_most_recent_image():
    count = 0
    first_two_buffered, finish = threading.Event(), threading.Event()

    def frame():
        nonlocal count
        count += 1
        if count == 3:
            first_two_buffered.set()
            assert finish.wait(2)
        return str(count).encode()

    session = PreviewSession(lambda: (frame, lambda: None), idle_wait=0)
    session.start()
    try:
        assert first_two_buffered.wait(1)
        assert session.latest() == b'2'
        assert session.latest() is None
    finally:
        session.stop()
        finish.set()
        session.thread.join(2)
