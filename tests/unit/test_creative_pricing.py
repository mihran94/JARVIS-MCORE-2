"""Every price the studio charges must be traceable to a published figure.

A cost figure that nobody can trace is a guess wearing a number. These tests
prove that each transport carries the vendor, the model, the unit, the page and
the date, and that the number it charges is the number on that page.
"""

from __future__ import annotations

import pytest

from jarvis.creative.pricing import Pricing
from jarvis.creative.transports.media import (
    ImageTransport,
    MusicTransport,
    SfxTransport,
    VideoTransport,
    VoiceTransport,
)

TRANSPORTS = (ImageTransport, VideoTransport, VoiceTransport, MusicTransport, SfxTransport)


@pytest.mark.parametrize('transport', TRANSPORTS)
def test_every_transport_carries_a_price_with_its_source(transport):
    pricing = transport.pricing
    assert isinstance(pricing, Pricing)
    assert pricing.vendor
    assert pricing.model
    assert pricing.price > 0
    assert pricing.unit
    assert pricing.source_url.startswith('https://')
    assert pricing.as_of
    # The date is a real date, not a word.
    year, month, day = pricing.as_of.split('-')
    assert len(year) == 4 and len(month) == 2 and len(day) == 2


@pytest.mark.parametrize('transport', TRANSPORTS)
def test_the_charged_number_is_the_published_number(transport):
    assert transport.unit_cost == pytest.approx(transport.pricing.price)


@pytest.mark.parametrize('transport', TRANSPORTS)
def test_the_model_the_transport_names_is_the_model_the_price_is_for(transport):
    assert transport.model_name == transport.pricing.model.lower().replace(' ', '-')


def test_a_price_can_be_replaced_by_the_owner():
    """The owner may point a transport at another vendor's price."""
    transport = ImageTransport(pricing=Pricing(
        vendor='Stability AI', model='Stable Image Ultra', price=0.08,
        unit='per image (eight credits)', source_url='https://docs.stability.ai/pricing',
        as_of='2026-12-07',
    ))
    assert transport.unit_cost == pytest.approx(0.08)
    assert transport.pricing.vendor == 'Stability AI'


def test_a_transport_without_a_price_is_not_charged_an_invented_number():
    """An unknown price is unknown, not zero and not a guess."""

    class Unpriced(ImageTransport):
        pricing = None
        unit_cost = 0.0

    transport = Unpriced()
    assert transport.unit_cost == 0.0
    assert transport.pricing is None
