# 0019: No telemetry

shopping-mcp is a fork of [handle-mcp](https://github.com/NJohansen/handle-mcp). Upstream sends anonymous usage counts to its own Umami site ([ADR 0005](0005-anonymous-usage-counts.md), [ADR 0014](0014-usage-counts-ask-first.md)). This fork removed that code completely: `telemetry.py`, the consent question, the `telemetry` command, the Umami website id and every event call.

## Why

Counts that go to upstream's analytics would report this fork's users to someone who never asked for them. Making telemetry "off by default" would still leave a destination in the code. With no code there is nothing to switch on by mistake, by environment variable, or by an old config file.

## Consequences

- The server's only network traffic is to the providers the human asks about.
- `tests/test_no_telemetry.py` fails if the module comes back, if an analytics address appears in the source, or if a tool call makes a request that no provider asked for.
- Cart links still carry `utm_*` tags (`utm_source=shoppingmcp`), so a store can see where a click came from. Nothing is counted on our side.
