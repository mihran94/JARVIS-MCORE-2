"""The HUD design tokens and the stylesheet must not drift apart.

The HUD carries its design system in two places: the TypeScript inventory the
components read, and the CSS custom properties the stylesheet uses. A colour that
changes in one place and stays stale in the other is a defect no type checker can
see, so the two are compared here. The contrast targets are measured again with an
implementation of the WCAG formula that is independent of the TypeScript one, so a
mistake in one is caught by the other.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

HUD = Path(__file__).resolve().parents[2] / 'apps' / 'hud' / 'src' / 'design'
TOKENS_TS = HUD / 'tokens.ts'
TOKENS_CSS = HUD / 'tokens.css'


def _read(path: Path) -> str:
    return path.read_text(encoding='utf-8')


def _colour_inventory(text: str) -> dict[str, str]:
    block = re.search(r'export const COLOR = \{(?P<body>.*?)\n\} as const;', text, re.S)
    assert block, 'the colour inventory was not found in tokens.ts'
    return dict(re.findall(r"(\w+):\s*'(#[0-9a-fA-F]{6})'", block.group('body')))


def _variable_map(text: str) -> dict[str, str]:
    block = re.search(
        r'export const CSS_VARIABLE: Record<ColorToken, string> = \{(?P<body>.*?)\n\};',
        text,
        re.S,
    )
    assert block, 'the CSS variable map was not found in tokens.ts'
    return dict(re.findall(r"(\w+):\s*'(--[a-z-]+)'", block.group('body')))


def _custom_properties(text: str) -> dict[str, str]:
    return dict(re.findall(r'(--[a-z-]+):\s*(#[0-9a-fA-F]{6})\s*;', text))


def _spacing(text: str) -> dict[str, int]:
    block = re.search(r'export const SPACING = \{(?P<body>.*?)\n\} as const;', text, re.S)
    assert block, 'the spacing scale was not found in tokens.ts'
    return {name: int(value) for name, value in re.findall(r'(\w+):\s*([0-9]+),', block.group('body'))}


def _requirements(text: str) -> list[tuple[str, str, str, float]]:
    block = re.search(
        r'export const CONTRAST_REQUIREMENTS: readonly ContrastRequirement\[\] = \[(?P<body>.*?)\n\];',
        text,
        re.S,
    )
    assert block, 'the contrast requirements were not found in tokens.ts'
    found: list[tuple[str, str, str, float]] = []
    for line in block.group('body').splitlines():
        match = re.search(
            r"id: '([^']+)', foreground: '([^']+)', background: '([^']+)', minimum: ([0-9.]+)",
            line,
        )
        if match:
            found.append((match.group(1), match.group(2), match.group(3), float(match.group(4))))
    return found


def _channel(value: int) -> float:
    scaled = value / 255
    if scaled <= 0.03928:
        return scaled / 12.92
    return ((scaled + 0.055) / 1.055) ** 2.4


def _luminance(colour: str) -> float:
    raw = colour.lstrip('#')
    red, green, blue = (int(raw[index:index + 2], 16) for index in (0, 2, 4))
    return 0.2126 * _channel(red) + 0.7152 * _channel(green) + 0.0722 * _channel(blue)


def _contrast(first: str, second: str) -> float:
    lighter, darker = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def test_the_stylesheet_carries_every_colour_of_the_inventory() -> None:
    text = _read(TOKENS_TS)
    inventory = _colour_inventory(text)
    variables = _variable_map(text)
    properties = _custom_properties(_read(TOKENS_CSS))
    assert inventory, 'the colour inventory is empty'
    assert set(inventory) == set(variables), 'a colour has no CSS variable, or the other way round'
    for token, colour in inventory.items():
        variable = variables[token]
        assert variable in properties, f'{variable} is missing from tokens.css'
        assert properties[variable].lower() == colour.lower(), f'{variable} differs from the inventory'


def test_the_stylesheet_carries_no_unknown_colour() -> None:
    text = _read(TOKENS_TS)
    variables = set(_variable_map(text).values())
    properties = set(_custom_properties(_read(TOKENS_CSS)))
    assert properties <= variables, f'tokens.css has colours the inventory does not know: {properties - variables}'


def test_every_documented_colour_pair_meets_its_contrast_target() -> None:
    text = _read(TOKENS_TS)
    inventory = _colour_inventory(text)
    requirements = _requirements(text)
    assert requirements, 'no contrast requirement was found'
    for identifier, foreground, background, minimum in requirements:
        ratio = _contrast(inventory[foreground], inventory[background])
        assert ratio >= minimum, f'{identifier} is {ratio:.2f}:1, below the required {minimum}:1'


def test_the_contrast_formula_is_the_one_wcag_describes() -> None:
    assert _contrast('#ffffff', '#000000') == pytest.approx(21.0, abs=0.01)
    assert _contrast('#ffffff', '#ffffff') == pytest.approx(1.0, abs=0.001)


def test_the_spacing_scale_is_on_a_four_pixel_rhythm() -> None:
    spacing = _spacing(_read(TOKENS_TS))
    assert spacing, 'the spacing scale is empty'
    for name, value in spacing.items():
        assert value % 4 == 0, f'spacing {name} is not on the 4px rhythm'
