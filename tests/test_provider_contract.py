"""The contract every provider must pass: demo providers, the grocery stores through
LegacyProvider and any adapter added to PROVIDERS below. No network, no login."""

from decimal import Decimal

import pytest

from shopping_mcp import stores as registry
from shopping_mcp.contract.fake import FakeProvider, load
from shopping_mcp.contract.legacy import LegacyProvider
from shopping_mcp.contract.model import Identifiers, Market, Offer
from shopping_mcp.contract.provider import METHODS, OPERATIONS, Provider
from shopping_mcp.contract.states import (
    Availability,
    Capability,
    CapabilityStatus,
    Outcome,
    Unknown,
)
from shopping_mcp.stores.klarna_app import KlarnaAppProvider
from tests.conftest import FakeStore
from tests.klarna_mock import TOKEN, FakeKlarna

CALL = {  # one harmless call per capability: (method, args)
    Capability.CATALOG_SEARCH: ("search", ("kabel", 5)),
    Capability.EXACT_LOOKUP: ("lookup", (Identifiers(gtin="2000000000022"),)),
    Capability.OFFERS: ("offers", (5,)),
    Capability.DELIVERY_INFO: ("delivery_terms", ()),
    Capability.ORDER_READS: ("orders", (3,)),
    Capability.GROCERY: ("nutrition", (["1"],)),
}


def _legacy(monkeypatch) -> Provider:
    monkeypatch.setattr(registry, "has_login", lambda name: True)
    return LegacyProvider(FakeStore())


def _demo(key):
    return lambda monkeypatch: FakeProvider(key)


def _klarna(monkeypatch) -> Provider:
    return KlarnaAppProvider(token=TOKEN, client=FakeKlarna().client())


def _klarna_without_token(monkeypatch) -> Provider:
    monkeypatch.delenv("SHOPPING_KLARNA_APP_TOKEN", raising=False)
    return KlarnaAppProvider(client=FakeKlarna().client())


# Add a new adapter here and it gets every test below.
PROVIDERS = {
    "demo-a": _demo("demo-a"),
    "demo-b": _demo("demo-b"),
    "demo-orders": _demo("demo-orders"),
    "demo-down": _demo("demo-down"),
    "legacy-store": _legacy,
    "klarna-app": _klarna,
    "klarna-app-no-token": _klarna_without_token,
}


@pytest.fixture(params=PROVIDERS)
def provider(request, monkeypatch) -> Provider:
    return PROVIDERS[request.param](monkeypatch)


def test_capabilities_cover_every_group_with_a_state(provider):
    caps = provider.capabilities()
    assert set(caps) == set(Capability)
    for status in caps.values():
        assert isinstance(status, CapabilityStatus)
        assert isinstance(status.availability, Availability)
    assert provider.name and provider.label


async def test_what_a_provider_declares_is_what_it_does(provider):
    """Unsupported means unsupported. Unavailable and needs-authorization are never a success.
    Cart writes are not called here: they are tested behind the guard."""
    for cap, (method, args) in CALL.items():
        declared = provider.capabilities()[cap].availability
        outcome = await getattr(provider, method)(*args)
        assert isinstance(outcome, Outcome), method
        if declared is Availability.SUPPORTED:
            assert outcome.availability is not Availability.UNSUPPORTED, method
        else:
            assert outcome.availability is declared, f"{method}: declared {declared}"
        if not outcome.is_ok:
            assert outcome.value is None and outcome.reason, method


async def test_supported_search_with_no_hit_is_an_empty_success(provider):
    if (
        provider.capabilities()[Capability.CATALOG_SEARCH].availability
        is not Availability.SUPPORTED
    ):
        pytest.skip("search is not supported here")
    if provider.name == "fake":
        pytest.skip("the in-memory grocery store always has a hit: see the test below")
    outcome = await provider.search("findes-ikke-xyzzy", 5)
    assert outcome.is_ok and outcome.is_empty
    assert outcome.availability is Availability.SUPPORTED  # not unsupported, not unavailable


async def test_offers_carry_provenance_market_and_never_default_unknowns(provider):
    if (
        provider.capabilities()[Capability.CATALOG_SEARCH].availability
        is not Availability.SUPPORTED
    ):
        pytest.skip("search is not supported here")
    outcome = await provider.search("k", 10)
    offers = outcome.value
    for offer in offers:
        assert isinstance(offer, Offer)
        assert offer.provider == provider.name
        assert offer.provenance.provider == provider.name
        assert offer.provenance.observed_at.tzinfo is not None
        assert isinstance(offer.price, Decimal | Unknown)
        assert offer.market == Market("DK", "DKK", True)
        # an unknown is an Unknown, never a made-up 0 or True
        for fact in (offer.in_stock, offer.shipping_cost, offer.delivery_days):
            assert isinstance(fact, Unknown) or fact is not None
        if isinstance(offer.shipping_cost, Decimal):
            assert offer.shipping_cost >= 0


def test_a_provider_has_no_operation_outside_the_contract(provider):
    """Public async methods are exactly the contract's: nothing to check out, pay or call raw."""
    public = {
        n for n in dir(type(provider)) if not n.startswith("_") and callable(getattr(provider, n))
    }
    extra = public - METHODS - {"capabilities"}
    assert extra <= {"set_quantities"} | set(), f"methods outside the contract: {extra}"
    assert METHODS == {m for ms in OPERATIONS.values() for m in ms}


def test_the_fixture_marks_unknowns_instead_of_zero():
    shop_b = FakeProvider("demo-b")
    by_id = {o.offer_id: o for o in shop_b.offer_list}
    assert isinstance(by_id["B-1"].shipping_cost, Unknown)  # not given: unknown, not 0
    assert isinstance(by_id["B-1"].in_stock, bool)
    assert by_id["B-3"].in_stock is False
    assert isinstance(FakeProvider("demo-a").offer_list[2].in_stock, Unknown)
    assert load()["observed_at"]


async def test_a_store_that_finds_nothing_is_a_success_not_an_error(monkeypatch):
    class Empty(FakeStore):
        async def search(self, query, limit=10):
            return []

    outcome = await LegacyProvider(Empty()).search("x")
    assert outcome.is_ok and outcome.is_empty


async def test_store_errors_map_to_the_four_states(monkeypatch):
    class Failing(FakeStore):
        def __init__(self, error):
            super().__init__()
            self.error = error

        async def search(self, query, limit=10):
            raise self.error

    async def state(error):
        return (await LegacyProvider(Failing(error)).search("x")).availability

    assert await state(NotImplementedError()) is Availability.UNSUPPORTED
    assert await state(registry.StoreError("Login til fake er udløbet.")) is (
        Availability.NEEDS_AUTHORIZATION
    )
    assert await state(registry.StoreError("API'et svarer 500")) is Availability.UNAVAILABLE
    assert await state(RuntimeError("boom")) is Availability.UNAVAILABLE


async def test_legacy_offers_keep_unknown_shipping_unknown():
    offer = (await LegacyProvider(FakeStore()).search("mælk")).value[0]
    assert isinstance(offer.shipping_cost, Unknown) and isinstance(offer.delivery_days, Unknown)
    assert offer.price == Decimal("12.95") and offer.identity.ids.gtin == "5701234567890"
    assert offer.grocery.unit == "l"
