"""The vocabulary every provider shares: capabilities, their four states and unknown values.

Four things a caller must be able to tell apart (docs/adr/0020):
- unsupported: this provider can never do it;
- unavailable: it can, but not right now (the site is down, the feature is switched off);
- needs_authorization: it can, once the human has logged in;
- supported, with an empty result: it worked and found nothing.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Capability(StrEnum):
    CATALOG_SEARCH = "catalog_search"  # find offers by words
    EXACT_LOOKUP = "exact_lookup"  # find offers by GTIN/EAN, MPN or merchant SKU
    OFFERS = "offers"  # current offers and campaigns
    DELIVERY_INFO = "delivery_info"  # shipping cost, minimum order, delivery time
    ORDER_READS = "order_reads"  # the human's own past orders (needs a login)
    CART_WRITES = "cart_writes"  # set quantities in the cart. Guarded: off by default
    GROCERY = "grocery"  # extension: recipes and nutrition (unit prices live on the offer)


class Availability(StrEnum):
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    UNAVAILABLE = "unavailable"
    NEEDS_AUTHORIZATION = "needs_authorization"


@dataclass(frozen=True)
class CapabilityStatus:
    availability: Availability
    reason: str | None = None  # in Danish, for the human


@dataclass(frozen=True)
class Unknown:
    """A fact the provider did not tell us. Never 0, never "in stock", never "free"."""

    reason: str | None = None

    def __bool__(self) -> bool:  # `if cost:` on an unknown must not read as a yes or a zero
        raise TypeError("Unknown has no truth value: test `is_known()` first")


def is_known(value: object) -> bool:
    return not isinstance(value, Unknown)


@dataclass
class Outcome[T]:
    """What a capability call returns: a state, and a value only when it is supported.
    `Outcome.ok([])` is a success with nothing found, which is not the same as unsupported."""

    availability: Availability
    value: T | None = None
    reason: str | None = None

    @classmethod
    def ok(cls, value: T) -> Outcome[T]:
        return cls(Availability.SUPPORTED, value)

    @classmethod
    def unsupported(cls, reason: str | None = None) -> Outcome[T]:
        return cls(Availability.UNSUPPORTED, None, reason or "Understøttes ikke af denne kilde.")

    @classmethod
    def unavailable(cls, reason: str) -> Outcome[T]:
        return cls(Availability.UNAVAILABLE, None, reason)

    @classmethod
    def needs_authorization(cls, reason: str) -> Outcome[T]:
        return cls(Availability.NEEDS_AUTHORIZATION, None, reason)

    @property
    def is_ok(self) -> bool:
        return self.availability is Availability.SUPPORTED

    @property
    def is_empty(self) -> bool:
        """A success that found nothing. False for every state that is not a success."""
        return self.is_ok and not self.value
