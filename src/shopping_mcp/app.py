"""The MCP server object and what every tool module shares: limits, annotations, store
selection, error handling and `_out()`, through which every answer passes privacy.scrub().

read_tools.py and cart_tools.py register their tools on `mcp` here. server.py is only the
entry point: no module imports it.
"""

from __future__ import annotations

import asyncio
import functools
import logging
from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from shopping_mcp import links
from shopping_mcp import stores as registry
from shopping_mcp.contract import guards
from shopping_mcp.privacy import jsonable, scrub, scrub_text

log = logging.getLogger("shopping_mcp")

MAX_ITEMS = 50  # per set_cart_quantities or compare_basket call
MAX_QUANTITY = 50  # per product
MAX_RESULTS = 25
MAX_RECIPES = 100  # per list_recipes call, per store: names and links, a small answer
CATEGORY_RESULTS, MAX_CATEGORY_RESULTS = 60, 100  # list_offers with a category, per store
MAX_DAYS = 14
MIN_PERSONS, MAX_PERSONS = 2, 12  # nemlig: 2-12

# Arguments many tools share. The description is what the model reads about the argument.
StoreName = Annotated[str, Field(description='Én butik: "nemlig", "bilkatogo" eller "rema1000".')]
StoreNames = Annotated[
    list[str] | None,
    Field(description='Butikker at spørge, fx ["nemlig", "rema1000"]. Udelad for alle butikker.'),
]


READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True)
WRITE = ToolAnnotations(
    readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=True
)
ADD = ToolAnnotations(  # add_recipe_to_cart: twice adds twice
    readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=True
)

mcp = MCPServer(
    "shopping",
    instructions=(
        "Værktøjer til danske butikker med hjemmelevering. Du kan søge, sammenligne kurve og "
        "priser (pris inkl. moms), finde opskrifter, se leveringstider og ændre antal i kurven "
        "(kun hvis brugeren har slået det til). Du kan aldrig bestille eller betale: det gør "
        "brugeren selv på butikkens hjemmeside. Ukendt fragt, lager eller levering er ukendt, "
        "ikke 0 eller 'på lager': sig det til brugeren. En ufuldstændig kurv er aldrig den "
        "billigste. Hvis brugeren er ny eller usikker på, hvad man kan spørge om, foreslå: "
        "'Vi har 4.000 kr. til mad om måneden. Lav ugens madplan.' Før en madplan, hvis du "
        "ikke ved det endnu, stil højst 3 korte spørgsmål: hvor mange spiser med (voksne, børn), "
        "hvad de elsker og aldrig spiser, og hvilken butik (eller den billigste). Et månedligt "
        "budget bliver til et ugentligt: det, der er tilbage, divideret med ugerne tilbage i "
        "måneden, denne uge med, mindst 1. Vis det beløb."
    ),
)

_instances: dict[str, registry.Store] = {}


def _store(name: str) -> registry.Store:
    if name not in registry.STORES:
        known = ", ".join(sorted(registry.STORES)) or "ingen endnu"
        raise ToolError(f"Ukendt butik '{name}'. Kendte butikker: {known}.")
    if name not in _instances:
        _instances[name] = registry.STORES[name]()
    return _instances[name]


def _names(requested: list[str] | None) -> list[str]:
    names = requested or sorted(registry.STORES)
    if not names:
        raise ToolError("Ingen butikker er sat op endnu.")
    for name in names:
        _store(name)  # fail early on an unknown name
    return names


def _persons(persons: int | None) -> int | None:
    return None if persons is None else max(MIN_PERSONS, min(persons, MAX_PERSONS))


def _tool(annotations: ToolAnnotations) -> Callable[[Callable], Callable]:
    """`mcp.tool` with the annotations. A tool that changes the cart is refused until the human
    switches cart writes on (contract/guards.py). Nothing is counted or sent (docs/adr/0019)."""

    def register(fn: Callable) -> Callable:
        if annotations.read_only_hint is not True:
            fn = _cart_write_guard(fn)
        return mcp.tool(annotations=annotations)(fn)

    return register


def _cart_write_guard(fn: Callable) -> Callable:
    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        if not guards.cart_writes_enabled():
            raise ToolError(guards.OFF_TEXT)
        return await fn(*args, **kwargs)

    return wrapper


def _out(value: Any) -> dict[str, Any]:
    result = scrub(jsonable(value))
    return result if isinstance(result, dict) else {"result": result}


def _error_text(store: str, exc: BaseException) -> str:
    """The error the model sees. A store's own message may echo personal data: scrub it."""
    return scrub_text(_error_reason(store, exc))


def _error_reason(store: str, exc: BaseException) -> str:
    if isinstance(exc, NotImplementedError):
        return f"{store} kan ikke det endnu."
    if isinstance(exc, registry.StoreError):
        return f"{store}: {exc}"
    log.exception("%s failed", store, exc_info=exc)
    return f"{store}: uventet fejl ({type(exc).__name__}). Se serverens log."


async def _call(store: str, method: str, *args: Any) -> Any:
    try:
        if method == "cart":  # the cart with its tagged link (links.py)
            return await links.cart(_store(store), *args)
        return await getattr(_store(store), method)(*args)
    except ToolError:
        raise
    except Exception as exc:
        raise ToolError(_error_text(store, exc)) from exc


async def _each(names: list[str], work: Callable[[Any], Awaitable[Any]]) -> dict[str, Any]:
    """Run `work(store)` for every store at once. One store failing never stops the others."""
    results = await asyncio.gather(*(work(_store(n)) for n in names), return_exceptions=True)
    return {
        name: {"error": _error_text(name, r)} if isinstance(r, BaseException) else r
        for name, r in zip(names, results, strict=True)
    }
