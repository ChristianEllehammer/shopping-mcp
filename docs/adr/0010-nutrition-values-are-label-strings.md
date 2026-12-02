# 0010: Næringsværdier er varedeklarationens tal som strenge, ikke penge

`get_nutrition` returnerer det, der står i butikkens tabel "Næringsindhold" pr. 100 g eller 100 ml. Butikkerne skriver `"0,13 g"`, `"1.017 kJ"`, `"329 kJ / 78 Kcal"` og `"<0,5 g"`.

## Beslutning

- Hver værdi er en streng med punktum som decimalseparator og lige så mange decimaler som på varedeklarationen: `"0.13"`, `"1017"`, `"4.0"`. Det er ikke en `Decimal`, så `privacy.jsonable()` afrunder den ikke til to decimaler som penge (ADR 0002). Salt `"0.125"` forbliver `"0.125"`.
- "Mindre end" bliver stående i værdien: `"<0.5"`. At fjerne `<` ville få et gæt til at ligne fakta.
- `per` er `"100 g"` eller `"100 ml"` fra varedeklarationens overskrift, eller `null`, når butikken ikke oplyser det. Værdier omregnes aldrig mellem de to. REMA 1000s tabel siger `"Pr. 100 g/ml"`: dér følger `per` varens prisenhed (kg → `"100 g"`, ltr → `"100 ml"`) og er `null` for en vare solgt pr. stk.
- En linje, som varedeklarationen udelader, er `null`. En vare uden varedeklaration (ofte frisk kød, frugt og grønt) har `nutrition: null` og en dansk `reason`.
- Næringsindhold er sit eget værktøj, ikke et felt i `search_products` eller `compare_basket`: nemlig kræver ét kald pr. vare, og svarene holdes små.

## Konsekvenser

- En model, der vil have et tal, parser strengen. En værdi med `<` er en øvre grænse.
- `"2.100 g"` med punktum som decimaltegn ville blive læst som 2100. Ingen butik skriver sådan i dag: BilkaToGo og nemligs `productbff` bruger komma som decimaltegn.
