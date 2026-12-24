"""Regressions from the second review of the Klarna APP change. Synthetic data, no network."""

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

import httpx
import pytest

from shopping_mcp.contract import basket
from shopping_mcp.contract.alternatives import (
    Alternative,
    AltLine,
    compare_alternatives,
    evaluate,
)
from shopping_mcp.contract.model import (
    DeliveryTerms,
    Identity,
    Market,
    Offer,
    Provenance,
    ShippingScope,
    Wanted,
)
from shopping_mcp.contract.states import Availability, Unknown, is_known
from shopping_mcp.stores import klarna_app
from shopping_mcp.stores.klarna_app import KlarnaAppProvider, _money, _web_url
from tests.klarna_mock import TOKEN, FakeKlarna

D = Decimal
UNKNOWN = Unknown("ikke oplyst")


def offer(name, merchant, price, shipping, currency="DKK", stock=True, per_order=False):
    return Offer(
        provider="x",
        offer_id=f"{name}-{merchant}-{price}",
        identity=Identity(name),
        price=D(price),
        provenance=Provenance("x", "fixture", datetime(2026, 12, 24, tzinfo=UTC)),
        market=Market(currency=currency),
        in_stock=stock,
        shipping_cost=D(shipping) if shipping is not None else UNKNOWN,
        merchant=merchant,
        shipping_scope=ShippingScope.PER_ORDER if per_order else ShippingScope.UNSTATED,
    )


def build(*pools, provider="x", terms=None, quantity=1):
    wanted = [Wanted(pool[0].identity.name, quantity) for pool in pools]
    return basket.build(provider, wanted, list(pools), terms, allow_substitutes=True)


def provider(fake=None) -> KlarnaAppProvider:
    async def nosleep(_):
        return None

    return KlarnaAppProvider(token=TOKEN, client=(fake or FakeKlarna()).client(), sleep=nosleep)


# --- known stock before a cheaper offer of unknown stock --------------------------------------


async def test_a_cheaper_backorder_does_not_keep_the_basket_from_being_ranked():
    offers = (await provider().search("MX Keys S Combo Nordic")).value
    wanted = Wanted("MX Keys S Combo Nordic", gtin="02000000000640")
    got = basket.build("klarna-app", [wanted], [offers])
    assert got.total == D("1999.00") and not got.unknown_stock
    assert "ukendt lagerstatus" in " ".join(got.lines[0].notes)
    assert basket.compare([got]).cheapest_complete == "klarna-app"


def test_known_stock_also_wins_with_delivery_terms():
    pool = [offer("alfa", "A", "90", "0", stock=UNKNOWN), offer("alfa", "B", "100", "0")]
    got = build(pool, terms=DeliveryTerms(shipping_cost=D(39)))
    assert got.total == D(139) and not got.unknown_stock


def test_only_unknown_stock_is_shown_but_not_ranked():
    got = build([offer("alfa", "A", "90", "0", stock=UNKNOWN)])
    assert got.unknown_stock and basket.compare([got]).ranked == []


# --- one currency -----------------------------------------------------------------------------


def test_baskets_in_two_currencies_are_not_ranked():
    dk = build([offer("alfa", "A", "200", "0")], provider="dk")
    eu = build([offer("alfa", "B", "30", "0", "EUR")], provider="eu")
    got = basket.compare([dk, eu])
    assert got.ranked == [] and got.cheapest_complete is None and "valuta" in got.summary
    assert basket.compare([eu]).ranked == ["eu"]


@pytest.mark.parametrize("terms", [None, DeliveryTerms(shipping_cost=D(39))])
def test_a_missing_currency_never_gives_a_total(terms):
    got = build([offer("alfa", "A", "100", "0", "")], terms=terms)
    assert not is_known(got.total) and basket.compare([got]).ranked == []


def test_offers_for_one_item_are_only_compared_within_one_currency():
    alfa = [offer("alfa", "B", "30", "0", "EUR"), offer("alfa", "A", "100", "0")]
    got = build(alfa, [offer("beta", "A", "50", "0")])
    assert got.total == D(150) and "anden eller ukendt valuta" in " ".join(got.lines[0].notes)


