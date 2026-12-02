# 0019: Ingen telemetri

shopping-mcp er en fork af [handle-mcp](https://github.com/NJohansen/handle-mcp). Opstrømsprojektet sender anonym brugsstatistik til sit eget Umami-site ([ADR 0005](0005-anonymous-usage-counts.md), [ADR 0014](0014-usage-counts-ask-first.md)). Denne fork har fjernet al den kode helt: `telemetry.py`, samtykkespørgsmålet, kommandoen `telemetry`, Umami-website-id'et og samtlige hændelseskald.

## Hvorfor

Tællinger, der går til opstrømsprojektets statistik, ville indberette denne forks brugere til nogen, der aldrig har bedt om dem. At gøre telemetri "slået fra som standard" ville stadig efterlade en modtager i koden. Når koden slet ikke findes, er der intet, der kan slås til ved en fejl, via en miljøvariabel eller via en gammel konfigurationsfil.

## Konsekvenser

- Serverens eneste netværkstrafik går til de kilder, mennesket spørger om.
- `tests/test_no_telemetry.py` fejler, hvis modulet dukker op igen, hvis en statistikadresse optræder i kildekoden, eller hvis et værktøjskald laver en forespørgsel, som ingen kilde bad om.
- Kurvlinks har stadig `utm_*`-tags (`utm_source=shoppingmcp`), så en butik kan se, hvor et klik kom fra. Der tælles intet på vores side.
