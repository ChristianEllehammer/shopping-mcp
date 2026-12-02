# 0006: Afhentning er en leveringsform

En BilkaToGo-kurv kan være sat til afhentning i en Bilka-butik. shopping-mcp læser afhentningskurve og deres afhentningstider. Den vælger aldrig en butik, en tid eller en leveringsform.

## Leveringsformer

`delivery_mode` er `"home"`, `"pickup"` eller `null` i `get_cart`, i begge dele af `get_delivery_info` og på hver butik i `compare_basket`. `pickup_store` er butikkens navn ved afhentning, ellers `null`. nemlig er altid `"home"`.

BilkaToGo afgør det ud fra kurvens `deliveryAddress` ét sted (`_mode()` i `stores/bilkatogo/__init__.py`). Den fejler sikkert (fail closed):

- **home:** `dawa_uid` eller `recipient_name` er sat.
- **pickup:** ingen markør for hjemlevering, et `sid`, og `name` starter med `Bilka`.
- **ukendt (`null`):** alt andet. Svaret siger `BilkaToGo viser ikke, om kurven er sat til hjemlevering eller afhentning. Vælg det på bilkatogo.dk.`, og `list_delivery_slots` afviser kaldet.

På en hjemleveringskurv er `name` kundens navn. Derfor læses `name` kun, når intet tyder på hjemlevering, og kun et navn, der starter med `Bilka`, bliver til `pickup_store`.

## Svar

- En afhentningskurv har ingen advarsel. `home_delivery` forbliver `false`.
- Afhentningsgebyret er kurvens `delivery_price`. `0` er et kendt gebyr (`"0.00"`), ikke et manglende.
- `list_delivery_slots` viser afhentningstider med `kind: "Afhentning"`.
- `compare_basket` tilføjer `Afhentning i <butik>: du henter selv varerne.` Turen til butikken prissættes ikke.

## Regel 1 gælder stadig

At vælge afhentningsbutik, afhentningstid eller leveringsform tæller som at ændre adressen (ADR 0001). Ingen kode gør det. Mennesket vælger på bilkatogo.dk.

## Hvorfor

Mange familier henter selv varerne i Bilka. Tidligere fik en afhentningskurv kun beskeden "Vælg hjemlevering", hvilket er et forkert råd til dem. Idé og fakta fra Go-porten [McAndersDK/handle-mcp-go](https://github.com/McAndersDK/handle-mcp-go) (MIT).

## Ikke bekræftet live

Formatet på afhentningskurven er fra en rigtig optagelse (`cart_logged_in.json`). Listen over afhentningstider antages at have samme format som for hjemlevering: den ene live-optagelse, vi kender til, havde ingen afhentningsintervaller.