def test_shared_shipping_never_moves_a_line_to_another_currency():
    alfa = [offer("alfa", "A", "100", "49"), offer("alfa", "B", "15", "5", "EUR", per_order=True)]
    beta = [offer("beta", "A", "100", "49"), offer("beta", "B", "15", "5", "EUR", per_order=True)]
    got = build(alfa, beta)
    assert got.total == D(298)


def test_alternatives_never_add_shipping_across_currencies():
    lines = (
        AltLine("a", offer("alfa", "A", "100", "39")),
        AltLine("b", offer("beta", "B", "100", "49", "SEK")),
    )
    got = evaluate(Alternative("blandet", lines))
    assert not is_known(got.shipping) and not is_known(got.total)
    assert not is_known(evaluate(Alternative("tom", ())).shipping)


def test_a_negative_tolerance_is_explained():
    only = Alternative("a", (AltLine("a", offer("alfa", "A", "100", "0")),))
    with pytest.raises(ValueError, match="negativ"):
        compare_alternatives([only], tolerance=D(-1))


# --- shipping ---------------------------------------------------------------------------------


@pytest.mark.parametrize("price,noted", [("110", True), ("149", False), ("160", False)])
def test_unknown_shipping_is_noted_when_it_could_be_cheaper_delivered(price, noted):
    got = build([offer("alfa", "A", "100", "49"), offer("alfa", "B", price, None)])
    assert got.total == D(149)
    assert ("ukendt fragt" in " ".join(got.lines[0].notes)) is noted


def test_the_note_counts_the_whole_quantity():
    pool = [offer("alfa", "A", "100", "49"), offer("alfa", "B", "130", None)]
    notes = " ".join(build(pool, quantity=3).lines[0].notes)
    assert "ukendt fragt" not in notes  # 390 is already more than 349


def test_only_per_order_offers_share_a_charge():
    # At S: 90 with its own unstated charge, or 95 on the shared one. Only the latter shares.
    alfa = [offer("alfa", "S", "90", "60"), offer("alfa", "S", "95", "40", per_order=True)]
    beta = [offer("beta", "S", "100", "40", per_order=True)]
    got = build(alfa, beta)
    assert got.total == D(235)
    gamma = [
        offer("gamma", "T", "120", "0"),
        *(replace(o, identity=Identity("gamma")) for o in alfa),
    ]
    assert build(gamma, beta).total == D(235)


# --- external input ---------------------------------------------------------------------------


async def test_an_answer_above_the_byte_limit_is_refused_before_it_is_read_in_full(monkeypatch):
    monkeypatch.setattr(klarna_app, "MAX_BYTES", 1000)
    sent = 0

    async def endless():
        nonlocal sent
        for _ in range(1000):
            sent += 100
            yield b" " * 100

    fake = FakeKlarna()
    fake.override = lambda r: httpx.Response(200, content=endless())
    out = await provider(fake).search("MX")
    assert out.availability is Availability.UNAVAILABLE and "for meget data" in out.reason
    assert sent <= 1200


async def test_json_nested_too_deep_is_unavailable():
    fake = FakeKlarna()
    fake.override = lambda r: httpx.Response(200, content=b"[" * 200_000)
    out = await provider(fake).search("MX")
    assert out.availability is Availability.UNAVAILABLE


@pytest.mark.parametrize("empty", [None, ""])
def test_an_empty_value_falls_back_to_amount(empty):
    raw = {"value": empty, "amount": "10.00", "currency": "DKK"}
    assert _money(raw, "DKK", "Pris") == D("10.00")


def test_a_negative_zero_is_zero():
    got = _money({"value": "-0.00", "currency": "DKK"}, "DKK", "Fragt", allow_zero=True)
    assert str(got) == "0.00"


@pytest.mark.parametrize(
    "url",
    ["https://:80/", "https://@/", "https://exa mple.com/p", "https://a.invalid:x/", "https:///p"],
)
def test_a_url_without_a_real_host_is_dropped(url):
    assert _web_url(url) is None
    assert _web_url("https://example.invalid:8443/p?q=1") == "https://example.invalid:8443/p?q=1"
