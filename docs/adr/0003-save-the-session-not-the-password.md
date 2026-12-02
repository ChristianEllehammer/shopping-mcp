# 0003: Gem sessionen, ikke kodeordet

`shopping-mcp login <store>` bruger kodeordet til ét login og glemmer det derefter. Den gemmer kun det, butikken sender tilbage efter et login:

- nemlig.com: `.ASPXAUTH`-cookien (lever i 1 år).
- BilkaToGo: Gigyas `login_token`, som henter en frisk 24-timers JWT ved hver opstart.

Posten i nøgleringen (og `--from-env`-filen) er `{"email", "session"}`. Når sessionen udløber, siger værktøjet `"Login til <store> er udløbet. Kør i en terminal: shopping-mcp login <store>"`.

## Hvorfor

På macOS kan enhver proces, der kører som brugeren, læse en post i nøgleringen oprettet med `security`-CLI'et uden at spørge (rapporteret i #81). Et stjålet kodeord bliver ofte genbrugt andre steder og kan ikke tilbagekaldes. En stjålet session virker kun i én butik og dør, når du logger ud dér eller skifter kodeord. Det forhindrer også, at kodeordet sendes over netværket ved hver opstart af serveren.

## Konsekvenser

- Der skal logges ind igen, hver gang en session udløber: omkring én gang om året hos nemlig. Levetiden for Bilkas `login_token` bestemmes af butikken; vi tjekker den live.
- En død nemlig-cookie giver en anonym kurv, ikke en 401. Med en gemt session tjekker butikken, at hver kurv den læser har en e-mail — også før den ændrer antal — så den aldrig handler anonymt ved en fejl.
- En ratebegrænsning eller serverfejl hos Gigya giver "prøv igen senere", ikke en udløbet session.
- Gamle poster med et kodeord virker stadig. Efter næste login med dem erstatter butikken kodeordet med sessionen (`stores.save_session`).
- Miljøvariablerne `SHOPPING_<STORE>_EMAIL`/`_PASSWORD` indeholder stadig et kodeord. Det er brugerens eget valg; intet gemmes fra dem undtagen med `--from-env`, som gemmer sessionen.
