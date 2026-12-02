"""The upstream tool through synthetic providers only, without network or logins."""

from dataclasses import replace
from decimal import Decimal

import httpx
import pytest

from shopping_mcp import read_tools
from shopping_mcp.contract.fake import FakeProvider
from shopping_mcp.contract.model import GroceryFacts
from shopping_mcp.contract.states import Unknown


@pytest.fixture
def demo(monkeypatch):
    providers = {key: FakeProvider(key) for key in ("demo-a", "demo-b", "demo-down")}
    providers["demo-a"].offer_list = providers["demo-a"].offer_list[:3]
    # Patch the registry function, not the comparison or matching behavior.
    from shopping_mcp.contract import registry

    monkeypatch.setattr(registry, "all_providers", lambda: providers)

    def refuse(*args, **kwargs):
        raise AssertionError("network is forbidden")

    monkeypatch.setattr(httpx.AsyncClient, "send", refuse)
    monkeypatch.setattr(httpx.Client, "send", refuse)
    return providers


async def test_only_complete_known_baskets_are_ranked(demo):
    out = await read_tools.compare_basket(["powerbank"], ["demo-a", "demo-b", "demo-down"])
    assert out["ranked"] == ["demo-a"] and out["cheapest"] == "demo-a"
    assert out["stores"]["demo-a"]["total"] == "238.00"
    assert out["stores"]["demo-b"]["total"]["unknown"]
    assert out["stores"]["demo-down"]["status"] == "unavailable"
    assert out["comparable_totals"] == {"demo-a": "238.00"}


@pytest.mark.parametrize("fact", ["price", "in_stock"])
async def test_unknown_price_or_stock_never_wins(demo, fact):
    a = demo["demo-a"]
    a.offer_list[0] = replace(a.offer_list[0], **{fact: Unknown("Synthetic unknown")})
    out = await read_tools.compare_basket(["powerbank"], ["demo-a"])
    assert out["cheapest"] is None and out["ranked"] == []
    assert out["stores"]["demo-a"]["unknowns"]
    if fact == "in_stock":
        assert out["stores"]["demo-a"]["lines"][0]["product"]["available"]["unknown"]


async def test_missing_and_sold_out_lines_are_incomplete(demo):
    out = await read_tools.compare_basket(["powerbank", "xyzzy"], ["demo-a"])
    assert out["stores"]["demo-a"]["missing"] == ["xyzzy"]
    assert not out["stores"]["demo-a"]["complete"]
    assert out["cheapest"] is None
    sold = await read_tools.compare_basket(["hovedtelefoner"], ["demo-b"])
    assert not sold["stores"]["demo-b"]["complete"] and sold["cheapest"] is None


@pytest.mark.parametrize(
    "gtin,others", [(None, ()), ("bad", ()), ("2000000000015", ("2000000000022",))]
)
async def test_words_never_prove_an_exact_match(demo, gtin, others):
    a = demo["demo-a"]
    o = a.offer_list[0]
    a.offer_list[0] = replace(
        o, identity=replace(o.identity, ids=replace(o.identity.ids, gtin=gtin, other_gtins=others))
    )
    out = await read_tools.compare_basket(["powerbank"], ["demo-a"])
    line = out["stores"]["demo-a"]["lines"][0]
    assert line["status"] == "substitute"
    assert not out["stores"]["demo-a"]["exact"]


async def test_grocery_pack_count_and_multibuy_are_preserved(demo):
    a = demo["demo-a"]
    o = a.offer_list[0]
    a.offer_list = [
        replace(
            o,
            price=Decimal(20),
            grocery=GroceryFacts(
                size="500 g", unit_price=Decimal(40), unit="kg", offer_text="3 for 48 kr"
            ),
        )
    ]
    out = await read_tools.compare_basket(["powerbank 1.5 kg"], ["demo-a"])
    line = out["stores"]["demo-a"]["lines"][0]
    assert line["quantity"] == 3 and line["line_total"] == "48.00"
    assert line["product"]["unit_price"] == "40.00"
    assert out["stores"]["demo-a"]["total"] == "87.00"


async def test_unknown_delivery_terms_can_use_known_offer_shipping(demo):
    demo["demo-a"].spec = {**demo["demo-a"].spec, "terms": None}
    out = await read_tools.compare_basket(["kabel"], ["demo-a"])
    assert out["cheapest"] == "demo-a"


async def test_grocery_offer_limit_is_preserved(demo):
    a = demo["demo-a"]
    o = a.offer_list[0]
    a.offer_list = [
        replace(
            o, price=Decimal(0), grocery=GroceryFacts(max_per_order=1, price_over_limit=Decimal(20))
        )
    ]
    out = await read_tools.compare_basket(["3 x powerbank"], ["demo-a"])
    q = out["stores"]["demo-a"]
    assert q["lines"][0]["line_total"] == "40.00"
    assert q["total"] == "79.00"


async def test_unexpected_provider_failure_is_isolated(demo, monkeypatch):
    async def broken(*args, **kwargs):
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(demo["demo-b"], "search", broken)
    out = await read_tools.compare_basket(["powerbank"], ["demo-a", "demo-b"])
    assert out["cheapest"] == "demo-a"
    assert out["stores"]["demo-b"]["status"] == "unavailable"


async def test_declared_search_state_is_respected_without_calling_provider(demo, monkeypatch):
    from shopping_mcp.contract.states import Availability, Capability, CapabilityStatus

    a = demo["demo-a"]
    caps = a.capabilities()
    caps[Capability.CATALOG_SEARCH] = CapabilityStatus(Availability.NEEDS_AUTHORIZATION, "Login")
    monkeypatch.setattr(a, "capabilities", lambda: caps)
    out = await read_tools.compare_basket(["powerbank"], ["demo-a"])
    assert out["stores"]["demo-a"]["status"] == "needs_authorization"
    assert "search" not in a.calls


async def test_catalog_search_hit_is_not_automatically_an_acceptable_match(demo, monkeypatch):
    from shopping_mcp.contract.states import Outcome

    async def broad_search(*args, **kwargs):
        return Outcome.ok([demo["demo-a"].offer_list[0]])

    monkeypatch.setattr(demo["demo-a"], "search", broad_search)
    out = await read_tools.compare_basket(["powerbank kabel"], ["demo-a"])
    assert out["stores"]["demo-a"]["missing"] == ["powerbank kabel"]
    assert out["cheapest"] is None
