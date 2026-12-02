# 0009: REMA 1000s login er en cookie-session, og butiksvalget bliver lokalt

REMA 1000 har intet token-API som nemlig.com eller BilkaToGo. Dens webshop logger ind via en OAuth-side og gemmer sessionen i cookies. Dens Køb & Hent-tider hører til en bestemt butik, og REMAs eget butiksvalg er en del af kurven, som shopping-mcp aldrig rører (ADR 0001, ADR 0007).

## Beslutning

- `shopping-mcp login rema1000` kører REMAs eget login én gang: loginsiden, ét POST med e-mail og kodeord og derefter viderestillingerne. Viderestillingerne følges manuelt og kun til REMAs egne værter. En kø eller et bot-tjek stopper loginet: det omgås aldrig.
- Kun sidens sessionscookies gemmes (`access_token`, `refresh_token`, `api_session` og load balancerens `AWSALB`-par) sammen med `access_exp`. Aldrig kodeordet (ADR 0003).
- Access-tokenet lever omkring en time. Det fornyes med cookies via sidens eget refresh-kald. Det kald gentages aldrig ved fejl: et genforsøg kan brænde et `refresh_token` af, der netop er roteret. Når REMA afviser det, logger mennesket ind igen. REMA svarer 500, ikke 401, når en session er slut, så en 500 alene siger ikke, hvad der skete: den første beder mennesket prøve igen, og den anden i træk for samme `refresh_token` tæller som en afvisning. REMA roterer `refresh_token` ved hver fornyelse, og flere shopping-mcp-processer (Claude Desktop, Claude Code, en testkørsel) deler den gemte session. Derfor indlæser en proces den gemte session før fornyelse, hvis en anden allerede har fornyet den, i stedet for at bruge et `refresh_token`, der ikke længere er gyldigt. To processer, der fornyer i samme sekund, kan stadig støde sammen; en lås på tværs af processer er ikke besværet værd for så sjældent et tilfælde.
- Loginet kører på sin egen HTTP-klient. Dets cookies følger aldrig med i en søgning eller et API-kald, som kun bruger Bearer-tokenet.
- Efter login vælger mennesket en eller flere butikker i rækkefølge i sin egen terminal. Kun butiks-id'erne gemmes lokalt sammen med sessionen; `SHOPPING_REMA1000_STORE_ID` tilsidesætter dem. Intet ændres hos REMA.
- Den første valgte butik med Køb & Hent giver `pickup_store` og afhentningstiderne. Butikslisten læses igen efter en time, så en butik, der får Køb & Hent, dukker op af sig selv. En butik uden Køb & Hent kan godt vælges: søgning og indkøbslisten virker stadig.

## Hvorfor

- Cookies er det, REMAs egen webshop gemmer. Alt andet ville kræve en klient, som REMA ikke forventer.
- Et lokalt butiksvalg lader menneskets REMA-konto være i fred og holder shopping-mcp væk fra REMAs kurv og dens valg af butik, tid og betaling.

Fakta fra Go-porten [McAndersDK/handle-mcp-go](https://github.com/McAndersDK/handle-mcp-go) (MIT), bekræftet live 2026-11-07.
