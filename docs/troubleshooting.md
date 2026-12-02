# Fejlfinding

Fejl fra en butik kommer tilbage til agenten som én kort dansk linje, fx `nemlig: ...`. At én butik fejler, stopper aldrig de andre.

| Besked | Løsning |
|---|---|
| `Intet login til <store>` | Kør `shopping-mcp login <store>` i en terminal. |
| `afviser login. Tjek email og kodeord.` | Forkert e-mail eller kodeord. Kør `shopping-mcp login <store>` igen. |
| `nemlig.com har kø lige nu (queue-it)` | nemlig har kø. Prøv igen om et par minutter. |
| `Kurven er sat til afhentning` (BilkaToGo) | Vælg hjemlevering (ikke afhentning) én gang på bilkatogo.dk. |
| `uventet fejl (...)` | Butikkens API kan have ændret sig. Loggen på stderr indeholder detaljerne. Opret gerne et issue. |
