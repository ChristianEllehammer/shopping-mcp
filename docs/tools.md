# Værktøjer

| Værktøj | Skriver? | Butikker | Hvad |
|---|---|---|---|
| `search_products(query, stores?)` | nej | nemlig, BilkaToGo, REMA 1000 | Pris, pris pr. kg/l, tilbud og EAN når det kendes. nemlig og BilkaToGo kræver login; REMA 1000 gør ikke |
| `search_recipes(query, stores?)` | nej | nemlig, REMA 1000 | Butikkens egne opskrifter: navn og link. `get_recipe` giver tid, antal personer og varer. BilkaToGo har ingen opskriftsøgning: brug `list_recipes` med `category` |
| `list_recipes(stores?, tags?, category?, limit?, offset?, ingredients?, without?)` | nej | nemlig, BilkaToGo, REMA 1000 | Ugens fremhævede opskrifter (nemligs "Ugens udvalgte"), eller med `tags` alle opskrifter, der har hvert angivet tag, fx `["Familievenlig", "Budgetvenlig"]` eller `["Under 30 min", "Kylling"]`. Op til 100 pr. butik pr. kald; `offset` springer så mange over for at læse næste side: forøg det med `limit`, med samme `limit` hver gang, indtil en butik giver færre end `limit`. `ingredients` sat til true giver hver opskrift dens ingredienslinjer, som butikken har skrevet dem (`null` med `ingredients_reason`, når butikken ikke opgav dem), så kalderen kan vælge ud fra, hvad der er i retten: ét kald pr. opskrift hos nemlig og BilkaToGo, få ad gangen; ingen hos REMA 1000; højst 25 opskrifter pr. kald. `without` (`["oregano", "fisk"]`) fjerner intet: hver opskrift får `hits`, altså dens navn og de linjer, der indeholder et af ordene (også inde i længere ord: `løg` rammer også `hvidløg`); `hits` er `null`, når linjerne ikke blev læst, så intet blev tjekket. En ret med én uønsket linje kan ofte laves uden den (`add_recipe_to_cart` har `skip` og `swap`); mennesket bestemmer. Ingen butik har selv et sådant filter. Hver opskrift har butikkens egne `tags` (BilkaToGo har ingen), samt `time` og `persons`, når butikkens liste oplyser dem (REMA 1000; `get_recipe` har dem for alle butikker). nemlig: `category` er aftensmad (standard), frokost, madpakke, ..., eller en underkategori efter navn eller med overkategori (`julefrokost`, `juleopskrifter/julefrokost`). Et ukendt tag eller en ukendt kategori svarer med nemligs liste. `category` `madplan` er butikkens egne ugeplaner med ugen i `group`: nemligs "Ugens madplan", tidligere uger og "Mad til flere dage" (ingen tags sammen med den); BilkaToGos plan for denne uge og tidligere uger med 7 aftensmåltider i hver, hvor en ret i to planer nævnes i begge; REMA 1000 har ingen ugeplan og svarer med "Avisopskrifter". BilkaToGo har ingen tags: uden `category` vises ugens "Madplan" (7 aftensmåltider, mandag først), med `category` vises alle opskrifter i den del af bilkatogo.dk/inspiration/opskrifter (`aftensmad`, `aftensmad/pastaretter`, `boern-i-koekkenet` ...), blandet på tværs af underkategorier. En ukendt kategori svarer med BilkaToGos liste. REMA 1000: uden tags eller kategori vises "Avisopskrifter" (aftensmåltider lavet ud fra ugens tilbudsavis, nyeste først); `tags` er REMAs egne (Aftensmad, Mad for børn, Nem hverdagsmad, Kødfri ...), mest populære først, og `category` fungerer som et ekstra tag. Et ukendt tag svarer med REMAs liste. To eller flere tags giver alle opskrifter, der har dem alle |
| `get_recipe(store, recipe, persons?)` | nej | nemlig, BilkaToGo, REMA 1000 | Varerne bag butikkens "Se varer og læg i kurv": pr. ingrediens får du varen, antal pakker til `persons`, pris og alternativer. `have_at_home`-varer (salt, olie) udelades af `total`. Derudover rettens billede (`image`), `description`, `method` (afsnit med trin) og `tip`. Teksten i `ingredients` gælder for `ingredients_persons`, ikke `persons`. Fyld kurven med `add_recipe_to_cart` efter et ja. BilkaToGo: én pakke af hver vare under sidens "Det skal du bruge" (ingen mængder, ingen alternativer, ingen `have_at_home`); `persons` bruges ikke, opskriftens eget personantal returneres (`null` når angivet i styk, fx "16 stk."); `missing` viser varenumre, der ikke sælges på din adresse; priser kræver login. REMA 1000: intet login; den vare REMA vælger pr. ingrediens, antal pakker til opskriftens eget personantal (`persons` bruges ikke), ingen alternativer; `have_at_home` er det, REMA markerer som basisvare (salt, mel, løg); en ingrediens, som REMA ikke har en vare til, står kun i `ingredients` |
| `list_offers(stores?, limit?, category?)` | nej | nemlig, BilkaToGo, REMA 1000 | Ugens tilbud, også varer du ikke ville søge efter. Uden `category` får du et første overblik: nemligs Skarp pris, Priskup, Dagstilbud, Undgå madspild og gratis gaver; de første af BilkaToGos tilbud; REMA 1000s tilbudsavis (Avisvarer) uden login og med maks. pr. kunde i `offer_text`. Med `category` får du alle tilbud i kategorien, op til 100 pr. butik ([ADR 0013](adr/0013-offers-are-asked-per-category.md)): nemligs kategoriside (overskriften på en kampagneblok er `campaign`), BilkaToGos kategori (tilbudsavisens navn på tilbuddet står i `offer_text`), REMA 1000s afdelinger. Kategorier: frugt og grønt, kød og fisk, mejeri og æg, pålæg, brød og kager, kolonial, frost, drikkevarer, slik og snacks, husholdning, pleje, baby. Gratis gaver har pris 0, et maks. pr. ordre og deres eget varenummer. nemlig kræver ikke login (med login passer tilbuddene til din leveringstid); BilkaToGo kræver login, fordi butikken følger din adresse |
| `get_nutrition(store, product_ids)` | nej | nemlig, BilkaToGo, REMA 1000 | Næringsindhold pr. 100 g eller 100 ml fra butikkens varedeklaration: `energy_kj`, `energy_kcal`, `fat`, `saturated_fat`, `carbohydrate`, `sugar`, `protein`, `salt`, `fibre`. Værdierne er strenge, som de står på varedeklarationen (`"0.13"`, `"<0.5"`), og en manglende linje er `null` ([ADR 0010](adr/0010-nutrition-values-are-label-strings.md)). Ingen varedeklaration (ofte frisk kød, frugt og grønt): `nutrition: null` med en `reason`. Op til 50 varenumre fra `search_products`, `list_offers` eller `compare_basket`; dubletter fjernes, og rækkefølgen bevares. Én fejlende vare får sin fejl som `reason`, mens de øvrige stadig svarer. Intet login nødvendigt. REMA 1000 skriver "pr. 100 g/ml": `per` følger varens prisenhed (kg → `100 g`, l → `100 ml`), ellers `null` |
| `compare_basket(items, stores?)` | nej | nemlig, BilkaToGo, REMA 1000 | Priser en indkøbsliste i hver butik: op til 5 kandidater pr. vare med fakta og flag, gebyrer, minimumskøb, markering af usikre og manglende varer samt billigste butik. Varer med `uden`, `fri for` eller et ord, der ender på `fri` (`frit`/`frie`, fx `pomfrit`), markeres aldrig som sikre; kandidater filtreres og rangeres ikke efter disse ord. REMA 1000 er afhentning eller indkøb i butikken, og pakkegebyret kendes ikke: en note gør opmærksom på det |
| `get_cart(store?)` | nej | nemlig, BilkaToGo, REMA 1000 | Kurvens linjer, gebyrer, total, minimumskøb og `url` (kurvsiden med UTM-tags). Uden `store`: hver butiks kurv, inddelt efter butiksnavn. REMA 1000: indkøbslisten "shopping-mcp" i REMAs app ([ADR 0007](adr/0007-rema-cart-is-a-shopping-list.md)); linjer, der er afkrydset i appen, udelades, `pant` er et gebyr, og pakkegebyret kendes ikke |
| `set_cart_quantities(store, items)` | **ja** | nemlig, BilkaToGo, REMA 1000 | Absolutte antal (0 fjerner). Kun kurven. Returnerer den nye kurv med `url`. REMA 1000: kun indkøbslisten "shopping-mcp", som oprettes ved første skrivning og aldrig gøres til primær liste; linjer, der er afkrydset i appen, fjernes |
| `add_recipe_to_cart(store, recipe, persons?, skip?, swap?, include?)` | **ja** | nemlig, BilkaToGo, REMA 1000 | Lægger varerne fra en opskrift fra `get_recipe` i kurven oven i det, der allerede ligger der (to gange tilføjer to gange). Spørg først. `have_at_home`-varer kommer kun med ved `include`; `skip` og `swap` (til et alternativs varenummer) angives efter ingrediens eller varenummer. Svarer med før/tilføjet/efter pr. vare samt hvad der blev sprunget over (udsolgt, har hjemme, udeladt). REMA 1000: tilføjer til indkøbslisten "shopping-mcp" |
| `get_delivery_info(store)` | nej | nemlig, BilkaToGo, REMA 1000 | Valgt leveringstid, næste ledige dag, gebyrer, `delivery_mode` (`home`, `pickup` eller `null`) og `pickup_store`. BilkaToGo kan være afhentning, se [ADR 0006](adr/0006-pickup-is-a-delivery-mode.md). REMA 1000 er altid `pickup`; med login og en valgt butik vises `pickup_store` og næste ledige dag |
| `list_delivery_slots(stores?, days?)` | nej | nemlig, BilkaToGo, REMA 1000 | Ledige leveringstider med gebyret pr. tidsrum, de 3 billigste først. BilkaToGo-kurve til afhentning: afhentningstider med `kind: "Afhentning"`. REMA 1000: Køb & Hent-tider i den første butik, du valgte ved `shopping-mcp login rema1000`, som har Køb & Hent, med `kind: "Køb & Hent"` og `price: null` (REMA oplyser det ikke) |
| `get_orders(store)` / `get_order(store, id)` | nej | nemlig, BilkaToGo | Tidligere ordrer, til "hvad vi plejer at købe" |
| `list_providers()` | nej | nemlig, BilkaToGo, REMA 1000 | Hver kilde og hvad den kan: `supported`, `unsupported`, `unavailable` eller `needs_authorization` pr. evne ([ADR 0020](adr/0020-provider-capability-contract.md)). Ændringer af kurven vises som `unavailable`, indtil `SHOPPING_ALLOW_CART_WRITES=1` er sat |
| `search_offers(query, providers?, limit?)` | nej | nemlig, BilkaToGo, REMA 1000 | Søgning med ét samlet svarformat: `status`, `empty`, tilbud med pris inkl. moms, `provenance` og `observed_at`. Ukendt fragt, lagerstatus eller levering vises som `{"unknown": true}`, aldrig 0 |
| `compare_offers_basket(items, providers?, allow_substitutes?)` | nej | nemlig, BilkaToGo, REMA 1000 | Sammenligner en indkøbsliste uden at gætte: `complete`, ukendte omkostninger og `ranked` kun for komplette kurve med en kendt total |

