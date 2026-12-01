# Oversigt: handlinger og butikker

Status for forken `shopping-mcp` ved start af arbejdet (opstrøms: handle-mcp, commit `b7e7b9a`). De 14 handlinger kommer fra opstrøms; tre generiske værktøjer (`list_providers`, `search_offers`, `compare_offers_basket`) er tilføjet i denne fork og står nederst.

Kilde: adapterne i `src/shopping_mcp/stores/`, README og `docs/tools.md`. En butik, der ikke kan en handling, rejser `NotImplementedError`, og værktøjet siger det pænt.

## De 14 handlinger

"Login" er om den menneskelige bruger skal have kørt `shopping-mcp login <butik>`. "Skriver" er om handlingen ændrer noget hos butikken.

| Handling (værktøj) | Skriver? | Login | nemlig | BilkaToGo | REMA 1000 |
|---|---|---|:-:|:-:|:-:|
| `search_products` | nej | nemlig og BilkaToGo: ja. REMA 1000: nej | ✓ | ✓ | ✓ |
| `list_offers` | nej | nemlig og REMA 1000: nej. BilkaToGo: ja | ✓ | ✓ | ✓ |
| `compare_basket` | nej | som `search_products` | ✓ | ✓ | ✓ |
| `get_cart` | nej | ja (REMA 1000: indkøbslisten "shopping-mcp") | ✓ | ✓ | ✓ |
| `set_cart_quantities` | **ja**: kun antal i kurven | ja | ✓ | ✓ | ✓ (listen) |
| `get_delivery_info` | nej | ja | ✓ | ✓ | ✓ (afhentning) |
| `list_delivery_slots` | nej | ja | ✓ | ✓ | ✓ (Køb & Hent) |
| `get_orders` | nej | ja | ✓ | ✓ |  |
| `get_order` | nej | ja | ✓ | ✓ |  |
| `search_recipes` | nej | nej | ✓ |  | ✓ |
| `list_recipes` | nej | nej | ✓ | ✓ | ✓ |
| `get_recipe` | nej | nej | ✓ | ✓ | ✓ |
| `get_nutrition` | nej | BilkaToGo: ja | ✓ | ✓ | ✓ |
| `add_recipe_to_cart` | **ja**: lægger en opskrifts varer i kurven | ja | ✓ | ✓ | ✓ (listen) |

Ingen handling kan bestille, betale, vælge leveringstid eller ændre adresse ([ADR 0001](adr/0001-the-human-always-pays.md)). Forkens to skrivende værktøjer er desuden slået fra, til brugeren sætter `SHOPPING_ALLOW_CART_WRITES=1` ([ADR 0020](adr/0020-provider-capability-contract.md)).

## Læs, skriv og login i overblik

- **Kun læsning (12):** alle undtagen de to nedenfor.
- **Skriver (2):** `set_cart_quantities`, `add_recipe_to_cart`. Begge sætter absolutte antal i kurven.
- **Uden login:** `list_offers` (nemlig, REMA 1000), `search_products` (REMA 1000), opskrifter (alle tre), `get_nutrition` (nemlig, REMA 1000).
- **Kræver login:** alt om kurv, levering og ordrer, og al søgning hos nemlig og BilkaToGo.

## Tre generiske værktøjer (tilføjet i forken)

| Værktøj | Skriver? | Hvad |
|---|---|---|
| `list_providers` | nej | Hver kilde og hvad den kan, i fire tilstande: `supported`, `unsupported`, `unavailable`, `needs_authorization` |
| `search_offers` | nej | Søgning med ét svarformat på tværs af kilder |
| `compare_offers_basket` | nej | Kurvsammenligning der skelner komplet/ukomplet og aldrig rangerer ukendte priser |

De tre bygger på kontrakten i `src/shopping_mcp/contract/`. De tre dagligvarebutikker er pakket ind i den uden at deres egen kode er ændret.

## Baseline

Opstrøms testsuite (ikke-live): 801 bestået, 1 sprunget over, 42 fravalgt (live). `ruff check` og `ruff format --check` rene. Tallene efter ændringerne står i pull requesten.
