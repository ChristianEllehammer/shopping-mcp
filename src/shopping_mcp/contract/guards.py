"""Cart writes are off until the human switches them on: SHOPPING_ALLOW_CART_WRITES=1.

This is the one place that decides. Discovery shows the capability as unavailable while it is
off, the write tools refuse, and `cart_write` never reaches a provider. Even when on, the only
write is absolute cart quantities. Nothing here, or anywhere, can order or pay (ADR 0001).
"""

from __future__ import annotations

import os

from shopping_mcp.contract.provider import Provider
from shopping_mcp.contract.states import Availability, Capability, CapabilityStatus, Outcome

ENV = "SHOPPING_ALLOW_CART_WRITES"
OFF_TEXT = f"Ændringer af kurven er slået fra. Slå dem til med {ENV}=1."


def cart_writes_enabled() -> bool:
    return os.environ.get(ENV, "").strip().lower() in {"1", "true", "yes", "on"}


def guarded(status: dict[Capability, CapabilityStatus]) -> dict[Capability, CapabilityStatus]:
    """Capabilities as the human may use them: cart writes read as unavailable while off."""
    result = dict(status)
    cart = result.get(Capability.CART_WRITES)
    if cart and cart.availability is Availability.SUPPORTED and not cart_writes_enabled():
        result[Capability.CART_WRITES] = CapabilityStatus(Availability.UNAVAILABLE, OFF_TEXT)
    return result


async def cart_write(provider: Provider, items: dict[str, int]) -> Outcome[dict[str, int]]:
    """The only way to reach `Provider.set_quantities`."""
    if not cart_writes_enabled():
        return Outcome.unavailable(OFF_TEXT)
    return await provider.set_quantities(items)
