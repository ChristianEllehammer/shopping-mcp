"""Exact match, substitutable candidate and no match stay three separate answers."""

from datetime import UTC, datetime

import pytest

from shopping_mcp.contract.matching import MatchKind, match, valid_gtin
from shopping_mcp.contract.model import (
    Attribute,
    Condition,
    Identifiers,
    Identity,
    Offer,
    Provenance,
    Wanted,
)

EAN_1, EAN_2, EAN_3 = "2000000000015", "2000000000022", "2000000000039"


def offer(name="Voltix powerbank 10000 mAh", brand="Voltix", **ids) -> Offer:
    other = ids.pop("condition", Condition.NEW)
    attrs = ids.pop("attributes", ())
    return Offer(
        "shop",
        "o1",
        Identity(name, brand, Identifiers(**ids), attrs),
        price=1,
        provenance=Provenance("shop", "fixture", datetime(2026, 12, 1, tzinfo=UTC)),
        condition=other,
    )


@pytest.mark.parametrize(
    ("code", "ok"),
    [
        (EAN_1, True),
        ("2000000000016", False),
        ("123", False),
        (None, False),
        ("abcdefghijklm", False),
    ],
)
def test_gtin_check_digit(code, ok):
    assert valid_gtin(code) is ok


def test_equal_valid_gtin_is_exact():
    assert match(Wanted("x", gtin=EAN_1), offer(gtin=EAN_1)).kind is MatchKind.EXACT


def test_a_missing_ean_never_makes_an_exact_match():
    result = match(Wanted("voltix powerbank 10000 mah", gtin=EAN_1), offer())
    assert result.kind is MatchKind.SUBSTITUTABLE  # the words fit: a candidate, not proof
    assert any("ikke noget EAN" in r for r in result.reasons)


def test_an_invalid_ean_is_not_used():
    result = match(Wanted("voltix powerbank 10000 mah", gtin="2000000000016"), offer(gtin=EAN_1))
    assert result.kind is MatchKind.SUBSTITUTABLE


def test_an_ambiguous_ean_is_not_exact():
    ambiguous = offer(gtin=EAN_1, other_gtins=(EAN_2,))
    result = match(
        Wanted("voltix powerbank 10000 mah", gtin=EAN_1, mpn="VX", brand="Voltix"), ambiguous
    )
    assert result.kind is MatchKind.SUBSTITUTABLE
    assert any("flere EAN" in r for r in result.reasons)


def test_a_different_ean_is_at_most_a_substitute():
    result = match(Wanted("voltix powerbank 10000 mah", gtin=EAN_1), offer(gtin=EAN_2))
    assert result.kind is MatchKind.SUBSTITUTABLE
    assert match(Wanted("kaffemaskine", gtin=EAN_1), offer(gtin=EAN_2)).kind is MatchKind.NONE


def test_part_number_needs_the_brand_too():
    o = offer(mpn="VX-100")
    assert match(Wanted("x", mpn="vx-100", brand="Voltix"), o).kind is MatchKind.EXACT
    assert match(Wanted("x", mpn="VX-100"), o).kind is not MatchKind.EXACT
    assert match(Wanted("x", mpn="VX-100", brand="Andet"), o).kind is MatchKind.NONE


def test_part_number_cannot_override_a_different_ean():
    o = offer(gtin=EAN_2, mpn="VX-100")
    assert (
        match(Wanted("x", gtin=EAN_1, mpn="VX-100", brand="Voltix"), o).kind is not MatchKind.EXACT
    )


def test_condition_keeps_identity_but_is_not_the_same_offer():
    used = offer(gtin=EAN_1, condition=Condition.REFURBISHED)
    result = match(Wanted("x", gtin=EAN_1), used)
    assert result.kind is MatchKind.SUBSTITUTABLE and "Stand" in " ".join(result.reasons)


def test_a_conflicting_attribute_is_no_match():
    o = offer(attributes=(Attribute("kapacitet", "20000", "mAh"),))
    wanted = Wanted("voltix powerbank", attributes=(Attribute("kapacitet", "10000", "mAh"),))
    assert match(wanted, o).kind is MatchKind.NONE


def test_unrelated_words_are_no_match():
    assert match(Wanted("kaffemaskine"), offer()).kind is MatchKind.NONE


@pytest.mark.parametrize(
    ("wanted", "have"),
    [("AA-AA", "AA"), ("AA", "AA-AA"), ("VX-100", "VX100"), ("VX.100", "VX-100"), ("A/B", "AB")],
)
def test_distinct_part_numbers_are_never_exact(wanted, have):
    result = match(Wanted("x", mpn=wanted, brand="Voltix"), offer(mpn=have))
    assert result.kind is not MatchKind.EXACT


def test_part_number_ignores_only_case_and_whitespace():
    o = offer(mpn=" vx 100 ")
    assert match(Wanted("x", mpn="VX100", brand="Voltix"), o).kind is MatchKind.EXACT
