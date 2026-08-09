"""Controles op de samenhang tussen de kaart, de sensor en de README.

De kaart en de sensor zijn twee bestanden die elkaar via attribuutnamen
vinden. Verandert er aan de ene kant een naam, dan blijft de andere kant
stil kapot: geen foutmelding, alleen een leeg blok in het venster. Deze
tests halen die namen uit beide bestanden en vergelijken ze.
"""
import json
import re
from pathlib import Path

import pytest

WORTEL = Path(__file__).parent.parent
COMPONENT = WORTEL / "custom_components" / "stars"
KAART = COMPONENT / "www" / "stars-card.js"
SENSOR = COMPONENT / "sensor.py"
README = WORTEL / "README.md"


@pytest.fixture(scope="module")
def kaart_bron():
    return KAART.read_text(encoding="utf-8")


def _blok(bron: str, kop: str, haken: str = "{}") -> str:
    """De inhoud van een functie, methode of lijst, op haakjes geteld.

    Zoeken in het hele bestand werkt niet: dezelfde namen komen in
    meerdere functies voor.
    """
    open_haak, dicht_haak = haken
    begin = bron.index(kop)
    i = bron.index(open_haak, begin)
    diepte = 0
    for j in range(i, len(bron)):
        if bron[j] == open_haak:
            diepte += 1
        elif bron[j] == dicht_haak:
            diepte -= 1
            if diepte == 0:
                return bron[i:j + 1]
    raise AssertionError(f"geen sluitend {dicht_haak!r} voor {kop}")


# ── versie en registratie ───────────────────────────────────────────

def test_de_versie_van_de_kaart_loopt_gelijk(const):
    """Loopt dit uiteen, dan blijft de browser de oude kaart tonen."""
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
    assert const.VERSION == manifest["version"]


def test_het_kaartbestand_bestaat_waar_de_integratie_het_zoekt(const):
    assert (COMPONENT / "www" / const.KAART_BESTAND).is_file()
    assert const.KAART_URL == f"/{const.DOMAIN}/{const.KAART_BESTAND}"


def test_de_kaart_meldt_zich_aan_bij_lovelace(kaart_bron):
    assert "customElements.define('stars-card'" in kaart_bron
    assert "customElements.define('stars-card-editor'" in kaart_bron
    assert "window.customCards" in kaart_bron
    assert "type: 'stars-card'" in kaart_bron


def test_de_kaart_meldt_zich_maar_een_keer_aan(kaart_bron):
    """Een tweede `define` met dezelfde naam gooit een fout.

    Daar stopt de hele module: de editor eronder wordt dan niet meer
    aangemeld en de kaart komt niet in de kaartkiezer. Dat gebeurt als het
    bestand twee keer geladen wordt — de integratie meldt het aan, en
    iemand heeft het daarnaast ooit zelf als Lovelace-bron toegevoegd.
    """
    for naam in ("stars-card", "stars-card-editor"):
        assert f"customElements.get('{naam}')" in kaart_bron, \
            f"{naam} wordt aangemeld zonder te kijken of hij er al is"
    assert "customCards.some(" in kaart_bron, \
        "de kaart komt dubbel in de kaartkiezer te staan"


# ── de ingebedde catalogus ──────────────────────────────────────────

def test_de_catalogus_zit_er_nog_in(kaart_bron):
    assert "gegenereerd door tools/bouw_catalogus.py" in kaart_bron
    assert "/* ── einde catalogus ── */" in kaart_bron
    for naam in ("CAT_STERREN", "CAT_NAMEN", "CAT_BAYER", "CAT_FIGUREN"):
        gevonden = re.search(rf"const {naam} = '([^']*)'", kaart_bron)
        assert gevonden, f"{naam} ontbreekt of staat er anders in"
        assert gevonden.group(1), f"{naam} is leeg; draai tools/bouw_catalogus.py"


def test_de_sterren_staan_in_blokken_van_elf_tekens(kaart_bron):
    tekst = re.search(r"const CAT_STERREN = '([^']*)'", kaart_bron).group(1)
    stap = int(re.search(r"const STAP = (\d+);", kaart_bron).group(1))
    assert len(tekst) % stap == 0, "de catalogus is afgekapt"
    assert len(tekst) // stap > 1500, "te weinig sterren"
    assert re.fullmatch(r"[0-9a-z]+", tekst), "onverwacht teken in de catalogus"


def test_het_generatiescript_en_de_kaart_gebruiken_dezelfde_markeringen(kaart_bron):
    script = (WORTEL / "tools" / "bouw_catalogus.py").read_text(encoding="utf-8")
    for markering in ("BEGIN", "EINDE"):
        waarde = re.search(rf'^{markering} = "(.*)"$', script, re.M).group(1)
        assert waarde in kaart_bron, f"{markering} uit het script staat niet in de kaart"


# ── kaart en sensor spreken dezelfde taal ───────────────────────────

