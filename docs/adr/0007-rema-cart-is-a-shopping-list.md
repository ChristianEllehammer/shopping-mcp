# 0007: REMA 1000s kurv er en indkøbsliste

REMA 1000 er den tredje butik. Dens webshop tilbyder kun afhentning (Køb & Hent) i visse butikker. shopping-mcp rører aldrig REMAs egen kurv: den er knyttet til en afhentningsbutik, en afhentningstid, en kupon og betalingsjobs, og alt det hører til mennesket (ADR 0001, ADR 0006). Kurven i shopping-mcp er en indkøbsliste i REMAs app — de samme lister, som mennesket allerede bruger.

Dette udvider ADR 0001: for REMA 1000 er indkøbslisten kurven, og de skrivehandlinger på listen, der er beskrevet nedenfor, er de eneste tilladte skrivninger. Listen ligger tæt på en ordre, fordi REMAs handelsbetingelser siger, at en Køb & Hent-ordre starter fra den. Derfor gælder de samme grænser som for en kurv: mennesket åbner listen, gør den til en ordre, vælger tid og betaler. shopping-mcp gør aldrig noget af det.

## Én indkøbsliste ved navn "shopping-mcp"

- `get_cart` og `set_cart_quantities` bruger den ene indkøbsliste, der hedder præcis `shopping-mcp`. Den oprettes ved første skrivning og gøres aldrig til primær liste.
- En linje, som mennesket krydser af i appen (`bought: true`), er købt: `get_cart` udelader den, og næste skrivning fjerner den. Listen tømmer sig selv, mens mennesket handler.
- Antal er absolutte, og hver skrivning læses tilbage igen, ligesom i de andre butikker.
- Hvis en Køb & Hent-ordre ikke krydser linjerne af, spørger modellen `"Er listen handlet?"` og tømmer listen efter et ja.

## Sikre skrivninger

At oprette listen og tilføje en linje er POST-kald, ikke absolutte opdateringer. De gentages aldrig blindt: efter en timeout, en netværksfejl, en 429 eller en 5xx læser adapteren listen igen — op til 3 gange med 1 sekunds mellemrum — og sender kun POST igen, hvis listen eller linjen stadig mangler. Ændringer og fjernelser sætter absolutte værdier og beholder de normale genforsøg.

En læsning, der halter bagefter, kan stadig slippe en ekstra liste eller linje igennem. Adapteren retter det selv, så mennesket aldrig skal rydde op:

- To eller flere lister med navnet `shopping-mcp`: den med det laveste id er listen. Id'er sammenlignes som tal. De andre lades være og slettes aldrig, og `get_cart` advarer med antallet af dem, aldrig med deres navne.
- En vare på to linjer i listen: antallet er summen. Næste skrivning sætter den første linje og fjerner de andre.

## Afhentningsbutikken

`shopping-mcp login rema1000` spørger efter en eller flere butikker i rækkefølge i menneskets egen terminal. Valget gemmes lokalt sammen med sessionen. Intet ændres hos REMA. En butik uden Køb & Hent kan også vælges: listen bruges også til at handle selv i butikken, og afhentningstider dukker op, når butikken får Køb & Hent. Den første valgte butik med Køb & Hent giver `pickup_store` og afhentningstiderne.

## Gebyrer

Køb & Hent har et pakkegebyr og et emballagegebyr, der afhænger af ordrens størrelse (handelsbetingelser, afsnit 7.1). De kald, vi kender, oplyser dem ikke, så `fees` er `null` med en forklaring, og `compare_basket` siger, at gebyret mangler. Turen til butikken prissættes ikke (ADR 0006).

## Aldrig

Adapteren kalder aldrig REMAs kurv- eller betalings-endpoints, vælger aldrig butik, tid eller kupon, rører aldrig en anden liste, sletter aldrig en liste, gør aldrig en liste primær, deler aldrig en liste og læser aldrig en liste med `with=users` (navne og e-mails). `tests/test_safety.py` søger med grep efter `v3/cart`, `v3/jobs`, `vendor-baskets`, `checkoutCallback`, `/payment`, en `DELETE` og `primary` sat til true.

## Optælling

En fyldt indkøbsliste er ikke en fyldt kurv. Den tælles som sin egen hændelse, `list_filled` (butik, total afrundet til 50 kr., antal varer), med samme regel som `cart_filled` i ADR 0005: én gang pr. liste efter 30 minutter uden ændringer. De holdes adskilt, så tallene for butikkerne aldrig blander kurve og lister.

## Hvorfor

- En indkøbsliste er det eneste sted, REMA lader et program skrive, som mennesket kan se og styre, og som ikke kan bestille, vælge tid eller trække penge.
- Ét fast navn holder shopping-mcp væk fra menneskets egne lister og giver én liste i stedet for en ny hver dag.
- REMAs egen webshop laver de samme listekald, så det er dem, REMA forventer at se.

Fakta og design fra Go-porten [McAndersDK/handle-mcp-go](https://github.com/McAndersDK/handle-mcp-go) (MIT): dens ADR 0008 og research, bekræftet live 2026-11-07. Den bruger én liste pr. dag; vi bruger én fast liste.

## Bekræftet live

Skrivninger til indkøbslisten kørte live den 9. november 2026 (`tests/test_live_rema_list.py`): listen "shopping-mcp" blev oprettet, ikke som primær, én vare blev lagt på og fjernet igen, og menneskets egen primære liste blev ikke rørt.

## Ikke bekræftet live

REMAs egne vilkår siger, at en Køb & Hent-ordre starter fra indkøbslisten ([handelsbetingelser](https://rema1000.dk/information/handelsbetingelser-scan-selv), afsnit 3). Om ordren krydser linjerne af, vides ikke.
