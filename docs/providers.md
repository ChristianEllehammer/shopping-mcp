# Kilder uden for dagligvarer: vurdering

Dato: 2026-12-01. Mål: finde én skrivebeskyttet kilde uden for dagligvarer (elektronik, hjem m.m.), som danske forbrugere bruger, og som har en dokumenteret offentlig læsegrænseflade uden tilmelding, uden pris, med vilkår der tillader automatiseret læsning, og som er overkommelig at vedligeholde.

Krav fra ejeren: ingen tilmelding, ingen API-nøgler, ingen henvendelser, ingen private eller udokumenterede endpoints, intet der går mod vilkår eller robots.txt, ingen CAPTCHA- eller login-omgåelse.

**Resultat: ingen kilde opfylder kravene i dag. Der er derfor ikke bygget en live-adapter.** Den syntetiske demo-kilde (`demo-a`, `demo-b` m.fl., slås til med `SHOPPING_ENABLE_DEMO_PROVIDERS=1`) viser kontrakten.

## Vurderede kandidater

| Kandidat | Offentlig, dokumenteret, uden tilmelding? | Vilkår tillader automatiseret læsning? | Egnet nu? |
|---|---|---|---|
| Shopify Ajax API (`/products/{handle}.js`) på danske Shopify-butikker | Dokumenteret og uden login, men kun til butikkens egen storefront (temaer). Ingen produktliste eller søgning over flere butikker | Dokumentationen siger intet om tredjepart. Shopifys API-vilkår forbyder "systematic or automated data collection" og kræver, at butikken har givet adgang | Nej |
| Shopify Storefront API | Produkter og søgning kan kaldes uden token, men officielt er det til apps bygget til en bestemt butik. Fuld brug kræver token fra butikkens admin | Vilkårene kræver Partner-konto og butikkens samtykke. Bots har ratebegrænsning | Nej: kræver tilmelding og samtykke pr. butik |
| `/products.json` på Shopify-butikker | Ikke dokumenteret. Vi bruger ikke udokumenterede endpoints | Hver butiks egne vilkår og robots.txt gælder, og de er ikke gennemgået for en konkret butik | Nej |
| Dandomain Webshop API (en dansk webshop-platform) | Dokumenteret, men nøglen oprettes af butiksejeren i hver enkelt butik | Beregnet til butiksejere, ikke forbrugere | Nej |
| Shoporama, Dandomain og andre platforme: produktfeeds | Feeds er output som en butik selv genererer til prissammenligning | Ikke åbne for tredjepart | Nej |
| PriceRunner (Klarna), Prisjakt, Kelkoo | Partner-tilmelding kræves (ejerens vurdering) | Ikke gennemgået: udelukket på forhånd | Nej |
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
