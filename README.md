# Stars

Home Assistant-integratie die de sterrenhemel boven je huis op je dashboard
zet — met planeten, de maan in haar werkelijke schijngestalte, satellieten
die echt langskomen, en de horizon met de namen van wat er staat.

Werkt overal. De locatie komt uit Home Assistant zelf, de sterren worden
ter plekke berekend, en de ijkpunten op de horizon worden bij
OpenStreetMap opgezocht: stations, torens, bergtoppen en plaatsen rond
jouw huis, waar dat ook staat.

## Wat het laat zien

- **De hemel zoals hij nu is** — ruim tweeduizend sterren tot magnitude
  5,2 met hun echte kleur, de 88 sterrenbeelden met lijnfiguren, en een
  lucht die meekleurt met de stand van de zon
- **Zon en maan** met op- en ondergang en alle drie de schemeringen
  (burgerlijk, nautisch, astronomisch); de maan wordt getekend met de
  juiste fase én de juiste kanteling, zodat de sikkel dezelfde kant op
  wijst als buiten
- **Alle zeven planeten** met hoogte, kompasrichting en helderheid
- **Satellieten** met hun huidige plaats aan de hemel en de eerstvolgende
  zichtbare passages — met begin, hoogste punt, richting en duur
- **De horizon met namen**: torens, masten, schoorstenen, vuurtorens,
  molens, kerken, kastelen en bergtoppen — gekozen op of je ze van je
  stoep af ziet staan, en getekend op de hoogte waaronder je ze
  werkelijk ziet
- **Een tijdschuif** waarmee je twaalf uur vooruit of achteruit kunt
  kijken
- **Een feitje onder de tegel** dat steeds wisselt: hoeveel de dag korter
  is dan gisteren, wanneer het volle maan is, welke ster het dichtst bij
  het punt recht boven je hoofd staat, hoeveel van de 88 sterrenbeelden
  er nu helemaal boven de horizon staan, of welke planeet er precies
  boven de kerktoren hangt. In het venster staan ze allemaal op een rij

Is er iets niet, dan blijft het weg. Geen Overpass betekent een horizon
zonder namen; geen baangegevens betekent geen satellieten. Er wordt niets
geraden.

## Installatie via HACS

1. HACS → rechtsboven de drie puntjes → **Aangepaste repositories**
2. Plak de URL van deze repo, categorie **Integration**, en klik toevoegen
3. Zoek op *Stars*, installeer, en herstart Home Assistant

De Python-afhankelijkheid (`sgp4`, voor de satellietbanen) installeert
Home Assistant automatisch.

## Handmatige installatie

Kopieer `custom_components/stars/` naar de map `custom_components/` van je
Home Assistant en herstart.

## Configuratie

Ga naar **Instellingen → Apparaten & Services → Integratie toevoegen**,
zoek op *Stars* en bevestig. Er valt niets in te vullen: de integratie
leest je locatie uit Home Assistant.

> Staat je locatie nog niet ingesteld, doe dat dan eerst onder
> **Instellingen → Systeem → Algemeen**. Zonder plaats valt er niets te
> berekenen, en dat zegt de kaart dan ook.

De sensor heet daarna `sensor.stars`. Zijn toestand is `Dag`,
`Burgerlijke schemering`, `Nautische schemering`,
`Astronomische schemering` of `Nacht` — handig om een automatisering aan
op te hangen.

### Instellingen

Achter **Configureren** bij de integratie stel je in:

| Instelling | Standaard |
|---|---|
| IJkpunten zoeken binnen (km) | 25 |
| Maximaal aantal ijkpunten | 10 |
| Eigen ijkpunten | leeg |
| Satellieten (NORAD-nummers) | 25544, 48274, 20580 |
| Passage tonen vanaf (graden hoogte) | 15 |
| Passages vooruit kijken (dagen) | 3 |
| Verversen elke (minuten) | 10 |

Wijzigingen gaan meteen in; de integratie herlaadt zichzelf.

### Welke ijkpunten je krijgt

Niet de dichtstbijzijnde, maar die je ook echt ziet staan. Een station op
een kilometer gaat schuil achter de huizen — en de richting ervan weet je
toch wel. Een mast op vijftien kilometer steekt boven alles uit en is
juist wél bruikbaar.