Beløb er strenge i kroner med to decimaler (`"12.95"`, `"39.00"`) i alle butikker. Datoer er i ISO-format. En oplysning, som butikken ikke giver, er `null` og udelades aldrig.

Alle varer fra `search_products` og `list_offers` har de samme felter. Tre af dem er ofte `null`:

| Felt | nemlig | BilkaToGo | REMA 1000 |
|---|---|---|---|
| `before_price` (prisen uden tilbud) | når nemlig viser en overstreget pris; en "Skarp pris" uden har `null` | når tilbuddet har en normalpris | prisen efter tilbudsugen |
| `offer_until` (tilbuddets sidste dag, ISO-dato) | fra `search_products`; nemligs tilbudslister (`list_offers`) oplyser den ikke, så `null` | altid `null`: BilkaToGo oplyser den ikke | altid, ud fra prisperioden |
| `price_over_limit` (pris pr. pakke over `max_per_order`) | `null` | `null` | når REMA angiver en pris over tilbudsgrænsen |

Kandidater i `compare_basket` medtager kun de oplysninger, der er kendte, for at holde svaret kort.

Hvad den **aldrig** kan gøre: bestille, betale, læse betalingskort, vælge leveringstid eller ændre adressen. Den kode findes ikke, og en test fejler, hvis den dukker op. Se [ADR 0001](adr/0001-the-human-always-pays.md).


