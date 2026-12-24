# 0021: Kombipakker og leveret pris

[ADR 0020](0020-provider-capability-contract.md) siger, hvad en kilde kan, og at ukendt er en værdi. Det rækker ikke til to ting, som en priskilde som Klarnas Agentic Product Protocol gør vigtige: en kombipakke (fx tastatur, mus og håndledsstøtte i én æske) er ikke den samme vare som delene hver for sig, og en pris uden fragt er ikke det, man betaler. Denne ADR ændrer ikke 0020; den bygger ovenpå.

## Beslutning

**a) Kombipakker.** En `Identity` kan have `components`: en liste af `Component` med `gtin`, `mpn` eller `name` og et antal. En vare med komponenter er en kombipakke.

- En kombipakke er aldrig et eksakt match for en enkelt komponent, og en enkelt vare er aldrig et eksakt match for en kombipakke. Det gælder også ved ordmatch: kombipakken er `none`, ikke en mulig erstatning. Undtagelsen er et ønske, der angiver kombipakkens eget gyldige GTIN.
- To kombipakker er kun eksakt ens, når deres komponenter er identiske (samme gyldige GTIN eller MPN og antal; et ugyldigt GTIN uden MPN tæller som uverificeret) og de øvrige match-regler fra 0020 også holder. En anden sammensætning er `none`.
- En komponent, der kun er kendt på navn, er "uverificeret indhold". Et match på en sådan kombipakke kan højst være en mulig erstatning, og det står i årsagerne. Navn bevises aldrig lig med indhold.
- En kilde behøver ikke oplyse komponenter. Klarnas protokol gør det ikke. Den, der kender indholdet, kan udfylde det (`with_components`); kontrakten gætter det aldrig.

**b) Leveret pris.** Leveret pris = pris + fragt. Er enten pris eller fragt ukendt, er den leverede pris `Unknown`. Fri fragt er kun 0, når kilden har oplyst 0.

**c) Kurv af alternativer.** Et alternativ er en mængde linjer, hver med et behov og et tilbud (fx tre enkeltvarer, eller én kombipakke). Alternativerne sammenlignes uden at gætte:

- Et alternativ rangeres kun, når hvert behov har et tilbud, hver pris og hver fragt er kendt, og hvert tilbud er kendt på lager. Alt andet vises med årsager og kaldes aldrig billigst.
- Fragt regnes én gang pr. forhandler kun hvis kilden angiver, at den gælder pr. ordre (`ShippingScope.PER_ORDER`). Ellers regnes den pr. tilbud (pr. linje, ikke pr. stk.: to stk. af samme tilbud giver én fragt), og alternativet får en markering om, at totalen kan være for høj.
- Ligger totalerne inden for en indstillelig tolerance (standard 0 kr.) af den billigste, vinder den med færrest forhandlere; derefter den billigste. Resten rangeres efter total.
- Alle tilbud skal have samme valuta. Blandede eller ukendte valutaer lægges aldrig sammen: alternativet rangeres ikke, og to valutaer sammenlignes aldrig.
- Udsolgt er ikke et tilbud: linjen mangler. Ukendt lager er ikke "på lager".

Kurven pr. kilde (`contract/basket.py`, værktøjet `compare_offers_basket`) følger de samme fragtregler, når kilden ingen leveringsvilkår har. Så vælges hver vare efter leveret pris for linjen. Siger kilden, at fragten gælder pr. ordre, prøves det også, om det kan betale sig at samle varer hos én forhandler. Det er en grådig gennemgang, ikke et bevist minimum.

- Et tilbud, der er kendt på lager, vælges før et billigere med ukendt lager, for det sidste kan ikke rangeres. Linjen siger det, når et udeladt tilbud kan være billigere.
- Priser sammenlignes kun inden for én valuta. En kurv bruger den valuta, der dækker flest varer. Dækker flere lige mange, bruges den med flest tilbud, der kan rangeres. Mangler valutaen, er der ingen total, og er kurvene i forskellige valutaer, rangeres ingen af dem.

**d) Ikke i kildelaget.** Prishistorik og prisovervågning hører til det program, der bruger kilderne. Kildelaget har ingen lagring og ingen planlægning: det svarer på, hvad der gælder nu, med `observed_at`. Det gælder også for Klarna-kilden.

## Konsekvenser

- Eksisterende tilbud har ingen komponenter og er upåvirkede. Matchning er uændret for dem. Kurve med leveringsvilkår (dagligvarebutikkerne) regnes som før, bortset fra at reglerne om kendt lager og én valuta også gælder dem.
- `Offer` får `merchant` og `shipping_scope`. `shipping_scope` er `unstated` som standard, så fragt aldrig deles ved et gæt.
- Kombipakker kan sammenlignes med enkeltvarer i biblioteket (`contract/alternatives.py`). Der er endnu intet nyt MCP-værktøj; den, der bruger biblioteket, finder tilbuddene.
