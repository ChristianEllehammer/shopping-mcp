"""Regressions from the re-check of the Klarna APP change. Synthetic data, no network."""

import pytest

from shopping_mcp.contract import basket
from shopping_mcp.contract.alternatives import (
    Alternative,
    AltLine,
    compare_alternatives,
    evaluate,
)
from shopping_mcp.contract.model import Wanted
from shopping_mcp.contract.states import is_known
from tests.test_klarna_review_neon import UNKNOWN, D, build, offer

OTHER_CURRENCY = "Tilbud i en anden eller ukendt valuta er ikke regnet med."


@pytest.mark.parametrize("missing", ["", "   "])
def test_an_offer_without_currency_never_hides_one_with(missing):
    pool = [offer("alfa", "A", "10", "0", currency=missing), offer("alfa", "B", "100", "0")]
    line = basket.pick(Wanted("alfa"), pool, allow_substitutes=True)
    assert line.offer.merchant == "B"
    assert OTHER_CURRENCY in line.notes
    result = basket.from_lines("x", [line])
    assert result.total == D("100")
    assert basket.compare([result]).ranked == ["x"]


@pytest.mark.parametrize(
    "euro",
    [
        offer("alfa", "E", "10", None, "EUR"),
        offer("alfa", "E", "10", "0", "EUR", stock=UNKNOWN),
    ],
    ids=["unknown shipping", "unknown stock"],
)
def test_a_tie_between_currencies_goes_to_the_one_that_can_be_ranked(euro):
    result = build([euro, offer("alfa", "D", "100", "0")])
    assert result.total == D("100")
    assert basket.compare([result]).ranked == ["x"]


def test_a_currency_covering_more_of_the_list_still_wins_over_a_rankable_one():
    result = build(
        [offer("alfa", "E", "10", None, "EUR"), offer("alfa", "D", "100", "0")],
        [offer("beta", "E", "10", None, "EUR")],
    )
    assert {ln.offer.market.currency for ln in result.lines} == {"EUR"}


def test_a_currency_of_only_spaces_is_unknown_everywhere():
    blank = offer("alfa", "A", "100", "0", currency="   ")
    result = build([blank])
    assert not is_known(result.total)
    assert basket.compare([result]).ranked == []
    alternative = Alternative("a", [AltLine("alfa", blank)])
    assert not evaluate(alternative).rankable
    assert compare_alternatives([alternative]).ranked == []


def test_moving_a_line_to_a_shared_shipment_keeps_the_currency_note():
    result = build(
        [
            offer("alfa", "T", "100", "40"),
            offer("alfa", "S", "110", "40", per_order=True),
            offer("alfa", "E", "10", "0", "EUR"),
        ],
        [offer("beta", "S", "100", "40", per_order=True)],
    )
    assert [ln.offer.merchant for ln in result.lines] == ["S", "S"]
    assert result.lines[0].notes.count(OTHER_CURRENCY) == 1
    assert OTHER_CURRENCY not in result.lines[1].notes
