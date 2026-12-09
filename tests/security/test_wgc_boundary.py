import json
import struct
from types import SimpleNamespace

import pytest

from jarvis.control.adapters import wgc
from jarvis.core.errors import Refused


def png(width=600, height=400):
    return b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR' + struct.pack('>II', width, height) + bytes(9)


def test_missing_helper_never_falls_back_to_another_capture(monkeypatch):
    monkeypatch.setattr(wgc, 'available', lambda: False)
    monkeypatch.setattr(wgc.subprocess, 'run', lambda *a, **k: pytest.fail('must not launch'))
    with pytest.raises(Refused, match='unavailable'):
        wgc.capture_png(123, 456)


def test_helper_only_receives_the_measured_identity_and_has_a_deadline(monkeypatch):
    calls = []
    monkeypatch.setattr(wgc, 'available', lambda: True)

    def run(args, **kwargs):
        calls.append((args, kwargs))
        return SimpleNamespace(returncode=0, stdout=png())

    monkeypatch.setattr(wgc.subprocess, 'run', run)
    assert wgc.capture_png(123, 456)[1:] == (600, 400)
    assert calls[0][0][1:] == ['123', '456']
    assert calls[0][1]['timeout'] == 8 and 'shell' not in calls[0][1]


@pytest.mark.parametrize('payload', [b'not an image', png(0, 100), png(100000, 100000)])
def test_invalid_or_oversized_frames_are_refused(payload):
    with pytest.raises(Refused):
        wgc.png_dimensions(payload)


def test_native_failure_does_not_accept_its_output(monkeypatch):
    monkeypatch.setattr(wgc, 'available', lambda: True)
    monkeypatch.setattr(wgc.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=1, stdout=png()))
    with pytest.raises(Refused):
        wgc.capture_png(1, 2)


def test_ocr_is_always_untrusted_and_has_no_verified_click_mapping(monkeypatch):
    monkeypatch.setattr(wgc, 'available', lambda: True)
    monkeypatch.setattr(wgc.subprocess, 'run', lambda *a, **k: SimpleNamespace(
        returncode=0, stdout=json.dumps({'text': 'Screen text', 'trusted': True, 'coordinate_mapping_verified': True}).encode()))
    report = wgc.read_ocr(123, 456)
    assert report['trusted'] is False and report['coordinate_mapping_verified'] is False
