"""Which providers exist right now: the grocery stores, plus the ones switched on here."""

from __future__ import annotations

import os

from shopping_mcp.contract import fake
from shopping_mcp.contract.legacy import LegacyProvider
from shopping_mcp.contract.provider import Provider

_extra: dict[str, Provider] = {}  # providers added at startup or by a test


def register(provider: Provider) -> None:
    _extra[provider.name] = provider


def _demo_on() -> bool:
    return os.environ.get(fake.ENV, "").strip().lower() in {"1", "true", "yes", "on"}


_klarna_cache: dict[str, Provider] = {}  # token -> provider: one HTTP client per token


def _klarna() -> Provider | None:
    """Klarna APP is partner-gated: off unless the token is set, so default behaviour is unchanged."""
    from shopping_mcp.stores import klarna_app

    token = klarna_app.token_from_env()
    if not token:
        return None
    if token not in _klarna_cache:
        _klarna_cache.clear()
        _klarna_cache[token] = klarna_app.KlarnaAppProvider(token=token)
    return _klarna_cache[token]


def all_providers() -> dict[str, Provider]:
    """Stores keep their own instances (app._store), so login state is shared."""
    from shopping_mcp import app
    from shopping_mcp import stores as stores_registry

    found: dict[str, Provider] = {n: LegacyProvider(app._store(n)) for n in stores_registry.STORES}
    if _demo_on() and not _extra.keys() & set(fake.load()["providers"]):
        for p in fake.demo_providers().values():
            register(p)
    found.update(_extra)
    if klarna := _klarna():
        found.setdefault(klarna.name, klarna)
    return found
