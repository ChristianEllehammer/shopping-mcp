"""The tools that read products, recipes, offers and nutrition, and compare a basket.
They register on app.mcp. Nothing here writes.
"""

from __future__ import annotations

import asyncio
from typing import Annotated, Any, Literal

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from shopping_mcp import compare, recipe_lines
from shopping_mcp.app import (
    CATEGORY_RESULTS,
    MAX_CATEGORY_RESULTS,
    MAX_ITEMS,
    MAX_RECIPES,
    MAX_RESULTS,
    READ,
    StoreName,
    StoreNames,
    _call,
    _each,
    _error_text,
    _names,
    _out,
    _persons,
    _tool,
)
from shopping_mcp.contract import basket, grocery_basket
from shopping_mcp.contract import registry as providers
from shopping_mcp.contract.serialize import plain
from shopping_mcp.contract.states import Outcome
from shopping_mcp.stores import OFFER_CATEGORIES


@_tool(READ)
async def search_products(
    query: Annotated[str, Field(description='Hvad der søges efter, på dansk, fx "letmælk".')],
    stores: StoreNames = None,
    limit: Annotated[int, Field(description="Varer pr. butik, 1-25.")] = 10,
    sort: Annotated[
        Literal["relevance", "price", "unit_price"],
        Field(description='"unit_price" er pr. kg/l/stk.'),
    ] = "relevance",
) -> dict:
    """Søg varer i en eller flere butikker. Giver pris inkl. moms, pris pr. kg/l, tilbud og EAN,
    når den kendes. Butikkerne rangerer efter relevans og lægger billige varer langt nede: når
    brugeren vil have det billigste, brug sort="unit_price" (pr. kg/l/stk) eller "price". Til en
    hel indkøbsliste, brug compare_basket."""
    limit = max(1, min(limit, MAX_RESULTS))
    return _out(await _each(_names(stores), lambda s: compare.search(s, query, limit, sort)))


@_tool(READ)
async def search_recipes(
    query: Annotated[str, Field(description='Søgeord, fx "kylling karry".')],
    stores: StoreNames = None,
    limit: Annotated[int, Field(description="Opskrifter pr. butik, 1-25.")] = 5,
) -> dict:
    """Find butikkernes egne opskrifter, fx "kylling karry". Giver navn og link.
    Brug den, når brugeren nævner en ret; til at bladre efter tag eller kategori, brug list_recipes.
    Brug get_recipe til tid, personer og de varer, der skal købes.
    nemlig og REMA 1000: BilkaToGo har ingen opskriftssøgning, brug list_recipes med `category`
    dér."""
    limit = max(1, min(limit, MAX_RESULTS))
    return _out(await _each(_names(stores), lambda s: s.recipes(query, limit)))


@_tool(READ)
async def get_recipe(
    store: StoreName,
    recipe: Annotated[
        str, Field(description="Opskriftens link eller id fra search_recipes eller list_recipes.")
    ],
    persons: Annotated[
        int | None, Field(description="Antal personer, 2-12. Udelad for opskriftens egne.")
    ] = None,
) -> dict:
    """De varer, der skal købes til en af butikkens opskrifter, som på butikkens "Se varer og læg i
    kurv": pr. ingrediens butikkens vare, pakker til `persons` og alternativer. `have_at_home`
    (salt, olie) er det, butikken antager, du har: de er ikke med i `total`, spørg først.
    Også `image`, `description`, `method`, `tip`. Skalér `ingredients` fra `ingredients_persons`.
    `recipe` er opskriftens link eller id fra search_recipes eller list_recipes. Læg varerne i
    kurven med add_recipe_to_cart, når brugeren har sagt ja.
    BilkaToGo: én pakke pr. vare, ingen alternativer; `persons` er fast (null ved stykantal).
    REMA 1000: intet login nødvendigt; pakker til opskriftens egne personer, `persons` bruges
    ikke; ingen alternativer; en ingrediens uden vare hos REMA står kun i `ingredients`.
    `missing`: vare-id'er, der ikke sælges på adressen: sig det til brugeren."""
    return _out(await _call(store, "recipe", recipe, _persons(persons)))


