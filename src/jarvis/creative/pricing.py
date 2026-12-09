"""The price of a generation, and where that price came from.

A cost figure that nobody can trace is a guess wearing a number. Every price
this project charges carries the vendor it belongs to, the model it belongs to,
the unit the vendor publishes it in, the page it was read from and the date it
was read. When a vendor publishes no price, the price is unknown and the
transport says so rather than inventing a number.

The figures here were read from the vendors' own pricing pages on 2026-12-07.
They are a planning ceiling, not an invoice: the price a real request is
billed at is the provider's rate at the time of the request.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Pricing(BaseModel):
    """One published price, with its provenance."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    #: The vendor that publishes this price.
    vendor: str

    #: The model or API the price belongs to.
    model: str

    #: The price, in the currency below.
    price: float = Field(gt=0)

    currency: str = 'USD'

    #: The unit the vendor publishes the price in: "per 1 count (one image)",
    #: "per 1K characters", "per minute".
    unit: str

    #: The page the price was read from.
    source_url: str

    #: The date the page was read.
    as_of: str

    #: What the vendor says about a free tier, when it says anything.
    free_tier: str = ''

    #: Anything that has to be said about this figure.
    note: str = ''

    def describe(self) -> str:
        """One line that says what this costs and where the figure came from."""
        return (
            f'{self.vendor} {self.model}: {self.price:.4f} {self.currency} {self.unit} '
            f'(read {self.as_of} from {self.source_url})'
        )
