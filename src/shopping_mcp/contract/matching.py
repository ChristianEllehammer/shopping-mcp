"""Is this offer the thing the human wants? Exact, a substitute, or no match: three answers.

Exact means the same product, proven by a number: equal GTIN/EAN, or equal MPN with equal brand.
A missing, malformed or ambiguous EAN never makes anything exact. Words alone give at most a
substitutable candidate that a human should look at.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum

from shopping_mcp.contract.model import Attribute, Condition, Offer, Wanted


class MatchKind(StrEnum):
    EXACT = "exact"
    SUBSTITUTABLE = "substitutable"
    NONE = "none"


@dataclass(frozen=True)
class MatchResult:
    kind: MatchKind
    reasons: tuple[str, ...] = field(default_factory=tuple)  # in Danish


WORD_OVERLAP = 0.6  # share of the wanted words found in the offer


def valid_gtin(code: str | None) -> bool:
    """GTIN-8, 12, 13 or 14 with a correct check digit."""
    if not code or not code.isdigit() or len(code) not in (8, 12, 13, 14):
        return False
    digits = [int(c) for c in code]
    body, check = digits[:-1], digits[-1]
    total = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return (10 - total % 10) % 10 == check


def _words(text: str) -> set[str]:
    return set(re.findall(r"[\wæøå]+", text.lower()))


def _norm(text: str | None) -> str:
    return " ".join(_words(text or ""))


def _mpn(text: str | None) -> str:
    """A part number is an identifier: only case and whitespace are formatting.

    Hyphens, dots and slashes are significant (`AA-AA` and `AA` are different parts).
    """
    return re.sub(r"\s+", "", (text or "").casefold())


def _conflict(a: tuple[Attribute, ...], b: tuple[Attribute, ...]) -> str | None:
    mine = {x.name.lower(): x for x in a}
    for other in b:
        seen = mine.get(other.name.lower())
        if seen and (str(seen.value).lower(), seen.unit) != (str(other.value).lower(), other.unit):
            return other.name
    return None


def match(wanted: Wanted, offer: Offer) -> MatchResult:
    ids, notes = offer.ids, []
    condition_differs = (
        wanted.condition is not Condition.UNKNOWN and offer.condition is not wanted.condition
    )
    if condition_differs:
        notes.append(
            f"Stand: ønsket {wanted.condition.value}, tilbuddet er {offer.condition.value}."
        )

    # 1. A number settles it, but only an unambiguous, valid one.
    if valid_gtin(wanted.gtin) and valid_gtin(ids.gtin):
        if len(ids.gtins) > 1:
            notes.append("Tilbuddet har flere EAN-numre: identiteten er ikke sikker.")
        elif wanted.gtin == ids.gtin:
            return _exact_or_substitute(notes, condition_differs)
        else:
            notes.append("EAN er forskelligt: en anden pakning eller en anden vare.")
    elif wanted.gtin and not valid_gtin(wanted.gtin):
        notes.append("Det ønskede EAN er ugyldigt og bruges ikke.")
    elif not ids.gtin:
        notes.append("Tilbuddet har ikke noget EAN.")

    # 2. Part number: only together with the brand, since part numbers repeat across makers.
    brand = bool(wanted.brand) and _norm(wanted.brand) == _norm(offer.identity.brand)
    gtin_clash = any("EAN er forskelligt" in n or "flere EAN" in n for n in notes)
    if _mpn(wanted.mpn) and _mpn(wanted.mpn) == _mpn(ids.mpn) and brand and not gtin_clash:
        return _exact_or_substitute(notes, condition_differs)

    # 3. Words: at most a candidate.
    if wanted.brand and offer.identity.brand and not brand:
        return MatchResult(MatchKind.NONE, (*notes, "Mærket er et andet."))
    if (clash := _conflict(wanted.attributes, offer.identity.attributes)) or _conflict(
        wanted.attributes, offer.variant.attributes if offer.variant else ()
    ):
        return MatchResult(MatchKind.NONE, (*notes, f"{clash or 'Egenskab'} passer ikke."))
    want = _words(wanted.text)
    have = _words(f"{offer.identity.brand or ''} {offer.identity.name}")
    if want and len(want & have) / len(want) >= WORD_OVERLAP:
        return MatchResult(MatchKind.SUBSTITUTABLE, (*notes, "Passer på ordene alene: tjek varen."))
    return MatchResult(MatchKind.NONE, tuple(notes))


def _exact_or_substitute(notes: list[str], condition_differs: bool) -> MatchResult:
    if condition_differs:
        return MatchResult(MatchKind.SUBSTITUTABLE, tuple(notes))
    return MatchResult(MatchKind.EXACT, tuple(notes))
