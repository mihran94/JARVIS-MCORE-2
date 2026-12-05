"""The Unavailable sentinel: a measured fact that could not be established.

A missing measurement is a *value*, not an absence. It must never be reported as
zero, because "the GPU has 0 bytes of VRAM" and "we could not read the VRAM" are
completely different statements, and only one of them is safe to act on.

The sentinel is a singleton, compares equal only to itself, is falsy in a boolean
context and refuses to take part in arithmetic or ordering comparisons, so a
careless min(value, 4) fails loudly instead of quietly turning "unknown" into a
number.
"""

from __future__ import annotations

from typing import Any, ClassVar

from pydantic import GetCoreSchemaHandler
from pydantic_core import core_schema


class Unavailable:
    """A fact that could not be measured.

    Use the shared UNAVAILABLE instance rather than constructing new ones. The
    class is exported so type annotations can name it.
    """

    _instance: ClassVar[Unavailable | None] = None

    def __new__(cls) -> Unavailable:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __bool__(self) -> bool:
        return False

    def __repr__(self) -> str:
        return 'Unavailable'

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Unavailable)

    def __hash__(self) -> int:
        return hash('jarvis.hardware.Unavailable')

    def __reduce__(self) -> tuple[Any, ...]:
        return (Unavailable, ())

    @classmethod
    def __get_pydantic_core_schema__(cls, source_type: Any, handler: GetCoreSchemaHandler) -> core_schema.CoreSchema:
        """Serialise as the literal string unavailable in JSON, never as a number."""
        return core_schema.no_info_plain_validator_function(
            cls._validate,
            serialization=core_schema.plain_serializer_function_ser_schema(
                lambda _value: "unavailable",
                return_schema=core_schema.str_schema(),
                when_used='json',
            ),
        )

    @classmethod
    def _validate(cls, value: Any) -> Unavailable:
        if isinstance(value, Unavailable):
            return value
        raise ValueError('value is not an Unavailable measurement')


#: The single shared instance of the sentinel.
UNAVAILABLE = Unavailable()


def is_unavailable(value: object) -> bool:
    """True when the value is the Unavailable sentinel.

    Always use this instead of a truthiness test: Unavailable is falsy, and a
    falsy check would silently treat an unknown measurement as a zero.
    """
    return isinstance(value, Unavailable)


__all__ = ['UNAVAILABLE', 'Unavailable', 'is_unavailable']
