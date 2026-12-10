"""Bundles, delivered price and alternatives (docs/adr/0021), on synthetic Klarna APP data."""

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

from shopping_mcp.contract.alternatives import Alternative, AltLine, compare_alternatives, evaluate
from shopping_mcp.contract.delivered import delivered_price
from shopping_mcp.contract.matching import MatchKind, match
from shopping_mcp.contract.model import (
    Component,
    Identifiers,
    Identity,
    Market,
    Offer,
    Provenance,
    ShippingScope,
    Wanted,
    with_components,
)
from shopping_mcp.contract.states import Unknown
from shopping_mcp.stores.klarna_app import KlarnaAppProvider
from tests.klarna_mock import TOKEN, FakeKlarna, load

G = {int(k): v for k, v in load()["gtin14"].items()}  # 1 M4, 2 M3S, 3 KeysS, 4 combo, 5 palm
D = Decimal


async def _nosleep(_):
    return None


async def catalog() -> dict[str, Offer]:
    """Every synthetic offer by sku. The combo is declared a bundle by the caller, as APP does
    not say what is in the box."""
    p = KlarnaAppProvider(token=TOKEN, client=FakeKlarna().client(), sleep=_nosleep)
    out = {}
    for q in ("MX Master 4", "MX Master 3S", "MX Keys S Nordic", "Combo", "Palm"):
        out |= {o.offer_id.split(":")[-1]: o for o in (await p.search(q, 5)).value}
    parts = (Component(gtin=G[3]), Component(gtin=G[2]), Component(gtin=G[5]))
    for sku in ("A-COMBO", "B-COMBO"):
        out[sku] = with_components(out[sku], parts)
    return out


def _wanted(text, gtin=None, **kw):
    return Wanted(text, gtin=gtin, brand="Logitech", **kw)


def _line(need, offer, qty=1):
    return AltLine(need, offer, qty)


async def test_a_bundle_is_never_an_exact_match_for_a_component_nor_a_pairing():
    c = await catalog()
    combo = c["A-COMBO"]
    for text, gtin in (
        ("MX Keys S Nordic Graphite", G[3]),
        ("MX Master 3S Graphite", G[2]),
        ("MX Palm Rest", G[5]),
        ("MX Master 4 Graphite", G[1]),
    ):
        assert match(_wanted(text, gtin), combo).kind is MatchKind.NONE, text
    asked = _wanted("MX Keys S Combo Nordic", components=combo.identity.components)
    assert match(asked, c["A-KS"]).kind is MatchKind.NONE  # a single part is not the bundle
    assert match(_wanted("Logitech MX Keys S"), combo).kind is MatchKind.NONE  # words: no candidate
    assert match(_wanted("MX Keys S Nordic Graphite", G[3]), c["A-KS"]).kind is MatchKind.EXACT


async def test_same_bundle_contents_match_and_a_different_pairing_does_not():
    c = await catalog()
    combo = c["A-COMBO"]
    same = _wanted("Combo", combo.ids.gtin, components=tuple(reversed(combo.identity.components)))
    assert match(same, combo).kind is MatchKind.EXACT  # order does not matter
    pairing = (Component(gtin=G[3]), Component(gtin=G[1]), Component(gtin=G[5]))  # Master 4
    got = match(_wanted("Combo", combo.ids.gtin, components=pairing), combo)
    assert got.kind is MatchKind.NONE and "indhold" in got.reasons[0]
    doubled = (Component(gtin=G[3], quantity=2), *combo.identity.components[1:])
    assert match(_wanted("c", components=doubled), combo).kind is MatchKind.NONE


async def test_contents_known_only_by_name_are_unverified_and_never_exact():
    c = await catalog()
    names = (Component(name="MX Keys S"), Component(name="MX Master 3S"))
    combo = with_components(c["A-COMBO"], names)
    got = match(_wanted("Combo", combo.ids.gtin, components=names), combo)
    assert got.kind is MatchKind.SUBSTITUTABLE and "uverificeret" in " ".join(got.reasons)


async def test_nothing_changes_for_offers_without_components():
    c = await catalog()
    assert not c["A-KS"].identity.is_bundle
    assert match(_wanted("k", G[3][1:]), c["A-KS"]).kind is MatchKind.EXACT  # EAN-13 == gtin14