@_tool(READ)
async def list_recipes(
    stores: StoreNames = None,
    tags: Annotated[
        list[str] | None, Field(description='Alle tags skal passe, fx ["Familievenlig"].')
    ] = None,
    category: Annotated[
        str | None,
        Field(
            description='fx "aftensmad", "frokost", "juleopskrifter/julefrokost" eller "madplan" '
            "(butikkens ugeplaner). Udelad for standarden."
        ),
    ] = None,
    limit: Annotated[
        int,
        Field(
            description=f"Opskrifter pr. butik, 1-{MAX_RECIPES}; med `ingredients` eller `without` "
            f"1-{MAX_RESULTS}, et højere tal skæres til {MAX_RESULTS}."
        ),
    ] = 20,
    offset: Annotated[
        int | None,
        Field(
            description="Spring så mange opskrifter over pr. butik, for at læse næste side (standard 0)."
        ),
    ] = None,
    ingredients: Annotated[
        bool,
        Field(
            description="true: hver opskrift får sine ingredienslinjer. Så højst "
            f"{MAX_RESULTS} opskrifter pr. kald."
        ),
    ] = False,
    without: Annotated[
        list[str] | None,
        Field(
            description='Ord husstanden ikke spiser, fx ["oregano", "fisk"]: hver '
            "opskrift får `hits`, dens navn og ingredienslinjer med et af dem. Fjerner intet."
        ),
    ] = None,
) -> dict:
    """Bladr i butikkens opskrifter, med link, når brugeren ikke har en bestemt ret i tankerne (til
    en ret ved navn, brug search_recipes). Uden tags og kategori: ugens fremhævede opskrifter
    (nemlig: "Ugens udvalgte"). Med `tags`: opskrifter, der har alle tags, fx ["Familievenlig",
    "Budgetvenlig"] eller ["Under 30 min", "Kylling"]. nemligs tags omfatter Under 20/30 min,
    Budgetvenlig, Familievenlig, Populær, Mad til flere dage, Vegetarisk, Kylling, Fisk, Oksekød,
    Gris og køkkener; et ukendt tag svarer med hele listen.
    `category` (nemlig: aftensmad som standard, frokost, madpakke, morgenmad, ...; en underkategori
    med navn eller med sin forælder, fx "julefrokost" eller "juleopskrifter/julefrokost"; en ukendt
    svarer med nemligs liste).
    For at læse alle opskrifter i et tag eller en kategori: spørg igen med `offset` hævet med
    `limit`, samme `limit` hver gang, til en butik giver færre end `limit`.
    For at vælge efter indholdet (hvad husstanden ikke spiser, hvad der er i køleskabet, få
    ingredienser): `ingredients` true giver hver opskrift sine ingredienslinjer, som butikken
    skrev dem (null med `ingredients_reason`, når butikken ikke gav dem). Du vurderer: laks er
    fisk; en ret med én uønsket linje ("1 tsk oregano") kan ofte laves uden den. Tilbyd det som
    "passer, hvis vi udelader ..."; efter et ja har add_recipe_to_cart `skip` og `swap`. `without`
    er et sikkerhedsnet: det fjerner intet og giver hver opskrift `hits`, dens navn og de linjer,
    der indeholder et af ordene (også inde i længere ord: "løg" rammer også "hvidløg"); `hits`
    null = linjerne blev ikke læst, så intet er tjekket. Ingen butik har selv et sådant filter.
    `category` "madplan" er butikkens egne ugeplaner, ugen står i `group`: nemligs "Ugens
    madplan", tidligere uger og "Mad til flere dage" (middage og madpakker i én pakke; ingen tags
    hertil); BilkaToGos plan for denne uge og ugerne før, 7 middage hver; REMA 1000 har ingen
    ugeplan og svarer med sine "Avisopskrifter".
    BilkaToGo: ingen tags; ingen kategori er denne uges "Madplan" (7 middage); `category` er en sti
    som aftensmad eller aftensmad/pastaretter, en ukendt svarer med listen.
    REMA 1000: ingen tags eller kategori er "Avisopskrifter" (middage fra ugens tilbudsavis); tags
    er REMAs egne, fx Aftensmad, Mad for børn, Nem hverdagsmad, Kødfri, Fisk & skaldyr, og
    `category` er endnu et tag; et ukendt tag svarer med listen.
    Hver opskrift har butikkens egne `tags` (BilkaToGo har ingen), og `time` og `persons`, når
    butikkens liste siger dem (REMA 1000; ellers null: get_recipe har dem).
    Brug get_recipe."""
    words = [w for w in without or [] if w.strip()]
    lines = ingredients or bool(words)
    limit = max(1, min(limit, MAX_RESULTS if lines else MAX_RECIPES))
    offset = max(0, offset or 0)

    async def page(store: Any) -> Any:
        if not tags and not category:
            found = (await store.featured_recipes(offset + limit))[offset:]
        else:
            found = await store.recipes_by_tag(tags or [], category, limit, offset)
        return await recipe_lines.with_ingredients(store, found, words) if lines else found

    return _out(await _each(_names(stores), page))


