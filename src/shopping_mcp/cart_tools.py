"""The tools for the human's cart, delivery times and orders. They register on app.mcp.
Only set_cart_quantities and add_recipe_to_cart write, and only the cart: never an order,
a payment or a delivery time.
"""

from __future__ import annotations

import asyncio
import re
from typing import Annotated, Any

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BeforeValidator, Field

from shopping_mcp import links, recipe_cart
from shopping_mcp import stores as registry
from shopping_mcp.app import (
    ADD,
    MAX_DAYS,
    MAX_ITEMS,
    MAX_QUANTITY,
    MAX_RESULTS,
    READ,
    WRITE,
    StoreName,
    StoreNames,
    _call,
    _each,
    _names,
    _out,
    _persons,
    _tool,
)


def _whole(value: Any) -> Any:
    """A count is a number or plain digits. int() reads "2_0" as 20 and True as 1."""
    if isinstance(value, bool) or (
        isinstance(value, str) and not re.fullmatch(r"\s*[0-9]+\s*", value)
    ):
        raise ValueError("Antal skal være et helt tal, fx 2.")
    return value


Count = Annotated[int, BeforeValidator(_whole)]
Quantities = Annotated[
    dict[str, Count],
    Field(description='Vare-id → absolut antal, fx {"5012345": 2, "5098765": 0}.'),
]


@_tool(READ)
async def get_cart(
    store: Annotated[
        str | None,
        Field(description='Én butik: "nemlig", "bilkatogo" eller "rema1000". Udelad for alle.'),
    ] = None,
) -> dict:
    """Vis kurven, som den er nu: linjer, gebyrer, total, om minimumskøb er opfyldt og `url`, butikkens
    kurvside, hvor brugeren tjekker kurven og betaler: giv den til brugeren. Med `store` den
    butiks kurv; uden, hver butiks kurv under butikkens navn, en butik der fejler (fx intet login)
    som {"error": ...} ved siden af de andre. REMA 1000: kurven er indkøbslisten "shopping-mcp"
    i REMAs app, hvor brugeren bestiller. Brug den før set_cart_quantities for at se, hvad der
    ligger; til tidligere ordrer brug get_orders."""
    if store is not None:
        return _out(await _call(store, "cart"))
    return _out(await _each(_names(None), links.cart))


@_tool(WRITE)
async def set_cart_quantities(store: StoreName, items: Quantities) -> dict:
    """Sæt ABSOLUTTE antal i en butiks kurv (0 fjerner varen). Bestiller og betaler aldrig. Vare-id'er
    kommer fra search_products, compare_basket eller list_offers. Giver et resultat pr. vare og den
    nye kurv med sin `url`: giv brugeren det link til at tjekke og betale. REMA 1000: sætter
    indkøbslisten "shopping-mcp", aldrig en anden liste. Slået fra som standard: brugeren skal sætte
    SHOPPING_ALLOW_CART_WRITES=1, ellers svarer værktøjet med en forklaring."""
    if not items:
        raise ToolError("Ingen varer angivet.")
    if len(items) > MAX_ITEMS:
        raise ToolError(f"Højst {MAX_ITEMS} varer pr. kald.")
    bad = [pid for pid, qty in items.items() if not 0 <= qty <= MAX_QUANTITY]
    if bad:
        raise ToolError(f"Antal skal være 0-{MAX_QUANTITY}. Forkert for: {', '.join(bad)}.")
    results = await _call(store, "set_quantities", dict(items))
    cart = await _call(store, "cart", False)
    return _out({"results": results, "cart": cart})


