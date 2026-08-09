# CLAUDE.md — Stars

Context voor Claude Code. Lees dit vóór je iets wijzigt.

## Wat dit is

Home Assistant custom component die de sterrenhemel boven je huis op een
dashboard zet: sterren, sterrenbeelden, zon, maan, planeten, satellieten en
de horizon met de namen van wat daar staat. Bedoeld om overal ter wereld te
werken; de locatie komt uit Home Assistant zelf.

- Domein: `stars`
- Entiteit: `sensor.stars` (toestand: Dag / Burgerlijke schemering /
  Nautische schemering / Astronomische schemering / Nacht)
- Kaart: `custom:stars-card`
- Installatie: HACS (custom repository) of handmatig kopiëren
- Configuratie: config flow

## Werkafspraken

- **Alle communicatie en codecommentaar in het Nederlands.**
- **Nooit data verzinnen.** Ontbreekt een bron, laat het veld leeg en laat
  de kaart dat onderdeel weglaten. Geen geraden sterposities, geen
  passages zonder baangegevens, geen ijkpunten uit het hoofd. Sterdata
  komt uit HYG en Stellarium en wordt door een script omgezet, niet met de
  hand ingetypt.
- **Benoem onzekerheid expliciet.** De README heeft een kop "Hoe
  nauwkeurig is het?"; wat je verandert aan de rekenkant hoort daar terug
  te komen.
- **Elke wijziging aan de integratie hoogt het versienummer op**, in
  dezelfde commit, in `manifest.json` én `const.py` — die twee blijven
  gelijk. Zonder ophoging meldt Home Assistant nog de oude versie en blijft
  de browser door `?v={VERSION}` de oude kaart tonen. Patch bij een
  reparatie, minor bij iets nieuws. Alleen aan README, CLAUDE.md of tests
  gezeten? Dan hoeft het niet.
- **Het nieuwe versienummer staat vooraan in het commitbericht**, als
  `v0.1.1 — korte omschrijving`. Alleen op commits die het nummer echt
  ophogen; geen prefix betekent dus dat de versie niet is aangeraakt, en dat
  maakt een vergeten ophoging meteen zichtbaar. Merge-commits van GitHub
  krijgen niets — de branchcommit eronder draagt het nummer. Reden: Home
  Assistant meldt een nummer en jij wilt van dat nummer naar de commit. Deze
  repo heeft geen release-workflow en geen tags, dus `git log --oneline` is
  de enige plek waar dat verband staat.
- Degradeer netjes: een mislukte fetch logt op debug- of waarschuwingsniveau
  en geeft een lege lijst terug, nooit een exception naar boven.

## De taakverdeling — lees dit eerst

Dit is de belangrijkste ontwerpkeuze en de reden dat het bestand zo is
opgedeeld:

**De kaart doet alle astronomie.** Sterren, sterrenbeelden, zon, maan en
planeten worden in de browser berekend, elke keer dat er getekend wordt.
Dat moet ook: de tijdschuif laat je twaalf uur vooruit en achteruit kijken,
en dat kan een sensor die elke tien minuten ververst niet leveren.

**De sensor doet wat een browser slecht kan.** Twee dingen:

1. **IJkpunten** uit OpenStreetMap. Een Overpass-vraag is zwaar en
   Overpass draait op vrijwilligerswerk. Server-side, hooguit maandelijks,
   bewaard in `.storage` — dus één vraag per installatie per maand, niet
   één per browser per keer dat iemand de kaart opent.
2. **Satellieten.** Vergt sgp4 en verse baangegevens. De sensor levert een
   *spoor*: `[[unix-seconden, hoogte, azimut], …]` voor de komende twee uur,
   alleen de punten boven de horizon. De kaart interpoleert daartussen en
   heeft zo een vloeiende live positie zonder zelf SGP4 te hoeven doen.

Wil je iets toevoegen, vraag dan eerst: kan de browser dit zelf? Zo ja, dan
hoort het in de kaart.

## Architectuur

