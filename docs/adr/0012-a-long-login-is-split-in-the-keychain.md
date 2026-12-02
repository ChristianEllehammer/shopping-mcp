# 0012: Et langt login deles op i nøgleringen

Et gemt login på over 1000 tegn deles op over flere poster i nøgleringen. Posten `<store>` indeholder da `{"parts": n, "id": x}`, og delene ligger i posterne `<store>.<x>.1` til `<store>.<x>.n`. Et kortere login er én post som før. Koden ligger i `stores/_keychain.py`.

## Hvorfor

Windows Credential Manager kan rumme 2560 bytes pr. post, og `keyring` skriver UTF-16: omkring 1280 tegn. En REMA 1000-session (to tokens og tre cookies) fylder omkring 2500 tegn, når den gemmes, så `shopping-mcp login rema1000` kunne ikke gemmes på Windows (#151). Windows-backend'en rejser også sin egen fejltype i stedet for en `KeyringError`, så brugeren så en traceback.

De andre muligheder var værre:

- Falde tilbage til login-filen uden at spørge: sessionen ville ligge i klar tekst på disken, når brugeren havde bedt om nøgleringen.
- Gemme mindre af sessionen: størrelsen på et token bestemmes af butikken, og det kan vokse igen.

## Konsekvenser

- Opdelingen er ens på alle styresystemer, så testene på alle styresystemer dækker den. Nøgleringen i testene har Windows-grænsen, og en test på Windows i CI skriver et langt login i den rigtige Credential Manager.
- Delene skrives først, og posten, der peger på dem, skrives til sidst med et nyt id ved hver gemning. En læser får enten det gamle login eller det nye, aldrig en blanding. De gamle dele fjernes efter gemningen, og `logout` fjerner dem alle.
- To processer, der gemmer i samme øjeblik, kan efterlade taberens dele. De er krypterede, og intet peger på dem.
- En gemning, der fejler, fanges uanset fejltype. `login` siger det på dansk og nævner `--from-env`; serveren logger en advarsel og fortsætter.
- En ældre version af shopping-mcp kan ikke læse et opdelt login. Den beder om et nyt login.
- På Linux kan Secret Service vente uendeligt på en oplåsningsprompt, ingen ser (fx en Raspberry Pi uden skærm, #195). Dér får et kald til nøgleringen 30 sekunder. Derefter fejler det som en manglende nøglering: `login` nævner `--from-env`, og serveren går videre til login-filen. Processen spørger ikke nøgleringen igen. macOS og Windows viser deres egen prompt, som aldrig afbrydes.
- Et kald, der fik timeout, kører videre i sin tråd. Hvis nøgleringen svarer senere, kan et login blive gemt, efter at `login` sagde, at det ikke blev det. Det er krypteret, og næste `login` eller `logout` erstatter det.
