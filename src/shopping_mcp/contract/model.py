"""One shape for what a provider sells: identity, variant and offer.

A product (identity) can have variants (size, colour), and each seller has an offer for it with
a price, a condition, stock and shipping. Grocery facts (unit price, offer text) are an optional
extension. Money is Decimal in the market's currency, consumer price with VAT (moms) unless the
market says otherwise. The market is configuration, not architecture.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from shopping_mcp.contract.states import Unknown


@dataclass(frozen=True)
class Market:
    country: str = "DK"
    currency: str = "DKK"
    vat_included: bool = True  # pris inkl. moms: what a Danish consumer pays


class Condition(StrEnum):
    NEW = "new"
    USED = "used"
    REFURBISHED = "refurbished"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Provenance:
    provider: str
    source: str  # "store-api", "feed", "fixture": where the data came from
    observed_at: datetime  # when we saw it. Prices change: never show them without a date.
    url: str | None = None


@dataclass(frozen=True)
class Identifiers:
    gtin: str | None = None  # GTIN/EAN as the provider wrote it (checked in matching.py)
    mpn: str | None = None  # the maker's part number (varenummer hos producenten)
    sku: str | None = None  # the merchant's own number (varenummer hos butikken)
    other_gtins: tuple[str, ...] = ()  # more GTINs on the same listing: the EAN is ambiguous

    @property
    def gtins(self) -> set[str]:
        return {g for g in (self.gtin, *self.other_gtins) if g}


@dataclass(frozen=True)
class Attribute:
    name: str  # "farve", "lagerplads", "størrelse"
    value: str | Decimal | bool
    unit: str | None = None  # "GB", "cm", "ml"


@dataclass(frozen=True)
class Component:
    """One part of a bundle (kombipakke), by number or, failing that, by name only."""

    gtin: str | None = None
    mpn: str | None = None
    name: str | None = None
    quantity: int = 1

    @property
    def verified(self) -> bool:
        """Known by a number. A name alone proves nothing about the contents (docs/adr/0021)."""
        from shopping_mcp.contract.matching import valid_gtin  # matching imports this module

        return valid_gtin(self.gtin) or bool(self.mpn and self.mpn.strip())


@dataclass(frozen=True)
class Identity:
    """The product itself, whoever sells it."""

    name: str
    brand: str | None = None
    ids: Identifiers = field(default_factory=Identifiers)
    attributes: tuple[Attribute, ...] = ()
    components: tuple[Component, ...] = ()  # set only for a bundle

    @property
    def is_bundle(self) -> bool:
        return bool(self.components)


@dataclass(frozen=True)
class Variant:
    """One size, colour or pack of the identity."""

    id: str
    label: str | None = None
    ids: Identifiers = field(default_factory=Identifiers)
    attributes: tuple[Attribute, ...] = ()


@dataclass(frozen=True)
class GroceryFacts:
    """The grocery extension. Everything is optional."""

    size: str | None = None  # "1 l", "400 g"
    unit_price: Decimal | None = None  # pris pr. enhed
    unit: str | None = None  # "kg", "l", "stk"
    on_offer: bool = False
    offer_text: str | None = None
    before_price: Decimal | None = None
    offer_until: date | None = None
    category: str | None = None
    campaign: str | None = None
    max_per_order: int | None = None
    price_over_limit: Decimal | None = None


class ShippingScope(StrEnum):
    """Whether one shipping charge covers all of a merchant's items in an order."""

    PER_ORDER = "per_order"  # the provider says so: charged once per merchant
    PER_OFFER = "per_offer"  # the provider says each offer carries its own charge
    UNSTATED = "unstated"  # not said: counted per offer and flagged (docs/adr/0021)


@dataclass(frozen=True)
class Offer:
    provider: str
    offer_id: str  # the provider's own id: what the cart takes
    identity: Identity
    price: Decimal | Unknown  # per piece, in market.currency
    provenance: Provenance
    variant: Variant | None = None
    condition: Condition = Condition.UNKNOWN
    market: Market = field(default_factory=Market)
    in_stock: bool | Unknown = field(default_factory=lambda: Unknown("Lager er ikke oplyst."))
    shipping_cost: Decimal | Unknown = field(
        default_factory=lambda: Unknown("Fragt er ikke oplyst.")
    )
    delivery_days: int | Unknown = field(
        default_factory=lambda: Unknown("Leveringstid er ikke oplyst.")
    )
    url: str | None = None
    grocery: GroceryFacts | None = None
    merchant: str | None = None  # who sells it (id or name), when the provider says
    shipping_scope: ShippingScope = ShippingScope.UNSTATED

    @property
    def ids(self) -> Identifiers:
        """The variant's numbers where it has them, the product's for the rest."""
        base, v = self.identity.ids, self.variant.ids if self.variant else Identifiers()
        if v.gtin:
            return Identifiers(v.gtin, v.mpn or base.mpn, v.sku or base.sku, v.other_gtins)
        return Identifiers(base.gtin, v.mpn or base.mpn, v.sku or base.sku, base.other_gtins)


def stated_currency(offer: Offer) -> str:
    """The offer's currency, or "" when it is missing or only spaces."""
    return (offer.market.currency or "").strip()


@dataclass(frozen=True)
class Wanted:
    """What the human is looking for: words and, when known, exact numbers."""

    text: str
    quantity: int = 1
    gtin: str | None = None
    mpn: str | None = None
    brand: str | None = None
    condition: Condition = Condition.NEW
    attributes: tuple[Attribute, ...] = ()
    components: tuple[Component, ...] = ()  # set when the human wants a particular bundle


@dataclass(frozen=True)
class DeliveryTerms:
    shipping_cost: Decimal | Unknown = field(
        default_factory=lambda: Unknown("Fragt er ikke oplyst.")
    )
    free_shipping_from: Decimal | None = None  # fri fragt fra dette beløb
    minimum_order: Decimal | None = None
    delivery_days: int | Unknown = field(
        default_factory=lambda: Unknown("Leveringstid er ikke oplyst.")
    )
    note: str | None = None
    other_fees: dict[str, Decimal] = field(default_factory=dict)
    home_delivery: bool | None = None
    delivery_mode: str | None = None
    pickup_store: str | None = None
    delivery_day: date | None = None


def with_components(offer: Offer, components: tuple[Component, ...]) -> Offer:
    """The same offer, declared to be a bundle with these contents."""
    return replace(offer, identity=replace(offer.identity, components=tuple(components)))


@dataclass(frozen=True)
class OrderSummary:
    provider: str
    id: str
    status: str
    total: Decimal | Unknown
    placed_at: datetime | None = None