```
custom_components/stars/
  const.py          sleutels, standaardwaarden, grenzen, opslagnamen
  __init__.py       config entry opzetten, herladen, de kaart registreren
  config_flow.py    toevoegen en het optiescherm
  sensor.py         coordinator + de ene sensor
  www/stars-card.js de Lovelace-kaart, met de catalogus ingebakken
tools/
  bouw_catalogus.py bouwt de sterrencatalogus uit HYG + Stellarium
```

- `StarsCoordinator(DataUpdateCoordinator)` haalt alles op en krijgt de
  opties uit de config entry mee. `self._opt(sleutel)` leest er één, met de
  waarde uit `OPTION_DEFAULTS` als terugval — ook bij onzin in de opslag.
- Wie een instelling toevoegt raakt vier plekken: `const.py` (`CONF_*`,
  `DEFAULT_*`, `OPTION_DEFAULTS`), het schema in `config_flow.py`,
  `strings.json` plus elke vertaling, en de tabel in de README.
  `tests/test_repo.py` en `tests/test_kaart.py` falen als er één achterblijft.
- `sgp4` blokkeert, dus `_reken_satellieten` draait via
  `async_add_executor_job`. Het netwerkwerk loopt over
  `async_get_clientsession` (aiohttp), niet over urllib.
- Twee `Store`-caches: `stars_ijkpunten` (30 dagen, opnieuw bij verhuizen
  of een andere straal) en `stars_tle` (8 uur).

## De kaart

`www/stars-card.js` is één bestand met vijf lagen:

1. **De catalogus**, tussen `/* ── catalogus: gegenereerd … ── */` en
   `/* ── einde catalogus ── */`. Vier tekenreeksen base36. **Nooit met de
   hand bijwerken** — draai `tools/bouw_catalogus.py`.
2. **De rekenkant**: `naarAltAz`, `zonPositie`, `maanPositie`,
   `planeetPositie`, `hemeltijden`, `satelliet_op`.
3. **`class Hemel`**: tekent op een canvas en houdt de kijkrichting bij.
   Wordt twee keer gebruikt — klein op de tegel (vast) en groot in het
   venster (slepen, knijpen, tikken).
4. **De feitjes**: `feitjes()` en `blokFeitje()`, zie hieronder.
5. **`class StarsCard`** en de editor.

Achter de kaart-URL hangt `?v={VERSION}`; die constante in `const.py` moet
gelijk blijven aan `version` in de manifest, anders blijft de browser na
een update de oude kaart tonen. `tests/test_kaart.py` bewaakt dat.

De kaart bouwt zijn DOM **één keer** op en werkt daarna alleen de inhoud
bij. Ga niet terug naar `innerHTML` overschrijven bij elke `set hass`: dan
verdwijnt het canvas en met hem de kijkrichting en de open dialoog.

Bij `setConfig` gebeurt dat wél — de editor roept die bij elke aanpassing
opnieuw aan op dezelfde kaart — en dan moet `_tegelHemel` op `null`. Blijft
die verwijzing staan, dan wijst hij naar een weggegooid canvas en zoekt
`_tekenTegel` naar elementen die er niet meer zijn.

De vijfde laag is `feitjes()`: één functie die de hele lijst zinnen
oplevert die op dít moment ergens op slaan. Getoond wordt er telkens
maar één — `_feit()` loopt de lijst af, één stap per `FEIT_TEMPO`, en
`blokFeitje` zet diezelfde zin bovenin het venster. Vier regels gelden
daar:

1. **Elk feitje wordt gerekend, nooit opgezocht.** Er staat geen enkele
   zin met een ingebakken getal in. Ontbreekt de bron — geen ijkpunten,
   geen baangegevens, geen zonsopkomst boven de poolcirkel — dan valt dat
   feitje weg. Een tekstje over algemene sterrenkunde dat niet uit de
   stand van dit moment volgt hoort er niet in.
