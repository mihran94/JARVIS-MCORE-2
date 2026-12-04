"""Financial research helpers over a local fixture dataset (F6-04).

The research layer answers questions about instruments using data that lives on
this machine. The data is a **fixture**: the prices are simulated, they are not
a market feed, and every answer says so. Nothing here reaches a network and
nothing here can place an order.

Research output is always labelled as research, and it is never presented as a
live quote.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..core.errors import NotFound, Refused

#: Every price in this module comes from this label. It is not a market feed.
DATA_SOURCE = 'offline fixture dataset (simulated prices, not a market feed)'

#: The label every research answer carries.
RESEARCH_LABEL = 'research'


class Instrument(BaseModel):
    """One instrument in the fixture dataset."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    symbol: str
    name: str
    sector: str
    last_price: float
    change_percent: float
    volume: int
    currency: str = 'USD'
    source: str = DATA_SOURCE


class ResearchQuery(BaseModel):
    """A research request. Inputs are untrusted, so they are validated."""

    model_config = ConfigDict(extra='forbid')

    symbol: str = Field(min_length=1, max_length=16)
    horizon_days: int = Field(default=5, ge=1, le=365)
    include_peers: bool = False


class ResearchNote(BaseModel):
    """The research answer for one instrument."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    label: str = RESEARCH_LABEL
    symbol: str
    name: str
    sector: str
    last_price: float
    change_percent: float
    volume: int
    currency: str = 'USD'
    horizon_days: int = 5
    source: str = DATA_SOURCE
    summary: str = ''
    real_money: bool = False
    live_broker: bool = False


#: The offline fixture dataset. The values are invented and stable.
FIXTURE_INSTRUMENTS: tuple[Instrument, ...] = (
    Instrument(
        symbol='ACME',
        name='Acme Industries',
        sector='industrial',
        last_price=142.35,
        change_percent=0.82,
        volume=1_204_500,
    ),
    Instrument(
        symbol='BLTZ',
        name='Blitz Software',
        sector='technology',
        last_price=58.9,
        change_percent=-1.44,
        volume=3_980_120,
    ),
    Instrument(
        symbol='CRWN',
        name='Crown Retail Group',
        sector='consumer',
        last_price=24.07,
        change_percent=2.13,
        volume=8_112_400,
    ),
    Instrument(
        symbol='DRVN',
        name='Driven Logistics',
        sector='transport',
        last_price=91.6,
        change_percent=-0.35,
        volume=612_880,
    ),
    Instrument(
        symbol='ENRG',
        name='Energo Utilities',
        sector='energy',
        last_price=77.42,
        change_percent=1.02,
        volume=2_004_310,
    ),
    Instrument(
        symbol='FRST',
        name='First Harvest Foods',
        sector='consumer',
        last_price=18.55,
        change_percent=-2.71,
        volume=5_440_900,
    ),
    Instrument(
        symbol='HLTH',
        name='Healthline Medical',
        sector='healthcare',
        last_price=203.18,
        change_percent=0.24,
        volume=430_770,
    ),
    Instrument(
        symbol='IRNS',
        name='Ironside Steel',
        sector='industrial',
        last_price=45.02,
        change_percent=-1.09,
        volume=1_880_050,
    ),
    Instrument(
        symbol='JADE',
        name='Jade Pharma',
        sector='healthcare',
        last_price=312.77,
        change_percent=3.41,
        volume=302_140,
    ),
    Instrument(
        symbol='KRNL',
        name='Kernel Systems',
        sector='technology',
        last_price=126.84,
        change_percent=1.67,
        volume=2_771_900,
    ),
)

_BY_SYMBOL = {instrument.symbol: instrument for instrument in FIXTURE_INSTRUMENTS}


def _dataset(dataset: tuple[Instrument, ...] | list[Instrument] | None) -> dict[str, Instrument]:
    if dataset is None:
        return _BY_SYMBOL
    return {instrument.symbol: instrument for instrument in dataset}


def find_instrument(
    symbol: str,
    *,
    dataset: tuple[Instrument, ...] | list[Instrument] | None = None,
) -> Instrument:
    """One instrument of the dataset.

    Raises NotFound when the symbol is unknown. The symbol is matched exactly,
    after upper-casing and trimming.
    """
    key = str(symbol).strip().upper()
    if not key:
        raise Refused('a symbol is required')
    instruments = _dataset(dataset)
    try:
        return instruments[key]
    except KeyError:
        raise NotFound(f'Unknown symbol: {symbol!r}') from None


def research(
    query: ResearchQuery,
    *,
    dataset: tuple[Instrument, ...] | list[Instrument] | None = None,
) -> ResearchNote:
    """Research one symbol and return a labelled answer."""
    instrument = find_instrument(query.symbol, dataset=dataset)
    direction = 'up' if instrument.change_percent >= 0 else 'down'
    return ResearchNote(
        symbol=instrument.symbol,
        name=instrument.name,
        sector=instrument.sector,
        last_price=instrument.last_price,
        change_percent=instrument.change_percent,
        volume=instrument.volume,
        currency=instrument.currency,
        horizon_days=query.horizon_days,
        source=instrument.source,
        summary=(
            f'{instrument.name} ({instrument.symbol}) is in the {instrument.sector} sector. '
            f'The fixture price is {instrument.last_price} {instrument.currency}, '
            f'{direction} {abs(instrument.change_percent)} percent on the fixture data.'
        ),
    )


def research_many(
    symbols: list[str],
    *,
    dataset: tuple[Instrument, ...] | list[Instrument] | None = None,
) -> list[ResearchNote]:
    """Research several symbols. An unknown symbol raises NotFound."""
    return [
        research(ResearchQuery(symbol=symbol), dataset=dataset)
        for symbol in symbols
    ]


def research_report(
    symbols: list[str],
    *,
    dataset: tuple[Instrument, ...] | list[Instrument] | None = None,
) -> dict[str, Any]:
    """A research report over several symbols.

    The report is labelled as research and states that the prices are simulated.
    """
    notes = research_many(symbols, dataset=dataset)
    by_sector: dict[str, int] = {}
    for note in notes:
        by_sector[note.sector] = by_sector.get(note.sector, 0) + 1
    return {
        'label': RESEARCH_LABEL,
        'kind': 'research_report',
        'generated_from': DATA_SOURCE,
        'symbols': [note.symbol for note in notes],
        'notes': [note.model_dump(mode='json') for note in notes],
        'sector_counts': by_sector,
        'simulation': True,
        'real_money': False,
        'live_broker': False,
        'disclaimer': (
            'Research over an offline fixture dataset. The prices are simulated, '
            'not a market feed. No order can be placed and no money can move.'
        ),
    }


__all__ = [
    'DATA_SOURCE',
    'FIXTURE_INSTRUMENTS',
    'RESEARCH_LABEL',
    'Instrument',
    'ResearchNote',
    'ResearchQuery',
    'find_instrument',
    'research',
    'research_many',
    'research_report',
]
