"""Delivered price: what the human pays for an offer, goods plus shipping (docs/adr/0021)."""

from __future__ import annotations

from decimal import Decimal

from shopping_mcp.contract.model import Offer
from shopping_mcp.contract.states import Unknown, is_known


def delivered_price(offer: Offer) -> Decimal | Unknown:
    """Price plus shipping per piece. Unknown when either is unknown: never price alone."""
    if not is_known(offer.price):
        return Unknown("Pris er ikke oplyst.")
    if not is_known(offer.shipping_cost):
        return Unknown("Fragt er ikke oplyst: den leverede pris kan ikke beregnes.")
    return offer.price + offer.shipping_cost
