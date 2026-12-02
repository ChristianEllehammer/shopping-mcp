# 0001: Mennesket betaler altid

shopping-mcp læser fra butikker og ændrer antal i kurven. Den bestiller aldrig, betaler aldrig, læser aldrig betalingskort, vælger aldrig leveringstid og ændrer aldrig adressen. De endpoints findes ikke i koden, og `tests/test_safety.py` fejler, hvis et af dem dukker op.

## Hvorfor

En ændring i kurven kan gøres om og koster ingenting. En bestilling bruger penge og forpligter butikken til at pakke ordren. En fejl i koden, et misforstået API-svar eller en forvirret model må aldrig kunne gøre det.

## Konsekvenser

- Mennesket godkender og betaler på butikkens egen hjemmeside eller app.
- Alt, der går videre end kurven, kræver en ny ADR, der erstatter eller udvider denne.
- REMA 1000 har ingen kurv, vi må røre ved. Dér er "kurven" én indkøbsliste i REMAs app med navnet `shopping-mcp` ([ADR 0007](0007-rema-cart-is-a-shopping-list.md)). De samme grænser gælder: shopping-mcp sætter antal på varer på den liste og intet andet. En Køb & Hent-ordre starter fra listen, men kun mennesket gør den til en ordre, vælger tid og betaler.
