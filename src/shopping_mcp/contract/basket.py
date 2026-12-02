"""Compare one shopping list across providers without pretending to know what we do not.

A basket is complete when every wanted item has an exact match (or an accepted substitute) that
is not known to be out of stock. Its total is known only when every price and the shipping are
known. Only a complete basket with a known total and no unknown stock is ranked. Anything else
is listed with the reasons, and is never called the cheapest (docs/adr/0020).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from shopping_mcp.contract.matching import MatchKind, match
from shopping_mcp.contract.model import DeliveryTerms, Offer, Wanted
from shopping_mcp.contract.states import Unknown, is_known


@dataclass
class BasketLine:
    wanted: Wanted
    status: str  # "exact", "substitute" or "missing"
    offer: Offer | None = None
    line_total: Decimal | Unknown = field(default_factory=lambda: Unknown("Ingen vare valgt."))
    notes: list[str] = field(default_factory=list)


@dataclass
class ProviderBasket:
    provider: str
    lines: list[BasketLine]
    items_total: Decimal | Unknown
    shipping: Decimal | Unknown
    total: Decimal | Unknown
    complete: bool  # every item has an acceptable offer that is not known to be sold out
    exact: bool  # ...and every match is exact, none a substitute
    unknowns: list[str]  # what is not known, in Danish
    missing: list[str]  # items with no acceptable offer
    unknown_stock: bool = False


@dataclass
class BasketComparison:
    ranked: list[str]  # complete baskets with a known total, cheapest first
    cheapest_complete: str | None
    baskets: dict[str, ProviderBasket]
    summary: str


def _cheapest(pool: list[tuple]) -> tuple:
    priced = [x for x in pool if is_known(x[1].price)]
    return min(priced, key=lambda x: x[1].price) if priced else pool[0]


def pick(wanted: Wanted, offers: list[Offer], allow_substitutes: bool) -> BasketLine:
    """The cheapest acceptable offer for one item. Exact beats a substitute at any price."""
    scored = [(match(wanted, o), o) for o in offers]
    kinds = (MatchKind.EXACT, MatchKind.SUBSTITUTABLE if allow_substitutes else None)
    for kind in filter(None, kinds):
        pool = [(m, o) for m, o in scored if m.kind is kind and o.in_stock is not False]
        if pool:
            m, o = _cheapest(pool)
            total = o.price * wanted.quantity if is_known(o.price) else o.price
            status = "exact" if kind is MatchKind.EXACT else "substitute"
            return BasketLine(wanted, status, o, total, list(m.reasons))
    notes = []
    if any(m.kind is not MatchKind.NONE and o.in_stock is False for m, o in scored):
        notes.append("Varen findes, men er ikke på lager.")
    if not allow_substitutes and any(m.kind is MatchKind.SUBSTITUTABLE for m, _ in scored):
        notes.append("Der er kun en mulig erstatning: den er ikke regnet med.")
    return BasketLine(wanted, "missing", None, Unknown("Varen blev ikke fundet."), notes)


def build(
    provider: str,
    wanted: list[Wanted],
    offers: list[list[Offer]],
    terms: DeliveryTerms | None = None,
    allow_substitutes: bool = False,
) -> ProviderBasket:
    lines = [pick(w, o, allow_substitutes) for w, o in zip(wanted, offers, strict=True)]
    return from_lines(provider, lines, terms)


def from_lines(
    provider: str, lines: list[BasketLine], terms: DeliveryTerms | None = None
) -> ProviderBasket:
    """Apply the same completeness and cost rules to pre-priced grocery lines."""
    found = [ln for ln in lines if ln.offer is not None]
    missing = [ln.wanted.text for ln in lines if ln.offer is None]
    unknowns: list[str] = []
    no_price = [ln.wanted.text for ln in found if not is_known(ln.line_total)]
    if no_price:
        unknowns.append("Pris mangler: " + ", ".join(no_price))
    no_stock = [ln.wanted.text for ln in found if not is_known(ln.offer.in_stock)]
    if no_stock:
        unknowns.append("Lagerstatus mangler: " + ", ".join(no_stock))
    complete = bool(lines) and not missing
    items_total: Decimal | Unknown = Unknown("Varerne er ikke komplette eller mangler pris.")
    if complete and not no_price:
        items_total = sum((ln.line_total for ln in found), Decimal(0))
    shipping = _shipping(items_total, terms, found)
    if is_known(items_total) and not is_known(shipping):
        unknowns.append("Fragt er ikke oplyst.")
    if is_known(items_total) and is_known(shipping):
        total: Decimal | Unknown = items_total + shipping
    else:
        total = Unknown("Totalen kan ikke beregnes: " + "; ".join(unknowns or ["varer mangler"]))
    return ProviderBasket(
        provider=provider,
        lines=lines,
        items_total=items_total,
        shipping=shipping,
        total=total,
        complete=complete,
        exact=complete and all(ln.status == "exact" for ln in lines),
        unknowns=unknowns,
        missing=missing,
        unknown_stock=bool(no_stock),
    )


def _shipping(
    items_total: Decimal | Unknown, terms: DeliveryTerms | None, found: list[BasketLine]
) -> Decimal | Unknown:
    if terms is not None:
        free = terms.free_shipping_from
        if free is not None and is_known(items_total) and items_total >= free:
            shipping = Decimal(0)
        else:
            shipping = terms.shipping_cost
        return (
            shipping + sum(terms.other_fees.values(), Decimal(0))
            if is_known(shipping)
            else shipping
        )
    costs = [ln.offer.shipping_cost for ln in found]
    if costs and all(is_known(c) for c in costs):
        return max(costs)
    return Unknown("Fragt er ikke oplyst.")


def compare(baskets: list[ProviderBasket]) -> BasketComparison:
    """Rank complete baskets with a known total and known stock. Nothing else is ranked."""
    rankable = [b for b in baskets if b.complete and is_known(b.total) and not b.unknown_stock]
    names = [b.provider for b in sorted(rankable, key=lambda b: b.total)]
    skipped = [b.provider for b in baskets if b.provider not in names]
    if names:
        summary = f"Billigst komplette kurv: {names[0]}."
    else:
        summary = "Ingen kurv er komplet med kendt pris. Ingen er kaldt billigst."
    if skipped:
        summary += " Ikke rangeret (ufuldstændig eller ukendt pris): " + ", ".join(skipped) + "."
    return BasketComparison(
        ranked=names,
        cheapest_complete=names[0] if names else None,
        baskets={b.provider: b for b in baskets},
        summary=summary,
    )
