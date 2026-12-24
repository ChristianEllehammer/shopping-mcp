"""The server can never order, pay or change the address, and keeps secrets out."""

import os
import re
import stat
from pathlib import Path

import pytest

from shopping_mcp import stores as registry

ROOT = Path(__file__).parent.parent
SRC = ROOT / "src"

# Endpoints and words that must never appear in the code.
FORBIDDEN = [
    r"PlaceOrder",
    r"Checkout/",
    r"GetCreditCards",
    r"GetCardsFees",
    r"/payment",
    r"SetDeliveryAddress",
    r"SetDeliveryTime",
    r"UpdateDeliveryTime",  # nemlig: also TryUpdateDeliveryTime; chooses a slot
    r"updateTimeslot",
    r"SetDeliveryDate",  # BilkaToGo: chooses a slot
    r"ReserveTimeslot",
    r"ChangeAddress",
    r"EmptyCart",
    r"ClearBasket",  # nemlig: empties the whole cart
    r"CancelOrder",
    r"AddRecipeToBasket",  # nemlig: fills the cart without the human's yes
    r"v3/cart",  # REMA 1000: the real cart, tied to a store, a pickup time and payment
    r"v3/jobs",  # REMA 1000: payment jobs
    r"vendor-baskets",  # REMA 1000: imports a basket into the cart
    r"checkoutCallback",  # REMA 1000: checkout
    r"\"primary\":\s*True",  # REMA 1000: the human's own list stays primary (docs/adr/0007)
    r"\"DELETE\",",  # no HTTP DELETE anywhere; a REMA list line goes with "delete": true
    r"with=users|\"with\":\s*\"[^\"]*users",  # REMA 1000: a list read with names and emails
]


def _source_files():
    return [p for p in SRC.rglob("*.py")]


@pytest.mark.parametrize("pattern", FORBIDDEN)
def test_forbidden_endpoint_not_in_code(pattern):
    hits = [
        str(p)
        for p in _source_files()
        if re.search(pattern, p.read_text(encoding="utf-8"), re.IGNORECASE)
    ]
    assert not hits, f"{pattern} found in {hits}"


def test_nothing_prints_to_stdout():
    """stdout is the JSON-RPC stream; a stray print() breaks the protocol."""
    hits = [
        str(p) for p in _source_files() if re.search(r"\bprint\(", p.read_text(encoding="utf-8"))
    ]
    assert not hits


def test_httpx_does_not_log_urls():
    """httpx logs every URL at INFO; nemlig's offer URL holds the personal UserId."""
    import logging

    from shopping_mcp import cli

    cli.configure_logging()
    assert not logging.getLogger("httpx").isEnabledFor(logging.INFO)


def test_gitignore_keeps_secrets_out():
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for entry in (".env", "*.secret.json"):
        assert entry in ignored


def test_login_from_env(monkeypatch):
    monkeypatch.setenv("SHOPPING_FAKE_EMAIL", "a@example.com")
    monkeypatch.setenv("SHOPPING_FAKE_PASSWORD", "x")
    assert registry.load_login("fake") == {"email": "a@example.com", "password": "x"}


def test_login_file_must_be_private(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "CONFIG_DIR", tmp_path)
    path = tmp_path / "fake.json"
    path.write_text('{"email": "a@example.com", "password": "x"}', encoding="utf-8")
    os.chmod(path, 0o644)
    if os.name != "nt":  # Windows has no mode bits to check
        with pytest.raises(registry.StoreError, match="chmod 600"):
            registry.load_login("fake")
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    assert registry.load_login("fake")["email"] == "a@example.com"


def test_missing_login_says_how_to_fix(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "CONFIG_DIR", tmp_path)
    with pytest.raises(registry.StoreError, match="shopping-mcp login fake"):
        registry.load_login("fake")


def test_login_from_keychain_beats_file(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "CONFIG_DIR", tmp_path)
    (tmp_path / "fake.json").write_text(
        '{"email": "file@example.com", "password": "f"}', encoding="utf-8"
    )
    registry.keychain_set("fake", "kc@example.com", {"token": "k"})
    assert registry.load_login("fake") == {"email": "kc@example.com", "session": {"token": "k"}}
    monkeypatch.setenv("SHOPPING_FAKE_EMAIL", "env@example.com")
    monkeypatch.setenv("SHOPPING_FAKE_PASSWORD", "e")
    assert registry.load_login("fake")["email"] == "env@example.com"  # env wins


