"""Compare one shopping list across providers without pretending to know what we do not.

A basket is complete when every wanted item has an exact match (or an accepted substitute) that
is not known to be out of stock. Its total is known only when every price and the shipping are
known. Only a complete basket with a known total and no unknown stock is ranked. Anything else
is listed with the reasons, and is never called the cheapest (docs/adr/0020).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal

from shopping_mcp.contract.delivered import delivered_price, merchant_of, merchant_shipping
from shopping_mcp.contract.matching import MatchKind, MatchResult, match
from shopping_mcp.contract.model import (
    DeliveryTerms,
    Offer,
    ShippingScope,
    Wanted,
    stated_currency,
)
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
    flags: list[str] = field(default_factory=list)  # caveats that do not block ranking


@dataclass
class BasketComparison:
    ranked: list[str]  # complete baskets with a known total, cheapest first
    cheapest_complete: str | None
    baskets: dict[str, ProviderBasket]
    summary: str


Scored = tuple[MatchResult, Offer]

_OTHER_CURRENCY = "Tilbud i en anden eller ukendt valuta er ikke regnet med."


def _line_cost(offer: Offer, quantity: int) -> Decimal:
    """Goods plus one shipping charge for the line. Only for a known delivered price."""
    return offer.price * quantity + offer.shipping_cost


def _currency(offer: Offer) -> str:
    return stated_currency(offer)


def _cheapest(pool: list[Scored], quantity: int, delivered: bool) -> Scored:
    """Known stock with a known cost first: a cheaper offer of unknown stock could not be ranked."""
    if delivered:  # no delivery terms: the offer's own shipping is part of what is paid
        full = [x for x in pool if is_known(delivered_price(x[1]))]
        if full := [x for x in full if x[1].in_stock is True] or full:
            return min(full, key=lambda x: _line_cost(x[1], quantity))
    priced = [x for x in pool if is_known(x[1].price)]
    priced = [x for x in priced if x[1].in_stock is True] or priced
    return min(priced, key=lambda x: x[1].price) if priced else pool[0]


def _pool(wanted: Wanted, offers: list[Offer], allow_substitutes: bool) -> list[Scored]:
    """The acceptable offers that are not sold out. Exact beats a substitute at any price."""
    scored = [(match(wanted, o), o) for o in offers]
    kinds = (MatchKind.EXACT, MatchKind.SUBSTITUTABLE if allow_substitutes else None)
    for kind in filter(None, kinds):
        if pool := [(m, o) for m, o in scored if m.kind is kind and o.in_stock is not False]:
            return pool
    return []


def _in_one_currency(pool: list[Scored], wanted: str) -> list[Scored]:
    """Prices are only compared within one currency: `wanted` if the pool has it, else the
    first one that is stated."""
    seen = [_currency(o) for _, o in pool]
    keep = wanted if wanted and wanted in seen else next(filter(None, seen), "")
    return [x for x in pool if _currency(x[1]) == keep]


def _common_currency(pools: list[list[Scored]], delivered: bool) -> str:
    """The stated currency that covers most of the list. On a tie: the one that covers most of
    it with offers that could be ranked, then the first one seen."""

    def rankable(offer: Offer) -> bool:
        cost = delivered_price(offer) if delivered else offer.price
        return offer.in_stock is True and is_known(cost)

    cover: Counter[str] = Counter()
    usable: Counter[str] = Counter()
    for pool in pools:
        cover.update(c for c in dict.fromkeys(_currency(o) for _, o in pool) if c)
        usable.update({_currency(o) for _, o in pool if rankable(o)})
    return max(cover, key=lambda c: (cover[c], usable[c]), default="")


def _line(wanted: Wanted, chosen: Scored, pool: list[Scored], delivered: bool) -> BasketLine:
    m, best = chosen
    quantity = wanted.quantity
    total = best.price * quantity if is_known(best.price) else best.price
    status = "exact" if m.kind is MatchKind.EXACT else "substitute"
    line = BasketLine(wanted, status, best, total, list(m.reasons))
    if not is_known(delivered_price(best) if delivered else best.price):
        return line
    paid = _line_cost(best, quantity) if delivered else total
    # The least each offer can cost: its goods, plus its shipping when that is known and counts.
    least = [
        (
            o,
            o.price * quantity
            + (o.shipping_cost if delivered and is_known(o.shipping_cost) else 0),
        )
        for _, o in pool
        if is_known(o.price)
    ]
    cheaper = [o for o, cost in least if cost < paid]
    if delivered and any(not is_known(o.shipping_cost) for o in cheaper):
        line.notes.append(
            "Et tilbud, der kan være billigere, har ukendt fragt og er ikke regnet med."
        )
    if best.in_stock is True and any(not is_known(o.in_stock) for o in cheaper):
        line.notes.append(
            "Et tilbud, der kan være billigere, har ukendt lagerstatus og er ikke regnet med."
        )
    return line


def pick(
    wanted: Wanted,
    offers: list[Offer],
    allow_substitutes: bool,
    delivered: bool = False,
    currency: str = "",
) -> BasketLine:
    """The cheapest acceptable offer for one item: by delivered price when `delivered`."""
    if every := _pool(wanted, offers, allow_substitutes):
        pool = _in_one_currency(every, currency)
        line = _line(wanted, _cheapest(pool, wanted.quantity, delivered), pool, delivered)
        if len(pool) < len(every):
            line.notes.append(_OTHER_CURRENCY)
        return line
    scored = [(match(wanted, o), o) for o in offers]
    notes = []
    if any(m.kind is not MatchKind.NONE and o.in_stock is False for m, o in scored):
        notes.append("Varen findes, men er ikke på lager.")
    if not allow_substitutes and any(m.kind is MatchKind.SUBSTITUTABLE for m, _ in scored):
        notes.append("Der er kun en mulig erstatning: den er ikke regnet med.")
    return BasketLine(wanted, "missing", None, Unknown("Varen blev ikke fundet."), notes)


def _share_shipping(lines: list[BasketLine], pools: list[list[Scored]]) -> list[BasketLine]:
    """Lines picked one by one miss what a per-order charge saves across the list. Try each
    such merchant for every line it is cheaper on before shipping, and keep what lowers the
    whole basket. A greedy pass: it does not try two merchants together."""

    def total(chosen: list[BasketLine]) -> Decimal | None:
        found = [ln for ln in chosen if ln.offer is not None]
        if len({_currency(ln.offer) for ln in found}) > 1:
            return None
        shipping, _ = merchant_shipping([ln.offer for ln in found])
        if not is_known(shipping) or not all(is_known(ln.line_total) for ln in found):
            return None
        return sum((ln.line_total for ln in found), shipping)

    merchants = dict.fromkeys(
        merchant_of(o)
        for pool in pools
        for _, o in pool
        if o.shipping_scope is ShippingScope.PER_ORDER
    )
    improved = True
    while improved:
        improved = False
        for name in merchants:
            trial = []
            for line, pool in zip(lines, pools, strict=True):
                own = [
                    x
                    for x in pool
                    if merchant_of(x[1]) == name
                    and x[1].shipping_scope is ShippingScope.PER_ORDER
                    and x[1].in_stock is True
                    and is_known(delivered_price(x[1]))
                ]
                if own and is_known(line.line_total):
                    there = _line(line.wanted, min(own, key=lambda x: x[1].price), pool, True)
                    fee = line.offer.shipping_cost
                    paid = line.line_total + fee if is_known(fee) else None
                    if paid is None or there.line_total < paid:
                        if _OTHER_CURRENCY in line.notes:
                            there.notes.append(_OTHER_CURRENCY)
                        line = there
                trial.append(line)
            new, old = total(trial), total(lines)
            if new is not None and (old is None or new < old):
                lines, improved = trial, True
    return lines


def build(
    provider: str,
    wanted: list[Wanted],
    offers: list[list[Offer]],
    terms: DeliveryTerms | None = None,
    allow_substitutes: bool = False,
) -> ProviderBasket:
    delivered = terms is None
    pairs = list(zip(wanted, offers, strict=True))
    pools = [_pool(w, o, allow_substitutes) for w, o in pairs]
    currency = _common_currency(pools, delivered)
    lines = [pick(w, o, allow_substitutes, delivered, currency) for w, o in pairs]
    if delivered:
        lines = _share_shipping(lines, [_in_one_currency(p, currency) for p in pools])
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
    currencies = {_currency(ln.offer) for ln in found}
    mixed = len(currencies) > 1 or "" in currencies
    if mixed:
        unknowns.append("Blandede eller ukendte valutaer: beløb lægges aldrig sammen.")
    items_total: Decimal | Unknown = Unknown("Varerne er ikke komplette eller mangler pris.")
    if complete and not no_price and not mixed:
        items_total = sum((ln.line_total for ln in found), Decimal(0))
    shipping, flags = _shipping(items_total, terms, found)
    if mixed:
        shipping = Unknown("Blandede eller ukendte valutaer: fragt lægges ikke sammen.")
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
        flags=flags,
    )


def _shipping(
    items_total: Decimal | Unknown, terms: DeliveryTerms | None, found: list[BasketLine]
) -> tuple[Decimal | Unknown, list[str]]:
    if terms is not None:
        free = terms.free_shipping_from
        if free is not None and is_known(items_total) and items_total >= free:
            shipping = Decimal(0)
        else:
            shipping = terms.shipping_cost
        if is_known(shipping):
            shipping += sum(terms.other_fees.values(), Decimal(0))
        return shipping, []
    if not found:
        return Unknown("Fragt er ikke oplyst."), []
    return merchant_shipping([ln.offer for ln in found])


def compare(baskets: list[ProviderBasket]) -> BasketComparison:
    """Rank complete baskets with a known total and known stock, all in one currency.
    Nothing else is ranked: two currencies are never compared."""
    rankable = [b for b in baskets if b.complete and is_known(b.total) and not b.unknown_stock]
    currencies = {_currency(ln.offer) for b in rankable for ln in b.lines if ln.offer}
    if len(currencies) > 1:
        rankable = []
    names = [b.provider for b in sorted(rankable, key=lambda b: b.total)]
    skipped = [b.provider for b in baskets if b.provider not in names]
    if names:
        summary = f"Billigst komplette kurv: {names[0]}."
    elif len(currencies) > 1:
        summary = "Kurvene er i forskellige valutaer og sammenlignes ikke. Ingen er kaldt billigst."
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
