# 0015: Loginet har et grafisk udtryk i terminalen

`shopping-mcp login <store>` i en rigtig terminal viser et logo, en titellinje, indrammede spørgsmål og valg med piletasterne. Udseendet ligger i `tui.py`. Ordlyden, tjekkene og svarene bliver i `cli.py` og `question.py`.

Det tilføjer to afhængigheder: `rich` til rammer og farver samt `prompt-toolkit` til spørgsmålene.

De regler, den overholder:

- **Kun stderr.** stdout er JSON-RPC, også under et login.
- **Almindelig tekst, hvor udseendet ikke kan vises.** I en pipe, med `NO_COLOR`, med `TERM=dumb` og i den gamle Windows-konsol er loginet den samme tekst som før. `tui.fancy()` afgør det.
- **Indlæses kun ved login.** `tui.py` importerer begge biblioteker inde i sine funktioner, så MCP-serveren starter lige så hurtigt som før og aldrig indlæser dem.
- **De samme ord.** Spørgsmålet om brugsstatistik er `question.body()` i en ramme: det grafiske udtryk kan aldrig vise andre ord end den almindelige tekst ([ADR 0014](0014-usage-counts-ask-first.md)).
- **Markøren starter på Nej.** Et blindt Enter er et nej, og det samme er Ctrl-C. Et ja kræver et tastetryk.
- **Et kodeord vises aldrig.** Hverken mens det skrives, og bagefter kun som otte prikker uanset længde.

## Hvorfor

Loginet er det første, en ny bruger ser, og det eneste sted, hvor shopping-mcp taler direkte med et menneske. Det beder om et kodeord og om et ja eller nej til optælling. En skærm, der ser velgennemarbejdet ud, er lettere at have tillid til og lettere at læse: ét spørgsmål ad gangen, hvert i sin egen ramme.

To velkendte biblioteker er mindre kode at vedligeholde end håndskrevne escape-koder og tastehåndtering på tre styresystemer.

## Konsekvenser

- Alle, der installerer shopping-mcp, får `rich` og `prompt-toolkit` samt deres afhængigheder — også dem, der kun kører serveren. Dependabot holder øje med dem ligesom resten.
- Logoet tegnes med halvblokke i præcise farver. En terminal uden dem får stadig rammerne; en smal terminal (under 80 kolonner) får intet logo.
- `tests/test_tui.py` skriver i de rigtige spørgsmål gennem en pipe. Hvordan det ser ud i en bestemt terminal, tjekkes med øjnene.