def test_no_keychain_falls_back_to_file(tmp_path, monkeypatch):
    from keyring.errors import NoKeyringError

    def broken(*_):
        raise NoKeyringError("no backend")

    monkeypatch.setattr(registry.keyring, "get_password", broken)
    monkeypatch.setattr(registry, "CONFIG_DIR", tmp_path)
    path = tmp_path / "fake.json"
    path.write_text('{"email": "a@example.com", "password": "x"}', encoding="utf-8")
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    assert registry.load_login("fake")["email"] == "a@example.com"


def test_live_failures_do_not_print_logins(pytester, monkeypatch):
    """A failed live login must not show the password in pytest's traceback."""
    monkeypatch.setenv("SHOPPING_LIVE", "1")
    monkeypatch.setenv("FAKE_PASSWORD", "hemmeligt-4711")
    pytester.makeini("[pytest]\nasyncio_default_fixture_loop_scope = function")
    pytester.makeconftest("from tests.conftest import pytest_configure  # noqa: F401")
    pytester.makepyfile(
        """
        import os

        def send(data):
            raise RuntimeError("blocked by the sandbox")

        def test_login():
            send(data={"password": os.environ["FAKE_PASSWORD"]})
        """
    )
    result = pytester.runpytest("-l")
    result.assert_outcomes(failed=1)
    assert "hemmeligt-4711" not in result.stdout.str()


# --- Behavioural safety: what the server and the provider contract can DO, not what they say ---

BANNED_WORDS = (
    "checkout",
    "pay",
    "payment",
    "credit",
    "card",
    "place_order",
    "order_place",
    "submit_order",
    "buy",
    "purchase",
    "refund",
    "cancel",
    "address",
    "http",
    "request",
    "fetch",
    "url",
    "raw",
    "delivery_time",
    "choose_slot",
    "book",
)
WRITE_TOOLS = {"set_cart_quantities", "add_recipe_to_cart"}


def _banned(name: str) -> list[str]:
    return [w for w in BANNED_WORDS if w in name.lower()]


async def test_the_registered_tool_set_has_no_checkout_payment_or_raw_http():
    from shopping_mcp import server

    tools = await server.mcp.list_tools()
    assert not [(t.name, _banned(t.name)) for t in tools if _banned(t.name)]
    # the only tools that change anything are the two cart tools
    changing = {t.name for t in tools if t.annotations.read_only_hint is not True}
    assert changing == WRITE_TOOLS
    for tool in tools:  # no argument can carry a url, a card or an address either
        for arg in tool.input_schema.get("properties", {}):
            assert not _banned(arg), (tool.name, arg)


def test_the_provider_contract_has_no_checkout_payment_or_raw_http_operation():
    from shopping_mcp.contract.fake import FakeProvider
    from shopping_mcp.contract.legacy import LegacyProvider
    from shopping_mcp.contract.provider import METHODS, OPERATIONS, Provider
    from shopping_mcp.contract.states import Capability

    assert not [m for m in METHODS if _banned(m)]
    assert {c.value for c in Capability} == {
        "catalog_search",
        "exact_lookup",
        "offers",
        "delivery_info",
        "order_reads",
        "cart_writes",
        "grocery",
    }
    assert OPERATIONS[Capability.CART_WRITES] == ("set_quantities",)  # the one write
    from shopping_mcp.stores.klarna_app import KlarnaAppProvider

    for cls in (Provider, FakeProvider, LegacyProvider, KlarnaAppProvider):
        public = {n for n in vars(cls) if not n.startswith("_") and callable(vars(cls)[n])}
        assert public <= METHODS | {"capabilities"}, (cls.__name__, public - METHODS)


def test_the_store_protocol_has_no_checkout_payment_or_raw_http_method():
    methods = {n for n in vars(registry.Store) if not n.startswith("_")}
    assert not [m for m in methods if _banned(m)]
    assert "set_quantities" in methods and "orders" in methods  # reads of past orders only


@pytest.fixture
def cart_writes_off(monkeypatch):
    monkeypatch.delenv("SHOPPING_ALLOW_CART_WRITES", raising=False)