De integratie rekent daarom per punt uit hoe hoog het boven de horizon
uitsteekt, uit de hoogte in OpenStreetMap en de afstand, mét de kromming
van de aarde erin verwerkt. Wat daarmee onder de horizon uitkomt wordt
weggelaten. De rest wordt gerangschikt op hoe ver het boven de horizon
uitsteekt, verdeeld over acht windstreken zodat niet alles uit één
richting komt.

Kent OpenStreetMap de hoogte niet, dan blijft het punt staan als
*richting*: op de horizonlijn, lichter getekend. Niet weten is immers iets
anders dan weten dat je het niet ziet. Dorpsnamen, treinhaltes,
uitzichtpunten en monumenten vallen helemaal af — dat zijn richtingen
zonder iets om naar te kijken. Stations en plaatsnamen staan onderaan de
lijst en verschijnen alleen als er in die windstreek niets beters is.

**Eigen ijkpunten** zet je er één per regel bij, als
`naam; breedtegraad; lengtegraad`:

```
Schoorsteen van de fabriek; 52.1106; 5.0334
Kerktoren; 52.0907; 5.1214
```

Handig voor wat OpenStreetMap niet kent, of voor het punt aan de horizon
waar jij je op oriënteert.

**Satellieten** geef je op met hun NORAD-nummer. 25544 is het ISS, 48274
Tiangong en 20580 Hubble. Andere nummers vind je op
[celestrak.org](https://celestrak.org/satcat/search.php).

## Dashboard

De kaart zit in de integratie: je hoeft geen resources te registreren en
geen extra frontend-kaarten te installeren.

**Voeg hem toe zoals elke andere kaart.** Bewerk je dashboard, kies
*Kaart toevoegen* en zoek op *Stars*. De kaart heeft een eigen
instelscherm; YAML komt er niet aan te pas.

Liever toch typen? Dit volstaat:

```yaml
type: custom:stars-card
```

| Optie | Standaard | Betekenis |
|---|---|---|
| `entity` | `sensor.stars` | welke sensor de kaart uitleest |
| `view` | `sky` | `sky` toont een kleine hemel, `line` een compacte regel |
| `height` | `200` | hoogte van de tegel in pixels, alleen bij `sky` |
| `magnitude` | `4.8` | de zwakste ster die wordt getekend |
| `facts` | `true` | een wisselend feitje onder de tegel, en de hele lijst in het venster |
| `details` | `true` | een tik opent het detailvenster |

En per soort, aan of uit:

| Optie | Standaard | Betekenis |
|---|---|---|
| `stars` | `true` | de sterren zelf |
| `constellations` | `true` | de lijnfiguren van de sterrenbeelden |
| `planets` | `true` | de planeten |
| `moon` | `true` | de maan |
| `sun` | `true` | de zon |
| `satellites` | `true` | de satellieten uit de sensor |
| `landmarks` | `true` | de ijkpunten op de horizon |

Wat je uitzet verdwijnt ook uit de lijsten in het detailvenster, uit de
regel onder de tegel en uit de feitjes: zet je de satellieten weg, dan
komt er ook geen passage meer voorbij. Twee dingen blijven staan: de lucht
kleurt mee met de stand van de zon, ook als `sun` uit staat, en de
schemeringstijden blijven in het venster zolang `sun` of `moon` aan is.

In het detailvenster staat voor elk van deze soorten ook een knop. Daarmee
zet je iets even weg zonder de kaart aan te passen; bij het opnieuw openen
staat alles weer zoals het hier is ingesteld.

### Voorbeelden

Alles wat je kunt instellen, met de standaardwaarden erbij:

```yaml
type: custom:stars-card
entity: sensor.stars   # welke sensor
view: sky              # of: line
height: 200            # hoogte van de tegel
magnitude: 4.8         # zwakste ster
facts: true            # wisselend feitje onder de tegel
details: true          # tik opent het detailvenster
stars: true            # sterren tekenen
constellations: true   # sterrenbeelden tekenen
planets: true          # planeten tekenen
moon: true             # maan tekenen
sun: true              # zon tekenen
satellites: true       # satellieten tekenen
landmarks: true        # ijkpunten op de horizon
```

**Alleen de sterrenbeelden**, zonder de rest erbij:

```yaml
type: custom:stars-card
planets: false
moon: false
sun: false
satellites: false
landmarks: false
```

**Een grotere hemel**, bijvoorbeeld op een tablet aan de muur:

```yaml
type: custom:stars-card
height: 380
magnitude: 5.0
```

**Een regel die er altijd staat.** Deze weergave is compact: hoe donker
het is, het feitje van dit moment, en wanneer de eerstvolgende satelliet
langskomt. Met `facts: false` staat er in plaats van het feitje de korte
samenvatting: de maanfase en welke planeten er nu staan:

```yaml
type: custom:stars-card
view: line
```

**De twee samen**, wat waarschijnlijk het prettigst werkt:

```yaml
type: vertical-stack
cards:
  - type: custom:stars-card
    view: sky
    height: 220
  - type: custom:stars-card
    view: line
```

**Alleen de tegel, zonder venster** — handig op een tablet waar je niet
wilt dat er iets opengaat bij een aanraking:

```yaml
type: custom:stars-card
details: false
```

### Het venster

Een tik op de tegel opent de hemel op ware grootte. Daar kun je:

- **slepen** om rond te kijken, **knijpen** of **scrollen** om in te zoomen;
  zoom je in, dan komen er zwakkere sterren bij, net als wanneer je ogen
  aan het donker wennen
- **op iets tikken** om te zien wat het is
- met de **tijdschuif** twaalf uur vooruit of achteruit kijken — zo zie je
  waar de ISS straks staat, of hoe de hemel er vannacht bij ligt
- met de knoppen **sterren**, **beelden**, **planeten**, **maan**, **zon**,
  **satellieten** en **horizon** een soort even wegzetten; de lijsten
  eronder volgen mee, en bij het opnieuw openen staat alles weer zoals je
  de kaart hebt ingesteld
- in de lijsten eronder op een planeet, satelliet of ijkpunt tikken; de
  hemel draait er dan naartoe
- bovenaan **alle feitjes** lezen die op dit moment ergens op slaan, in
  plaats van het ene dat toevallig onder de tegel staat; ook daar draait
  de hemel naar het onderwerp toe als je erop tikt. Verzet je de
  tijdschuif, dan verschuiven de feitjes mee

## Waar de gegevens vandaan komen

| Wat | Bron | Hoe vaak |
|---|---|---|
| Sterren, sterrenbeelden | [HYG v41](https://github.com/astronexus/HYG-Database) en [Stellarium](https://github.com/Stellarium/stellarium) | ingebakken in de kaart |
| Zon, maan, planeten | ter plekke berekend | doorlopend |
| IJkpunten | [OpenStreetMap](https://www.openstreetmap.org) via Overpass | hooguit maandelijks |
| Satellietbanen | [Celestrak](https://celestrak.org) | elke acht uur |

De ijkpunten en de baangegevens worden in `.storage` bewaard en overleven
een herstart. Overpass wordt pas opnieuw bevraagd als je verhuist, de
zoekstraal wijzigt, of er een maand voorbij is — één vraag per maand per
installatie, en niet één per browser.

## Hoe nauwkeurig is het?

Goed genoeg om buiten te herkennen wat je ziet, niet goed genoeg om een
telescoop op te richten.

- **Sterposities** komen uit de catalogus (J2000) en worden zonder
  precessie getekend. Dat scheelt op dit moment ongeveer een derde graad —
  minder dan de maan breed is.
- **Zon en maan** zitten er enkele boogminuten naast.
- **Planeetposities** gebruiken de benaderde baanelementen van JPL,
  bruikbaar van 1800 tot 2050, met een fout van hooguit enkele
  boogminuten.
- **Planeethelderheid** is een schatting volgens de wet van Lambert. Mars,
  Jupiter, Uranus en Neptunus komen binnen een tiende magnitude uit;
  Venus wordt op haar helderst ongeveer 0,7 magnitude te helder geschat,
  omdat een smalle sikkel zich niet aan die wet houdt.
- **Satellietposities** komen uit sgp4 met verse baangegevens en zijn
  ruim voldoende om een passage te vinden. Of de satelliet in het
  zonlicht staat wordt met een cilindrische schaduw bepaald: vlak bij de
  schaduwrand kan dat er een halve minuut naast zitten.
- **De hoogte van een ijkpunt** boven de horizon volgt uit de hoogte in
  OpenStreetMap en de afstand, met de gebruikelijke correctie voor
  kromming en refractie (factor 1,13). Twee aannames zitten erin: de grond
  onder een toren ligt op dezelfde hoogte als bij jou, en er staat niets
  tussen. In vlak land klopt dat aardig, in de bergen niet. Bergtoppen
  gebruiken hun hoogte boven zeeniveau en hebben dat probleem niet.
- **Op- en ondergangstijden** worden gezocht door de hoogte af te tasten
  en dan te bisecteren, en zijn op een halve minuut nauwkeurig. Op
  poolhoogte is er soms geen op- of ondergang; dan staat er een streepje
  in plaats van een verzonnen tijd.
- **De feitjes** rekenen met dezelfde getallen als de tekening en zijn
  dus even nauwkeurig — geen ervan komt uit een lijstje. Het moment van
  volle of nieuwe maan wordt gezocht met dezelfde maanpositie en klopt
  daarmee tot op enkele minuten. Ontbreekt de bron, dan verdwijnt het
  feitje: zonder ijkpunten staat er niets over de horizon, zonder
  baangegevens niets over passages, en boven de poolcirkel niets over een
  daglengte die er niet is. Twee feitjes gaan uit van de klok van je
  browser: "vandaag duurt de dag" en "de zon staat vandaag om … op haar
  hoogst" nemen de kalenderdag van je eigen tijdzone.

## De kaart verschijnt niet

De integratie meldt de kaart aan zodra hij geladen wordt. Loopt dat mis,
dan werkt de sensor gewoon door en zie je alleen de kaart niet. Loop dit
na:

1. **Staat de integratie er?** Instellingen → Apparaten & Services. De
   sensor `sensor.stars` hoort te bestaan.
2. **Kun je het bestand ophalen?** Open
   `http://<jouw-ha>:8123/stars/stars-card.js` in je browser. Zie je
   JavaScript, dan is de aanmelding gelukt en zit het probleem in de
   browser (stap 4). Krijg je een 404, ga dan naar stap 3.
3. **Wat zegt het logboek?** Zoek op `stars`. Bij succes staat er
   `Lovelace-kaart aangemeld op /stars/...`. Staat er in plaats daarvan
   `Kaartbestand niet gevonden`, dan mist `www/` in je installatie.
4. **Leeg de browsercache.** Een harde herlaad (Ctrl+Shift+R, op mobiel de
   app-cache legen) haalt de kaart alsnog op. Dit is verreweg de meest
   voorkomende oorzaak vlak na een installatie.

## "Configuratiefout" op de plek van de kaart

Staat er een balk **Configuratiefout** met daaronder *Custom element
doesn't exist: stars-card*, dan is de kaart als zodanig in orde: de
browser kende hem alleen nog niet toen het dashboard getekend werd.

Home Assistant zet de verwijzing naar `stars-card.js` in de HTML van de
pagina op het moment dat je die pagina opvraagt. Laad je een pagina
terwijl de integratie nog aan het opstarten is, dan zit die verwijzing er
niet in, en blijft hij er die hele sessie uit — ook als je binnen het
dashboard heen en weer klikt. **Eén keer helemaal opnieuw laden** (niet
alleen terug naar het dashboard) haalt hem alsnog op.

Blijft het terugkomen, kijk dan of het bestand er twee keer in zit: onder
Instellingen → Dashboards → ⋮ → Bronnen hoort géén regel naar
`stars-card.js` te staan. De integratie meldt de kaart zelf aan; een
handmatig toegevoegde bron ernaast laadt hetzelfde bestand een tweede
keer, en dat kan een oudere kopie zijn.

## De sterrencatalogus opnieuw bouwen

De catalogus staat ingebakken in `stars-card.js`, tussen twee markeringen.
Opnieuw bouwen doe je zo:

```bash
python3 tools/bouw_catalogus.py
```

Het script haalt HYG en de Stellarium-skycultuur op, en vervangt het blok
in de kaart. Met `--hyg` en `--stellarium` wijs je eerder gedownloade
bestanden aan.

## Licentie

MIT — zie [LICENSE](LICENSE). Gebruik, aanpassen en doorgeven mag, ook
commercieel; de licentietekst moet meeliften en er is geen garantie.

De sterdata komt uit de HYG-database (CC BY-SA 4.0) en de
Stellarium-skycultuur (CC BY-SA 4.0); de ijkpunten uit OpenStreetMap
(ODbL).

## Ontwikkelen

```bash
pip install pytest voluptuous sgp4
pytest tests/                      # pure functies, geen netwerk nodig
node tests/browser/hemel_test.mjs  # de rekenkant van de kaart
node --check custom_components/stars/www/stars-card.js
```

Zie [CLAUDE.md](CLAUDE.md) voor de architectuur en de valkuilen die je
moet kennen voordat je iets wijzigt.