def test_de_kaart_leest_alleen_attributen_die_de_sensor_zet(kaart_bron):
    """De sensor levert een woordenboek; de kaart pakt daar velden uit.

    Beide kanten worden hier uit de bron gelezen, zodat een hernoeming aan
    één kant meteen opvalt.
    """
    gelezen = set()
    for kop in ("_verwerk(st) {", "_plaats(st) {"):
        gelezen |= set(re.findall(r"\ba\.(\w+)", _blok(kaart_bron, kop)))

    bron = SENSOR.read_text(encoding="utf-8")
    gezet = set(re.findall(r'^\s+"(\w+)":', bron, re.M))

    ontbreekt = gelezen - gezet
    assert not ontbreekt, f"de kaart leest attributen die de sensor niet zet: {ontbreekt}"


def test_de_kaart_kent_de_velden_van_een_satelliet(kaart_bron):
    bron = SENSOR.read_text(encoding="utf-8")
    for veld in ("name", "track", "sunlit"):
        assert f'"{veld}":' in bron, f"sensor.py zet geen {veld} per satelliet"
        assert re.search(rf"\.{veld}\b|\['{veld}'\]", kaart_bron), \
            f"de kaart gebruikt {veld} niet"


def test_de_kaart_kent_de_velden_van_een_passage(kaart_bron):
    bron = SENSOR.read_text(encoding="utf-8")
    blok = _blok(kaart_bron, "function blokSatellieten(")
    for veld in ("start", "end", "max_altitude", "start_azimuth", "end_azimuth"):
        assert f'"{veld}":' in bron, f"sensor.py zet geen {veld} per passage"
        assert f"p.{veld}" in blok or f"{veld}" in blok, \
            f"de kaart toont {veld} niet"


def test_de_kaart_kent_de_velden_van_een_ijkpunt(kaart_bron):
    """Deze namen komen uit kies_ijkpunten en lees_extra_ijkpunten."""
    for veld in ("name", "bearing", "distance_km"):
        assert re.search(rf"l\.{veld}\b", kaart_bron), f"de kaart gebruikt {veld} niet"


# ── de opties van de kaart ──────────────────────────────────────────

KAART_OPTIES = {"entity", "view", "details", "height", "magnitude", "facts",
                "stars", "constellations", "planets", "moon", "sun",
                "satellites", "landmarks"}

# De soorten die je aan en uit kunt zetten: een deelverzameling van
# KAART_OPTIES, in de kaart bijgehouden in ONDERDELEN.
SOORTEN = {"stars", "constellations", "planets", "moon", "sun",
           "satellites", "landmarks"}


def test_setconfig_kent_elke_kaartoptie(kaart_bron):
    blok = _blok(kaart_bron, "setConfig(config) {")
    for optie in KAART_OPTIES:
        assert re.search(rf"^\s+{optie}:", blok, re.M), \
            f"{optie} ontbreekt in setConfig van de kaart"


def test_de_editor_kent_elke_kaartoptie(kaart_bron):
    velden = set(re.findall(
        r"name: '(\w+)',", _blok(kaart_bron, "const VELDEN = [", "[]")))
    assert velden == KAART_OPTIES, f"verschil met de editor: {velden ^ KAART_OPTIES}"


def test_de_readme_beschrijft_elke_kaartoptie():
    tekst = README.read_text(encoding="utf-8")
    for optie in KAART_OPTIES:
        assert f"`{optie}`" in tekst, f"{optie} staat niet in de README"


def test_de_readme_beschrijft_elke_integratieoptie(const):
    tekst = README.read_text(encoding="utf-8")
    labels = json.loads((COMPONENT / "strings.json").read_text(encoding="utf-8"))
    for label in labels["options"]["step"]["init"]["data"].values():
        assert label in tekst, f"de instelling '{label}' staat niet in de README"


def test_elke_soort_staat_in_onderdelen(kaart_bron):
    """ONDERDELEN voedt de knoppen, de standaardwaarden en de tekenlus.

    Staat een soort er niet in, dan krijgt hij geen knop in het venster en
    geen standaardwaarde in `Hemel` — de optie doet dan niets.
    """
    blok = _blok(kaart_bron, "const ONDERDELEN = [", "[]")
    opties = set(re.findall(r"optie: '(\w+)'", blok))
    assert opties == SOORTEN, f"verschil met ONDERDELEN: {opties ^ SOORTEN}"

    sleutels = re.findall(r"sleutel: '(\w+)'", blok)
    assert len(sleutels) == len(SOORTEN), "een sleutel staat er dubbel in"

    # de meeste worden in teken() zelf afgevangen, ijkpunten pas in _horizon
    hemel = _blok(kaart_bron, "class Hemel {")
    for sleutel in sleutels:
        assert f"this.opties.{sleutel}" in hemel, \
            f"Hemel kijkt nergens naar de optie {sleutel}"


def test_de_terugvaleditor_kent_dezelfde_velden(kaart_bron):
    """Zonder ha-form valt de editor terug op een eigen formulier."""
    blok = _blok(kaart_bron, "_teken() {\n    if (!this.shadowRoot || !this._config) return;")
    for optie in KAART_OPTIES:
        assert f'name="{optie}"' in blok, f"{optie} ontbreekt in het eigen formulier"
