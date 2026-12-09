"""The one window: the Arc Core, the systems as ring gauges, and the dock.

The Mark 58 parity work makes the HUD a single screen: an Arc Core at the
centre, the machine's own load drawn as ring gauges, and a dock of round
buttons at the foot whose drawers open upward over the button that opened
them.

Three things about that screen are easy to break quietly, and none of them
would show up in a screenshot:

* the dial would drift away from the shape the reference draws - 27 segments
  over 270°, amber from 85%;
* a reading would appear on the screen that the backend never sent, which is
  the one thing this HUD is not allowed to do;
* the turning parts of the core would keep moving when the operating system or
  the LOOK has asked for stillness.

These gates check those three things in the source, so the screen can be
checked without a browser and without a running backend.
"""

from __future__ import annotations

import re
from pathlib import Path

HUD = Path(__file__).resolve().parents[2] / 'apps' / 'hud' / 'src'
DESIGN = HUD / 'design'
COMPONENTS = HUD / 'components'
STYLES = HUD / 'styles.css'
APP_TSX = HUD / 'App.tsx'
GAUGE_TS = DESIGN / 'gauge.ts'
DOCK_TS = DESIGN / 'dock.ts'
ARC_CORE = COMPONENTS / 'ArcCore.tsx'
RING_GAUGE = COMPONENTS / 'RingGauge.tsx'
HUD_DOCK = COMPONENTS / 'HudDock.tsx'


def _read(path: Path) -> str:
    return path.read_text(encoding='utf-8')


def _number(text: str, name: str) -> float:
    match = re.search(rf'{name}\s*(?::[^=]+)?=\s*(-?\d+(?:\.\d+)?)\s*;', text)
    assert match, f'{name} is not declared as a number'
    return float(match.group(1))


def test_the_dial_is_twenty_seven_segments_of_two_hundred_and_seventy_degrees() -> None:
    """The dial is the shape the reference draws: 27 segments over 270°."""
    text = _read(GAUGE_TS)
    assert _number(text, 'GAUGE_SEGMENT_COUNT') == 27
    assert _number(text, 'GAUGE_SWEEP_DEGREES') == 270
    # The mouth is open at the bottom, so the dial starts at the lower left.
    assert _number(text, 'GAUGE_START_DEGREES') == 225


def test_the_dial_turns_amber_from_eighty_five() -> None:
    """A reading wants a look from 85 %, and only from there."""
    text = _read(GAUGE_TS)
    assert _number(text, 'GAUGE_WARN_PERCENT') == 85
    assert "value >= GAUGE_WARN_PERCENT ? 'warn' : 'normal'" in text


def test_the_dial_lights_nothing_without_a_reading() -> None:
    """An unread gauge must not look like an idle machine."""
    text = _read(GAUGE_TS)
    assert 'export function gaugeLitCount' in text
    body = re.search(r'export function gaugeLitCount.*?\n}', text, re.S)
    assert body, 'the lit count is not implemented'
    assert 'if (value === null) return 0;' in body.group(0), 'a missing reading lights segments'


def test_the_gauge_wears_the_figure_and_the_label() -> None:
    """The figure stands in the middle and the label in the open mouth."""
    text = _read(RING_GAUGE)
    assert 'ring-gauge-figure' in text, 'the gauge has no figure'
    assert 'ring-gauge-label' in text, 'the gauge has no label'
    assert 'ring-gauge-hairline' in text, 'the gauge has no inner hairline ring'
    assert 'ring-gauge-glow' in text, 'the lit segments have no glow'


def test_the_core_draws_the_parts_the_reference_names() -> None:
    """Bearing scale, segmented ring, the two load arcs, radar, orbits, rings."""
    text = _read(ARC_CORE)
    for part in (
        'arc-core-bearing-tick',
        'arc-core-degree',
        'arc-core-segment',
        'arc-core-highlight',
        'arc-core-radar-wedge',
        'arc-core-orbit',
        'arc-core-broken-ring',
        'arc-core-arc',
        'arc-core-prism',
    ):
        assert part in text, f'the core does not draw {part}'
    # Two thick arcs, one for the CPU and one for the memory.
    assert text.count('className="arc-core-arc load"') == 2, 'the core does not draw two load arcs'
    assert "data-load=\"cpu\"" in text and "data-load=\"memory\"" in text


def test_the_core_reads_the_machine_and_never_a_timer() -> None:
    """The core shows what the backend measured. Nothing here runs on a clock."""
    text = _read(ARC_CORE)
    assert 'setInterval' not in text, 'the core animates a reading on a timer'
    assert 'setTimeout' not in text, 'the core animates a reading on a timer'
    assert 'Math.random' not in text, 'the core invents a reading'
    app = _read(APP_TSX)
    assert 'cpu={system?.cpu_percent ?? null}' in app, 'the core is not fed the backend CPU reading'
    assert 'memory={system?.ram_percent ?? null}' in app, 'the core is not fed the backend memory reading'


