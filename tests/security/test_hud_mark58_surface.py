"""The Mark-58 HUD surface in M-CORE's own source must stay what it claims.

The parity work adds the parts of the Mark-58 look this build draws itself: the
panels as numbered modules, the lines that run from every panel to the centre
with a pulse along them, the LOOK choice of which panels are shown, the dock's
status strip and its real keyboard shortcuts, the second centrepiece, and the
backdrop styles painted into the workspace.

These gates check the claims that would quietly rot:

- the panels carry their module number and the outer ruler;
- the connectors are drawn from the panels that are actually on screen;
- a panel the owner switched off is not drawn at all;
- the dock's shortcuts are the ones the reference uses, and they work;
- the backdrop styles are painted into the workspace, not only into the page;
- the reactor is projected from geometry rather than drawn from a picture.

They read the source, so they run without a browser and without a backend.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HUD = ROOT / 'apps' / 'hud' / 'src'
COMPONENTS = HUD / 'components'
DESIGN = HUD / 'design'
STYLES = HUD / 'styles.css'
APP = HUD / 'App.tsx'
SERVER = ROOT / 'src' / 'jarvis' / 'api' / 'server.py'


def _read(path: Path) -> str:
    return path.read_text(encoding='utf-8')


def test_the_panels_carry_a_module_number_and_a_ruler() -> None:
    """The reference gives every panel a numbered tab and an outer ruler."""
    app = _read(APP)
    indexes = re.findall(r'data-hud-index="(\d+)"', app)
    assert indexes, 'no panel carries a module number'
    # The numbers run around the core in reading order - the left column first,
    # then the right - so they are unique and contiguous, not in DOM order.
    assert len(set(indexes)) == len(indexes), 'two panels share a module number'
    assert sorted(int(value) for value in indexes) == list(range(1, len(indexes) + 1)), (
        f'the module numbers are not a run from 01: {indexes}'
    )
    sides = re.findall(r'data-hud-side="(left|right)"', app)
    assert set(sides) == {'left', 'right'}, 'a panel does not say which edge it stands on'
    styles = _read(STYLES)
    assert '[data-hud-index]::before' in styles, 'the numbered tab is not drawn'
    assert '[data-hud-index]::after' in styles, 'the outer ruler is not drawn'
    assert 'repeating-linear-gradient' in styles, 'the ruler has no ticks'
    assert 'data-hud-side=\'right\'' in styles, 'the ruler does not follow the panel\'s edge'


def test_the_lines_to_the_centre_are_measured_from_the_panels() -> None:
    """The lines run from the panels that are on screen to the core's ring."""
    text = _read(COMPONENTS / 'HudConnectors.tsx')
    assert 'getBoundingClientRect' in text, 'the connectors are not measured from the DOM'
    assert 'panelSelector' in text and 'coreSelector' in text, 'the connectors do not name the core'
    assert 'querySelectorAll' in text, 'the connectors do not look for the panels'
    styles = _read(STYLES)
    assert '.hud-connector-pulse' in styles, 'the pulse along the line is not drawn'
    assert '@keyframes mc-connector-pulse' in styles, 'the pulse does not move'
    assert 'prefers-reduced-motion: reduce' in styles, 'the pulse ignores the motion preference'


def test_the_measureable_host_is_always_rendered() -> None:
    """The connector component must not wait for its own element to draw.

    The component measures the panels from the DOM, so the element it measures
    from has to be in the document before the measurement can run. If the
    component returned nothing until it had connectors to draw, it would never
    measure anything and the lines would never appear - a defect that a test
    reading the source cannot see.
    """
    text = _read(COMPONENTS / 'HudConnectors.tsx')
    body = text.split('return (', 1)[-1]
    assert 'className="hud-connectors"' in body, 'the connector host is not rendered'
    # The host carries the ref, so it has to be on the element that is always
    # in the tree rather than on one that is drawn conditionally.
    assert 'ref={hostRef}' in body, 'the host does not carry the ref'
    assert 'if (!measured.connectors.length) return null' not in text, (
        'the component returns nothing until it has connectors, so it can never '
        'measure any and the lines are never drawn'
    )


def test_the_lines_run_from_the_numbered_modules() -> None:
    """The line leaves each numbered module, not from the panel holding the core."""
    app = _read(APP)
    assert 'panel[data-hud-index]' in app, 'the lines do not run from the numbered modules'


def test_a_panel_the_owner_switched_off_is_not_drawn() -> None:
    """The LOOK choice of which panels are shown has to reach the drawing."""
    app = _read(APP)
    assert "moduleOn(look.modules, 'systems')" in app, 'the systems panel ignores the choice'
    assert "moduleOn(look.modules, 'status')" in app, 'the status panel ignores the choice'
    assert "moduleOn(look.modules, 'tasks')" in app, 'the tasks panel ignores the choice'
    look = _read(DESIGN / 'look.ts')
    assert 'export function moduleOn' in look, 'the choice has no rule of its own'
    assert 'MODULE_PANELS' in look, 'the panels that can be shown are not named'


def test_the_dock_shortcuts_are_the_reference_ones_and_they_work() -> None:
    """F4 mutes, F11 is full screen and Escape interrupts."""
    app = _read(APP)
    assert "'F4'" in app, 'F4 does nothing'
    assert "'F11'" in app, 'F11 does nothing'
    assert 'requestFullscreen' in app, 'F11 does not go full screen'
    assert 'setVoiceMuted' in app, 'F4 does not mute'
    dock = _read(COMPONENTS / 'HudDock.tsx')
    assert 'F4 MUTE' in dock or 'F4 MUTE' in app, 'the dock does not say what F4 does'
    assert 'ESC INTERRUPT' in dock or 'ESC INTERRUPT' in app, 'the dock does not say what Escape does'
    voice = _read(COMPONENTS / 'VoiceDialog.tsx')
    assert 'muted' in voice, 'the voice panel ignores the mute'
    assert 'set_muted' in _read(ROOT / 'src' / 'jarvis' / 'voice' / 'devices.py'), 'the capture gate cannot be muted'


def test_the_dock_shows_the_real_status() -> None:
    """The status strip says what is actually running."""
    app = _read(APP)
    assert 'status?.provider' in app, 'the dock does not name the running engine'
    assert 'status?.version' in app, 'the dock does not name the protocol version'
    assert 'voiceMuted' in app, 'the dock does not say whether the microphone is muted'
    server = _read(SERVER)
    assert "report['version'] = __version__" in server, 'the running build does not publish its version'


def test_the_backdrop_styles_are_painted_into_the_workspace() -> None:
    """The reference paints its backdrop into the scene, not into the page."""
    styles = _read(STYLES)
    for backdrop in ('grid', 'hex', 'stars', 'plain'):
        assert f":root[data-look-background='{backdrop}'] .mark-workspace" in styles, (
            f'the {backdrop} backdrop is not painted into the workspace'
        )


def test_the_reactor_is_projected_from_geometry() -> None:
    """The second centre is drawn, not a stored picture."""
    text = _read(COMPONENTS / 'ReactorCore.tsx')
    assert 'function project(' in text, 'the sphere is not projected'
    assert 'CAMERA_DISTANCE' in text, 'the projection has no camera'
    assert 'requestAnimationFrame' in text, 'the sphere does not turn'
    assert 'Math.random' not in text, 'the motes are random rather than fixed'
    look = _read(DESIGN / 'look.ts')
    assert "id: 'reactor'" in look, 'the LOOK does not offer the reactor'
