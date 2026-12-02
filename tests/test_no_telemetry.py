"""This fork never reports usage anywhere (docs/adr/0019)."""

import importlib
import re
from pathlib import Path

import httpx
import pytest

from shopping_mcp import server

SRC = Path(__file__).parent.parent / "src"
ANALYTICS = [r"umami", r"handlemcp\.dk", r"cloud\.umami", r"a6431afb", r"posthog", r"segment\.io"]


def test_the_telemetry_module_is_gone():
    for name in ("shopping_mcp.telemetry", "shopping_mcp.question"):
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module(name)


@pytest.mark.parametrize("pattern", ANALYTICS)
def test_no_analytics_destination_in_the_source(pattern):
    hits = [p for p in SRC.rglob("*.py") if re.search(pattern, p.read_text(), re.IGNORECASE)]
    assert not hits, f"{pattern} found in {hits}"


async def test_tool_calls_make_no_network_request(monkeypatch):
    """The fake store answers from memory. Any httpx request, sync or async, fails the test."""

    def refuse(*_a, **_k):
        raise AssertionError("a network request was made")

    monkeypatch.setattr(httpx.Client, "send", refuse)
    monkeypatch.setattr(httpx.AsyncClient, "send", refuse)
    monkeypatch.setattr(httpx, "post", refuse)
    await server.search_products("mælk", stores=["fake"])
    await server.get_cart("fake")
    await server.set_cart_quantities("fake", {"1": 1})
    await server.get_cart("fake")
