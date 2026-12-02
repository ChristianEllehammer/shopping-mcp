# Lav din egen skill ovenpå

Serveren finder og regner. Din skill eller agent vælger. Smag, favoritter, budget og øko-regler hører til i din skill, aldrig i denne server.

`compare_basket` giver hver linje på indkøbslisten op til 5 `candidates`. Den første har `suggested: true`: serverens gæt ud fra ordregler, intet mere. Når søgningen har fundet en økologisk vare, er én af kandidaterne økologisk.

| Felt | Betydning |
|---|---|
| `id` | Varenummer. Brug det i `set_cart_quantities` |
| `name`, `brand`, `size`, `category` | Som butikken viser dem, fx kategorien `Kolonial > Konserves` |
| `quantity` | Antal pakker, der skal til for mængden på listen |
| `line_total` | Pris for den mængde, inkl. tilbud. Sammenlign på dette felt |
| `price`, `unit_price`, `unit` | Pris pr. pakke samt pr. kg, l eller stk. |
| `offer_text` | Butikkens tilbud, fx `2 for 30` |
| `name_match` | `full`, `partial` eller `none` (et gæt: intet ord på listen matchede) |
| `size_fits` | `false`: pakkerne giver for meget eller for lidt. Udelades, når størrelser ikke kan sammenlignes |
| `prepared` | Pålæg, røget, paneret |
| `processed` | `frost` eller `konserves` |
| `blend` | En blanding, fx hakket kød med grøntsager |
| `oeko` | Økologisk |
| `note` | Hvorfor linjen er usikker, på dansk |

Flag, der er falske, og oplysninger, der er ukendte, udelades for at holde svaret kort. `sure: false` på en linje betyder: kig efter, eller spørg brugeren. Når ingen kandidat passer, så kald `search_products` med andre søgeord.