2. **Ze volgen dezelfde schakelaars als de tekening.** Wie de satellieten
   wegzet wil er ook niets over lezen; `feitjes()` krijgt daarom `soort`
   mee. `tests/browser/hemel_test.mjs` faalt als een uitgezette soort nog
   praat.
3. **Eén korte zin per feitje.** Ze staan op één regel onder de tegel en
   op één regel in het venster; `tests/browser/hemel_test.mjs` kapt af op
   negentig tekens. De hele lijst tegelijk tonen is geprobeerd en weer
   teruggedraaid: dat werd een muur tekst boven de lijsten met zon, maan
   en planeten, die het meeste al in tabelvorm vertellen.
4. **Duur werk gaat door `tijden()` en `standen()`**, de twee luie
   hulpjes bovenin: de op- en ondergangstijden en de stand van alle 2092
   sterren worden hooguit één keer per aanroep gerekend. De kaart bewaart
   de uitkomst per tijdvak van `FEIT_TEMPO`; zonder dat zou elke tik van
   dertig seconden de hele lijst opnieuw uitrekenen.

Wie een kaartoptie toevoegt raakt vier plekken: `setConfig`, de lijst
`VELDEN` in de editor, het terugvalformulier eronder, en de optietabel in
de README. Schrijf sleutels in `this._config` **voluit** (`view: view`,
niet de verkorte vorm), want `tests/test_kaart.py` leest ze met een regex.

Gaat het om een **soort die je aan en uit kunt zetten** — sterren,
sterrenbeelden, planeten, maan, zon, satellieten, ijkpunten — zet hem dan
in `ONDERDELEN`, de lijst boven `class Hemel`. Daaruit komen de
standaardwaarden van `Hemel`, de knoppen in het venster, de stand van die
knoppen en de vertaling van de kaartsleutel (`planets`) naar de
tekenoptie (`planeten`, via `soortOpties`). `teken()` moet er zelf nog wel
naar kijken; `tests/test_kaart.py` en `tests/browser/hemel_test.mjs`
controleren dat een uitgezette soort ook echt van het scherm verdwijnt en
dat de andere blijven staan.

## Valkuilen die al tijd hebben gekost

**Planeten zijn geocentrisch, niet heliocentrisch.** Het prototype waar dit
uit voortkomt rekende de heliocentrische positie uit en zette die
rechtstreeks om naar RA/dec — zonder de aardpositie af te trekken. Venus
en Mars stonden daardoor tientallen graden verkeerd. `planeetPositie` trekt
`AARDE` eraf. De test die dit bewaakt is *de uitwijking van de
binnenplaneten*: Mercurius komt nooit verder dan ~28° van de zon en Venus
nooit verder dan ~47°. Zonder de aftrekking wandelen ze de hele dierenriem
rond en faalt die test meteen.

**Een satelliet staat niet op zijn grondspoor.** Datzelfde prototype nam de
positie onder de satelliet en rekende die om alsof het een ster was. Een
satelliet op 400 km hoogte staat dan bij de horizon terwijl hij in
werkelijkheid recht boven je hoofd hangt. Daarom sgp4 plus
`teme_naar_ecef` en `topocentrisch`, met de waarnemer op de WGS84-ellipsoïde.

**De loodlijn op de ellipsoïde is niet de lijn naar het middelpunt.** Op
onze breedte schelen die een vijfde graad. Wil je in een test een punt
recht boven de waarnemer, gebruik dan `waarnemer_ecef(lat, lon, hoogte)` en
niet de waarnemersvector maal een factor.

**De maansikkel moet naar de zon wijzen.** De terminator is een halve
ellips met halve as `r·(1−2k)`, en het geheel wordt gedraaid over de hoek
naar de zon in beeldcoördinaten (`eenGraadRichting`). Laat je die draaiing
weg, dan staat de sikkel scheef en klopt het beeld niet met wat je buiten
ziet.