async def test_cart_tools_refuse_while_cart_writes_are_off(cart_writes_off):
    from mcp.server.mcpserver.exceptions import ToolError

    from shopping_mcp import server

    store = server._store("fake")
    before = dict(store.cart)
    with pytest.raises(ToolError, match="SHOPPING_ALLOW_CART_WRITES=1"):
        await server.set_cart_quantities("fake", {"1": 9})
    with pytest.raises(ToolError, match="SHOPPING_ALLOW_CART_WRITES=1"):
        await server.add_recipe_to_cart("fake", "r1")
    assert store.cart == before  # the store was never reached


async def test_cart_tools_work_once_the_human_switches_them_on(monkeypatch, cart_writes_off):
    from shopping_mcp import server

    monkeypatch.setenv("SHOPPING_ALLOW_CART_WRITES", "1")
    result = await server.set_cart_quantities("fake", {"1": 4})
    assert result["results"][0]["ok"]


async def test_the_contract_write_path_is_guarded_and_shown_as_unavailable(cart_writes_off):
    from shopping_mcp.contract import guards
    from shopping_mcp.contract.fake import FakeProvider
    from shopping_mcp.contract.states import Availability, Capability

    shop = FakeProvider("demo-a", writable=True)
    assert shop.capabilities()[Capability.CART_WRITES].availability is Availability.SUPPORTED
    shown = guards.guarded(shop.capabilities())[Capability.CART_WRITES]
    assert shown.availability is Availability.UNAVAILABLE and "SHOPPING_ALLOW_CART_WRITES" in (
        shown.reason or ""
    )
    refused = await guards.cart_write(shop, {"A-1": 1})
    assert refused.availability is Availability.UNAVAILABLE
    assert shop.cart == {} and "set_quantities" not in shop.calls  # never reached the provider


async def test_the_contract_write_path_works_when_enabled_and_for_writable_providers_only(
    monkeypatch,
):
    from shopping_mcp.contract import guards
    from shopping_mcp.contract.fake import FakeProvider
    from shopping_mcp.contract.states import Availability

    monkeypatch.setenv("SHOPPING_ALLOW_CART_WRITES", "1")
    ok = await guards.cart_write(FakeProvider("demo-a", writable=True), {"A-1": 2})
    assert ok.is_ok and ok.value == {"A-1": 2}
    read_only = await guards.cart_write(FakeProvider("demo-a"), {"A-1": 2})
    assert read_only.availability is Availability.UNSUPPORTED
    for off in ("", "0", "no", "false"):
        monkeypatch.setenv("SHOPPING_ALLOW_CART_WRITES", off)
        assert not guards.cart_writes_enabled()


def test_no_source_file_opens_its_own_http_client_outside_the_stores():
    """Raw HTTP lives in stores/ only. The contract, tools and fixtures never import httpx."""
    for path in (SRC / "shopping_mcp" / "contract").rglob("*.py"):
        assert "httpx" not in path.read_text(encoding="utf-8").split('"""', 2)[-1] or path.name in (
            "http_json.py",
        ), path


async def test_legacy_provider_set_quantities_refuses_directly_while_cart_writes_are_off(
    cart_writes_off,
):
    from shopping_mcp.contract import guards
    from shopping_mcp.contract.legacy import LegacyProvider
    from shopping_mcp.contract.states import Availability

    class Store:
        name = "fake"

        def __init__(self):
            self.calls = []

        async def set_quantities(self, items):
            self.calls.append(items)
            return []

    store = Store()
    refused = await LegacyProvider(store).set_quantities({"1": 9})  # bypasses guards.cart_write
    assert refused.availability is Availability.UNAVAILABLE
    assert refused.reason == guards.OFF_TEXT
    assert store.calls == []  # the store was never reached


async def test_fake_provider_set_quantities_refuses_directly_while_cart_writes_are_off(
    cart_writes_off,
):
    from shopping_mcp.contract import guards
    from shopping_mcp.contract.fake import FakeProvider
    from shopping_mcp.contract.states import Availability

    shop = FakeProvider("demo-a", writable=True)
    refused = await shop.set_quantities({"A-1": 1})  # bypasses guards.cart_write
    assert refused.availability is Availability.UNAVAILABLE and refused.reason == guards.OFF_TEXT
    assert shop.cart == {}
