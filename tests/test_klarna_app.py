"""KlarnaAppProvider against synthetic fixtures through httpx.MockTransport. No network."""

from datetime import UTC, datetime
from decimal import Decimal

import httpx
import pytest

from shopping_mcp.contract import guards
from shopping_mcp.contract.model import Condition, Identifiers, ShippingScope
from shopping_mcp.contract.states import Availability, Capability, Unknown
from shopping_mcp.stores.klarna_app import MAX_IDS, KlarnaAppProvider
from tests.klarna_mock import TOKEN, FakeKlarna, load

NOW = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)


async def _nosleep(_):
    return None


def make(fake: FakeKlarna | None = None, token: str | None = TOKEN, **kw) -> KlarnaAppProvider:
    fake = fake or FakeKlarna()
    return KlarnaAppProvider(
        token=token, client=fake.client(), now=lambda: NOW, sleep=_nosleep, **kw
    )


def by_id(offers):
    return {o.offer_id.split(":")[-1]: o for o in offers}


async def test_search_maps_search_and_offer_fields():
    out = await make().search("MX Master 3S", 5)
    assert out.is_ok
    o = by_id(out.value)
    b = o["B-M3S"]  # the OpenAPI spelling: price.amount
    assert b.price == Decimal("679.00") and b.shipping_cost == Decimal("39.00")
    assert b.in_stock is True and b.delivery_days == 4
    assert b.merchant == "Synth Shop B" and b.identity.brand == "Logitech"
    assert b.identity.name == "MX Master 3S Graphite"
    assert b.ids.gtin == "02000000000626"  # gtin14 from the product
    assert b.provenance.provider == "klarna-app" and b.provenance.source == "partner-api"
    assert b.provenance.observed_at == NOW and b.provenance.url == b.url
    assert b.url.startswith("https://example.invalid/out/")
    assert b.shipping_scope is ShippingScope.UNSTATED
    assert b.condition is Condition.NEW  # from the product's itemCondition


async def test_unknowns_are_unknown_never_zero_or_in_stock():
    offers = by_id((await make().search("MX Master 4", 5)).value)
    b = offers["B-M4"]  # shippingCost null
    assert isinstance(b.shipping_cost, Unknown)
    assert b.price == Decimal("879.00")
    combo = by_id((await make().search("Combo", 5)).value)["B-COMBO"]
    assert isinstance(combo.in_stock, Unknown) and "BACKORDER" in combo.in_stock.reason
    used = by_id((await make().search("MX Master 3S", 5)).value)["U-M3S"]
    assert isinstance(used.delivery_days, Unknown)  # minDays/maxDays both null
    assert used.condition is Condition.USED  # the offer's own condition wins


async def test_out_of_stock_is_false_and_missing_fields_do_not_crash():
    offers = by_id((await make().search("MX Master 3S", 5)).value)
    assert offers["A-M3S"].in_stock is False
    fake = FakeKlarna()
    fake.data["products"][0]["offers"] = [
        {},
        {"price": {"value": "abc", "currency": "DKK"}},
        {"price": {"value": "5", "currency": "SEK"}},
        {"price": {"value": "-1"}},
    ]
    got = (await make(fake).search("MX Master 4", 5)).value
    assert len(got) == 4
    for o in got:
        assert isinstance(o.price, Unknown) and isinstance(o.shipping_cost, Unknown)
        assert isinstance(o.in_stock, Unknown) and isinstance(o.delivery_days, Unknown)
        assert o.condition is Condition.NEW and o.merchant is None


async def test_a_product_without_offers_is_one_offer_with_unknown_price():
    fake = FakeKlarna()
    fake.data["products"][4]["offers"] = []
    got = (await make(fake).search("Palm", 5)).value
    assert len(got) == 1 and isinstance(got[0].price, Unknown)


async def test_several_gtins_stay_ambiguous():
    fake = FakeKlarna()
    p = fake.data["products"][0]
    p["product"]["gtin14s"] = ["02000000000619", "02000000000626"]
    for o in p["offers"]:
        o.pop("gtin14", None)
    o = (await make(fake).search("MX Master 4", 5)).value[0]
    assert len(o.ids.gtins) == 2


async def test_search_with_no_hit_is_an_empty_success_and_blank_query_calls_nothing():
    fake = FakeKlarna()
    p = make(fake)
    out = await p.search("findes-ikke-xyzzy", 5)
    assert out.is_ok and out.is_empty
    n = len(fake.requests)
    assert (await p.search("   ", 5)).is_empty and len(fake.requests) == n


async def test_offers_uses_category_as_search_phrase_else_empty():
    p = make()
    assert (await p.offers(5)).is_empty
    assert (await p.offers(5, "Palm Rest")).value


