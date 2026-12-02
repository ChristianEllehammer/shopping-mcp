# 0013: Tilbud hentes pr. kategori

Dato: 2026-11-14

## Kontekst

`list_offers` viste kun en lille del af hver butiks tilbud, uden at gøre opmærksom på det (set live 2026-11-14):

- nemlig: kun de fem lister på `/tilbud` (Skarp pris, Priskup, Dagstilbud, Undgå madspild,
  gaver). Siden har også en blok pr. kategori, og 1.273 varer i de blokke var ikke på
  nogen af de fem lister. En kampagne som fx frugt til én fast pris var aldrig med i svaret.
- BilkaToGo: de første 25 ud af ca. 14.600 tilbud i indeksets egen rækkefølge. Mere end halvdelen af
  tilbuddene er tøj, legetøj og andre non-food-varer.
- REMA 1000: 191 af tilbudsavisens 416 varer blev udeladt, fordi de er annonceret til en
  fast pris og ikke er en kampagne.

Ét svar med alle tilbud er over 1.000 varer pr. butik: for langsomt og for meget for en
model at læse ordentligt.

## Beslutning

`list_offers` tager en valgfri `category`, ét af tolv navne i `stores.OFFER_CATEGORIES`.

- Uden den giver svaret det første overblik som før, plus nemligs gratis gaver uanset hvor de står.
- Med den giver hver butik alle tilbud i kategorien, op til 100 pr. butik.
- Hver butik oversætter et navn til en eller flere af sine egne kategorier: nemligs undersider af `/tilbud`,
  BilkaToGos `consumerFacingHierarchy.lvl0` og REMA 1000s afdelinger. Butikkernes kategorier
  stemmer ikke helt overens: BilkaToGo har pålæg under "Mejeri & køl", så "pålæg" og "mejeri og æg" giver
  den samme liste dér.
- Et ukendt navn giver en fejl, der lister de kendte navne. Et gæt ville i stilhed udelade tilbud.
- En vare til normalpris i en kategoriliste er ikke et tilbud og udelades.
- En avisvare til fast pris er et tilbud uden førpris, men kun i `list_offers`.
  Kampagner kommer først, så en fast pris aldrig skubber en prisnedsættelse ud af svaret.

## Konsekvenser

- Et kategorikald er én lille forespørgsel pr. butik (nemlig ca. 0,3 s mod 1,3 s for
  hele siden), så det koster mindre at bede om fem kategorier end ét svar med alt.
- Kalderen skal spørge pr. kategori. Værktøjsbeskrivelsen siger det. En kalder, der ikke gør det,
  ser det samme som før.
- nemligs fisketilbud har ingen underside, så "kød og fisk" er kun kød dér.
- nemligs kategorisider oplyser ingen slutdato: `offer_until` er `null` på de varer.
- nemlig har intet navn for en kampagne, der ikke har sin egen blok: sådan en vare vises som "Tilbud"
  med førprisen.
- En ny kategori i en butik kræver en linje i den butiks opslagstabel.
