# 0002: Penge har to decimaler

Hver `Decimal` i et værktøjssvar er en streng i kroner med præcis to decimaler: `"39.00"`, `"0.00"`, `"12.95"`. `privacy.jsonable()` formaterer den, så ingen butiksfil selv skal gøre det.

## Hvorfor

Butikkerne sender forskellige decimalformater: nemlig `"0.0"` og `"32.0"`, BilkaToGo `"0"` og `"39.00"`. En agent, der sammenlignede de to, så to formater for det samme. Decimal-strenge forbliver nøjagtige; det gør en float ikke.

## Konsekvenser

- En værdi med mere end to decimaler (fx en enhedspris som `0.125`) afrundes opad ved halve (`half up`) til `"0.13"`. Øre er den mindste enhed, en butik opkræver, så der mistes intet, som et menneske kunne betale.
- En værdi, som `Decimal` ikke kan afrunde (`NaN`, urimeligt stor), vises som den er og udelades aldrig.
- Penge forbliver en streng. At ændre det til et tal ville kræve en ny hovedversion.
