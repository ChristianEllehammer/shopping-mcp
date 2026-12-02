# Test

| Lag | Kommando | Hvad det beviser |
|---|---|---|
| Enheds- og adaptertest | `uv run pytest -q` | Vores kode læser rigtige (optagede, rensede) svar fra butikkerne korrekt. Intet netværk |
| MCP-protokol | `tests/test_protocol.py` (en del af ovenstående) | Værktøjerne, som Claude ser dem: JSON, fejl og annoteringer. `tests/snapshots/tools.json` indeholder beskrivelsen af hvert værktøj: opdatér den bevidst med `SHOPPING_UPDATE_SNAPSHOT=1 uv run pytest tests/test_protocol.py` |
| Sikkerhed | `tests/test_safety.py` (en del af ovenstående) | Ingen endpoints til bestilling, betaling, leveringstid, "læg opskrift i kurv" eller "tøm kurv" i koden |
| Live, kun læsning | `SHOPPING_LIVE=1 uv run pytest -m live` | Butikkerne svarer stadig, som vi forventer. Kræver logins. Skriver aldrig til kurven |

## Kør live-testene ofte

Butikker ændrer deres API'er uden varsel. Kør live-testene før et merge, der rører ved en butik,
og gerne fast på et skema, hvis du kan — fx som en planlagt opgave i dit eget værktøj, der kører
`SHOPPING_LIVE=1 uv run pytest -m live -q` på hverdage. Live-testene læser kun: de skriver aldrig til
kurven, og de udskriver korte tracebacks uden lokale variabler, så intet login ender i en log.
