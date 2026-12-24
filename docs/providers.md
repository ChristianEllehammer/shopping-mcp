# Kilder uden for dagligvarer: vurdering

Dato: 2026-12-01. Mål: finde én skrivebeskyttet kilde uden for dagligvarer (elektronik, hjem m.m.), som danske forbrugere bruger, og som har en dokumenteret offentlig læsegrænseflade uden tilmelding, uden pris, med vilkår der tillader automatiseret læsning, og som er overkommelig at vedligeholde.

Krav fra ejeren: ingen tilmelding, ingen API-nøgler, ingen henvendelser, ingen private eller udokumenterede endpoints, intet der går mod vilkår eller robots.txt, ingen CAPTCHA- eller login-omgåelse.

**Resultat: ingen åben kilde opfylder kravene i dag. Der er derfor ikke bygget en adapter til en åben kilde.** Den ene adapter uden for dagligvarer, [Klarna APP](#klarna-agentic-product-protocol-app), bygger på en aftale med kilden og er slået fra som standard. Den syntetiske demo-kilde (`demo-a`, `demo-b` m.fl., slås til med `SHOPPING_ENABLE_DEMO_PROVIDERS=1`) viser kontrakten.

## Vurderede kandidater

| Kandidat | Offentlig, dokumenteret, uden tilmelding? | Vilkår tillader automatiseret læsning? | Egnet nu? |
|---|---|---|---|
| Shopify Ajax API (`/products/{handle}.js`) på danske Shopify-butikker | Dokumenteret og uden login, men kun til butikkens egen storefront (temaer). Ingen produktliste eller søgning over flere butikker | Dokumentationen siger intet om tredjepart. Shopifys API-vilkår forbyder "systematic or automated data collection" og kræver, at butikken har givet adgang | Nej |
| Shopify Storefront API | Produkter og søgning kan kaldes uden token, men officielt er det til apps bygget til en bestemt butik. Fuld brug kræver token fra butikkens admin | Vilkårene kræver Partner-konto og butikkens samtykke. Bots har ratebegrænsning | Nej: kræver tilmelding og samtykke pr. butik |
| `/products.json` på Shopify-butikker | Ikke dokumenteret. Vi bruger ikke udokumenterede endpoints | Hver butiks egne vilkår og robots.txt gælder, og de er ikke gennemgået for en konkret butik | Nej |
| Dandomain Webshop API (en dansk webshop-platform) | Dokumenteret, men nøglen oprettes af butiksejeren i hver enkelt butik | Beregnet til butiksejere, ikke forbrugere | Nej |
| Shoporama, Dandomain og andre platforme: produktfeeds | Feeds er output som en butik selv genererer til prissammenligning | Ikke åbne for tredjepart | Nej |
| PriceRunner (Klarna), Prisjakt, Kelkoo | Partner-tilmelding kræves (ejerens vurdering). Klarnas officielle API til Pricerunner er der nu en adapter til: se nedenfor | Dækkes af partneraftalen, ikke af åben adgang | Kun Klarna, med token |
| Danske dagligvarekæders interne API'er (nemlig, BilkaToGo, REMA 1000) | Udokumenterede. Det er dem, den oprindelige handle-mcp allerede bruger | Ingen tilladelse dokumenteret; er dagligvarer og dermed uden for dette mål | Uden for målet |

## Hvorfor Shopify ikke er en genvej

Shopify er den mest udbredte platform bag mindre danske webshops, så det var den oplagte kandidat. Men:

1. API-vilkårene forbyder automatiseret indsamling via API'et og kræver registrering og butikkens samtykke.
2. Hver butik har sine egne handelsbetingelser og sin egen robots.txt. Der findes ingen generel tilladelse, og en adapter ville derfor kræve en liste over konkrete, gennemgåede butikker. Det er en vedligeholdelsesbyrde og en juridisk vurdering pr. butik, ikke en teknisk opgave.
3. Det dokumenterede, tokenløse Storefront-kald er beregnet til en butiks egen storefront, ikke til en tredjepart der læser mange butikker.

## Hvad der ville ændre svaret

- En butik eller kæde, der udgiver et åbent feed eller API med en eksplicit licens til genbrug (fx åben data). Så kan en adapter skrives og testes mod anonymiserede fixtures.
- Ejerens egen aftale med en kilde (tilmelding, nøgle eller samarbejde). Det er bevidst ikke gjort her.
- En konkret Shopify-butik, hvis ejer skriftligt tillader læsning.

## Klarna Agentic Product Protocol (APP)

Klarnas officielle produkt- og prisgrænseflade (Pricerunner), `klarna-app`. Adgang kræver et token (`tokenId`) fra Klarnas onboarding; ansøg hos Klarna. Det er en aftale med kilden, ikke åben adgang, og derfor er kilden **slået fra, medmindre `SHOPPING_KLARNA_APP_TOKEN` er sat**. Uden token ændres intet, og hvis kilden bliver spurgt direkte, svarer den `needs_authorization` med en dansk forklaring.

Adapteren er bygget efter den offentlige OpenAPI-fil og dokumentationen og testet mod syntetiske svar i `tests/fixtures/klarna_app/`. **Den er ikke verificeret mod live-svar**, for der har ikke været et token. Test mod det rigtige API, når tokenet er der, før du stoler på felterne.

**Indstillinger** (miljøvariabler): `SHOPPING_KLARNA_APP_TOKEN` (aldrig logget, fjernes fra fejl), `SHOPPING_KLARNA_APP_BASE` (standard `https://api.pricerunner.com`; kun `api.pricerunner.com` og `api-us.pricerunner.com` er tilladt, uden port, sti eller brugernavn, og omdirigeringer følges aldrig). Marked: DK, priser i DKK inkl. moms.

**Hvad der er kortlagt**

| Evne | Status | Hvordan |
|---|---|---|
| `catalog_search` | understøttet | `GET /agentic/v2/product/search/DK`, derefter tilbud for hitsene |
| `offers` | understøttet | Tilbud for de bedste hits på et søgeord (`category`). APP har ingen kampagneliste |
| `exact_lookup` | ikke understøttet | APP kan ikke slå op på EAN. Eksakte match bruger de `gtin14`, som søgningen giver tilbage |
| `delivery_info`, `order_reads`, `cart_writes`, `grocery` | ikke understøttet | Findes ikke i APP |

Tilbud pr. forhandler: pris, fragt (`shippingCost`), lager (`stockStatus`), leveringstid (`deliveryTime`, største antal dage), `offerUrl`, stand og `gtin14`. Kilde er `klarna-app`/`partner-api` med tidspunkt og link. Tilbud hentes højst 50 produkter ad gangen.

**Ukendt er ukendt.** Alle felter er valgfri. Mangler pris, fragt eller leveringstid, mangler valutaen eller er den en anden, har et beløb flere end to decimaler (det rundes aldrig) eller er prisen 0, bliver det `Unknown`. Kun `IN_STOCK` er "på lager" og `OUT_OF_STOCK` "udsolgt"; `PREORDER`, `BACKORDER`, `SPECIAL_ORDER`, `COLLECT_IN_STORE` og `UNKNOWN` er ukendt lager. Et svar uden den forventede liste er `unavailable`, ikke et tomt resultat. Det samme gælder et svar over 5 MB, som afvises uden at blive læst færdigt. Kun `http`- og `https`-links vises. Fragten regnes pr. tilbud, for APP siger ikke, at den gælder pr. ordre (se [ADR 0021](adr/0021-kombipakker-og-leveret-pris.md)).

**Hvad der ikke er med.** Ingen EAN-opslag, ingen prishistorik, ingen prisalarmer og ingen billedsøgning. Historik og overvågning hører til det program, der bruger serveren: kildelaget gemmer intet og planlægger intet. APP oplyser heller ikke, hvad en kombipakke indeholder; det må den, der kender indholdet, selv angive.

**Uoverensstemmelser mellem OpenAPI-filen og dokumentationen** (adapteren tåler begge): beløb hedder `amount` i filen og `value` i dokumentationen; `merchant` har kun `id` i filen, men `merchantName` m.fl. i dokumentationen; `shippingCost`, `stockStatus`, `deliveryTime`, `offerUrl`, `gtin14` pr. tilbud og `gtin14s` pr. produkt står kun i dokumentationen; og dokumentationen nævner ingen `Retry-After` ved 429.

## Hvordan en kilde tilføjes senere

1. Skriv en klasse, der arver fra `shopping_mcp.contract.provider.Provider`, og overstyr kun de evner kilden har.
2. Meld evnerne i `capabilities()`: `supported`, `unsupported`, `unavailable` eller `needs_authorization`.
3. Registrér den i `contract/registry.py` og tilføj den til `PROVIDERS` i `tests/test_provider_contract.py`.
4. Test kun mod syntetiske eller anonymiserede fixtures. Ingen live-test i den almindelige testkørsel.
5. Beskriv dækning og begrænsninger ærligt her.

## Kilder

- Shopify Ajax API, produkt: <https://shopify.dev/docs/api/ajax/reference/product>
- Shopify Storefront API: <https://shopify.dev/docs/api/storefront>
- Shopify API-vilkår: <https://www.shopify.com/legal/api-terms>
- Dandomain API: <https://support.dandomain.dk/webshop-hjaelp/api/api-documentation/>
- Shoporama om feeds: <https://www.shoporama.dk/en/ordbog/feed>
