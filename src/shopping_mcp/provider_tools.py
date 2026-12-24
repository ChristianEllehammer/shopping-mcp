"""Tools on the provider contract: what each source can do, search across sources and compare a
basket without guessing. Everything here only reads. Nothing here writes, orders or pays.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable
from typing import Annotated, Any, Literal

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from shopping_mcp.app import MAX_ITEMS, MAX_RESULTS, READ, _out, _tool
from shopping_mcp.contract import basket, guards
from shopping_mcp.contract.model import Condition, Identifiers, Offer, Wanted
from shopping_mcp.contract.provider import Provider
from shopping_mcp.contract.registry import all_providers
from shopping_mcp.contract.serialize import plain
from shopping_mcp.contract.states import Capability, Outcome

log = logging.getLogger(__name__)

Providers = Annotated[
    list[str] | None,
    Field(description='Kilder at spørge, fx ["nemlig"]. Udelad for alle. Se list_providers.'),
]


class WantedItem(BaseModel):
    text: str = Field(description='Varen med ord, fx "USB-C kabel 1 m".')
    quantity: int = Field(default=1, ge=1, le=50, description="Antal stk.")
    gtin: str | None = Field(default=None, description="EAN/GTIN, hvis du kender det.")
    mpn: str | None = Field(default=None, description="Producentens varenummer, hvis kendt.")
    brand: str | None = Field(default=None, description="Mærke, hvis kendt.")
    condition: Literal["new", "used", "refurbished"] = Field(
        default="new", description="Stand: ny, brugt eller renoveret."
    )


def _pick(names: list[str] | None) -> dict[str, Provider]:
    found = all_providers()
    if not names:
        return found
    unknown = [n for n in names if n not in found]
    if unknown:
        raise ToolError(f"Ukendt kilde: {', '.join(unknown)}. Kendte: {', '.join(sorted(found))}.")
    return {n: found[n] for n in names}


async def _isolated(p: Provider, call: Awaitable[Any]) -> Any:
    """One source that raises is unavailable; the other sources still answer."""
    try:
        return await call
    except Exception as exc:
        log.exception("%s failed", p.name, exc_info=exc)
        return Outcome.unavailable(f"{p.label}: uventet fejl ({type(exc).__name__}).")


@_tool(READ)
async def list_providers() -> dict:
    """Vis hvilke kilder der findes, og hvad hver kan: søgning, opslag på EAN, tilbud, levering,
    ordrehistorik, kurv (slået fra som standard) og dagligvare-ekstra (opskrifter, næringsindhold).
    Hver evne er "supported", "unsupported" (kan aldrig), "unavailable" (kan ikke lige nu) eller
    "needs_authorization" (kræver login). Kun læsning."""
    out: dict[str, Any] = {}
    for name, p in _pick(None).items():
        caps = guards.guarded(p.capabilities())
        out[name] = {
            "label": p.label,
            "market": p.market,
            "capabilities": {c.value: s for c, s in caps.items()},
        }
    return _out(plain({"providers": out, "cart_writes_enabled": guards.cart_writes_enabled()}))


@_tool(READ)
async def search_offers(
    query: Annotated[str, Field(description='Hvad der søges efter, fx "powerbank".')],
    providers: Providers = None,
    limit: Annotated[int, Field(description="Tilbud pr. kilde, 1-25.")] = 10,
) -> dict:
    """Søg varer hos flere kilder med samme svarformat. Svaret pr. kilde har `status` (supported,
    unsupported, unavailable, needs_authorization) og `empty` (true = virkede, men intet fundet).
    Pris er pr. stk. inkl. moms i DKK. Ukendt fragt, lager eller levering står som
    {"unknown": true}, aldrig som 0 eller "på lager". Hvert tilbud har `provenance` (kilde,
    observed_at). Kun læsning."""
    limit = max(1, min(limit, MAX_RESULTS))
    chosen = _pick(providers)
    outcomes = await asyncio.gather(
        *(_isolated(p, p.search(query, limit)) for p in chosen.values())
    )
    for outcome in outcomes:  # a source may count products, not offers: cap the answer here
        if outcome.is_ok and outcome.value:
            outcome.value = outcome.value[:limit]
    return _out(plain(dict(zip(chosen, outcomes, strict=True))))


async def _offers_for(p: Provider, item: WantedItem) -> Outcome[list[Offer]]:
    """Exact numbers first, where the provider can look them up; then words."""
    if (item.gtin or item.mpn) and p.capabilities()[
        Capability.EXACT_LOOKUP
    ].availability.value == "supported":
        found = await p.lookup(Identifiers(gtin=item.gtin, mpn=item.mpn))
        if found.is_ok and found.value:
            return found
    return await p.search(item.text, 10)


async def _basket(p: Provider, items: list[WantedItem], substitutes: bool) -> Any:
    wanted = [
        Wanted(i.text, i.quantity, i.gtin, i.mpn, i.brand, Condition(i.condition)) for i in items
    ]
    offers: list[list[Offer]] = []
    for item in items:  # one call at a time per provider: be kind to the source
        outcome = await _offers_for(p, item)
        if not outcome.is_ok:
            return outcome  # not ranked: the reason is shown
        offers.append(outcome.value or [])
    terms = await p.delivery_terms()
    return basket.build(p.name, wanted, offers, terms.value if terms.is_ok else None, substitutes)


@_tool(READ)
async def compare_offers_basket(
    items: Annotated[list[WantedItem], Field(description="Varerne på listen.")],
    providers: Providers = None,
    allow_substitutes: Annotated[
        bool, Field(description="Medregn mulige erstatninger. Standard er nej.")
    ] = False,
) -> dict:
    """Sammenlign en indkøbsliste på tværs af kilder uden at gætte. En vare er kun sikker, når
    EAN (eller varenummer plus mærke) passer. Mangler en vare, eller er pris, fragt eller lager
    ukendt, er kurven `complete: false` eller får en ukendt total, og den rangeres ALDRIG som
    billigst. `ranked` og `cheapest_complete` omfatter kun komplette kurve med kendt total.
    Kilder der ikke kunne spørges står i `skipped` med årsag. Pris inkl. moms, DKK. Kun læsning."""
    if not items:
        raise ToolError("Ingen varer angivet.")
    if len(items) > MAX_ITEMS:
        raise ToolError(f"Højst {MAX_ITEMS} varer pr. kald.")
    chosen = _pick(providers)
    results = await asyncio.gather(
        *(_isolated(p, _basket(p, items, allow_substitutes)) for p in chosen.values())
    )
    baskets = [r for r in results if isinstance(r, basket.ProviderBasket)]
    skipped = {n: r for n, r in zip(chosen, results, strict=True) if isinstance(r, Outcome)}
    return _out(plain({"comparison": basket.compare(baskets), "skipped": skipped}))
