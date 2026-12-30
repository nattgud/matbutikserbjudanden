# Matbutikserbjudanden för Home Assistant

Visar var varorna på din inköpslista är billigast. Hämtar matbutikernas erbjudanden varje
vecka och jämför dem med ordinarie priser. Inköpslistan är en att-göra-lista som du väljer. Kräver Home Assistant 2025.8 eller senare.

## Installera

Med [HACS](https://hacs.xyz):

[![Öppna i HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=nattgud&repository=matbutikserbjudanden&category=integration)

1. Klicka på knappen ovan. Eller öppna HACS, välj **Anpassade arkiv** i menyn och lägg till
   `https://github.com/nattgud/matbutikserbjudanden` som typen **Integration**.
2. Ladda ner **Matbutikserbjudanden** och starta om Home Assistant.
3. Gå till **Inställningar → Enheter och tjänster → Lägg till integration** och sök efter
   **Matbutikserbjudanden**.
4. Välj inköpslista och butiker. Första hämtningen startar direkt och tar ungefär en minut.

Utan HACS: kopiera `custom_components/matbutikserbjudanden` till `/config/custom_components/` och
fortsätt från omstarten i steg 2.

Byt lista eller butiker senare med kugghjulet på integrationens sida.

## Coop

Coops sida kräver en riktig webbläsare, och Playwright går inte att installera i Home Assistant.
Integrationen fjärrstyr därför en separat Chromium. Hoppa över detta om du inte vill ha Coop.

**Home Assistant OS:**

[![Lägg till tilläggsarkivet](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fnattgud%2Fmatbutikserbjudanden)

1. Klicka på knappen ovan, eller lägg till `https://github.com/nattgud/matbutikserbjudanden` under **Arkiv** i butiken för tillägg
   (kallas appar i nyare versioner).
2. Installera och starta **Chromium för matbutikserbjudanden**. Det byggs på din maskin, så
   installationen tar några minuter.
3. Markera Coop i integrationens inställningar och fyll i webbläsarens adress:
   `http://e3a93b77-erbjudanden-chromium:9222`. Svarar den inte, jämför med värdnamnet som visas på
   tilläggets informationssida.

**Home Assistant Container:** bygg och kör `chromium-app` på samma Docker-nätverk som
Home Assistant och ange `http://<containernamn>:9222`. Publicera inte porten: den som når den
kan styra webbläsaren.

## Använda

- **Erbjudanden** i sidomenyn: fliken *Inköpslistan* visar billigaste butiken per rad och ungefär
  vad hela listan kostar i varje butik, fliken *Sök* söker bland alla erbjudanden. Tryck på en rad för att se
  andra butiker, erbjudanden och varor. Symbolen högst upp visar om allt är hämtat. Tryck på den för att se
  läget i varje butik eller hämta nytt. Listan uppdateras när du ändrar i inköpslistan. Avbockade rader räknas inte.
- **Sensorer:** antal rader med erbjudande (attributet `rader` innehåller bästa träffen per rad),
  antal aktuella erbjudanden (attributet `butiker` visar status per butik), senaste hämtning och
  billigaste butiken för listan (attributet `rader` innehåller billigaste varan per rad).
- **Knapp:** hämtar direkt.
- **Åtgärd** `matbutikserbjudanden.sok`: söker från skript och automationer.

```yaml
action: matbutikserbjudanden.sok
data:
  text: kaffe
  max_pris: 60
response_variable: svar
```

## Billigaste butiken direkt i listan

Under varje vara i Home Assistants vanliga listvy står till exempel:

> 🏷️ Billigast: ICA Maxi Kristianstad, 50 kr/kg (2 för 50 kr, till 3 jan)

- Vill du hellre köpa en annan vara trycker du på raden i panelen och sedan på ringen framför varan. Då står den i listan i stället,
  med dagens pris, tills du tar bort valet eller varan lämnar listan. *Hela listan* och sensorn räknar
  fortfarande med det billigaste.
- Stäng av det med *Visa billigaste butiken i listan* i integrationens inställningar.
- Kräver en lista med beskrivningar, till exempel en lokal att-göra-lista, Google Tasks, Todoist eller
  Bring. Home Assistants inbyggda *Shopping list* har inga.
- Beskrivningar du själv har skrivit ändras aldrig. Lägger du till egen text efter vår blir den din.
- Texten tas bort när varan bockas av, när du stänger av valet och när integrationen tas bort.
- Synkas listan syns texten för alla som delar den.

## Notis i mobilen

Välj en eller flera mobiler under *Skicka notis till* i integrationens inställningar. De behöver ha Home
Assistant-appen. Då kommer till exempel:

> **Nya erbjudanden och priser**
> 612 nya erbjudanden från 11 butiker. 4 varor på inköpslistan har erbjudanden. Billigast för hela
> listan: Willys Långebro.

- Det blir en enda notis, när erbjudandena och listans priser är hämtade. ICA:s priser kan ta några timmar.
  Efter fyra timmar skickas notisen ändå och säger vad som saknas.
- Den skickas bara när det finns nya erbjudanden, oftast på måndagen, och inte när du lägger till en vara.
- Ett tryck på notisen öppnar panelen.

## Prisjämförelsen

| Butik | Erbjudanden | Ordinarie priser |
| --- | --- | --- |
| ICA Maxi, ICA Kvantum, City Gross | ja | ja, från butikens e-handel |
| Coop | ja, per butik | ja, för hemleverans i Kristianstad (gemensamt för alla Coop-butiker) |
| Willys Långebro | ja | ja, från Willys e-handel |
| Willys Hemma, Lidl, ÖoB | ja | nej |

- Butikerna jämförs på jämförpris. Skriver du "mjölk" jämförs varje butiks billigaste mjölk. Vill du
  jämföra samma vara, skriv till exempel "Arla mellanmjölk".
- E-handelns priser kan skilja sig från hyllans.
- Willys e-handel hade samma priser som Willys Långebro på alla varor som gick att jämföra
  (december 2026). Willys Hemma har andra, ofta högre priser, så där visas bara erbjudandena.
- *Hela listan* räknar bara varor som finns i alla butikerna i jämförelsen, omräknat till samma
  mängd. Mängder du skriver på raden räknas inte.
- Vilka ord som hör till vilken butikskategori står i `sortiment.py`.

Så hålls antalet anrop nere:

- En ny sorts vara hämtas några sekunder efter att den hamnat på listan. Hela kategorin hämtas på en
  gång, så nästa vara i samma kategori ger inget nytt anrop.
- Varje kategori hämtas högst en gång per butik och vecka. Butikernas sökfunktioner används aldrig.
- Varugrupper som har stått på listan minst två av de senaste åtta veckorna hämtas i förväg på
  måndagsmorgonen.
- Butiker på samma webbplats hämtas en i taget. ICA säger ifrån vid täta besök, så dit går från
  början högst fyra anrop per tjugo minuter. En lista med 30 olika varor kan ta flera
  timmar första gången innan alla ICA-priser är på plats. Symbolen högst upp i panelen visar hur långt den har kommit.
- Säger en butik ifrån väntar integrationen 15 minuter, sedan 1, 6 och 24 timmar. Symbolen högst upp i panelen visar när nästa försök görs.
- Takten ställer in sig själv. Säger butiken ifrån halveras den, och efter 20 godkända anrop i rad ökas den
  lite. ICA får aldrig mer än fyra anrop på femton minuter, och en takt som har avvisats undviks i 30 dagar.

## Bra att veta

- Erbjudandena hämtas på måndagar kl. 06:00. Har en butik inte bytt då görs nya försök på tisdagen och
  onsdagen. Andra dagar hämtas en butik bara om något av dess erbjudanden gick ut dagen innan, för då
  kan ett nytt ha kommit i stället. *Hämta nu* hämtar alltid allt.
- Erbjudanden som bara gäller vissa dagar, eller från nästa vecka, sparas när de annonseras och visas
  från rätt dag utan ny hämtning.
- Kl. 06:00 gäller Home Assistants tidszon. Var servern avstängd då hämtas erbjudandena vid nästa start.
- Erbjudanden som inte har börjat gälla döljs och dyker upp på startdagen. ICA anger inget
  startdatum, så där visas allt som ligger på butikens erbjudandesida.
- ÖoB läses ur annonsbladet, som är samma i hela landet. Bladets text är ostrukturerad, så bara
  erbjudanden som går att tolka entydigt tas med. Procentrabatter på hela varugrupper saknas.
- Willys tar bara emot automatiska besök 04:00–08:45 UTC (05:00–09:45 vintertid). Andra tider hoppas
  Willys över, även när du trycker på *Hämta nu*, och hämtas nästa morgon.
- För att nya varor ändå ska få pris från Willys på eftermiddagen läggs alla varugrupper i ett förråd på
  morgonen. Det som står på listan eller brukar göra det hämtas först och varje vecka, resten var fjärde
  vecka. Första gången tar det ungefär en halvtimme, med tio sekunder mellan anropen. Förrådet är ungefär
  3 MB och sparas en enda gång, när allt är hämtat, för att skona minneskortet.
- Misslyckas en butik görs två nya försök med en timmes mellanrum. De gamla erbjudandena ligger
  kvar tills de går ut.
- Mängder i raden ("2 l mjölk") ignoreras. Osäkra träffar, som *Kaffefilter* för "kaffe", hamnar
  under **Möjliga träffar**.
- Skriver du bara en varutyp, som "bröd", "ost" eller "frukt", matchar alla varor av den typen, även
  *Levain* och *Brie*. Singular och plural ger samma träffar. Varutyper och alias ("rostat bröd" =
  "toast") ligger i `varutyper.py`, undantag överst i `matchning.py`.
- Butikerna är förvalda för Kristianstad och ligger i `const.py`. Egna ändringar i filerna skrivs
  över när du uppdaterar via HACS.
- Ändrar en butik sin webbplats kan just den butiken sluta fungera. Symbolen högst upp i panelen blir då ett utropstecken, och ett tryck på den visar felet.

## Tester

```
python -m unittest discover tests
```
