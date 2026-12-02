"""Baskets say complete or incomplete, keep unknown costs unknown and never rank them cheapest."""

from decimal import Decimal

import pytest

from shopping_mcp.contract import basket
from shopping_mcp.contract.fake import FakeProvider
from shopping_mcp.contract.model import DeliveryTerms, Wanted
from shopping_mcp.contract.states import Unknown, is_known

G = {n: f"20000000000{n}" for n in ()}  # placeholder: the fixture holds the numbers
POWERBANK = "2000000000015"
CABLE = "2000000000022"
HEADSET = "2000000000039"


async def basket_of(key, wanted, substitutes=False):
    p = FakeProvider(key)
    offers = [(await p.search(w.text.split()[0])).value for w in wanted]
    terms = (await p.delivery_terms()).value if p.spec.get("terms") else None
    return basket.build(key, wanted, offers, terms, substitutes)


async def test_a_complete_basket_with_known_costs_has_a_total():
    b = await basket_of("demo-a", [Wanted("Voltix powerbank", gtin=POWERBANK)])
    assert b.complete and b.exact and is_known(b.total)
    assert b.items_total == Decimal("199.00") and b.shipping == Decimal("39.00")
    assert b.total == Decimal("238.00")


async def test_free_shipping_above_the_limit():
    wanted = [Wanted("Voltix powerbank", 3, gtin=POWERBANK)]  # 597 kr
    assert (await basket_of("demo-a", wanted)).shipping == Decimal(0)


async def test_unknown_shipping_makes_an_unknown_total_not_a_cheap_one():
    b = await basket_of("demo-b", [Wanted("Voltix powerbank", gtin=POWERBANK)])
    assert b.complete and b.items_total == Decimal("189.00")
    assert isinstance(b.shipping, Unknown) and isinstance(b.total, Unknown)
    assert "Fragt er ikke oplyst." in b.unknowns


async def test_a_missing_item_makes_the_basket_incomplete():
    wanted = [Wanted("Voltix powerbank", gtin=POWERBANK), Wanted("Kablo kabel", gtin=CABLE)]
    b = await basket_of("demo-b", wanted)  # B's cable has no EAN: only a substitute
    assert not b.complete and b.missing == ["Kablo kabel"] and not b.exact
    assert isinstance(b.total, Unknown)
    line = b.lines[1]
    assert line.status == "missing" and any("erstatning" in n for n in line.notes)


async def test_allowing_substitutes_counts_them_but_marks_the_basket_not_exact():
    wanted = [Wanted("USB-C kabel 1 m", gtin=CABLE, brand="Kablo")]
    b = await basket_of("demo-b", [Wanted("USB-C kabel 1 m", gtin=CABLE, brand="Kablo")], True)
    assert b.complete and not b.exact and b.lines[0].status == "substitute"
    assert wanted


async def test_a_sold_out_item_is_missing_and_says_why():
    b = await basket_of("demo-b", [Wanted("Lydo hovedtelefoner", gtin=HEADSET)])
    assert not b.complete and "ikke på lager" in " ".join(b.lines[0].notes)


async def test_unknown_stock_is_flagged_and_the_basket_is_not_ranked():
    b = await basket_of("demo-a", [Wanted("Lydo hovedtelefoner", gtin=HEADSET)])
    assert b.complete and is_known(b.total) and b.unknown_stock
    assert any("Lagerstatus" in u for u in b.unknowns)
    assert basket.compare([b]).cheapest_complete is None


async def test_exact_beats_cheaper_substitute_and_new_beats_refurbished():
    b = await basket_of("demo-a", [Wanted("Voltix powerbank", gtin=POWERBANK)])
    assert b.lines[0].offer.offer_id == "A-1"  # the refurbished one at 149 is not the new one


async def test_only_complete_known_baskets_are_ranked_and_never_the_cheaper_incomplete_one():
    wanted = [Wanted("Voltix powerbank", gtin=POWERBANK), Wanted("Kablo kabel", gtin=CABLE)]
    a = await basket_of("demo-a", wanted)
    b = await basket_of("demo-b", wanted)  # cheaper items, but incomplete and fragt unknown
    result = basket.compare([b, a])
    assert result.ranked == ["demo-a"] and result.cheapest_complete == "demo-a"
    assert "demo-b" in result.summary


async def test_nothing_ranked_means_no_cheapest():
    b = await basket_of("demo-b", [Wanted("Voltix powerbank", gtin=POWERBANK)])
    result = basket.compare([b])
    assert result.cheapest_complete is None and result.ranked == []
    assert "Ingen er kaldt billigst" in result.summary


def test_a_basket_with_no_items_is_not_complete():
    b = basket.build("x", [], [], DeliveryTerms(Decimal(0)))
    assert not b.complete and isinstance(b.total, Unknown)


def test_unknown_has_no_truth_value():
    with pytest.raises(TypeError):
        bool(Unknown())
