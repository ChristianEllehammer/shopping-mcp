# shopping-mcp

**Lad din AI-agent handle i [nemlig.com](https://www.nemlig.com), [BilkaToGo](https://www.bilkatogo.dk) og [REMA 1000](https://shop.rema1000.dk), og sammenlign priser på tværs af kilder.**
En MCP-server til Claude, ChatGPT, Codex eller en anden agent. Den læser tilbud, planlægger ugen inden for dit budget og fylder den billigste kurv. **Du betaler selv.**

> **Dette er en fork af [handle-mcp](https://github.com/NJohansen/handle-mcp)** af Niclas Johansen (MIT-licens). Forken er uafhængig: eget navn (`shopping-mcp`), egen nøglering og egen konfigurationsmappe, ingen statistik eller telemetri, og ingen udgivelse til PyPI. Historikken fra handle-mcp er bevaret. Se [CREDITS.md](CREDITS.md) og [LICENSE](LICENSE).

**Den kan aldrig bestille eller betale. Det gør du.** Koden findes ikke, og en test fejler, hvis den dukker op ([hvorfor](docs/adr/0001-the-human-always-pays.md)).

**Den sender ingen statistik, aldrig.** Der er ingen telemetri i koden ([hvorfor](docs/adr/0019-no-telemetry.md)).

**Ændringer af kurven er slået fra som standard.** Sæt `SHOPPING_ALLOW_CART_WRITES=1` for at lade agenten sætte antal i kurven. Læsning virker uden.

## Sådan virker det

1. **Planlæg.** Giv din agent et budget. Den læser ugens tilbud og opskrifter og planlægger måltiderne.
2. **Sammenlign.** Den priser hele listen i hver butik: pakkestørrelser, tilbud, leveringsgebyr og minimumskøb. Priser er pr. stk. inkl. moms i DKK.
3. **Fyld.** Hvis du har slået det til, fylder den den billigste butiks kurv med dit login. Kun kurven. (Hos REMA 1000: din indkøbsliste "shopping-mcp".)
4. **Betal.** Du åbner butikken, tjekker kurven, vælger levering eller afhentning og betaler.

Smag, budget og regler for måltider ligger i din egen prompt eller skill. Serveren finder og regner. [Lav din egen skill](docs/skills.md).

## Ukendt er ukendt

Fragt, lagerstatus og leveringstid, som en kilde ikke oplyser, vises som `{"unknown": true}`, aldrig som 0 eller "på lager". En kurv, hvor en vare mangler, eller hvor pris, fragt eller lager er ukendt, er `complete: false` eller har en ukendt total, og den rangeres **aldrig** som den billigste ([ADR 0020](docs/adr/0020-provider-capability-contract.md)).

## Krav

- macOS, Linux eller Windows (x64). Windows på ARM understøttes ikke endnu.
- [uv](https://docs.astral.sh/uv/). Den henter Python 3.12+, hvis du mangler den.
- En MCP-klient, fx Claude Code, Claude Desktop eller Codex.
- En konto hos nemlig.com eller BilkaToGo med hjemlevering til din adresse, eller hos REMA 1000 (Køb & Hent eller indkøb i butikken).

## Installation

Forken er ikke udgivet på PyPI. Kør den fra kildekoden:

```sh
git clone https://github.com/ChristianEllehammer/shopping-mcp.git
cd shopping-mcp
uv sync
uv run shopping-mcp login nemlig
claude mcp add shopping -- uv run --directory "$PWD" shopping-mcp
```

Spørg derefter fx:

- *"Vi har 4.000 kr. til mad om måneden. Lav ugens madplan."* Agenten spørger, hvem der spiser, hvad I kan lide og hvilken butik, og planlægger ud fra ugens tilbud.
- *"Hvad er på tilbud i denne uge? Er der gratis gaver?"*
- *"Hvilke leveringstider er billigst i morgen?"*

Andre butikker, Claude Desktop, maskiner uden terminal og AI-agenter (`--from-env`): [opsætning](docs/setup.md). nemligs tilbud og REMA 1000s søgning virker uden login. Dine logins gemmes i nøglering under navnet `shopping-mcp` og i `~/.config/shopping-mcp/`, adskilt fra en eventuel installeret handle-mcp.

## Værktøjer

| Værktøj | Skriver? | nemlig | BilkaToGo | REMA 1000 | Hvad |
|---|---|:-:|:-:|:-:|---|
| `search_products` | nej | ✓ | ✓ | ✓ | Pris, pris pr. kg/l, tilbud, EAN |
| `search_recipes` | nej | ✓ |  | ✓ | Butikkens opskrifter efter ret |
| `list_recipes` | nej | ✓ | ✓ | ✓ | Fremhævede opskrifter, efter tag eller kategori; `madplan` er butikkens egne ugeplaner |
| `get_recipe` | nej | ✓ | ✓ | ✓ | De varer, der skal købes til en opskrift |
| `list_offers` | nej | ✓ | ✓ | ✓ | Ugens tilbud og gratis gaver, også pr. kategori |
| `get_nutrition` | nej | ✓ | ✓ | ✓ | Næringsindhold pr. 100 g/ml fra varedeklarationen |
| `compare_basket` | nej | ✓ | ✓ | ✓ | Priser en liste i hver butik inkl. gebyrer, billigst først |
| `get_cart` | nej | ✓ | ✓ | ✓ | Kurvens linjer, gebyrer og total |
| `set_cart_quantities` | **ja** | ✓ | ✓ | ✓ | Sætter antal i kurven (kræver `SHOPPING_ALLOW_CART_WRITES=1`). Intet andet |
| `add_recipe_to_cart` | **ja** | ✓ | ✓ | ✓ | Lægger en opskrifts varer i kurven efter dit ja (kræver `SHOPPING_ALLOW_CART_WRITES=1`) |
| `get_delivery_info` | nej | ✓ | ✓ | ✓ | Valgt levering, gebyrer |
| `list_delivery_slots` | nej | ✓ | ✓ | ✓ | Ledige tider, billigste først |
| `get_orders` / `get_order` | nej | ✓ | ✓ |  | Hvad I plejer at købe |
| `list_providers` | nej | ✓ | ✓ | ✓ | Hvad hver kilde kan: understøttet, ikke understøttet, ikke tilgængelig eller kræver login |
| `search_offers` | nej | ✓ | ✓ | ✓ | Ét svarformat på tværs af kilder; ukendt fragt og lager forbliver ukendt |
| `compare_offers_basket` | nej | ✓ | ✓ | ✓ | Sammenligner en liste uden at gætte: ufuldstændige kurve rangeres aldrig billigst |

Alle argumenter og felter: [docs/tools.md](docs/tools.md). Hvilken butik kan hvad: [docs/inventory.md](docs/inventory.md).

## Kilder uden for dagligvarer

Kontrakten er generel. Der er ingen åben kilde uden for dagligvarer, som kan bruges uden tilmelding: vurderingen står i [docs/providers.md](docs/providers.md). Den eneste adapter uden for dagligvarer er **Klarna Agentic Product Protocol** (Pricerunner), en officiel kilde med partneradgang, som kun er slået til, når du har et token og sætter `SHOPPING_KLARNA_APP_TOKEN`. Den er bygget og testet mod den offentlige beskrivelse og syntetiske data, ikke mod live-svar. En syntetisk demo-kilde (`SHOPPING_ENABLE_DEMO_PROVIDERS=1`) viser kontrakten uden netværk. Kombipakker og leveret pris: [ADR 0021](docs/adr/0021-kombipakker-og-leveret-pris.md).

## Mere

[Opsætning](docs/setup.md) · [Skills](docs/skills.md) · [Sikkerhed](docs/security.md) · [Fejlfinding](docs/troubleshooting.md) · [Test](docs/testing.md) · [Køreplan](docs/roadmap.md) · [Bidrag](CONTRIBUTING.md) · [Kreditering](CREDITS.md)

Uofficiel. Bruger butikkernes private hjemmeside-API'er, så den kan gå i stykker når som helst. Ikke tilknyttet nemlig.com, Salling Group eller REMA 1000.

Licens: [MIT](LICENSE). Copyright (c) 2026 Niclas Johansen (handle-mcp) og Christian Ellehammer (ændringer i denne fork).