@_tool(READ)
async def list_offers(
    stores: StoreNames = None,
    limit: Annotated[
        int | None,
        Field(
            description="Uden `category`: varer pr. tilbudsliste, 1-25 (standard 25). "
            "Med: varer pr. butik, 1-100 (standard 60)."
        ),
    ] = None,
    category: Annotated[
        str | None,
        Field(description="Én kategori: " + ", ".join(f'"{c}"' for c in OFFER_CATEGORIES) + "."),
    ] = None,
) -> dict:
    """List denne uges tilbud i hver butik, også varer man ikke ville søge efter. Til en bestemt vare,
    brug search_products.
    Uden `category` kun et første kig: nemligs Skarp pris, Priskup, Dagstilbud, Undgå madspild og
    gaver; de første af BilkaToGos tilbud; REMA 1000s tilbudsavis (Avisvarer). Til en madplan eller
    en indkøbsliste, kald én gang pr. `category` du handler i: alle tilbud deri, i hver butik.
    Hver vare har pris inkl. moms, before_price og offer_until (null, når butikken ikke siger det),
    offer_text (flerkøb, max pr. kunde) og campaign (butikkens navn for tilbuddet). En vare på to
    lister vises én gang. En liste, butikken ikke sender, udelades (se serverens log). Gratis gaver
    har pris 0, max_per_order og eget vare-id, og beskæres ikke af `limit`."""
    if category is not None:
        category = category.strip().lower()
        if category not in OFFER_CATEGORIES:
            known = ", ".join(OFFER_CATEGORIES)
            raise ToolError(f"Ukendt kategori '{category}'. Vælg en af: {known}.")
        limit = max(1, min(limit or CATEGORY_RESULTS, MAX_CATEGORY_RESULTS))
    else:
        limit = max(1, min(limit or MAX_RESULTS, MAX_RESULTS))
    return _out(await _each(_names(stores), lambda s: s.offers(limit, category)))


@_tool(READ)
async def get_nutrition(
    store: StoreName,
    product_ids: Annotated[list[str], Field(description="Vare-id'er fra samme butik, op til 50.")],
) -> dict:
    """Næringsindhold pr. 100 g eller 100 ml fra butikkens varedeklaration: energy_kj, energy_kcal, fat,
    saturated_fat, carbohydrate, sugar, protein, salt, fibre som tekst ("0.13", "<0.5"), null, når
    deklarationen udelader en linje. Ingen deklaration (ofte frisk kød, frugt): `nutrition` null
    med en `reason`. Op til 50 id'er fra search_products, list_offers eller compare_basket;
    dubletter fjernes. nemlig, BilkaToGo og REMA 1000; intet login nødvendigt."""
    ids = list(dict.fromkeys(i.strip() for i in product_ids if i.strip()))  # order kept
    if not ids or len(ids) > MAX_ITEMS:
        raise ToolError(
            "Ingen vare-id'er angivet." if not ids else f"Højst {MAX_ITEMS} varer pr. kald."
        )
    return _out({"products": await _call(store, "nutrition", ids)})


@_tool(READ)
async def compare_basket(
    items: Annotated[
        list[str], Field(description='Én linje pr. vare med mængden, fx "rugbrød 1 kg".')
    ],
    stores: StoreNames = None,
) -> dict:
    """Pris en indkøbsliste i hver butik, fx ["2 x letmælk 1 l", "rugbrød", "æg 10 stk"].
    Mængder, enhedspriser, flerkøb og tilbudsgrænser bruges til at foreslå varer og op til fem
    candidates med flag for navn, størrelse og tilberedning. Ord alene er en mulig erstatning,
    aldrig et eksakt match. Tjek forslagene. Kun komplette kurve med kendt pris, fragt og lager
    rangeres; gæt uden navnematch medregnes ikke. Ukendt vises med årsag, aldrig som 0.
    Minimumskøb og leveringsnoter vises, når de kendes. Kun læsning."""
    items = [i.strip() for i in items if i.strip()]
    if not items:
        raise ToolError("Indkøbslisten er tom.")
    if len(items) > MAX_ITEMS:
        raise ToolError(f"Højst {MAX_ITEMS} varer pr. liste.")
    names = stores or _names(None)
    available = providers.all_providers()
    unknown = [n for n in names if n not in available]
    if unknown:
        raise ToolError(f"Ukendt butik: {', '.join(unknown)}.")
    results = await asyncio.gather(
        *(grocery_basket.quote(available[n], items) for n in names), return_exceptions=True
    )
    quotes, baskets = {}, []
    for name, result in zip(names, results, strict=True):
        if isinstance(result, BaseException):
            result = Outcome.unavailable(_error_text(name, result))
        if isinstance(result, Outcome):
            quotes[name] = {**plain(result), "error": result.reason}
        else:
            strict, quotes[name] = result
            baskets.append(strict)
    verdict = basket.compare(baskets)
    return _out(
        plain(
            {
                "stores": quotes,
                "cheapest": verdict.cheapest_complete,
                "ranked": verdict.ranked,
                "comparable_totals": {n: verdict.baskets[n].total for n in verdict.ranked},
                "summary": verdict.summary,
            }
        )
    )