async def test_requests_send_token_header_honest_user_agent_and_never_follow_redirects():
    fake = FakeKlarna()
    await make(fake).search("Palm", 5)
    for r in fake.requests:
        assert r.headers["tokenId"] == TOKEN
        assert (
            "shopping-mcp" in r.headers["user-agent"]
            and "python-httpx" not in r.headers["user-agent"]
        )
        assert r.url.host == "api.pricerunner.com" and r.method == "GET"
    assert KlarnaAppProvider(token="x")._client.follow_redirects is False


async def test_offers_are_batched_at_most_50_ids_per_call():
    fake = FakeKlarna()
    base = fake.data["products"][0]
    fake.data["products"] = [
        {
            "product": {**base["product"], "productIdentifier": f"krn:kpdc:product:{i}"},
            "offers": base["offers"][:1],
        }
        for i in range(120)
    ]
    out = await make(fake).search("MX Master", 100)
    assert len(out.value) == 100  # 100 products, one offer each
    calls = [r for r in fake.requests if "/offers/" in r.url.path]
    sizes = [len(r.url.params["productIdentifiers"].split(",")) for r in calls]
    assert sizes == [50, 50] and max(sizes) <= MAX_IDS


async def test_no_token_needs_authorization_in_danish_and_makes_no_call():
    fake = FakeKlarna()
    p = KlarnaAppProvider(token=None, client=fake.client())
    p._token = None  # an environment that has no token either
    caps = p.capabilities()
    for cap in (Capability.CATALOG_SEARCH, Capability.OFFERS):
        assert caps[cap].availability is Availability.NEEDS_AUTHORIZATION
        assert "token" in caps[cap].reason and "SHOPPING_KLARNA_APP_TOKEN" in caps[cap].reason
    out = await p.search("x")
    assert out.availability is Availability.NEEDS_AUTHORIZATION and out.value is None
    assert (await p.offers(5, "x")).availability is Availability.NEEDS_AUTHORIZATION
    assert fake.requests == []


def test_token_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("SHOPPING_KLARNA_APP_TOKEN", "from-env")
    monkeypatch.setenv("SHOPPING_KLARNA_APP_BASE", "https://api-us.pricerunner.com/")
    p = KlarnaAppProvider()
    assert p._token == "from-env" and p._base == "https://api-us.pricerunner.com"
    assert "from-env" not in repr(p)


def test_capability_catalog_matches_the_design():
    caps = make().capabilities()
    assert caps[Capability.CATALOG_SEARCH].availability is Availability.SUPPORTED
    assert caps[Capability.OFFERS].availability is Availability.SUPPORTED
    assert caps[Capability.EXACT_LOOKUP].availability is Availability.UNSUPPORTED
    assert "gtin14" in caps[Capability.EXACT_LOOKUP].reason
    for cap in (Capability.DELIVERY_INFO, Capability.ORDER_READS, Capability.GROCERY):
        assert caps[cap].availability is Availability.UNSUPPORTED
    assert caps[Capability.CART_WRITES].availability is Availability.UNSUPPORTED


async def test_lookup_orders_and_cart_are_unsupported(monkeypatch):
    monkeypatch.setenv("SHOPPING_ALLOW_CART_WRITES", "1")
    p = make()
    assert (await p.lookup(Identifiers(gtin="02000000000626"))).availability is (
        Availability.UNSUPPORTED
    )
    assert (await p.orders()).availability is Availability.UNSUPPORTED
    assert (await p.delivery_terms()).availability is Availability.UNSUPPORTED
    assert (await guards.cart_write(p, {"x": 1})).availability is Availability.UNSUPPORTED


async def test_a_wrong_token_is_needs_authorization_and_never_echoed():
    secret = "super-secret-token-value"
    p = make(token=secret)
    out = await p.search("Palm")
    assert out.availability is Availability.NEEDS_AUTHORIZATION
    assert secret not in (out.reason or "") and secret not in repr(p)


async def test_429_is_unavailable_with_retry_after_and_is_not_retried():
    fake = FakeKlarna()
    fake.override = lambda r: httpx.Response(429, headers={"retry-after": "30"})
    out = await make(fake).search("Palm")
    assert out.availability is Availability.UNAVAILABLE and out.value is None
    assert "30 sekunder" in out.reason and "429" in out.reason
    assert len(fake.requests) == 1
    fake.override = lambda r: httpx.Response(429)
    assert "lidt" in (await make(fake).search("Palm")).reason


async def test_5xx_is_retried_a_bounded_number_of_times_then_unavailable():
    fake = FakeKlarna()
    fake.override = lambda r: httpx.Response(503)
    out = await make(fake).search("Palm")
    assert out.availability is Availability.UNAVAILABLE and "503" in out.reason
    assert len(fake.requests) == 3  # one try and two retries

    calls = iter([httpx.Response(500), None])
    fake2 = FakeKlarna()
    fake2.override = lambda r: next(calls, None)
    assert (await make(fake2).search("Palm")).is_ok


