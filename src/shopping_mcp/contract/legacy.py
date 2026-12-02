"""The grocery stores seen through the contract. The Store classes are unchanged.

`LegacyProvider(store)` turns a `stores.Store` into a `Provider`: Product becomes Offer, a store
error becomes one of the four states, and a missing method (NotImplementedError) becomes
"unsupported". Shipping and stock that a store does not state stay Unknown.
"""

from __future__ import annotations

import dataclasses
import logging
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from shopping_mcp import stores as registry
from shopping_mcp.contract import guards
from shopping_mcp.contract.model import (
    Condition,
    DeliveryTerms,
    GroceryFacts,
    Identifiers,
    Identity,
    Market,
    Offer,
    OrderSummary,
    Provenance,
)
from shopping_mcp.contract.provider import Provider
from shopping_mcp.contract.states import (
    Availability,
    Capability,
    CapabilityStatus,
    Outcome,
    Unknown,
)
from shopping_mcp.match import get

log = logging.getLogger(__name__)

# What a store can never do, known from its adapter (REMA 1000 has no order history).
NEVER = {"rema1000": {Capability.ORDER_READS}}
# What needs the human's login before it works, per store (from the adapters: nemlig's search
# and BilkaToGo's whole assortment follow the account; nemlig's offers and REMA's search do not).
C = Capability
LOGIN = {C.ORDER_READS, C.CART_WRITES, C.DELIVERY_INFO}  # the default for any other store
NEEDS_LOGIN = {
    "nemlig": {C.CATALOG_SEARCH, *LOGIN},
    "bilkatogo": {C.CATALOG_SEARCH, C.OFFERS, C.GROCERY, *LOGIN},
    # Pickup notes/terms are public; unknown fees and login-only times stay unknown.
    "rema1000": {C.CART_WRITES},
}
SHIPPING = "Fragt afhænger af kurven og leveringstiden: se leveringsinfo."


def to_offer(store: str, p: Any, seen: datetime) -> Offer:
    def num(key: str) -> Decimal | None:
        v = get(p, key)
        return Decimal(str(v)) if v is not None else None

    grocery = GroceryFacts(
        size=get(p, "size"),
        unit_price=num("unit_price"),
        unit=get(p, "unit"),
        on_offer=bool(get(p, "on_offer")),
        offer_text=get(p, "offer_text"),
        before_price=num("before_price"),
        offer_until=get(p, "offer_until"),
        category=get(p, "category"),
        campaign=get(p, "campaign"),
        max_per_order=get(p, "max_per_order"),
        price_over_limit=num("price_over_limit"),
    )
    available = get(p, "available")
    return Offer(
        provider=store,
        offer_id=str(get(p, "id")),
        identity=Identity(str(get(p, "name")), get(p, "brand"), Identifiers(gtin=get(p, "ean"))),
        price=num("price") if get(p, "price") is not None else Unknown("Pris er ikke oplyst."),
        provenance=Provenance(store, "store-api", seen),
        condition=Condition.NEW,  # a grocery store sells new goods
        market=Market(),
        in_stock=Unknown("Lager er ikke oplyst.") if available is None else bool(available),
        shipping_cost=Unknown(SHIPPING),
        grocery=grocery,
    )


class LegacyProvider(Provider):
    def __init__(self, store: registry.Store):
        self.store = store
        self.name = store.name
        self.label = registry.LABELS.get(store.name, store.name)

    def capabilities(self) -> dict[Capability, CapabilityStatus]:
        out = {}
        never = NEVER.get(self.name, set())
        logged_in = registry.has_login(self.name)
        for cap in Capability:
            if cap in never or cap is Capability.EXACT_LOOKUP:
                out[cap] = CapabilityStatus(Availability.UNSUPPORTED)
            elif cap in NEEDS_LOGIN.get(self.name, LOGIN) and not logged_in:
                text = f"Kræver login: shopping-mcp login {self.name}"
                out[cap] = CapabilityStatus(Availability.NEEDS_AUTHORIZATION, text)
            else:
                out[cap] = CapabilityStatus(Availability.SUPPORTED)
        return out

    async def _run(self, make, convert) -> Outcome:
        try:
            return Outcome.ok(convert(await make()))
        except NotImplementedError:
            return Outcome.unsupported(f"{self.label} kan ikke det endnu.")
        except registry.StoreError as exc:
            text = str(exc)
            if "login" in text.lower() or "udløbet" in text:
                return Outcome.needs_authorization(text)
            return Outcome.unavailable(text)
        except Exception as exc:
            log.exception("%s failed", self.name, exc_info=exc)
            return Outcome.unavailable(f"{self.label}: uventet fejl ({type(exc).__name__}).")

    async def search(self, query: str, limit: int = 10) -> Outcome[list[Offer]]:
        seen = datetime.now(UTC)
        return await self._run(
            lambda: self.store.search(query, limit),
            lambda ps: [to_offer(self.name, p, seen) for p in ps],
        )

    async def offers(self, limit: int = 25, category: str | None = None) -> Outcome[list[Offer]]:
        seen = datetime.now(UTC)
        return await self._run(
            lambda: self.store.offers(limit, category),
            lambda ps: [to_offer(self.name, p, seen) for p in ps],
        )

    async def delivery_terms(self) -> Outcome[DeliveryTerms]:
        from shopping_mcp.compare import _day

        try:
            info = await self.store.delivery_info()
        except (NotImplementedError, registry.StoreError):
            info = None

        def convert(t: Any) -> DeliveryTerms:
            fee = get(t, "delivery_fee")
            return DeliveryTerms(
                shipping_cost=Decimal(str(fee)) if fee is not None else Unknown(SHIPPING),
                minimum_order=get(t, "minimum_order"),
                other_fees=get(t, "other_fees") or {},
                home_delivery=get(t, "home_delivery"),
                delivery_mode=get(t, "delivery_mode"),
                pickup_store=get(t, "pickup_store"),
                note=get(info, "note") if info is not None else None,
                delivery_day=_day(info),
            )

        return await self._run(self.store.terms, convert)

    async def orders(self, limit: int = 10) -> Outcome[list[OrderSummary]]:
        def convert(orders: list[Any]) -> list[OrderSummary]:
            return [
                OrderSummary(
                    self.name,
                    str(get(o, "id")),
                    str(get(o, "status")),
                    Decimal(str(get(o, "total"))),
                    get(o, "placed_at"),
                )
                for o in orders
            ]

        return await self._run(lambda: self.store.orders(limit), convert)

    async def set_quantities(self, items: dict[str, int]) -> Outcome[dict[str, int]]:
        if (
            not guards.cart_writes_enabled()
        ):  # the gate sits here too, not only in guards.cart_write
            return Outcome.unavailable(guards.OFF_TEXT)

        def convert(results: list[Any]) -> dict[str, int]:
            return {str(get(r, "product_id")): get(r, "applied") or 0 for r in results}

        return await self._run(lambda: self.store.set_quantities(items), convert)

    async def recipes(self, query: str, limit: int = 5) -> Outcome[list[dict]]:
        return await self._run(lambda: self.store.recipes(query, limit), _dicts)

    async def nutrition(self, ids: list[str]) -> Outcome[list[dict]]:
        return await self._run(lambda: self.store.nutrition(ids), _dicts)


def _dicts(items: list[Any]) -> list[dict]:
    return [dataclasses.asdict(i) if dataclasses.is_dataclass(i) else dict(i) for i in items]