async def test_delivered_price_is_price_plus_shipping_and_unknown_if_either_is():
    c = await catalog()
    assert delivered_price(c["B-M3S"]) == D("718.00")
    assert delivered_price(c["A-M4"]) == D("899.00")  # a stated 0 is free shipping
    unknown_ship = delivered_price(c["B-M4"])
    assert isinstance(unknown_ship, Unknown) and "Fragt" in unknown_ship.reason
    assert isinstance(delivered_price(replace(c["A-M4"], price=Unknown("x"))), Unknown)


async def test_basket_alternatives_ranking_individual_items_versus_combo():
    c = await catalog()
    singles = Alternative(
        "enkeltvarer (A)",
        (_line("tastatur", c["A-KS"]), _line("mus", c["A-M4"]), _line("støtte", c["A-PR"])),
    )
    combo = Alternative("kombipakke + 3S (A)", (_line("tastatur, mus og støtte", c["A-COMBO"]),))
    result = compare_alternatives([singles, combo])
    assert result.results[singles.label].total == D("2047.00")  # 899 + 899 + 249, shipping 0
    assert result.results[combo.label].total == D("1999.00")
    assert result.ranked == [combo.label, singles.label]
    assert result.cheapest == combo.label and "Billigst" in result.summary


async def test_incomplete_or_unknown_alternatives_are_never_ranked_cheapest():
    c = await catalog()
    ok = Alternative("dyr men komplet", (_line("mus", c["A-M4"]), _line("tastatur", c["A-KS"])))
    cases = {
        "mangler en vare": Alternative("a", (_line("mus", c["A-M4"]), _line("tastatur", None))),
        "ukendt fragt": Alternative("b", (_line("mus", c["B-M4"]),)),  # 879, shipping unknown
        "udsolgt": Alternative("c", (_line("mus", c["A-M3S"]),)),
        "ukendt lager": Alternative("d", (_line("kombi", c["B-COMBO"]),)),  # backorder
        "tom": Alternative("e", ()),
    }
    result = compare_alternatives([*cases.values(), ok])
    assert result.ranked == ["dyr men komplet"] and result.cheapest == "dyr men komplet"
    for alt in cases.values():
        r = result.results[alt.label]
        assert not r.rankable and r.reasons
        if alt.label != "d":  # unknown stock keeps a known total, but still no rank
            assert isinstance(r.total, Unknown)
    assert "Mangler: tastatur" in result.results["a"].reasons[0]
    assert "Fragt mangler" in result.results["b"].reasons[0]
    assert "Udsolgt" in result.results["c"].reasons[0]
    assert "Lagerstatus mangler" in result.results["d"].reasons[0]
    none = compare_alternatives(list(cases.values()))
    assert none.cheapest is None and none.ranked == [] and "Ingen er kaldt billigst" in none.summary


async def test_shipping_is_per_offer_and_flagged_unless_the_provider_says_per_order():
    c = await catalog()
    one, two = c["B-M3S"], c["B-KS"]  # same merchant, 39 shipping each
    r = evaluate(Alternative("b", (_line("mus", one), _line("tastatur", two))))
    assert r.shipping == D("78.00") and r.merchants == 1 and r.rankable
    assert any("pr. tilbud" in f for f in r.flags)
    per_order = [replace(o, shipping_scope=ShippingScope.PER_ORDER) for o in (one, two)]
    r2 = evaluate(Alternative("b", tuple(_line("x", o) for o in per_order)))
    assert r2.shipping == D("39.00") and not r2.flags and r2.total == D("1647.00")
    mixed = evaluate(Alternative("m", (_line("mus", c["A-M4"]), _line("tastatur", two))))
    assert mixed.merchants == 2 and mixed.shipping == D("39.00") and not mixed.flags


