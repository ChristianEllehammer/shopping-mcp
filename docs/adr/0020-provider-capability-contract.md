# 0020: En kildekontrakt med evnegrupper

Opstrømsprojektets `Store`-protokol har én samlet liste på 17 metoder, som hver butik skal have, og en butik, der mangler en metode, rejser `NotImplementedError`. Det passer til tre dagligvarebutikker. Det passer ikke til en webshop, der kun har et varekatalog, og det kan ikke fortælle, *hvorfor* noget mangler.

## Beslutning

`shopping_mcp.contract` lægger et andet, mindre lag ovenpå. Dagligvarebutikkerne pakkes ind af `LegacyProvider`, og deres egen kode er uændret.

**Syv evnegrupper**, ikke én liste over handlinger: `catalog_search`, `exact_lookup` (GTIN/EAN, MPN, butikkens SKU), `offers`, `delivery_info`, `order_reads`, `cart_writes` og `grocery` (opskrifter og næringsindhold; enhedspris bor på tilbuddet). En kilde implementerer de grupper, den understøtter. Hver metode har en standard, der svarer "unsupported".

**Fire forskellige svar**, både ved opslag af evner og ved hvert kald: `unsupported` (aldrig), `unavailable` (ikke nu), `needs_authorization` (kræver login) og `supported` med et tomt resultat. "Fandt intet" er en succes.

**Ukendt er en værdi.** `Unknown(reason)` står for fragt, lagerstatus, leveringstid og pris, som en kilde ikke har oplyst. Det er aldrig 0 og aldrig "på lager", og det har ingen sandhedsværdi, så `if cost:` rejser en fejl i stedet for at tolke det som gratis.

**Identitet, variant, tilbud.** En vareidentitet (navn, mærke, GTIN/MPN/SKU, typede attributter) kan have varianter; et tilbud tilføjer pris, stand, lagerstatus, fragt og oprindelse (kilde, kildehenvisning, `observed_at`). Marked og valuta er konfiguration (standard DK, DKK, pris inkl. moms). Dagligvarefakta er en valgfri udvidelse på tilbuddet.

**Matchning har tre udfald.** Eksakt match kræver ens gyldigt GTIN eller ens MPN med ens mærke. Et manglende, ugyldigt eller tvetydigt EAN gør aldrig noget til et eksakt match. Ord alene giver en mulig erstatning, aldrig et bevis.

**Kurve.** En kurv er komplet, når hver vare har et acceptabelt match, der ikke vides at være udsolgt. Kun en komplet kurv med en kendt total og kendt lagerstatus rangeres. Alt andet rapporteres med sine årsager og kaldes aldrig den billigste.

**Ændringer af kurven er beskyttet.** Den eneste skrivning i kontrakten er absolutte antal i kurven. Den er slået fra, indtil mennesket sætter `SHOPPING_ALLOW_CART_WRITES=1`; imens vises den som `unavailable` ved opslag af evner, og de to opstrøms kurvværktøjer afviser med en dansk besked. Det er en ændring i forhold til opstrømsprojektet, hvor de altid var slået til.

**Aldrig i kontrakten:** checkout, betaling, kredit, afgivelse af ordre, refunderinger, valg af leveringstid eller vilkårlig HTTP. `tests/test_safety.py` tjekker de registrerede værktøjer og kildemetoderne, ikke kun kildekodeteksten.

## Konsekvenser

- Tre nye skrivebeskyttede værktøjer bruger kontrakten. `compare_basket` er efterfølgende flyttet til samme kontrakt i issue #2; navn og argumenter er bevaret.
- En ny kilde kræver én klasse og én linje i registret og skal bestå `tests/test_provider_contract.py`.
- `compare_basket` bevarer dagligvarernes mængde- og prisregler, men rangerer nu kun komplette kurve med kendt total og lagerstatus. Ordmatch er mulige erstatninger; søgegæt uden navnematch medregnes ikke. `compare_offers_basket` tager også eksplicitte vareidentifikatorer og kræver som standard eksakte match. Se ændringerne i [værktøjsoversigten](../tools.md#compare_basket-og-kildekontrakten).
- Brugere, der tidligere fyldte kurve med forken, skal nu sætte én miljøvariabel.
