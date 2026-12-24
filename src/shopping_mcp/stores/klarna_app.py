"""Klarna's Agentic Product Protocol (APP, Pricerunner's partner API) as a read-only provider.

Official, partner-gated: every request needs a `tokenId` from Klarna's onboarding. Without the
token the provider says `needs_authorization` and never calls out. It is built strictly against
the published OpenAPI file and docs, and tested only against synthetic fixtures.

What it maps: product search (v2) and product listings (the offers per merchant). What APP does
not have, and so this does not: a GTIN query (exact matching uses the `gtin14` that comes back),
price history, alerts, delivery terms, orders or a cart. Every field is optional on our side: a
missing price, shipping, stock or delivery time becomes `Unknown`, never 0 or "in stock".
The provider is stateless: no storage and no scheduling (docs/adr/0021).

Configuration (environment):
  SHOPPING_KLARNA_APP_TOKEN   the tokenId. Never logged, redacted from every error.
  SHOPPING_KLARNA_APP_BASE    default https://api.pricerunner.com
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlsplit

import httpx

from shopping_mcp.contract.matching import valid_gtin
from shopping_mcp.contract.model import (
    Condition,
    Identifiers,
    Identity,
    Market,
    Offer,
    Provenance,
    ShippingScope,
)
from shopping_mcp.contract.provider import Provider
from shopping_mcp.contract.states import (
    Availability,
    Capability,
    CapabilityStatus,
    Outcome,
    Unknown,
)

logging.getLogger("httpx").setLevel(logging.WARNING)  # its INFO logs full URLs

TOKEN_ENV = "SHOPPING_KLARNA_APP_TOKEN"
BASE_ENV = "SHOPPING_KLARNA_APP_BASE"
DEFAULT_BASE = "https://api.pricerunner.com"
USER_AGENT = "shopping-mcp (+https://github.com/ChristianEllehammer/shopping-mcp; klarna-app)"
NAME = "klarna-app"
MAX_IDS = 50  # product identifiers per listings call (APP: more is a 400)
MAX_QUERY = 100  # characters; longer queries degrade results
MAX_PRODUCTS = 100
MAX_BYTES = 5_000_000  # a larger answer is refused, not read into memory
RETRIES = 2  # extra attempts on timeouts, network errors and 5xx
CURRENCIES = {"DK": "DKK", "SE": "SEK", "NO": "NOK"}

NEEDS_TOKEN = (
    "Klarna APP kræver et adgangstoken fra Klarnas onboarding. "
    f"Sæt {TOKEN_ENV}, når du har fået det."
)
BAD_TOKEN = (
    f"{TOKEN_ENV} indeholder tegn, der ikke kan sendes (kun synlige ASCII-tegn). "
    "Kopiér tokenet igen fra Klarna."
)
NO_GTIN_QUERY = (
    "Klarna APP kan ikke slå op på EAN. Eksakte match bruger de gtin14, som søgningen returnerer."
)

_STOCK = {"IN_STOCK": True, "OUT_OF_STOCK": False}
_CONDITIONS = {"NEW": "new", "USED": "used", "REFURBISHED": "refurbished"}


def token_from_env() -> str | None:
    return os.environ.get(TOKEN_ENV, "").strip() or None


def _dig(raw: Any, *path: str) -> Any:
    for key in path:
        if not isinstance(raw, dict):
            return None
        raw = raw.get(key)
    return raw


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _web_url(value: Any) -> str | None:
    """An http or https address with a host, else None: the human may click it."""
    text = (_text(value) or "").strip()
    if not text.isprintable() or " " in text:
        return None
    try:
        parts = urlsplit(text)
        _ = parts.port  # raises on a port that is not a number
    except ValueError:
        return None
    return text if parts.scheme in ("http", "https") and parts.hostname else None


def _list(body: Any, key: str) -> list | None:
    found = body.get(key) if isinstance(body, dict) else None
    return found if isinstance(found, list) else None


MAX_MONEY = Decimal(10) ** 9
CENT = Decimal("0.01")


def _money(raw: Any, currency: str, what: str, allow_zero: bool = False) -> Decimal | Unknown:
    """A Price object with at most two decimals (ADR 0002). Docs call the number `value`, the
    OpenAPI file `amount`: take either. Never rounded: more precision than a cent, a missing or
    other currency, a non-number, a huge value or a price of 0 is unknown (only a shipping
    charge may be an explicit 0)."""
    if not isinstance(raw, dict):
        return Unknown(f"{what} er ikke oplyst.")
    text = raw.get("value")
    if text in (None, ""):
        text = raw.get("amount")
    if text in (None, ""):
        return Unknown(f"{what} er ikke oplyst.")
    if raw.get("currency") != currency:
        return Unknown(f"{what} har ingen eller en anden valuta ({raw.get('currency')}).")
    unreadable = Unknown(f"{what} kunne ikke læses.")
    if isinstance(text, bool) or not isinstance(text, str | int | float):
        return unreadable
    try:
        value = Decimal(str(text))
        if not value.is_finite() or value < 0 or value >= MAX_MONEY:
            return unreadable
        if value != value.quantize(CENT) or (value == 0 and not allow_zero):
            return unreadable
        return abs(value.quantize(CENT))  # abs: "-0.00" is 0.00
    except InvalidOperation:
        return unreadable


APPROVED_HOSTS = frozenset({"api.pricerunner.com", "api-us.pricerunner.com"})


def approved_origin(base: str) -> str | None:
    """The origin if `base` is exactly an approved one, else None: https, an approved host,
    the default port, no userinfo, no query, no fragment and no path."""
    try:
        parts = urlsplit(base)
        port = parts.port
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    ok = (
        parts.scheme == "https"
        and host in APPROVED_HOSTS
        and port in (None, 443)
        and "@" not in parts.netloc
        and "\\" not in base
        and not parts.query
        and not parts.fragment
        and parts.path in ("", "/")
        and "?" not in base
        and "#" not in base
    )
    return f"https://{host}" if ok else None


class KlarnaAppProvider(Provider):
    name = NAME
    label = "Klarna APP (Pricerunner)"

    def __init__(
        self,
        token: str | None = None,
        base: str | None = None,
        market: str = "DK",
        client: httpx.AsyncClient | None = None,
        now=lambda: datetime.now(UTC),
        sleep=asyncio.sleep,
    ) -> None:
        self._token = token if token is not None else token_from_env()
        wanted = (base or os.environ.get(BASE_ENV) or DEFAULT_BASE).strip()
        self._origin = approved_origin(wanted)  # None: refused, nothing is ever sent
        self._base = self._origin or wanted
        self._market = market.upper()
        self.market = Market(self._market, CURRENCIES.get(self._market, "EUR"), True)
        self._client = client or httpx.AsyncClient(timeout=20, follow_redirects=False)
        self._now, self._sleep = now, sleep

    def __repr__(self) -> str:
        return f"KlarnaAppProvider(base={self._base!r}, market={self._market!r}, token=***)"

    # --- capabilities -------------------------------------------------------------------

    def _problem(self) -> CapabilityStatus | None:
        if not self._token:
            return CapabilityStatus(Availability.NEEDS_AUTHORIZATION, NEEDS_TOKEN)
        if not (self._token.isascii() and self._token.isprintable()):
            return CapabilityStatus(Availability.NEEDS_AUTHORIZATION, BAD_TOKEN)
        if not self._origin:
            return CapabilityStatus(
                Availability.UNAVAILABLE,
                f"{BASE_ENV} skal være https://api.pricerunner.com eller "
                "https://api-us.pricerunner.com, uden port, sti eller brugernavn.",
            )
        return None

    def capabilities(self) -> dict[Capability, CapabilityStatus]:
        ready = self._problem() or CapabilityStatus(Availability.SUPPORTED)
        status = {c: CapabilityStatus(Availability.UNSUPPORTED) for c in Capability}
        status[Capability.CATALOG_SEARCH] = ready
        status[Capability.OFFERS] = ready
        status[Capability.EXACT_LOOKUP] = CapabilityStatus(Availability.UNSUPPORTED, NO_GTIN_QUERY)
        return status

    # --- HTTP ---------------------------------------------------------------------------

    def _redact(self, text: str) -> str:
        return text.replace(self._token, "***") if self._token else text

    def _down(self, text: str) -> Outcome[Any]:
        return Outcome.unavailable(self._redact(text))

    async def _get(self, path: str, params: dict[str, Any]) -> Outcome[Any]:
        url = f"{self._base}{path.format(market=self._market)}"
        headers = {
            "tokenId": self._token or "",
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }
        resp, body = None, None
        for attempt in range(RETRIES + 1):
            try:
                resp, body = await self._fetch(url, params, headers)
            except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError) as exc:
                if attempt == RETRIES:
                    return self._down(f"Klarna APP svarer ikke ({type(exc).__name__}).")
            except httpx.HTTPError as exc:
                return self._down(f"Kan ikke nå Klarna APP ({type(exc).__name__}).")
            else:
                if resp.status_code == 429:
                    return self._down(self._rate_limited(resp))
                if resp.status_code < 500:
                    break
                if attempt == RETRIES:
                    return self._down(f"Klarna APP svarer {resp.status_code}. Prøv igen senere.")
            await self._sleep(0.5 * 2**attempt)
        return self._read(resp, body)

    async def _fetch(
        self, url: str, params: dict[str, Any], headers: dict[str, str]
    ) -> tuple[httpx.Response, bytes | None]:
        """The response and its body. None: the body is larger than MAX_BYTES and was dropped."""
        async with self._client.stream(
            "GET", url, params=params, headers=headers, follow_redirects=False
        ) as resp:
            body = bytearray()
            if resp.status_code == 200:
                async for chunk in resp.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        return resp, None
            return resp, bytes(body)

    @staticmethod
    def _rate_limited(resp: httpx.Response) -> str:
        wait = resp.headers.get("retry-after", "").strip()
        after = f" Prøv igen om {wait} sekunder." if wait.isdigit() else " Prøv igen om lidt."
        return "Klarna APP siger, at der er for mange kald (429)." + after

    def _read(self, resp: httpx.Response, body: bytes | None) -> Outcome[Any]:
        code = resp.status_code
        if resp.url.host != urlsplit(self._base).hostname:
            return self._down("Klarna APP svarede fra en anden adresse: afvist.")
        if code in (401, 403):
            return Outcome.needs_authorization(
                "Klarna APP afviste tokenet (403). Tjek tokenet og dets område."
            )
        if 300 <= code < 400:
            return self._down("Klarna APP svarede med en omdirigering: ikke fulgt.")
        if code != 200:
            return self._down(f"Klarna APP svarer {code}.")
        if body is None:
            return self._down("Klarna APP svarede med for meget data: afvist.")
        try:
            return Outcome.ok(json.loads(body))
        except (ValueError, RecursionError):
            return self._down("Klarna APP svarede ikke med læsbar JSON.")

    def _bad_shape(self) -> Outcome[Any]:
        return self._down("Klarna APP svarede i et ukendt format.")

    # --- capabilities: search and offers ------------------------------------------------

    async def search(self, query: str, limit: int = 10) -> Outcome[list[Offer]]:
        if problem := self._problem():
            return Outcome(problem.availability, None, problem.reason)
        query = " ".join(query.split())[:MAX_QUERY]
        if not query:
            return Outcome.ok([])
        size = max(1, min(limit, MAX_PRODUCTS))
        found = await self._get(
            "/agentic/v2/product/search/{market}", {"q": query, "size": size, "offset": 0}
        )
        if not found.is_ok:
            return Outcome(found.availability, None, found.reason)
        rows = _list(found.value, "products")
        if rows is None:
            return self._bad_shape()
        return await self._with_offers([p for p in rows if isinstance(p, dict)][:size])

    async def offers(self, limit: int = 25, category: str | None = None) -> Outcome[list[Offer]]:
        """APP has no list of campaigns. `category` is a search phrase: the offers of the best
        hits. Without it there is nothing to list, which is an empty success."""
        if problem := self._problem():
            return Outcome(problem.availability, None, problem.reason)
        if not category:
            return Outcome.ok([])
        return await self.search(category, limit)

    async def _with_offers(self, products: list[dict]) -> Outcome[list[Offer]]:
        products = [p for p in products if _text(p.get("productIdentifier"))]
        ids = [p["productIdentifier"] for p in products]
        listings: dict[str, dict] = {}
        for start in range(0, len(ids), MAX_IDS):
            batch = ids[start : start + MAX_IDS]
            got = await self._get(
                "/agentic/v1/product/offers/{market}", {"productIdentifiers": ",".join(batch)}
            )
            if not got.is_ok:
                return Outcome(got.availability, None, got.reason)
            rows = _list(got.value, "productListings")
            if rows is None:
                return self._bad_shape()
            for listing in rows:
                if not isinstance(_dig(listing, "offers"), list | None):
                    return self._bad_shape()
                key = _dig(listing, "product", "productIdentifier")
                if _text(key):
                    listings[key] = listing
        seen = self._now()
        out: list[Offer] = []
        used: set[str] = set()
        for product in products:
            key = product["productIdentifier"]
            listing = listings.get(key)
            merged = {**product, **(_dig(listing, "product") or {})} if listing else product
            raw_offers = [o for o in (_dig(listing, "offers") or []) if isinstance(o, dict)]
            if not raw_offers and isinstance(product.get("cheapestOffer"), dict):
                raw_offers = [product["cheapestOffer"]]
            if not raw_offers:
                out.append(self._offer(merged, {}, key, seen))
            for i, raw in enumerate(raw_offers):
                sku = _text(_dig(raw, "merchant", "merchantProductSku"))
                shop = _text(_dig(raw, "merchant", "id")) or _text(
                    _dig(raw, "merchant", "merchantName")
                )
                offer_id = f"{key}:{shop or i}:{sku or i}"
                if offer_id in used:  # the same merchant listing one SKU twice
                    offer_id = f"{key}:{shop or i}:{i}:{sku or i}"
                used.add(offer_id)
                out.append(self._offer(merged, raw, offer_id, seen))
        return Outcome.ok(out)

    # --- mapping ------------------------------------------------------------------------

    def _offer(self, product: dict, raw: dict, offer_id: str, seen: datetime) -> Offer:
        currency = self.market.currency
        raw_gtins = product.get("gtin14s")
        gtins = [g for g in raw_gtins if _text(g)] if isinstance(raw_gtins, list) else []
        own = raw.get("gtin14")
        if valid_gtin(_text(own)):
            ids = Identifiers(gtin=own)
        elif gtins:
            ids = Identifiers(gtin=gtins[0], other_gtins=tuple(gtins[1:]))  # several: ambiguous
        else:
            ids = Identifiers(gtin=_text(own))  # as written: matching rejects an invalid one
        merchant = raw.get("merchant") if isinstance(raw.get("merchant"), dict) else {}
        brand = product.get("brand") if isinstance(product.get("brand"), dict) else {}
        url = _web_url(raw.get("offerUrl")) or _web_url(product.get("klarnaProductPageUrl"))
        price = _money(raw.get("price"), currency, "Pris")
        status = raw.get("stockStatus")
        if isinstance(status, str) and status in _STOCK:
            in_stock: bool | Unknown = _STOCK[status]
        else:
            in_stock = Unknown(
                f"Lagerstatus er ikke 'på lager' ({status if isinstance(status, str) and status else 'ikke oplyst'})."
            )
        days = _dig(raw, "deliveryTime", "maxDays")
        delivery: int | Unknown = (
            days
            if isinstance(days, int) and not isinstance(days, bool) and days >= 0
            else Unknown("Leveringstid er ikke oplyst.")
        )
        cond = str(raw.get("condition") or product.get("itemCondition") or "").upper()
        return Offer(
            provider=NAME,
            offer_id=offer_id,
            identity=Identity(
                name=_text(product.get("name")) or offer_id,
                brand=_text(brand.get("name")),
                ids=ids,
            ),
            price=price,
            provenance=Provenance(NAME, "partner-api", seen, url),
            condition=Condition(_CONDITIONS.get(cond, "unknown")),
            market=self.market,
            in_stock=in_stock,
            shipping_cost=_money(raw.get("shippingCost"), currency, "Fragt", allow_zero=True),
            delivery_days=delivery,
            url=url,
            merchant=_text(merchant.get("merchantName")) or _text(merchant.get("id")),
            shipping_scope=ShippingScope.UNSTATED,
        )