async def test_fewer_merchants_win_within_the_tolerance_else_the_cheapest_wins():
    c = await catalog()
    one_shop = Alternative("en forhandler", (_line("kombi", c["A-COMBO"]),))  # 1999, 1 merchant
    two = Alternative(
        "to forhandlere",
        (_line("mus", c["B-M3S"]), _line("tastatur", c["A-KS"]), _line("støtte", c["A-PR"])),
    )  # 679+39 + 899 + 249 = 1866, two merchants
    assert compare_alternatives([one_shop, two]).cheapest == "to forhandlere"
    loose = compare_alternatives([one_shop, two], tolerance=D("150"))
    assert loose.cheapest == "en forhandler" and loose.ranked == ["en forhandler", "to forhandlere"]
    assert "Færre forhandlere" in loose.summary
    assert compare_alternatives([one_shop, two], tolerance=D("100")).cheapest == "to forhandlere"


async def test_unverified_bundle_contents_are_flagged():
    c = await catalog()
    named = with_components(c["A-COMBO"], (Component(name="MX Keys S"),))
    r = evaluate(Alternative("n", (_line("kombi", named),)))
    assert r.rankable and any("uverificeret" in f for f in r.flags)


def test_components_have_defaults_and_a_bundle_flag():
    assert Identity("x", components=(Component(name="a"),)).is_bundle
    assert not Identity("x").is_bundle
    assert not Component(name="a").verified and Component(mpn="m").verified
    now = datetime(2026, 1, 1, tzinfo=UTC)
    off = Offer("p", "1", Identity("x", ids=Identifiers()), D(1), Provenance("p", "f", now))
    assert off.merchant is None and off.shipping_scope is ShippingScope.UNSTATED


async def test_malformed_gtins_never_make_bundle_contents_verified_or_equal():
    c = await catalog()
    junk_a = (Component(gtin="123"), Component(gtin=G[2]))
    junk_b = (Component(gtin="456"), Component(gtin=G[2]))
    assert not Component(gtin="123").verified
    assert Component(gtin="123", mpn="M1").verified and Component(gtin=G[3]).verified
    from shopping_mcp.contract.matching import same_contents

    assert same_contents(junk_a, junk_b) is None  # unverified, never "same"
    offer = with_components(c["A-COMBO"], junk_a)
    got = match(_wanted("c", offer.ids.gtin, components=junk_b), offer)
    assert got.kind is MatchKind.SUBSTITUTABLE and "uverificeret" in " ".join(got.reasons)
    # a valid gtin compares across EAN-13 and gtin14; an invalid gtin with an mpn falls back to it
    assert same_contents((Component(gtin=G[3][1:]),), (Component(gtin=G[3]),)) is True
    assert same_contents((Component(gtin="1", mpn="a b"),), (Component(gtin="2", mpn="AB"),))
    assert same_contents((Component(gtin="1", mpn="A"),), (Component(gtin="2", mpn="B"),)) is False


def test_alternative_lines_reject_a_quantity_of_zero_or_less():
    import pytest

    for q in (0, -1):
        with pytest.raises(ValueError):
            AltLine("x", None, q)


async def test_mixed_currencies_are_never_summed_or_ranked():
    c = await catalog()
    sek = replace(c["A-KS"], market=Market("SE", "SEK", True))
    mixed = Alternative("blandet", (_line("mus", c["A-M4"]), _line("tastatur", sek)))
    r = evaluate(mixed)
    assert not r.rankable and isinstance(r.total, Unknown) and "valuta" in " ".join(r.reasons)
    # across alternatives: a SEK total is never put against a DKK one
    dkk = Alternative("dkk", (_line("tastatur", c["A-KS"]),))
    other = Alternative("sek", (_line("tastatur", sek),))
    both = compare_alternatives([dkk, other])
    assert both.cheapest is None and both.ranked == []
    assert all(not r.rankable for r in both.results.values())
    only = compare_alternatives([dkk, other], currency="DKK")
    assert only.ranked == ["dkk"] and not only.results["sek"].rankable
    assert "valuta" in " ".join(only.results["sek"].reasons)
    assert compare_alternatives([dkk]).cheapest == "dkk"  # one currency everywhere: fine


async def test_an_unknown_currency_is_unrankable():
    c = await catalog()
    blank = replace(c["A-KS"], market=Market("DK", "", True))
    r = evaluate(Alternative("x", (_line("tastatur", blank),)), "DKK")
    assert not r.rankable and "valuta" in " ".join(r.reasons)