def test_the_gauges_are_fed_by_the_backend_too() -> None:
    """The systems panel reads the machine, and an unread load stays empty."""
    app = _read(APP_TSX)
    assert '<RingGauge label="CPU" value={system?.cpu_percent ?? null} />' in app
    assert '<RingGauge label="MEM" value={system?.ram_percent ?? null} />' in app
    assert 'gpuLoad(system)' in app and 'diskLoad(system)' in app
    derive = _read(HUD / 'derive.ts')
    assert 'export function gpuLoad' in derive, 'the GPU load is not derived'
    assert 'export function diskLoad' in derive, 'the disk load is not derived'
    for body in re.findall(r'export function (?:gpuLoad|diskLoad).*?\n}', derive, re.S):
        assert 'percent: null' in body, 'an unread load is drawn as a reading'


def test_the_turning_parts_stop_when_motion_is_still() -> None:
    """The system's motion preference is the ceiling, and a still LOOK stops
    the core as well."""
    styles = _read(STYLES)
    assert '@media (prefers-reduced-motion: no-preference)' in styles, (
        'the core turns whatever the system asks for'
    )
    reduced = re.search(
        r'@media \(prefers-reduced-motion: reduce\)\s*\{(?P<body>[^}]*\.arc-core[^}]*)\}',
        styles,
    )
    assert reduced, 'the core does not stop under reduced motion'
    for part in ('arc-core-sweep', 'arc-core-radar', 'arc-core-orbits'):
        assert part in reduced.group('body'), f'{part} turns under reduced motion'
    assert "animation: none !important" in reduced.group('body')
    still = [
        match.group(0)
        for match in re.finditer(
            r":root\[data-look-motion='still'\](?P<selector>[^{]*)\{(?P<body>[^}]*)\}", styles
        )
        if 'arc-core-sweep' in match.group('selector')
    ]
    assert still, 'a still LOOK does not stop the core'
    for part in ('arc-core-sweep', 'arc-core-radar', 'arc-core-orbits'):
        assert part in still[0], f'{part} turns under a still LOOK'
    assert 'animation: none !important' in still[0], 'a still LOOK does not stop the core'


def test_the_dock_is_the_six_named_buttons() -> None:
    """SETUP, CONTROLS, LOOK, PLUGINS, MEMORY, SCREEN - in that order."""
    text = _read(DOCK_TS)
    labels = re.findall(r"id: '([a-z]+)', label: '([A-Z]+)'", text)
    assert [label for _, label in labels] == [
        'SETUP',
        'CONTROLS',
        'LOOK',
        'PLUGINS',
        'MEMORY',
        'SCREEN',
    ], f'the dock is {[label for _, label in labels]}'


def test_the_dock_shows_one_drawer_at_a_time() -> None:
    """One pop-up at a time: a second button replaces the drawer, not stacks."""
    text = _read(DOCK_TS)
    body = re.search(r'export function nextDrawer.*?\n}', text, re.S)
    assert body, 'the drawer rule is not implemented'
    assert 'current === requested ? null : requested' in body.group(0), (
        'the dock does not replace the open drawer'
    )
    dock = _read(HUD_DOCK)
    assert 'nextDrawer(open, button.id)' in dock, 'the dock does not use the one-drawer rule'


def test_the_drawer_opens_upward_over_its_button() -> None:
    """The drawer stands above the button that opened it."""
    styles = _read(STYLES)
    block = re.search(r'\.hud-drawer\s*\{(?P<body>[^}]*)\}', styles)
    assert block, 'the drawer is not styled'
    body = block.group('body')
    assert 'position: absolute' in body
    assert re.search(r'bottom:\s*calc\(100%', body), 'the drawer does not open upward'


def test_the_drawer_wears_the_shared_frame() -> None:
    """Every pop-up wears the same frame, the dock drawer included."""
    text = _read(HUD_DOCK)
    assert 'OVERLAY_FRAME_CLASS' in text, 'the drawer does not wear the shared frame'
    assert 'overlayFrameAttribute' in text, 'the drawer does not say which frame parts it wears'


def test_the_window_has_one_pop_up_at_a_time() -> None:
    """The settings panel and the dock drawer are the window's two pop-ups."""
    app = _read(APP_TSX)
    assert 'const openSettings' in app, 'the settings panel has no single entry point'
    settings = re.search(r'const openSettings.*?\n  \}, \[\]\);', app, re.S)
    assert settings, 'the settings panel is not opened in one place'
    assert 'setDockDrawer(null);' in settings.group(0), (
        'opening the settings panel leaves the dock drawer open'
    )
    dock = re.search(r'const openDock.*?\n  \}, \[\]\);', app, re.S)
    assert dock, 'the dock drawer is not opened in one place'
    assert 'setSettingsOpen(false);' in dock.group(0), (
        'opening a dock drawer leaves the settings panel open'
    )
