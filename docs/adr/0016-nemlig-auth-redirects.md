# 0016: Viderestillinger ved login hos nemlig er slået fra

Login og API-kald til nemlig bruger en HTTP-klient, der ikke følger viderestillinger (redirects).

## Beslutning

- `NemligStore._send()` afviser 3xx-svar i stedet for at sende forespørgslen videre.
- Queue-it-viderestillinger beholder deres eksisterende danske køfejl. De følges og omgås ikke.
- JSON-feltet `RedirectUrl` i loginsvaret behandles ikke som en instruktion om at sende loginforespørgslen et andet sted hen.
- Hvis nemlig senere viser, at en betroet viderestilling er nødvendig, skal den implementeres eksplicit og manuelt med en snæver tilladelsesliste (allowlist) over værter.

## Hvorfor

Httpx kan gentage en 307- eller 308-forespørgsel til en anden vært med den oprindelige metode og body. Login-body'en til nemlig indeholder e-mail og kodeord. Automatiske viderestillinger kunne derfor sende loginoplysninger videre til en uventet oprindelse.

Det live-login, der blev testet 2026-11-18, returnerede et normalt 200-svar og brugte kun `RedirectUrl` som JSON-data. Den skrivebeskyttede live-testsuite for nemlig bestod stadig med viderestillinger slået fra.

## Konsekvenser

- Gamle eller ændrede nemlig-endpoints, der returnerer en uforklarlig viderestilling, fejler sikkert.
- En reel og nødvendig viderestilling hos nemlig kræver eksplicit implementering og test; den må ikke bero på automatisk videresendelse på tværs af værter.
