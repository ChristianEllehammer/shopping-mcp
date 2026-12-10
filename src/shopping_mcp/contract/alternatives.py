"""Compare ways of covering the same needs: single items against a bundle (docs/adr/0021).

An alternative is a set of lines, each a need and the offer chosen for it. It is ranked only when
every need has an offer, and every price, every shipping charge and every stock status is known.
Anything else is listed with its reasons and is never called the cheapest. The caller picks the
offers (with `matching.match`); this module only does the arithmetic, honestly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from shopping_mcp.contract.model import Offer, ShippingScope
from shopping_mcp.contract.states import Unknown, is_known


@dataclass(frozen=True)
class AltLine:
    need: str  # what this line covers, in the human's words
    offer: Offer | None  # None: nothing found for it
    quantity: int = 1

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise ValueError("Antal skal være mindst 1.")


@dataclass(frozen=True)
class Alternative:
    label: str
    lines: tuple[AltLine, ...]


@dataclass
class AlternativeResult:
    label: str
    items_total: Decimal | Unknown
    shipping: Decimal | Unknown
    total: Decimal | Unknown  # delivered total
    merchants: int
    complete: bool  # every need has an offer that is not known to be sold out
    rankable: bool  # complete, known total, known stock
    reasons: list[str] = field(default_factory=list)  # why not rankable, in Danish
    flags: list[str] = field(default_factory=list)  # caveats that do not block ranking


@dataclass
class AlternativesComparison:
    ranked: list[str]
    cheapest: str | None
    results: dict[str, AlternativeResult]
    summary: str


def _merchant(offer: Offer) -> str:
    return f"{offer.provider}/{offer.merchant or offer.offer_id}"


def evaluate(alt: Alternative, currency: str | None = None) -> AlternativeResult:
    """`currency`: the one currency every offer must be in. None: they must all agree."""
    reasons: list[str] = []
    flags: list[str] = []
    lines = alt.lines
    gaps = [ln.need for ln in lines if ln.offer is None]
    if gaps:
        reasons.append("Mangler: " + ", ".join(gaps))
    if not lines:
        reasons.append("Ingen linjer.")
    sold_out = [ln.need for ln in lines if ln.offer and ln.offer.in_stock is False]
    if sold_out:
        reasons.append("Udsolgt: " + ", ".join(sold_out))
    complete = bool(lines) and not gaps and not sold_out
    found = [ln for ln in lines if ln.offer is not None]
    no_stock = [ln.need for ln in found if not is_known(ln.offer.in_stock)]
    if no_stock:
        reasons.append("Lagerstatus mangler: " + ", ".join(no_stock))
    no_price = [ln.need for ln in found if not is_known(ln.offer.price)]
    if no_price:
        reasons.append("Pris mangler: " + ", ".join(no_price))
    for ln in found:
        comps = ln.offer.identity.components
        if comps and not all(c.verified for c in comps):
            flags.append(f"Indhold af {ln.need} er uverificeret (kun navne).")

    currencies = {ln.offer.market.currency or "" for ln in found}
    wrong_currency = (
        "" in currencies
        or len(currencies) > 1
        or (currency is not None and currencies - {currency})
    )
    if wrong_currency:
        reasons.append(
            "Blandede eller ukendte valutaer: "
            + ", ".join(sorted(c or "ukendt" for c in currencies))
            + ". Beløb lægges aldrig sammen på tværs af valutaer."
        )

    items: Decimal | Unknown = Unknown("Varerne er ikke komplette eller mangler pris.")
    if complete and not no_price and not wrong_currency:
        items = sum((ln.offer.price * ln.quantity for ln in found), Decimal(0))

    shipping, merchants = _shipping(found, reasons, flags)
    if complete and is_known(items) and is_known(shipping):
        total: Decimal | Unknown = items + shipping
    else:
        total = Unknown("Totalen kan ikke beregnes: " + "; ".join(reasons or ["varer mangler"]))
    rankable = complete and is_known(total) and not no_stock and not wrong_currency
    return AlternativeResult(
        alt.label, items, shipping, total, merchants, complete, rankable, reasons, flags
    )


def _shipping(
    found: list[AltLine], reasons: list[str], flags: list[str]
) -> tuple[Decimal | Unknown, int]:
    by_merchant: dict[str, list[Offer]] = {}
    for ln in found:
        by_merchant.setdefault(_merchant(ln.offer), []).append(ln.offer)
    missing = [o for os in by_merchant.values() for o in os if not is_known(o.shipping_cost)]
    if missing:
        reasons.append("Fragt mangler: " + ", ".join(o.identity.name for o in missing))
        return Unknown("Fragt er ikke oplyst."), len(by_merchant)
    total = Decimal(0)
    for name, offers in by_merchant.items():
        if all(o.shipping_scope is ShippingScope.PER_ORDER for o in offers):
            total += max(o.shipping_cost for o in offers)  # one charge for the whole order
        else:
            total += sum((o.shipping_cost for o in offers), Decimal(0))
            if len(offers) > 1 and any(o.shipping_scope is ShippingScope.UNSTATED for o in offers):
                flags.append(
                    f"Fragt hos {name} er regnet pr. tilbud: kilden oplyser ikke, om den "
                    "deles. Totalen kan være for høj."
                )
    return total, len(by_merchant)


def compare_alternatives(
    alternatives: list[Alternative], tolerance: Decimal = Decimal(0), currency: str | None = None
) -> AlternativesComparison:
    """Rank rankable alternatives by delivered total. Within `tolerance` kr. of the cheapest,
    the one with fewest merchants wins. Nothing unrankable is ever called cheapest."""
    if currency is None:  # no currency given: every offer in every alternative must agree
        seen = {
            ln.offer.market.currency or ""
            for a in alternatives
            for ln in a.lines
            if ln.offer is not None
        }
        currency = next(iter(seen)) if len(seen) == 1 else ""
    results = [evaluate(a, currency) for a in alternatives]
    ok = sorted((r for r in results if r.rankable), key=lambda r: (r.total, r.merchants))
    ranked = list(ok)
    if ok:
        near = [r for r in ok if r.total <= ok[0].total + tolerance]
        lead = min(near, key=lambda r: (r.merchants, r.total))
        ranked = [lead, *[r for r in ok if r is not lead]]
    names = [r.label for r in ranked]
    skipped = [r.label for r in results if not r.rankable]
    if ranked:
        lead = ranked[0]
        summary = f"Billigst komplette alternativ: {lead.label} ({lead.total} kr. leveret)."
        if len(ok) > 1 and lead is not ok[0]:
            summary += (
                f" Færre forhandlere ({lead.merchants}) inden for en tolerance på {tolerance} kr."
            )
    else:
        summary = "Intet alternativ er komplet med kendt leveret pris. Ingen er kaldt billigst."
    if skipped:
        summary += " Ikke rangeret: " + ", ".join(skipped) + "."
    return AlternativesComparison(
        names, names[0] if names else None, {r.label: r for r in results}, summary
    )
