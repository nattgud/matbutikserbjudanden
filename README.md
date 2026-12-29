# Matbutikserbjudanden för Home Assistant

Hämtar matbutikernas erbjudanden varje dag kl. 06:00, gör dem sökbara och matchar dem mot
raderna i den att-göra-lista du väljer som inköpslista. Kräver Home Assistant 2025.8 eller senare.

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

- **Erbjudanden** i sidomenyn: fliken *Inköpslistan* visar erbjudanden per rad, fliken *Sök* söker
  bland alla. Listan uppdateras när du ändrar i inköpslistan. Avbockade rader räknas inte.
- **Sensorer:** antal rader med erbjudande (attributet `rader` innehåller bästa träffen per rad),
  antal aktuella erbjudanden (attributet `butiker` visar status per butik) och senaste hämtning.
- **Knapp:** hämtar direkt.
- **Åtgärd** `matbutikserbjudanden.sok`: söker från skript och automationer.

```yaml
action: matbutikserbjudanden.sok
data:
  text: kaffe
  max_pris: 60
response_variable: svar
```

## Bra att veta

- Kl. 06:00 gäller Home Assistants tidszon. Var servern avstängd då hämtas erbjudandena vid nästa start.
- Erbjudanden som inte har börjat gälla döljs och dyker upp på startdagen. ICA anger inget
  startdatum, så där visas allt som ligger på butikens erbjudandesida.
- ÖoB läses ur annonsbladet, som är samma i hela landet. Bladets text är ostrukturerad, så bara
  erbjudanden som går att tolka entydigt tas med. Procentrabatter på hela varugrupper saknas.
- Misslyckas en butik görs två nya försök med en timmes mellanrum. De gamla erbjudandena ligger
  kvar tills de går ut.
- Mängder i raden ("2 l mjölk") ignoreras. Osäkra träffar, som *Kaffefilter* för "kaffe", hamnar
  under **Möjliga träffar**.
- Skriver du bara en varutyp, som "bröd", "ost" eller "frukt", matchar alla varor av den typen, även
  *Levain* och *Brie*. Singular och plural ger samma träffar. Varutyper och alias ("rostat bröd" =
  "toast") ligger i `varutyper.py`, undantag överst i `matchning.py`.
- Butikerna är förvalda för Kristianstad och ligger i `const.py`. Egna ändringar i filerna skrivs
  över när du uppdaterar via HACS.
- Ändrar en butik sin webbplats kan just den butiken sluta fungera. Felet visas då i panelen.

## Tester

```
python -m unittest discover tests
```