**IJkpunten worden gekozen op zichtbaarheid, niet op categorie.** De
eerste opzet rangschikte op soort (station wint van dorp) en verdeelde
over 24 sectoren. Dat leverde een rommelige horizon vol dingen waarvan je
de richting toch al wist, en het beloonde nabijheid terwijl juist afstand
plus hoogte bepaalt of iets op je skyline staat. Nu telt `hoekhoogte()`:
hoogte gedeeld door afstand, mét de daling door kromming en refractie
(`KROMMING`). Wat daarmee onder `MIN_HOEKHOOGTE` uitkomt valt af. Zonder
hoogtegegeven blijft een punt staan als *richting* — `elevation_deg` is
dan `None` en de kaart tekent het lichter op de horizonlijn. Verwar die
twee gevallen niet: niets weten is iets anders dan weten dat het niet
zichtbaar is.

`kies_ijkpunten` sorteert binnen elke ronde op zichtbaarheid vóórdat het
afkapt. Doe je dat niet — de eerste opzet liep de sectoren op peiling af —
dan pakt een laag maximum simpelweg de eerste windstreken van het kompas
in plaats van de beste punten.

Verandert de manier van kiezen, hoog dan `OPZET_IJKPUNTEN` op. Bewaarde
punten uit een oudere opzet missen anders velden en worden half getoond.

**De kaart moet op een oude WebView blijven draaien.** `add_extra_js_url`
laadt dit bestand als module in élke frontend-pagina, dashboard of niet.
Eén stuk syntax dat de browser niet kent is daarmee geen kapotte kaart
maar een kapotte pagina: de module wordt niet geparst, dus er registreert
niets — ook niet op het inlogscherm. En er is geen weg terug zonder de
hele integratie uit te zetten; kaarten van een dashboard halen doet niets,
want de JS hangt niet aan een dashboard.

De ondergrens is **Chrome 61**, de eerste versie met ES-modules. Gebruik
dus geen `?.` of `??` (80), geen `replaceChildren` (86), geen flexbox
`gap` (84). Voor de eerste twee staan `ofAnders()` en `vervangInhoud()`
bovenin; voor de derde staat de tussenruimte overal als marge
(`> * + *`). Een `@supports (gap: 1px)` helpt daar niet: die is al waar
vanaf Chrome 66, toen alleen grid het kende.

`tests/browser/hemel_test.mjs` bewaakt dit met de lijst `TE_NIEUW`, op de
bron zónder commentaar — het commentaar noemt deze constructies zelf.

**De verwijzing naar de kaart wordt per pagina in de HTML gezet.**
`add_extra_js_url` vult een verzameling die de frontend uitleest op het
moment dat iemand een pagina opvraagt. Wie de pagina laadt vóórdat wij
die verwijzing hebben toegevoegd, krijgt hem niet — en houdt dat de hele
sessie, want binnen het dashboard heen en weer klikken laadt de pagina
niet opnieuw. Dat is de rode balk **Configuratiefout** met *Custom
element doesn't exist: stars-card*. Daarom meldt `async_setup` de kaart
aan zodra de component laadt, en niet pas `async_setup_entry`; die laatste
doet het nog eens als vangnet. Om dezelfde reden wordt het bestand mét
cachekopstukken geserveerd (`StaticPathConfig(..., True)`): de `?v=`
achter de URL doet het verversen na een update, dus de browser mag het
bewaren in plaats van honderd kilobyte op te halen bij élke
frontend-pagina.

**Twee keer `customElements.define` met dezelfde naam is een fout**, en
daar stopt de module — alles eronder wordt niet meer uitgevoerd. Dat
gebeurt zodra het bestand twee keer geladen wordt, bijvoorbeeld als
iemand het naast de integratie ook nog als Lovelace-bron heeft
toegevoegd. Beide `define`s en de duw in `window.customCards` staan
daarom achter een controle vooraf.

**Een target-vlag van een bundler vangt dit níét af.** `esbuild
--target=chrome61` is een transpileer-instructie: het verlaagt `?.` naar
een `void 0`-check en sluit af met exitcode 0. Als controle is het dus
waardeloos. Bovendien kijkt geen enkele target-vlag naar methoden of CSS,
en juist daar zaten de twee ergste gevallen — `replaceChildren` (86) en
flexbox `gap` (84) liggen hóger dan de drempel waar een scan op `?.`/`??`
op let. Wie alleen op die twee patronen zoekt krijgt een vals gevoel van
veiligheid.

