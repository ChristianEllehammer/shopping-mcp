# Opsætning

Virker på macOS, Linux og Windows. Kræver [uv](https://docs.astral.sh/uv/getting-started/installation/). Forken er ikke udgivet på PyPI: hent kildekoden og kør den derfra.

```sh
git clone https://github.com/ChristianEllehammer/shopping-mcp.git
cd shopping-mcp
uv sync
```

**1. Logins.** Gem hver butiks login i dit styresystems nøglering (macOS Nøglering, Windows Credential Locker eller Linux Secret Service). Kommandoen spørger om email og kodeord, logger ind og gemmer kun den session, butikken giver tilbage. Kodeordet gemmes aldrig ([ADR 0003](adr/0003-save-the-session-not-the-password.md)). Når sessionen udløber (nemlig: omkring en gang om året), beder værktøjet dig logge ind igen:

```sh
uv run shopping-mcp login
```

Den spørger, hvor du handler: markér dine butikker med Enter, fortsæt med "Videre", og log ind på hver. Eller navngiv én butik:

```sh
uv run shopping-mcp login nemlig
uv run shopping-mcp login bilkatogo
uv run shopping-mcp login rema1000
```

`login rema1000` spørger derefter efter dine REMA 1000-butikker: søg på postnummer, by eller navn, og vælg en eller flere i den rækkefølge, du foretrækker. Valget gemmes på din maskine sammen med sessionen; intet ændres hos REMA. Med `--from-env`, sæt `SHOPPING_REMA1000_STORE_ID` (butiks-id'er, komma-adskilt) til serveren i stedet.

`shopping-mcp logout <butik>` fjerner et login igen. Nøgleringen og konfigurationsmappen (`~/.config/shopping-mcp/`) hedder noget andet end handle-mcps, så forken kan aldrig læse eller overskrive dens sessioner.

Andre måder, tjekket i denne rækkefølge:
1. Miljøvariablerne `SHOPPING_<BUTIK>_EMAIL` og `SHOPPING_<BUTIK>_PASSWORD` (fx `SHOPPING_NEMLIG_EMAIL`).
2. Nøgleringen (ovenfor). Anbefalet.
3. En fil `~/.config/shopping-mcp/<butik>.json`, skrevet af `--from-env` nedenfor. Den indeholder sessionen, ikke kodeordet, og serveren afviser den, medmindre kun du kan læse den (`chmod 600`). Windows har ingen filrettigheder, så dér gælder din brugerprofils rettigheder ([ADR 0004](adr/0004-windows-has-no-file-modes.md)).

**Uden terminal / AI-agent.** Ingen terminal og ingen nøglering (en Linux-server, en container, en agent der sætter sig selv op)? Læg loginet i miljøvariabler til én kommando, som logger ind og skriver sessionen til `~/.config/shopping-mcp/<butik>.json` med `chmod 600`:

```sh
SHOPPING_NEMLIG_EMAIL=dig@example.com SHOPPING_NEMLIG_PASSWORD='...' \
  uv run shopping-mcp login nemlig --from-env
```

Miljøvariablerne skal kun bruges til den ene kommando; MCP-serveren læser filen bagefter. Fjern dem igen: filen har intet kodeord. Der skrives intet, hvis loginet fejler.

Uden login virker `list_offers` stadig hos nemlig; `search_products` kræver login. BilkaToGo kræver login til alt: butikken, priser og tilbud følger din leveringsadresse. REMA 1000s søgning og tilbud kræver intet login; afhentningstiderne gør.

**2. BilkaToGo:** vælg hjemlevering (ikke afhentning) én gang på bilkatogo.dk. Serveren læser butik og gebyrer fra din kurv.

**3. Ændringer af kurven.** De er slået fra som standard. Vil du lade agenten sætte antal i kurven, sæt `SHOPPING_ALLOW_CART_WRITES=1` i serverens miljø (se nedenfor). Den kan stadig aldrig bestille eller betale.

**4. Tilføj til din MCP-klient.** Claude Code:

```sh
claude mcp add shopping -- uv run --directory /sti/til/shopping-mcp shopping-mcp
```

Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "shopping": {
      "command": "uv",
      "args": ["run", "--directory", "/sti/til/shopping-mcp", "shopping-mcp"],
      "env": { "SHOPPING_ALLOW_CART_WRITES": "1" }
    }
  }
}
```

Fjern `env`, hvis agenten kun skal læse.

**Opdateringer.** Hent nye ændringer med `git pull` og kør `uv sync` igen.

Spørg så: *"Vi har 4.000 kr. til mad om måneden. Lav ugens madplan."* Første gang spørger agenten, hvem der spiser, hvad I kan lide og hvilken butik. Åbn butikkens hjemmeside for at tjekke kurven, vælge tid og betale.

**Demo-kilder.** `SHOPPING_ENABLE_DEMO_PROVIDERS=1` tilføjer syntetiske kilder (`demo-a`, `demo-b`, `demo-orders`, `demo-down`) til `list_providers`, `search_offers` og `compare_offers_basket`. De bruger intet netværk og ingen rigtige butikker.

**Klarna APP.** Har du fået et token fra Klarnas onboarding, så sæt `SHOPPING_KLARNA_APP_TOKEN` i serverens miljø. Så dukker `klarna-app` op i `list_providers`, `search_offers` og `compare_offers_basket`. Uden token er kilden slået fra. Se [docs/providers.md](providers.md#klarna-agentic-product-protocol-app).
