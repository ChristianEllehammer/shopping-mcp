"""The provider contract: capability groups instead of one operation list for everyone.

A provider is any source of offers: a grocery store, a webshop, a feed. It says what it can do
(`capabilities()`), and every capability method has a safe default, "unsupported", so a read-only
webshop implements only what it has. There is no method for checkout, payment, credit, order
placement, refunds or arbitrary HTTP, and none may be added (tests/test_safety.py).

The only write is `set_quantities` (CART_WRITES): optional, and refused by `guards` unless the
human switched cart writes on.
"""

from __future__ import annotations

from shopping_mcp.contract.model import (
    DeliveryTerms,
    Identifiers,
    Market,
    Offer,
    OrderSummary,
)
from shopping_mcp.contract.states import Capability, CapabilityStatus, Outcome

# The complete list of operations a provider may have. The safety test compares against it.
OPERATIONS: dict[Capability, tuple[str, ...]] = {
    Capability.CATALOG_SEARCH: ("search",),
    Capability.EXACT_LOOKUP: ("lookup",),
    Capability.OFFERS: ("offers",),
    Capability.DELIVERY_INFO: ("delivery_terms",),
    Capability.ORDER_READS: ("orders",),
    Capability.CART_WRITES: ("set_quantities",),
    Capability.GROCERY: ("recipes", "nutrition"),
}
METHODS = frozenset(m for ms in OPERATIONS.values() for m in ms)


class Provider:
    """Base class. Override the methods the provider has and say so in `capabilities()`."""

    name: str
    label: str
    market: Market = Market()

    def capabilities(self) -> dict[Capability, CapabilityStatus]:
        """Every capability with its state. Anything left out counts as unsupported."""
        raise NotImplementedError

    async def search(self, query: str, limit: int = 10) -> Outcome[list[Offer]]:
        return Outcome.unsupported()

    async def lookup(self, ids: Identifiers) -> Outcome[list[Offer]]:
        """Offers whose GTIN, MPN or SKU equals `ids`. Found nothing is `Outcome.ok([])`."""
        return Outcome.unsupported()

    async def offers(self, limit: int = 25, category: str | None = None) -> Outcome[list[Offer]]:
        return Outcome.unsupported()

    async def delivery_terms(self) -> Outcome[DeliveryTerms]:
        return Outcome.unsupported()

    async def orders(self, limit: int = 10) -> Outcome[list[OrderSummary]]:
        return Outcome.unsupported()

    async def set_quantities(self, items: dict[str, int]) -> Outcome[dict[str, int]]:
        """Set absolute quantities (0 removes). Only ever called through guards.cart_write."""
        return Outcome.unsupported()

    async def recipes(self, query: str, limit: int = 5) -> Outcome[list[dict]]:
        return Outcome.unsupported()

    async def nutrition(self, ids: list[str]) -> Outcome[list[dict]]:
        return Outcome.unsupported()