async def test_network_errors_and_bad_answers_are_unavailable_with_no_token_in_reason():
    def boom(request):
        raise httpx.ConnectError("failed for tokenId " + TOKEN)

    fake = FakeKlarna()
    fake.override = boom
    out = await make(fake).search("Palm")
    assert out.availability is Availability.UNAVAILABLE and TOKEN not in out.reason
    fake.override = lambda r: httpx.Response(302, headers={"location": "https://evil.invalid/"})
    out = await make(fake).search("Palm")
    assert out.availability is Availability.UNAVAILABLE and "omdirigering" in out.reason
    assert len(fake.requests) == 4  # 3 for the error, and the redirect was not followed: 1
    fake.override = lambda r: httpx.Response(200, content=b"<html>")
    assert (await make(fake).search("Palm")).availability is Availability.UNAVAILABLE


async def test_a_failing_offers_batch_fails_the_whole_search_honestly():
    fake = FakeKlarna()
    fake.override = lambda r: httpx.Response(503) if "/offers/" in r.url.path else None
    out = await make(fake).search("Palm")
    assert out.availability is Availability.UNAVAILABLE and out.value is None


async def test_non_https_base_is_unavailable():
    p = KlarnaAppProvider(token="x", base="http://example.invalid", client=FakeKlarna().client())
    assert p.capabilities()[Capability.CATALOG_SEARCH].availability is Availability.UNAVAILABLE


HOSTILE_BASES = [
    "http://api.pricerunner.com",
    "https://evil.example",
    "https://api.pricerunner.com.evil.example",
    "https://xapi.pricerunner.com",
    "https://evilapi.pricerunner.com",
    "https://api.pricerunner.com@evil.example",
    "https://user@api.pricerunner.com",
    "https://user:pw@api.pricerunner.com",
    "https://api.pricerunner.com:8443",
    "https://api.pricerunner.com/agentic",
    "https://api.pricerunner.com/?a=1",
    "https://api.pricerunner.com#frag",
    "https://api.pricerunner.com\\@evil.example",
    "//api.pricerunner.com",
    "api.pricerunner.com",
    "ftp://api.pricerunner.com",
]


@pytest.mark.parametrize("base", HOSTILE_BASES)
async def test_hostile_base_urls_are_unavailable_and_nothing_is_sent(base):
    fake = FakeKlarna()
    p = KlarnaAppProvider(token=TOKEN, base=base, client=fake.client(), sleep=_nosleep)
    assert p.capabilities()[Capability.CATALOG_SEARCH].availability is Availability.UNAVAILABLE
    out = await p.search("Palm")
    assert out.availability is Availability.UNAVAILABLE and out.value is None
    assert fake.requests == []


@pytest.mark.parametrize(
    "base",
    [
        "https://api.pricerunner.com",
        "https://api.pricerunner.com/",
        "https://API.pricerunner.com",
        "https://api-us.pricerunner.com",
        "https://api.pricerunner.com:443",
    ],
)
async def test_the_approved_origins_work(base):
    p = KlarnaAppProvider(token=TOKEN, base=base, client=FakeKlarna().client(), sleep=_nosleep)
    assert p.capabilities()[Capability.CATALOG_SEARCH].availability is Availability.SUPPORTED


async def test_an_injected_client_that_follows_redirects_never_reaches_another_host():
    seen = []

    def handler(request):
        seen.append(request.url)
        if request.url.host == "api.pricerunner.com":
            return httpx.Response(302, headers={"location": "https://evil.example/steal"})
        return httpx.Response(200, json={"products": []})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True)
    p = KlarnaAppProvider(token=TOKEN, client=client, sleep=_nosleep)
    out = await p.search("Palm")
    assert out.availability is Availability.UNAVAILABLE and "omdirigering" in out.reason
    assert [u.host for u in seen] == ["api.pricerunner.com"]  # the redirect was not followed


@pytest.mark.parametrize(
    "text",
    [
        "10.005",
        "0.001",
        "1.234",
        "NaN",
        "Infinity",
        "-Infinity",
        "1e400",
        "1e9",
        "99999999999999999999999999999",
        "abc",
        True,
        [1],
        {"a": 1},
    ],
)
def test_money_with_excess_precision_or_unrepresentable_values_is_unknown(text):
    from shopping_mcp.stores.klarna_app import _money

    assert isinstance(_money({"value": text, "currency": "DKK"}, "DKK", "Pris"), Unknown)


