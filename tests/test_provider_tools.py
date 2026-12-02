"""The contract tools, as an MCP client calls them, with the synthetic demo providers."""

import json

import httpx
import pytest
from mcp import Client

from shopping_mcp import server
from shopping_mcp.contract import registry as providers


@pytest.fixture(autouse=True)
def demo(monkeypatch):
    monkeypatch.setenv("SHOPPING_ENABLE_DEMO_PROVIDERS", "1")
    monkeypatch.setattr(providers, "_extra", {})


async def call(tool, args):
    async with Client(server.mcp, mode="legacy") as client:
        result = await client.call_tool(tool, args)
    assert not result.is_error, result
    return json.loads("".join(c.text for c in result.content if c.type == "text"))


async def test_list_providers_tells_the_four_states_apart():
    caps = (await call("list_providers", {}))["providers"]
    assert caps["demo-a"]["capabilities"]["catalog_search"]["status"] == "supported"
    assert caps["demo-a"]["capabilities"]["order_reads"]["status"] == "unsupported"
    assert caps["demo-orders"]["capabilities"]["order_reads"]["status"] == "needs_authorization"
    assert caps["demo-down"]["capabilities"]["catalog_search"]["status"] == "unavailable"
    assert caps["demo-a"]["market"] == {"country": "DK", "currency": "DKK", "vat_included": True}


async def test_the_demo_providers_are_off_unless_switched_on(monkeypatch):
    monkeypatch.delenv("SHOPPING_ENABLE_DEMO_PROVIDERS")
    names = (await call("list_providers", {}))["providers"]
    assert "demo-a" not in names and "fake" in names  # the grocery stores are always there


async def test_search_offers_shows_state_empty_and_unknown_facts():
    out = await call("search_offers", {"query": "powerbank", "providers": ["demo-a", "demo-down"]})
    a = out["demo-a"]
    assert a["status"] == "supported" and a["empty"] is False
    offer = a["value"][0]
    assert offer["price"] == "199.00" and offer["provenance"]["observed_at"]
    assert out["demo-down"]["status"] == "unavailable" and out["demo-down"]["value"] is None
    none = (await call("search_offers", {"query": "xyzzy", "providers": ["demo-a"]}))["demo-a"]
    assert none["status"] == "supported" and none["empty"] is True and none["value"] == []
    b = (await call("search_offers", {"query": "powerbank", "providers": ["demo-b"]}))["demo-b"]
    assert b["value"][0]["shipping_cost"] == {
        "unknown": True,
        "reason": "Fragt er ikke oplyst.",
    }  # never 0


async def test_unknown_provider_is_a_clear_error():
    async with Client(server.mcp, mode="legacy") as client:
        result = await client.call_tool("search_offers", {"query": "x", "providers": ["nope"]})
    assert result.is_error and "Ukendt kilde: nope" in result.content[0].text


async def test_basket_comparison_never_ranks_an_incomplete_or_unknown_basket():
    items = [
        {"text": "Voltix powerbank", "gtin": "2000000000015"},
        {"text": "Kablo USB-C kabel 1 m", "gtin": "2000000000022", "brand": "Kablo"},
    ]
    out = await call(
        "compare_offers_basket", {"items": items, "providers": ["demo-a", "demo-b", "demo-down"]}
    )
    cmp = out["comparison"]
    assert cmp["cheapest_complete"] == "demo-a" and cmp["ranked"] == ["demo-a"]
    b = cmp["baskets"]["demo-b"]
    assert b["complete"] is False and b["total"]["unknown"] is True
    assert b["missing"] == ["Kablo USB-C kabel 1 m"]
    assert out["skipped"]["demo-down"]["status"] == "unavailable"
    assert cmp["baskets"]["demo-a"]["total"] == "287.00"


async def test_when_nothing_is_complete_nobody_is_cheapest():
    items = [{"text": "Lydo hovedtelefoner", "gtin": "2000000000039"}]
    out = await call("compare_offers_basket", {"items": items, "providers": ["demo-a", "demo-b"]})
    assert out["comparison"]["cheapest_complete"] is None and out["comparison"]["ranked"] == []


async def test_exact_lookup_is_used_for_numbers_and_substitutes_are_opt_in():
    items = [{"text": "USB-C kabel 1 m", "gtin": "2000000000022", "brand": "Kablo"}]
    plain = await call("compare_offers_basket", {"items": items, "providers": ["demo-b"]})
    assert plain["comparison"]["baskets"]["demo-b"]["complete"] is False
    allowed = await call(
        "compare_offers_basket",
        {"items": items, "providers": ["demo-b"], "allow_substitutes": True},
    )
    basket = allowed["comparison"]["baskets"]["demo-b"]
    assert basket["complete"] and not basket["exact"]


async def test_contract_tools_never_touch_the_network(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("a network request was made")

    monkeypatch.setattr(httpx.AsyncClient, "send", refuse)
    monkeypatch.setattr(httpx.Client, "send", refuse)
    await call("list_providers", {})
    await call("search_offers", {"query": "kabel", "providers": ["demo-a", "demo-b"]})
    await call("compare_offers_basket", {"items": [{"text": "kabel"}], "providers": ["demo-a"]})


async def test_an_empty_list_is_refused():
    async with Client(server.mcp, mode="legacy") as client:
        result = await client.call_tool("compare_offers_basket", {"items": []})
    assert result.is_error
