"""Regressions from the review of the Klarna APP change. Synthetic data, no network."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from mcp import Client

from shopping_mcp import server
from shopping_mcp.contract import basket, registry
from shopping_mcp.contract.fake import FakeProvider
from shopping_mcp.contract.model import (
    Identity,
    Market,
    Offer,
    Provenance,
    ShippingScope,
    Wanted,
)
from shopping_mcp.contract.states import Availability, Unknown
from shopping_mcp.stores.klarna_app import KlarnaAppProvider
from tests.klarna_mock import TOKEN, FakeKlarna

D = Decimal
ONE, TWO = "02000000000619", "02000000000626"  # valid synthetic gtin14s


async def _nosleep(_):
    return None


def make(fake: FakeKlarna, token: str = TOKEN) -> KlarnaAppProvider:
    return KlarnaAppProvider(token=token, client=fake.client(), sleep=_nosleep)


def money(value: str) -> dict:
    return {"value": value, "currency": "DKK"}


def offer(merchant: str, price: str, shipping: str | None, sku: str | None = None, **extra):
    return {
        "merchant": {"merchantName": merchant, "merchantProductSku": sku or f"{merchant}-sku"},
        "offerUrl": "https://example.invalid/out",
        "price": money(price),
        "shippingCost": None if shipping is None else money(shipping),
        "stockStatus": "IN_STOCK",
        **extra,
    }


def product(number: int, name: str, gtin: str, offers: list[dict]) -> dict:
    return {
        "product": {
            "productIdentifier": f"krn:kpdc:product:{number}",
            "name": name,
            "brand": {"name": "Synth"},
            "klarnaProductPageUrl": "https://example.invalid/p",
            "gtin14s": [gtin],
            "itemCondition": "NEW",
        },
        "offers": offers,
    }


def shop(*products: dict) -> FakeKlarna:
    return FakeKlarna({"products": list(products)})


async def call(tool: str, args: dict) -> dict:
    async with Client(server.mcp, mode="legacy") as client:
        result = await client.call_tool(tool, args)
    assert not result.is_error, result
    return json.loads("".join(c.text for c in result.content if c.type == "text"))


@pytest.fixture
def klarna(monkeypatch):
    """Register a Klarna provider on a fake server as the only extra source."""

    def install(fake: FakeKlarna) -> KlarnaAppProvider:
        provider = make(fake)
        monkeypatch.setenv("SHOPPING_KLARNA_APP_TOKEN", TOKEN)
        monkeypatch.setattr(registry, "_klarna_cache", {TOKEN: provider})
        return provider

    return install


async def klarna_basket(items: list[dict]) -> dict:
    out = await call("compare_offers_basket", {"items": items, "providers": ["klarna-app"]})
    return out["comparison"]["baskets"]["klarna-app"]


def item(name: str, gtin: str) -> dict:
    return {"text": name, "gtin": gtin}


# --- 1: shipping is per merchant -----------------------------------------------------------


async def test_two_merchants_pay_two_shipping_fees_through_the_tool(klarna):
    klarna(
        shop(
            product(1, "Alfa", ONE, [offer("A", "100.00", "49.00")]),
            product(2, "Beta", TWO, [offer("B", "200.00", "39.00")]),
        )
    )
    got = await klarna_basket([item("Alfa", ONE), item("Beta", TWO)])
    assert got["shipping"] == "88.00" and got["total"] == "388.00"


async def test_one_merchant_with_unstated_scope_is_charged_per_line_and_flagged(klarna):
    klarna(
        shop(
            product(1, "Alfa", ONE, [offer("A", "100.00", "49.00", "one")]),
            product(2, "Beta", TWO, [offer("A", "200.00", "39.00", "two")]),
        )
    )
    got = await klarna_basket([item("Alfa", ONE), item("Beta", TWO)])
    assert got["total"] == "388.00" and "for høj" in " ".join(got["flags"])


def _offer(offer_id: str, merchant: str, price: str, shipping: str, currency: str = "DKK"):
    return Offer(
        provider="x",
        offer_id=offer_id,
        identity=Identity(offer_id.split("-")[0]),
        price=D(price),
        provenance=Provenance("x", "fixture", datetime(2026, 12, 8, tzinfo=UTC)),
        market=Market(currency=currency),
        in_stock=True,
        shipping_cost=D(shipping),
        merchant=merchant,
    )


def _build(*pools: list[Offer]):
    wanted = [Wanted(pool[0].identity.name) for pool in pools]
    return basket.build("x", wanted, list(pools), allow_substitutes=True)


def test_shipping_in_two_currencies_is_never_added():
    got = _build([_offer("alfa-1", "A", "100", "49")], [_offer("beta-1", "B", "20", "4", "EUR")])
    assert isinstance(got.total, Unknown) and isinstance(got.items_total, Unknown)


# --- 2: the delivered price decides ----------------------------------------------------------


async def test_free_shipping_beats_a_lower_price_with_a_high_fee(klarna):
    klarna(
        shop(product(1, "Alfa", ONE, [offer("A", "100.00", "99.00"), offer("B", "110.00", "0.00")]))
    )
    got = await klarna_basket([item("Alfa", ONE)])
    assert got["lines"][0]["offer"]["merchant"] == "B" and got["total"] == "110.00"


async def test_unknown_shipping_loses_to_a_known_delivered_price_and_says_so(klarna):
    klarna(
        shop(product(1, "Alfa", ONE, [offer("A", "100.00", None), offer("B", "110.00", "0.00")]))
    )
    got = await klarna_basket([item("Alfa", ONE)])
    assert got["total"] == "110.00" and "ukendt fragt" in " ".join(got["lines"][0]["notes"])


async def test_only_unknown_shipping_never_gives_a_total(klarna):
    klarna(shop(product(1, "Alfa", ONE, [offer("A", "100.00", None)])))
    got = await klarna_basket([item("Alfa", ONE)])
    assert got["total"]["unknown"] and got["shipping"]["unknown"]


def test_a_per_order_merchant_is_weighed_across_the_whole_list():
    def pool(name):
        rows = [("A", "100", "49"), ("B", "90", "99"), ("C", "140", "0")]
        return [
            replace(_offer(f"{name}-{m}", m, p, s), shipping_scope=ShippingScope.PER_ORDER)
            for m, p, s in rows
        ]

    got = _build(pool("alfa"), pool("beta"))
    assert got.total == D("249") and {ln.offer.merchant for ln in got.lines} == {"A"}


# --- 3: one bad source never takes the others with it ----------------------------------------


@pytest.mark.parametrize(
    "endpoint,body",
    [
        ("/search/", {"products": 5}),
        ("/search/", {"error": "x"}),
        ("/search/", []),
        ("/offers/", {"productListings": 5}),
        ("/offers/", {"error": "x"}),
        ("/offers/", "x"),
        (
            "/offers/",
            {
                "productListings": [
                    {"product": {"productIdentifier": "krn:kpdc:product:1"}, "offers": 5}
                ]
            },
        ),
    ],
)
async def test_an_answer_of_the_wrong_shape_is_unavailable(endpoint, body):
    import httpx

    fake = shop(product(1, "Alfa", ONE, [offer("A", "1.00", "0.00")]))
    fake.override = lambda r: httpx.Response(200, json=body) if endpoint in r.url.path else None
    out = await make(fake).search("Alfa")
    assert out.availability is Availability.UNAVAILABLE and out.value is None


async def test_an_empty_list_of_products_is_still_an_empty_success():
    out = await make(shop()).search("Alfa")
    assert out.is_ok and out.is_empty


@pytest.mark.parametrize("tool", ["search_offers", "compare_offers_basket"])
async def test_a_source_that_raises_leaves_the_healthy_ones(monkeypatch, tool):
    good, bad = FakeProvider("demo-a"), FakeProvider("demo-b")

    async def boom(*args, **kwargs):
        raise TypeError("synthetic failure")

    monkeypatch.setattr(bad, "search", boom)
    monkeypatch.setattr(bad, "lookup", boom)
    monkeypatch.setattr(registry, "all_providers", lambda: {"demo-a": good, "demo-b": bad})
    from shopping_mcp import provider_tools

    monkeypatch.setattr(provider_tools, "all_providers", registry.all_providers)
    if tool == "search_offers":
        out = await call(tool, {"query": "powerbank"})
        assert out["demo-a"]["value"] and out["demo-b"]["status"] == "unavailable"
    else:
        out = await call(tool, {"items": [{"text": "powerbank"}]})
        assert "demo-a" in out["comparison"]["baskets"]
        assert out["skipped"]["demo-b"]["status"] == "unavailable"


# --- 4: the limit counts offers in search_offers, not the basket's candidates ----------------


async def test_search_offers_caps_offers_but_the_basket_sees_them_all(klarna):
    rows = [offer(f"M{i}", f"{200 - i}.00", "0.00") for i in range(30)]
    klarna(shop(product(1, "Alfa", ONE, rows)))
    out = await call("search_offers", {"query": "Alfa", "providers": ["klarna-app"], "limit": 1})
    assert len(out["klarna-app"]["value"]) == 1
    got = await klarna_basket([item("Alfa", ONE)])
    assert got["total"] == "171.00"  # the 30th offer


# --- 5-8 ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url", ["javascript:alert(1)", "data:text/html,x", "file:///etc/passwd", "//x.invalid/p"]
)
async def test_only_http_and_https_urls_pass(url):
    row = product(1, "Alfa", ONE, [offer("A", "1.00", "0.00", offerUrl=url)])
    got = (await make(shop(row)).search("Alfa")).value[0]
    assert got.url == got.provenance.url == "https://example.invalid/p"
    row["product"]["klarnaProductPageUrl"] = url
    got = (await make(shop(row)).search("Alfa")).value[0]
    assert got.url is None and got.provenance.url is None


async def test_the_same_sku_at_two_merchants_is_two_offer_ids():
    rows = [offer("A", "1.00", "0.00", "SKU"), offer("B", "2.00", "0.00", "SKU")]
    rows += [offer("B", "3.00", "0.00", "SKU")]
    got = (await make(shop(product(1, "Alfa", ONE, rows))).search("Alfa")).value
    assert len({o.offer_id for o in got}) == 3


@pytest.mark.parametrize("token", ["hemmelig-nøgle", "abc\ndef"])
async def test_a_token_that_cannot_be_a_header_is_explained_without_repeating_it(token):
    fake = shop()
    out = await make(fake, token=token).search("Alfa")
    assert out.availability is Availability.NEEDS_AUTHORIZATION
    assert "SHOPPING_KLARNA_APP_TOKEN" in out.reason and token not in out.reason
    assert fake.requests == []


async def test_an_invalid_offer_gtin_does_not_hide_the_products_gtin():
    rows = [offer("A", "1.00", "0.00", gtin14="12345")]
    got = (await make(shop(product(1, "Alfa", ONE, rows))).search("Alfa")).value[0]
    assert got.ids.gtin == ONE