**De stijl staat in een template-literal.** Backticks in een
CSS-commentaar binnen `STIJL` sluiten de string en breken het bestand.

**De catalogus staat op helderheid gesorteerd** en `_sterren` gebruikt
`break` zodra de magnitude de grens passeert. Verander die volgorde niet
zonder de tekenlus aan te passen.

**Sternamen bevatten apostroffen.** "Bidelman's Helium Variable Star" brak
het hele bestand tot `_js()` in het bouwscript kwam. Alles wat de generator
in een JavaScript-string zet gaat daar doorheen.

**Er zitten sterren zwakker dan 5,2 in de catalogus.** Twintig stuks, omdat
een lijnfiguur ze nodig heeft. Ze staan achteraan en worden bijna nooit
getekend, maar een test die "alles onder 5,2" eist faalt erop.

## Testen

De sandbox/CI kan **Overpass en Celestrak niet bereiken**. Verifieer daarom
zo:

- `pytest tests/` — pure functies uit `sensor.py`, met gestubte
  HA-modules. Geen netwerk nodig. `sgp4` wordt wél echt gebruikt.
- `node tests/browser/hemel_test.mjs` — de rekenkant én de tekenkant van
  de kaart, met een canvas dat elk getal controleert dat erin gaat. Een
  NaN geeft geen foutmelding maar een lege plek op het scherm.
- `node --check custom_components/stars/www/stars-card.js` na elke
  wijziging aan de kaart.
- `python3 -m compileall custom_components/stars tools` na elke wijziging
  aan Python.

**Toets tegen iets wat je onafhankelijk weet**, niet tegen wat deze code
zelf oplevert. Wat er nu ligt: de daglengte op de evening, de
zonnedeclinatie bij de zonnewendes, de derde wet van Kepler, de maximale
uitwijking van Mercurius en Venus, de omlooptijd uit de baanregels, de
inclinatie als bovengrens voor de breedtegraad, en de gepubliceerde
maximale helderheid van elke planeet. Vervang die niet door verwachtingen
die je uit een testrun hebt overgenomen.

De config flow is **niet in een draaiende Home Assistant beproefd**: de
tests bouwen het optieschema op met gestubde HA-modules, wat niets zegt
over de vraag of het scherm verschijnt en de entry laadt. Hetzelfde geldt
voor de Overpass- en Celestrak-aanroepen: de parsers zijn getest, het
ophalen zelf niet.

## Bronnen

| Wat | Bron | Hoe vaak |
|---|---|---|
| Sterren, namen, sterrenbeelden | HYG v41, Stellarium modern | bij het bouwen |
| IJkpunten | Overpass (`overpass-api.de`, terugval `overpass.kumi.systems`) | maandelijks |
| Satellietbanen | Celestrak `gp.php`, groepen `visual` en `stations`, anders per `CATNR` | elke 8 uur |

De `User-Agent` (`AGENT` in `sensor.py`) noemt de integratie en de repo.
Laat dat staan: Overpass en Celestrak willen weten wie er aanklopt.

## Openstaande punten

- De helderheid van Venus wordt met de wet van Lambert op haar helderst
  ongeveer 0,7 magnitude te helder geschat. Een echte fasefunctie per
  planeet zou dat oplossen; de vraag is of het de extra code waard is.
- Saturnus krijgt geen ringcorrectie, dus zijn helderheid schommelt niet
  mee met de ringstand.
- Precessie wordt niet toegepast op de sterposities (J2000). Rond 2050
  loopt dat op tot ongeveer een halve graad.
- De schaduwtoets voor satellieten is cilindrisch; er is geen halfschaduw.
- Er is nog geen manier om een sterrenbeeld op naam op te zoeken in het
  venster.
