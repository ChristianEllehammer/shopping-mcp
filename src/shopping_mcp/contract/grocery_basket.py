"""Keep grocery amount/pricing heuristics, but use contract completeness and ranking."""

from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal
from typing import Any

from shopping_mcp import compare
from shopping_mcp.contract import basket
from shopping_mcp.contract.model import Offer, Wanted
from shopping_mcp.contract.provider import Provider
from shopping_mcp.contract.states import Availability, Capability, Outcome, Unknown, is_known
from shopping_mcp.match import parse_item, query
from shopping_mcp.pricing import packs, pieces


def _product(offer: Offer) -> dict:
    return {
        **(asdict(offer.grocery) if offer.grocery else {}),
        "store": offer.provider,
        "id": offer.offer_id,
        "name": offer.identity.name,
        "brand": offer.identity.brand,
        "ean": offer.ids.gtin,
        "price": offer.price,
        "available": offer.in_stock,
    }


async def quote(
    provider: Provider, items: list[str]
) -> tuple[basket.ProviderBasket, dict] | Outcome:
    caps = provider.capabilities()
    search = caps[Capability.CATALOG_SEARCH]
    if search.availability is not Availability.SUPPORTED:
        return Outcome(search.availability, None, search.reason or "Søgning understøttes ikke.")
    delivery = caps[Capability.DELIVERY_INFO]
    terms_result = (
        await provider.delivery_terms()
        if delivery.availability is Availability.SUPPORTED
        else Outcome(delivery.availability, None, delivery.reason)
    )
    terms = terms_result.value if terms_result.is_ok else None
    on = terms.delivery_day if terms else None
    lines, shown = [], []
    for item in items:
        result = await provider.search(query(item), compare.SEARCH_LIMIT)
        if not result.is_ok:
            return result
        offers = result.value or []
        priced = [o for o in offers if is_known(o.price)]
        # Let the word/quantity heuristic suggest unknown-stock offers. Preserve Unknown in
        # the response and contract line so they can never be ranked as available.
        suggestion = compare.best_match(
            item, [{**_product(o), "available": o.in_stock is not False} for o in priced], on
        )
        wanted = Wanted(query(item), parse_item(item)[0])
        selected = next(
            (o for o in priced if suggestion.product and o.offer_id == suggestion.product["id"]),
            None,
        )
        if selected is not None and selected.grocery is not None:
            # Text-only arguments cannot prove identity. The grocery word rules identify a
            # substitute; a search-engine guess with no name match remains missing.
            status = "missing" if suggestion.guess else "substitute"
            line = basket.BasketLine(
                Wanted(item, suggestion.quantity),
                status,
                None if suggestion.guess else selected,
                Unknown("Navnet matcher ikke.") if suggestion.guess else suggestion.line_total,
                [suggestion.note] if suggestion.note else [],
            )
            display = asdict(suggestion)
            display["product"]["available"] = selected.in_stock
        else:
            # Do not feed Unknown prices to the numeric grocery heuristics.
            line = basket.pick(wanted, offers, allow_substitutes=True)
            quantity, _, size = parse_item(item)
            if line.offer and line.offer.grocery:
                product = _product(line.offer)
                quantity = (
                    packs(size, quantity, product) or pieces(size, quantity, product) or quantity
                )
            line.wanted = Wanted(item, quantity)
            display = {
                "item": item,
                "quantity": line.wanted.quantity,
                "product": _product(line.offer) if line.offer else None,
                "line_total": line.line_total,
                "sure": False,
                "note": " ".join(line.notes),
                "candidates": [],
                "guess": False,
                "oeko": False,
            }
        display["status"] = line.status
        lines.append(line)
        # Retain guessed candidates for review, but never include them in the strict total.
        if display["product"] is not None:
            shown.append(display)

    strict = basket.from_lines(provider.name, lines, terms)
    minimum = terms.minimum_order if terms else None
    known_items = is_known(strict.items_total)
    notes = [terms.note] if terms and terms.note else []
    guesses = [ln["item"] for ln in shown if ln.get("guess")]
    if guesses:
        notes.append(
            f"Søgeresultatet er et gæt for {', '.join(guesses)}. "
            "Bekræft varerne, før totalen bruges."
        )
    if terms:
        if terms.delivery_mode == "pickup" and terms.pickup_store:
            notes.append(f"Afhentning i {terms.pickup_store}: du henter selv varerne.")
        elif terms.delivery_mode != "pickup" and terms.home_delivery is False and not terms.note:
            notes.append("Kurven er ikke sat til hjemlevering.")
    if minimum is not None and known_items and 0 < strict.items_total < minimum:
        notes.append(
            f"Under minimumskøb: {minimum - strict.items_total} kr. mangler til {minimum} kr."
        )
    fees: dict[str, Any] = {"levering": strict.shipping}
    if terms and is_known(strict.shipping):
        delivery = strict.shipping - sum(terms.other_fees.values(), Decimal(0))
        fees = {k: v for k, v in {"levering": delivery, **terms.other_fees}.items() if v}
    return strict, {
        "store": provider.name,
        "lines": shown,
        "missing": strict.missing,
        "unmatched": [ln for ln in lines if ln.offer is None],
        "products_total": strict.items_total,
        "fees": fees,
        "total": strict.total,
        "minimum_order": minimum,
        "minimum_met": None
        if minimum is None or not known_items
        else strict.items_total >= minimum,
        "notes": notes,
        "delivery_mode": terms.delivery_mode if terms else None,
        "pickup_store": terms.pickup_store if terms else None,
        "complete": strict.complete,
        "exact": strict.exact,
        "unknowns": strict.unknowns,
        "unknown_stock": strict.unknown_stock,
    }