@_tool(ADD)
async def add_recipe_to_cart(
    store: StoreName,
    recipe: Annotated[
        str, Field(description="Opskriftens link eller id, som givet til get_recipe.")
    ],
    persons: Annotated[
        int | None, Field(description="Antal personer, 2-12. Udelad for opskriftens egne.")
    ] = None,
    skip: Annotated[
        list[str] | None, Field(description="Ingrediensnavne eller vare-id'er, der udelades.")
    ] = None,
    swap: Annotated[
        dict[str, str] | None,
        Field(description="Ingrediensnavn eller vare-id → alternativets vare-id."),
    ] = None,
    include: Annotated[
        list[str] | None,
        Field(description='`have_at_home`-varer, der købes alligevel, fx ["olie"].'),
    ] = None,
) -> dict:
    """Læg en opskrifts varer i en butiks kurv, som get_recipe viser dem.
    SPØRG BRUGEREN FØRST: vis listen fra get_recipe og få et ja. Bestiller og betaler aldrig.
    Lægger oven i det, der allerede er i kurven, så to kald lægger to gange.
    `have_at_home` (salt, olie) udelades, medmindre de nævnes i `include`. `skip` udelader
    ingredienser; `swap` kobler en ingrediens (eller vare-id) til et af dens alternativers vare-id.
    Navne: ingrediens eller vare-id. Giver før/tilføjet/efter pr. vare, de udeladte og den nye
    kurv. Tjek `ok` pr. vare: en butik kan afvise nogle linjer; sig til brugeren hvilke. BilkaToGo:
    én pakke pr. vare; `persons` bruges ikke. REMA 1000: kurven er indkøbslisten "shopping-mcp";
    `persons` bruges ikke, pakkerne er til opskriftens egne personer. Slået fra som standard:
    kræver SHOPPING_ALLOW_CART_WRITES=1."""
    details = await _call(store, "recipe", recipe, _persons(persons))
    try:
        lines, skipped = recipe_cart.plan(details, skip, swap, include)
    except recipe_cart.PlanError as exc:
        raise ToolError(str(exc)) from exc
    if not lines:
        raise ToolError("Ingen varer at lægge i kurven.")
    if len(lines) > MAX_ITEMS:
        raise ToolError(f"Højst {MAX_ITEMS} varer pr. kald.")
    before = recipe_cart.in_cart(await _call(store, "cart"))
    targets = {pid: before.get(pid, 0) + ln["quantity"] for pid, ln in lines.items()}
    if bad := [pid for pid, qty in targets.items() if qty > MAX_QUANTITY]:
        raise ToolError(f"Højst {MAX_QUANTITY} stk. pr. vare. For mange af: {', '.join(bad)}.")
    results = await _call(store, "set_quantities", targets)
    added = recipe_cart.report(lines, before, results)
    cart = await _call(store, "cart", False)
    return _out({"added": added, "skipped": skipped, "cart": cart})


@_tool(READ)
async def get_delivery_info(store: StoreName) -> dict:
    """Vis den levering, brugeren allerede har valgt i en butik: tid, ændringsfrist og næste ledige
    dag, samt gebyrer og minimumskøb. `delivery_mode` er "home", "pickup" (BilkaToGo, REMA 1000,
    med `pickup_store`) eller null, når det er ukendt; tiden er null, når ingen er valgt. Til
    ledige tider, brug list_delivery_slots. Kun læsning."""
    info, terms = await asyncio.gather(_call(store, "delivery_info"), _call(store, "terms"))
    return _out({"delivery": info, "terms": terms})


@_tool(READ)
async def list_delivery_slots(
    stores: StoreNames = None,
    days: Annotated[int, Field(description="Dage frem at se på, 1-14.")] = 7,
) -> dict:
    """List ledige leveringstider de næste `days` dage med leveringsgebyr pr. tid, i tidsorden, samt
    de 3 billigste pr. butik. nemlig: "Personlig" (du er hjemme) eller "Fleksibel" (stilles ved
    døren). BilkaToGo: ét fast gebyr, nattelevering eller afhentningstider ("Afhentning"), når
    kurven er sat til afhentning. REMA 1000: Køb & Hent-tider i den butik, der blev valgt ved login,
    uden gebyr. Kun læsning: den vælger aldrig tid, butik eller leveringsform. Brugeren vælger på
    butikkens hjemmeside. Til den allerede valgte tid, brug get_delivery_info."""
    days = max(1, min(days, MAX_DAYS))
    return _out(await _each(_names(stores), lambda s: _slots(s, days)))


async def _slots(store: registry.Store, days: int) -> dict:
    slots = sorted(
        (s for s in await store.delivery_slots(days) if s.available), key=lambda s: s.start
    )
    cheapest = sorted(slots, key=lambda s: (s.price is None, s.price or 0, s.start))[:3]
    return {"cheapest": cheapest, "slots": slots}


@_tool(READ)
async def get_orders(
    store: StoreName,
    limit: Annotated[int, Field(description="Antal ordrer, 1-25.")] = 10,
) -> dict:
    """List brugerens tidligere ordrer i en butik, nyeste først: id, status, dato og total. Brug den til
    "hvad plejer vi at købe"; derefter get_order med et id for varerne. nemlig og BilkaToGo; kræver
    login. Kun læsning."""
    limit = max(1, min(limit, MAX_RESULTS))
    return _out({"orders": await _call(store, "orders", limit)})


@_tool(READ)
async def get_order(
    store: StoreName,
    order_id: Annotated[str, Field(description="Ordrens `id` fra get_orders.")],
) -> dict:
    """Vis én tidligere ordre med alle købte varer: navn, vare-id, antal og pris. Hent id'et fra
    get_orders først. Vare-id'erne virker i set_cart_quantities til at købe det samme igen.
    nemlig og BilkaToGo; kræver login. Kun læsning."""
    return _out(await _call(store, "order", order_id))
