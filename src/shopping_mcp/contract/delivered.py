"""Delivered price: what the human pays for an offer, goods plus shipping (docs/adr/0021)."""

from __future__ import annotations

from decimal import Decimal

from shopping_mcp.contract.model import Offer, ShippingScope
from shopping_mcp.contract.states import Unknown, is_known


def delivered_price(offer: Offer) -> Decimal | Unknown:
    """Price plus shipping per piece. Unknown when either is unknown: never price alone."""
    if not is_known(offer.price):
        return Unknown("Pris er ikke oplyst.")
    if not is_known(offer.shipping_cost):
        return Unknown("Fragt er ikke oplyst: den leverede pris kan ikke beregnes.")
    return offer.price + offer.shipping_cost


def merchant_of(offer: Offer) -> str:
    """Who charges the shipping. An offer without a merchant counts as its own."""
    return f"{offer.provider}/{offer.merchant or offer.offer_id}"


def by_merchant(offers: list[Offer]) -> dict[str, list[Offer]]:
    found: dict[str, list[Offer]] = {}
    for offer in offers:
        found.setdefault(merchant_of(offer), []).append(offer)
    return found


def merchant_shipping(offers: list[Offer]) -> tuple[Decimal | Unknown, list[str]]:
    """Shipping for one offer per basket line, with the caveats in Danish: once per merchant
    only when every offer says it is charged per order, else once per line."""
    if not all(is_known(o.shipping_cost) for o in offers):
        return Unknown("Fragt er ikke oplyst."), []
    total, flags = Decimal(0), []
    for name, own in by_merchant(offers).items():
        if all(o.shipping_scope is ShippingScope.PER_ORDER for o in own):
            total += max(o.shipping_cost for o in own)  # one charge for the whole order
            continue
        total += sum((o.shipping_cost for o in own), Decimal(0))
        if len(own) > 1 and any(o.shipping_scope is ShippingScope.UNSTATED for o in own):
            flags.append(
                f"Fragt hos {name} er regnet pr. tilbud: kilden oplyser ikke, om den "
                "deles. Totalen kan være for høj."
            )
    return total, flags
