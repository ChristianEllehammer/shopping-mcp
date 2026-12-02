"""A fake provider with synthetic data: for demos, and for the contract tests every provider passes.

It answers from `fixtures/demo.json`, which holds no real shop, price or product number. It is
read-only, makes no network call and has no login. Switch it on in the server with
SHOPPING_ENABLE_DEMO_PROVIDERS=1.
"""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from shopping_mcp.contract import guards
from shopping_mcp.contract.model import (
    Attribute,
    Condition,
    DeliveryTerms,
    GroceryFacts,
    Identifiers,
    Identity,
    Offer,
    OrderSummary,
    Provenance,
    Variant,
)
from shopping_mcp.contract.provider import Provider
from shopping_mcp.contract.states import (
    Availability,
    Capability,
    CapabilityStatus,
    Outcome,
    Unknown,
)

FIXTURE = Path(__file__).parent / "fixtures" / "demo.json"
ENV = "SHOPPING_ENABLE_DEMO_PROVIDERS"


def _fact(raw: Any, convert=lambda x: x, reason: str = "Ikke oplyst.") -> Any:
    """Fixture value to model value: the string "unknown" (or null) is Unknown, never 0."""
    return Unknown(reason) if raw in (None, "unknown") else convert(raw)


def load() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _offer(provider: str, raw: dict[str, Any], seen: datetime) -> Offer:
    ids = Identifiers(
        raw.get("gtin"), raw.get("mpn"), raw.get("sku"), tuple(raw.get("other_gtins", ()))
    )
    attrs = tuple(
        Attribute(a["name"], a["value"], a.get("unit")) for a in raw.get("attributes", ())
    )
    g = raw.get("grocery")
    grocery = None
    if g:
        grocery = GroceryFacts(
            size=g.get("size"),
            unit_price=Decimal(g["unit_price"]) if g.get("unit_price") else None,
            unit=g.get("unit"),
            on_offer=g.get("on_offer", False),
            offer_text=g.get("offer_text"),
            category=g.get("category"),
        )
    return Offer(
        provider=provider,
        offer_id=raw["offer_id"],
        identity=Identity(raw["name"], raw.get("brand"), ids, attrs),
        variant=Variant(raw["offer_id"], None, Identifiers(sku=raw.get("sku"))),
        price=_fact(raw["price"], Decimal, "Pris er ikke oplyst."),
        provenance=Provenance(provider, "fixture", seen),
        condition=Condition(raw.get("condition", "unknown")),
        in_stock=_fact(raw.get("in_stock"), bool, "Lager er ikke oplyst."),
        shipping_cost=_fact(raw.get("shipping_cost"), Decimal, "Fragt er ikke oplyst."),
        delivery_days=_fact(raw.get("delivery_days"), int, "Leveringstid er ikke oplyst."),
        grocery=grocery,
    )


class FakeProvider(Provider):
    def __init__(self, key: str, data: dict[str, Any] | None = None, writable: bool = False):
        fixture = data or load()
        spec = fixture["providers"][key]
        seen = datetime.fromisoformat(fixture["observed_at"])
        self.name, self.label = key, spec["label"]
        self.spec, self.writable = spec, writable
        self.offer_list = [_offer(key, o, seen) for o in spec["offers"]]
        self.cart: dict[str, int] = {}
        self.calls: list[str] = []  # every capability method called, for the tests

    def _down(self, cap: Capability) -> bool:
        return cap.value in self.spec.get("unavailable", ())

    def capabilities(self) -> dict[Capability, CapabilityStatus]:
        spec, status = self.spec, {}
        for cap in (Capability.CATALOG_SEARCH, Capability.EXACT_LOOKUP, Capability.OFFERS):
            status[cap] = CapabilityStatus(Availability.SUPPORTED)
        status[Capability.DELIVERY_INFO] = CapabilityStatus(
            Availability.SUPPORTED if spec.get("terms") else Availability.UNSUPPORTED
        )
        for cap in Capability:
            if self._down(cap):
                status[cap] = CapabilityStatus(Availability.UNAVAILABLE, f"{self.label} er nede.")
        if Capability.ORDER_READS.value in spec.get("needs_auth", ()):
            status[Capability.ORDER_READS] = CapabilityStatus(
                Availability.NEEDS_AUTHORIZATION, "Log ind for at se dine ordrer."
            )
        status[Capability.CART_WRITES] = CapabilityStatus(
            Availability.SUPPORTED if self.writable else Availability.UNSUPPORTED
        )
        return {c: status.get(c, CapabilityStatus(Availability.UNSUPPORTED)) for c in Capability}

    def _gate(self, cap: Capability, method: str) -> Outcome | None:
        self.calls.append(method)
        state = self.capabilities()[cap]
        if state.availability is Availability.SUPPORTED:
            return None
        return Outcome(state.availability, None, state.reason or "Understøttes ikke.")

    async def search(self, query: str, limit: int = 10) -> Outcome[list[Offer]]:
        if blocked := self._gate(Capability.CATALOG_SEARCH, "search"):
            return blocked
        words = query.lower().split()
        hits = [
            o
            for o in self.offer_list
            if all(w in f"{o.identity.brand} {o.identity.name}".lower() for w in words)
        ]
        return Outcome.ok(hits[:limit])

    async def lookup(self, ids: Identifiers) -> Outcome[list[Offer]]:
        if blocked := self._gate(Capability.EXACT_LOOKUP, "lookup"):
            return blocked
        wanted = ids.gtins | {x for x in (ids.mpn, ids.sku) if x}
        found = [
            o
            for o in self.offer_list
            if wanted & (o.ids.gtins | {x for x in (o.ids.mpn, o.ids.sku) if x})
        ]
        return Outcome.ok(found)

    async def offers(self, limit: int = 25, category: str | None = None) -> Outcome[list[Offer]]:
        if blocked := self._gate(Capability.OFFERS, "offers"):
            return blocked
        deals = [o for o in self.offer_list if o.grocery and o.grocery.on_offer]
        return Outcome.ok(deals[:limit])

    async def delivery_terms(self) -> Outcome[DeliveryTerms]:
        if blocked := self._gate(Capability.DELIVERY_INFO, "delivery_terms"):
            return blocked
        t = self.spec["terms"]
        free = t.get("free_shipping_from")
        minimum = t.get("minimum_order")
        return Outcome.ok(
            DeliveryTerms(
                shipping_cost=_fact(t.get("shipping_cost"), Decimal, "Fragt er ikke oplyst."),
                free_shipping_from=Decimal(free) if free else None,
                minimum_order=Decimal(minimum) if minimum else None,
                delivery_days=_fact(t.get("delivery_days"), int, "Leveringstid er ikke oplyst."),
            )
        )

    async def orders(self, limit: int = 10) -> Outcome[list[OrderSummary]]:
        if blocked := self._gate(Capability.ORDER_READS, "orders"):
            return blocked
        return Outcome.ok([])

    async def set_quantities(self, items: dict[str, int]) -> Outcome[dict[str, int]]:
        if blocked := self._gate(Capability.CART_WRITES, "set_quantities"):
            return blocked
        if not guards.cart_writes_enabled():
            return Outcome.unavailable(guards.OFF_TEXT)
        self.cart.update(items)
        self.cart = {k: v for k, v in self.cart.items() if v}
        return Outcome.ok(dict(self.cart))


def demo_providers() -> dict[str, FakeProvider]:
    return {key: FakeProvider(key) for key in load()["providers"]}
