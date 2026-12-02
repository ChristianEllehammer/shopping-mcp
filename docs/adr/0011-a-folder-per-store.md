# 0011: En mappe pr. butik er gruppering, ikke et lag

Hver butik havde én fil plus mixins ved siden af: `stores/nemlig.py`, `stores/nemlig_offers.py`, `stores/nemlig_recipes.py` og så videre. Med tre butikker blev det til 17 filer i én flad mappe, og hvert nyt emne tilføjer én fil pr. butik.

## Beslutning

- Hver butik er en pakke: `stores/<store>/__init__.py` indeholder butikkens klasse (login, kald, parsing), og `stores/<store>/<topic>.py` indeholder dens mixins (`offers.py`, `recipes.py`, `nutrition.py`, ...).
- `stores/__init__.py` (`Store`-protokollen, `StoreError`, logins, `STORES`) og `stores/_http.py` (forespørgsler, genforsøg, `per_product()`) bliver i roden: alle butikker bruger dem.
- Dette er gruppering, ikke et lag. Koden, klasserne, mixins og `Store`-protokollen er uændrede. Ingen basisklasse, intet register, intet plugin-system.
- Et undermodul tager aldrig navn efter en indbygget Python-funktion eller -type (`list.py`, `type.py`): inde i pakken ville det skygge for den indbyggede. REMA 1000s indkøbsliste hedder `shopping_list.py`.
- Størrelsesreglen følger mappen: < ~550 linjer pr. fil i en butiksmappe, < ~300 i alle andre filer.

## Konsekvenser

- En butiks kode ligger samlet ét sted, og en ny butik er én ny mappe. `ls stores/` viser butikkerne, ikke deres emner.
- `from shopping_mcp.stores.nemlig import NemligStore` virker som før. Kun imports af mixin-modulerne ændrede sig (`stores.nemlig_offers` er nu `stores.nemlig.offers`).
- `tests/test_safety.py` gennemsøger `src/` rekursivt, så tjekket for forbudte endpoints dækker alle butiksmapper.
