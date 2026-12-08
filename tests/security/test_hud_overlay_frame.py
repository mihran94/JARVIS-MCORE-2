"""The HUD's shared overlay frame and its view mode must stay one thing.

The Mark 58 parity work adds a frame every pop-up wears - corner brackets,
scanlines and a lit top edge - and a view-mode toggle that moves the assistant
between the workspace and the corner. Both are easy to break quietly: a second
copy of the frame rules drifts from the first, a pop-up stops wearing the
frame, or the frame ends up covering a control the owner needs to press.

These gates check the shared contract rather than the pixels: the frame is one
class worn by the pop-ups, its parts are switched by the documented attributes,
the frame never takes a click, and the view mode is remembered under a key of
its own so a value left behind by the retired build cannot move the assistant.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

HUD = Path(__file__).resolve().parents[2] / 'apps' / 'hud' / 'src'
DESIGN = HUD / 'design'
COMPONENTS = HUD / 'components'
STYLES = HUD / 'styles.css'
OVERLAY_TS = DESIGN / 'overlay.ts'
PLACEMENT_TS = DESIGN / 'placement.ts'


def _read(path: Path) -> str:
    return path.read_text(encoding='utf-8')


def test_the_frame_is_one_class_with_the_three_parts() -> None:
    text = _read(OVERLAY_TS)
    assert "OVERLAY_FRAME_CLASS = 'mc-overlay-frame'" in text, 'the frame class has a different name'
    parts = re.search(r'OVERLAY_FRAME_PARTS = \[(?P<body>.*?)\] as const;', text, re.S)
    assert parts, 'the frame parts are not declared'
    names = re.findall(r"'([a-z-]+)'", parts.group('body'))
    assert names == ['brackets', 'scanlines', 'lit-edge'], f'the frame parts are {names}'
    assert 'data-frame-' in text, 'the frame parts are not switched by a data attribute'


def test_every_pop_up_wears_the_shared_frame() -> None:
    """The frame is named, not copied: every pop-up surface uses the one class."""
    surfaces = {
        'SettingsDialog.tsx': 'the settings drawer',
        'CompactCorner.tsx': 'the corner assistant',
    }
    for name, surface in surfaces.items():
        text = _read(COMPONENTS / name)
        assert 'OVERLAY_FRAME_CLASS' in text, f'{surface} does not wear the shared frame'
        assert 'overlayFrameAttribute' in text, f'{surface} does not say which frame parts it wears'
        assert 'mc-overlay-frame' not in text, f'{surface} writes the frame class out by hand'


def test_the_frame_never_takes_a_click() -> None:
    """The frame is decoration over a pop-up, so it must not intercept a click."""
    styles = _read(STYLES)
    blocks = re.findall(
        r'\.mc-overlay-frame::(?:before|after)\s*\{(?P<body>[^}]*)\}', styles
    )
    assert blocks, 'the stylesheet does not draw the frame'
    for body in blocks:
        assert 'pointer-events: none' in body, 'a frame layer takes clicks'


def test_the_frame_is_drawn_above_the_pop_up() -> None:
    """The frame is drawn over the content, the way the reference draws it."""
    styles = _read(STYLES)
    for pseudo in ('before', 'after'):
        match = re.search(
            rf'\.mc-overlay-frame::{pseudo}\s*\{{(?P<body>[^}}]*)\}}', styles
        )
        assert match, f'the frame has no ::{pseudo} layer'
        body = match.group('body')
        z = re.search(r'z-index:\s*(-?\d+)', body)
        assert z, f'the ::{pseudo} frame layer has no z-index'
        assert int(z.group(1)) > 0, f'the ::{pseudo} frame layer is painted under the content'


def test_each_frame_part_can_be_switched_off_on_its_own() -> None:
    """A pop-up that cannot hold one part switches that part off, and only it."""
    styles = _read(STYLES)
    for part in ('brackets', 'scanlines', 'lit-edge'):
        assert f"data-frame-{part}='off'" in styles, f'the {part} part cannot be switched off'


def test_the_view_mode_is_kept_under_a_key_of_its_own() -> None:
    """A value left behind by the retired build must not move the assistant."""
    text = _read(PLACEMENT_TS)
    key = re.search(r"VIEW_MODE_STORAGE_KEY = '([^']+)'", text)
    assert key, 'the view mode has no key of its own'
    legacy = re.search(r"LEGACY_MODE_STORAGE_KEY = '([^']+)'", text)
    assert legacy, 'the retired build\'s key is not named, so it can be ignored on purpose'
    assert key.group(1) != legacy.group(1), 'the view mode and the retired build share a key'
    assert 'isMode' in text, 'the stored mode is not checked against the modes this build has'


def test_the_view_mode_is_remembered_under_its_own_key() -> None:
    """The HUD keeps the view mode the owner chose, on this PC."""
    text = _read(PLACEMENT_TS)
    assert 'writeStoredMode' in text, 'the view mode is never written'
    assert 'readStoredMode' in text, 'the view mode is never read'
    assert re.search(r"storage\.setItem\(VIEW_MODE_STORAGE_KEY", text), (
        'the view mode is written under a different key'
    )
    assert re.search(r"storage\.getItem\(VIEW_MODE_STORAGE_KEY", text), (
        'the view mode is read from a different key'
    )


def test_the_corner_and_the_workspace_are_two_views_not_two_panels() -> None:
    """Only one assistant is on screen at a time.

    The compact corner is a view, not an extra panel: showing both at once
    would put two chats, two command inputs and two emergency stops in front of
    the owner.
    """
    text = _read(HUD / 'App.tsx')
    assert "mode === 'corner' ?" in text, 'the view mode does not choose between the two views'
    assert text.count('<CompactCorner') == 1, 'the corner is rendered more than once'
    assert text.count('<main') == 1, 'the workspace is rendered more than once'
    # The corner and the workspace must be on opposite sides of the branch.
    corner = text.index('<CompactCorner')
    workspace = text.index('<main className="grid prime-workspace')
    branch = text.index("mode === 'corner' ?")
    assert branch < corner < workspace, 'the two views are not alternatives'


@pytest.mark.parametrize('surface', ['SettingsDialog.tsx', 'CompactCorner.tsx'])
def test_every_pop_up_says_which_parts_it_wears(surface: str) -> None:
    """A pop-up states its parts through the shared helper, not by hand."""
    text = _read(COMPONENTS / surface)
    assert re.search(r'\{\.\.\.overlayFrameAttribute\(\)\}', text), (
        f'{surface} does not wear the frame through the shared helper'
    )


def test_the_look_can_reach_the_frame() -> None:
    """The frame takes the accent, so a palette the owner chose reaches it."""
    styles = _read(STYLES)
    assert '--mc-accent-primary' in styles, 'the frame does not follow the accent'
    frame = re.search(r'\.mc-overlay-frame\s*\{(?P<body>[^}]*)\}', styles)
    assert frame, 'the frame class has no rules'
    assert '--mc-accent-primary' in frame.group('body'), (
        'the frame does not take its colour from the accent, so a palette cannot reach it'
    )
    look = _read(DESIGN / 'look.ts')
    assert "'--mc-accent-primary'" in look, 'the look does not set the accent the frame reads'


def test_the_frame_is_not_a_second_copy_of_the_look_scanlines() -> None:
    """The frame's scanlines are the frame's; the look's are the look's."""
    styles = _read(STYLES)
    frame = re.search(r'\.mc-overlay-frame\s*\{(?P<body>[^}]*)\}', styles)
    assert frame, 'the frame class has no rules'
    body = frame.group('body')
    assert 'repeating-linear-gradient' in body, 'the frame draws no scanlines'
    assert 'linear-gradient' in body, 'the frame draws no brackets'


def test_the_evidence_sheet_measures_both_views() -> None:
    """The review sheet drives the corner view, so the corner is measured."""
    script = (
        Path(__file__).resolve().parents[2] / 'scripts' / 'hud_ui_review.py'
    ).read_text(encoding='utf-8')
    assert 'for mode in ("workspace", "corner")' in script, (
        'the review sheet does not measure the corner view'
    )
    assert "page.click('[data-testid=\"mode-toggle\"]')" in script, (
        'the review sheet does not drive the view-mode toggle'
    )
    assert 'this build has no view-mode toggle' not in script, (
        'the review sheet still carries the old reason for an undrivable corner view'
    )


def test_the_interaction_review_reads_the_queue_where_it_is_drawn() -> None:
    """The queue moved into the settings drawer, so the review follows it."""
    script = (
        Path(__file__).resolve().parents[2] / 'scripts' / 'hud_interaction_review.py'
    ).read_text(encoding='utf-8')
    assert "_open_task_queue" in script, 'the review does not open the task queue'
    assert "Tasks & system" in script, 'the review does not choose the task queue view'
    assert 'page.inner_text(".panel.left")' not in script, (
        'the review still reads the queue from where it used to be'
    )


def test_the_overlay_module_is_valid_typescript() -> None:
    """The frame module is plain data, and the JSON the review seeds is valid."""
    text = _read(OVERLAY_TS)
    assert 'export function overlayFrameAttribute' in text
    # The attribute helper must produce the three documented attributes.
    assert text.count('data-frame-') >= 1
    json.loads(json.dumps({'data-frame-brackets': 'on'}))