Felter i hver kandidat fra `compare_basket`: [skills.md](skills.md).


### compare_basket og kildekontrakten

Fra issue #2 bruger `compare_basket(items, stores?)` kildekontrakten i ADR 0020.
Navn, argumenter og standardvalget af dagligvarebutikker er bevaret. `stores` kan også vælge
registrerede demo-kilder, når de er aktiveret.

Bevidste forskelle fra den tidligere sammenligning:

- `cheapest`, `ranked` og `comparable_totals` omfatter kun hele, komplette kurve med kendt
  total og lagerstatus. Der sammenlignes ikke længere på den fælles delmængde af varer.
  En enkelt komplet kurv kan derfor være den eneste rangerede kurv.
- Manglende varer, udsolgte varer og søgegæt uden navnematch gør kurven ufuldstændig.
  Kandidater fra søgegæt vises stadig til vurdering, men tæller ikke med i totalen.
  `products_total` og `total` er da `{"unknown": true, "reason": ...}`. `minimum_met`
  er `null`, når varetotalen er ukendt. `missing` og `unmatched` forklarer manglende match.
- Ordmatch vises som `status: "substitute"`, aldrig som eksakte match. `sure` er fortsat
  dagligvarereglens vurdering af navn og størrelse, ikke bevis for samme vareidentitet.
  Streng identifikation med GTIN eller MPN plus mærke findes i `compare_offers_basket`.
- Pris, fragt eller lager, som en kilde ikke oplyser, forbliver ukendt. En kurv med ukendt
  lagerstatus kan være `complete: true`, men rangeres ikke. Kilder med fejl eller manglende
  adgang vises med kontraktens status og årsag. REMA 1000s offentlige afhentningsnoter og
  vilkår kræver fortsat ikke login; evnegruppen er rettet til at afspejle det. Tider, som
  kræver login, og ukendte gebyrer forbliver ukendte.

Dagligvarernes pakkeantal, enhedsprisvalg, flerkøb, tilbudsgrænser og pris efter tilbuddets
udløb på leveringsdagen er bevaret. Leveringsgebyr, øvrige gebyrer, minimumskøb og noter om
hjemlevering eller afhentning følger med gennem kontrakten. Ukendt leveringsgebyr bliver
ikke til gratis levering. Forslag fra ordregler regnes fortsat som mulige erstatninger, der
skal vurderes af brugeren. Ingen skrivning til kurv, bestilling eller betaling er tilføjet.