@pytest.mark.parametrize(
    "text,want",
    [
        ("10.5", "10.50"),
        ("10.50", "10.50"),
        ("10.500", "10.50"),
        ("7", "7.00"),
        (12.5, "12.50"),
        (3, "3.00"),
    ],
)
def test_money_with_at_most_two_decimals_is_kept_exactly(text, want):
    from shopping_mcp.stores.klarna_app import _money

    assert str(_money({"value": text, "currency": "DKK"}, "DKK", "Pris")) == want


@pytest.mark.parametrize("status", [["IN_STOCK"], {"IN_STOCK": 1}, 1, True, None, "in_stock", ""])
async def test_odd_stock_status_values_are_unknown_and_never_raise(status):
    fake = FakeKlarna()
    fake.data["products"][4]["offers"] = [
        {**fake.data["products"][4]["offers"][0], "stockStatus": status}
    ]
    got = (await make(fake).search("Palm", 5)).value
    assert isinstance(got[0].in_stock, Unknown)


def test_the_fixture_is_labelled_synthetic():
    assert "SYNTETISK" in load()["_comment"]


# --- registry gating and the existing read-only tools -------------------------------------


async def _call(tool, args):
    import json

    from mcp import Client

    from shopping_mcp import server

    async with Client(server.mcp, mode="legacy") as client:
        result = await client.call_tool(tool, args)
    assert not result.is_error, result
    return json.loads("".join(c.text for c in result.content if c.type == "text"))


async def test_the_provider_is_off_unless_the_token_is_set(monkeypatch):
    monkeypatch.delenv("SHOPPING_KLARNA_APP_TOKEN", raising=False)
    assert "klarna-app" not in (await _call("list_providers", {}))["providers"]


async def test_with_a_token_it_flows_through_the_existing_tools(monkeypatch):
    from shopping_mcp.contract import registry

    monkeypatch.setenv("SHOPPING_KLARNA_APP_TOKEN", TOKEN)
    monkeypatch.setattr(registry, "_klarna_cache", {TOKEN: make()})  # no real client, no network
    listed = (await _call("list_providers", {}))["providers"]["klarna-app"]
    assert listed["capabilities"]["catalog_search"]["status"] == "supported"
    assert listed["capabilities"]["exact_lookup"]["status"] == "unsupported"
    out = await _call("search_offers", {"query": "Palm", "providers": ["klarna-app"]})
    offers = out["klarna-app"]["value"]
    assert offers and offers[0]["provenance"]["source"] == "partner-api"
    assert TOKEN not in str(out)
    basket = await _call(
        "compare_offers_basket",
        {
            "items": [{"text": "MX Palm Rest", "brand": "Logitech", "gtin": "02000000000657"}],
            "providers": ["klarna-app"],
        },
    )
    line = basket["comparison"]["baskets"]["klarna-app"]["lines"][0]
    assert line["status"] == "exact"  # the gtin14 from search matches the EAN-13 the human gave
    assert basket["comparison"]["cheapest_complete"] == "klarna-app"  # known price and shipping


def test_money_needs_a_currency_rejects_a_zero_price_and_keeps_two_decimals():
    from shopping_mcp.stores.klarna_app import _money

    assert isinstance(_money({"value": "10.00"}, "DKK", "Pris"), Unknown)  # no currency
    assert isinstance(_money({"value": "0", "currency": "DKK"}, "DKK", "Pris"), Unknown)
    assert _money({"value": "0", "currency": "DKK"}, "DKK", "Fragt", allow_zero=True) == 0
    assert isinstance(_money({"value": "10.005", "currency": "DKK"}, "DKK", "Pris"), Unknown)
    assert str(_money({"amount": "7", "currency": "DKK"}, "DKK", "Pris")) == "7.00"
    assert isinstance(_money({"value": "NaN", "currency": "DKK"}, "DKK", "Pris"), Unknown)


async def test_malformed_payloads_are_skipped_or_unknown_not_crashes():
    fake = FakeKlarna()
    base = fake.data["products"][0]
    fake.data["products"] = [
        {"product": {**base["product"], "productIdentifier": 42}, "offers": []},  # not a str
        {
            "product": {
                **base["product"],
                "gtin14s": "02000000000619",  # a string, not a list
                "brand": {"name": 7},
                "name": "Rod",
            },
            "offers": [
                {**base["offers"][0], "merchant": {"merchantName": ["x"], "id": 5}, "gtin14": 9}
            ],
        },
    ]
    got = (await make(fake).search("Rod", 5)).value
    assert len(got) == 1  # the row with a non-string id is skipped
    o = got[0]
    assert o.identity.brand is None and o.merchant is None
    assert len(o.ids.gtins) == 0  # no per-character gtins
    fake.data["products"][1]["product"]["gtin14s"] = ["02000000000619", 5, None, ""]
    fake.data["products"][1]["offers"][0].pop("gtin14")
    assert (await make(fake).search("Rod", 5)).value[0].ids.gtins == {"02000000000619"}
