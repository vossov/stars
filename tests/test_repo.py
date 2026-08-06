"""Controles op de repo-bestanden die hassfest en HACS in CI valideren.

Deze draaien zonder netwerk en vangen fouten af die anders pas in GitHub
Actions zichtbaar worden.
"""
import json
from pathlib import Path

WORTEL = Path(__file__).parent.parent
COMPONENT = WORTEL / "custom_components" / "stars"
MANIFEST = COMPONENT / "manifest.json"
HACS_JSON = WORTEL / "hacs.json"
STRINGS = COMPONENT / "strings.json"
VERTALINGEN = COMPONENT / "translations"


def _laad(pad):
    return json.loads(pad.read_text(encoding="utf-8"))


# ── manifest.json ───────────────────────────────────────────────────

def test_manifest_sleutels_zijn_gesorteerd():
    """Hassfest eist: domain, name, daarna alfabetisch."""
    sleutels = list(_laad(MANIFEST))
    assert sleutels[:2] == ["domain", "name"]
    rest = sleutels[2:]
    assert rest == sorted(rest), f"niet alfabetisch: {rest}"


def test_manifest_heeft_wat_hacs_vereist():
    """INTEGRATION_MANIFEST_JSON_SCHEMA van HACS."""
    m = _laad(MANIFEST)
    for sleutel in ("codeowners", "documentation", "domain", "issue_tracker",
                    "name", "version"):
        assert sleutel in m, f"manifest mist {sleutel}"
    assert isinstance(m["codeowners"], list)
    assert m["documentation"].startswith("https://")
    assert m["issue_tracker"].startswith("https://")
    assert m["version"]


def test_manifest_domein_klopt_met_de_map(const):
    m = _laad(MANIFEST)
    assert m["domain"] == const.DOMAIN == COMPONENT.name


def test_de_kaart_kan_worden_geserveerd():
    """Zonder deze twee kan __init__.py het statische pad niet aanmelden."""
    m = _laad(MANIFEST)
    for nodig in ("frontend", "http"):
        assert nodig in m.get("dependencies", []), f"dependencies mist {nodig}"


def test_de_kaart_wordt_vroeg_en_met_cache_aangemeld():
    """De twee dingen die "Configuratiefout" op de kaart voorkomen.

    Home Assistant zet de verwijzing naar de kaart in de HTML van een
    pagina op het moment dat die wordt opgevraagd. Gebeurt het aanmelden
    pas als de config entry klaar is, dan mist een pagina die tijdens het
    opstarten geladen wordt die verwijzing — en toont het dashboard
    "Custom element doesn't exist". Vandaar `async_setup`, en vandaar de
    cachekopstukken: zonder die haalt elke frontend-pagina het bestand
    opnieuw op, wat het gat tussen tekenen en aanmelden vergroot.
    """
    bron = (COMPONENT / "__init__.py").read_text(encoding="utf-8")
    assert "async def async_setup(" in bron, \
        "de kaart wordt pas bij de config entry aangemeld, en dat is te laat"
    assert "StaticPathConfig(KAART_URL, str(pad), True)" in bron, \
        "het statische pad wordt zonder cachekopstukken geserveerd"
    assert 'f"{KAART_URL}?v={VERSION}"' in bron, \
        "zonder ?v= houdt de browser na een update de oude kaart"


def test_sgp4_staat_vastgepind():
    """Zonder sgp4 zijn er geen satellieten, en zonder versie geen zekerheid."""
    eisen = _laad(MANIFEST).get("requirements", [])
    assert any(e.startswith("sgp4==") for e in eisen), f"sgp4 ontbreekt in {eisen}"


# ── hacs.json ───────────────────────────────────────────────────────

# HACS_MANIFEST_JSON_SCHEMA weigert onbekende sleutels (PREVENT_EXTRA).
HACS_TOEGESTAAN = {
    "content_in_root", "country", "filename", "hacs", "hide_default_branch",
    "homeassistant", "name", "persistent_directory", "render_readme",
    "zip_release",
}


def test_hacs_json_is_geldig():
    h = _laad(HACS_JSON)
    assert "name" in h, "hacs.json mist de verplichte sleutel 'name'"
    onbekend = set(h) - HACS_TOEGESTAAN
    assert not onbekend, f"onbekende sleutels in hacs.json: {onbekend}"
    if h.get("zip_release"):
        assert h.get("filename"), "zip_release zonder filename"


# ── config flow ─────────────────────────────────────────────────────

def test_config_flow_is_aangemeld():
    """Zonder deze vlag toont HA geen toevoegscherm."""
    assert _laad(MANIFEST).get("config_flow") is True
    assert (COMPONENT / "config_flow.py").exists()


def _sleutelboom(obj, pad=""):
    """Alle sleutelpaden van een geneste dict, voor vergelijking."""
    if not isinstance(obj, dict):
        return {pad}
    uit = set()
    for k, v in obj.items():
        uit |= _sleutelboom(v, f"{pad}.{k}" if pad else k)
    return uit


def test_vertalingen_dekken_dezelfde_sleutels():
    """Een ontbrekende vertaling laat hassfest struikelen en het scherm leeg."""
    verwacht = _sleutelboom(_laad(STRINGS))
    bestanden = sorted(VERTALINGEN.glob("*.json"))
    assert bestanden, "geen vertalingen gevonden"
    assert (VERTALINGEN / "en.json").exists(), "en.json is verplicht"
    for pad in bestanden:
        assert _sleutelboom(_laad(pad)) == verwacht, f"{pad.name} wijkt af van strings.json"


def test_optiescherm_kent_elke_optie(const):
    """Elke optiesleutel heeft een standaardwaarde en een label."""
    labels = set(_laad(STRINGS)["options"]["step"]["init"]["data"])
    sleutels = {v for k, v in vars(const).items()
                if k.startswith("CONF_") and isinstance(v, str)}
    assert sleutels == labels, f"verschil tussen CONF_* en de labels: {sleutels ^ labels}"
    assert set(const.OPTION_DEFAULTS) == sleutels, "OPTION_DEFAULTS dekt niet elke optie"


def test_elke_optie_staat_in_het_schema(flow_mod, const):
    """Een optie zonder veld in de config flow is niet in te stellen."""
    bron = (COMPONENT / "config_flow.py").read_text(encoding="utf-8")
    for naam, waarde in vars(const).items():
        if naam.startswith("CONF_") and isinstance(waarde, str):
            assert naam in bron, f"{naam} ontbreekt in het optieschema"


def test_standaardwaarden_liggen_binnen_de_grenzen(const):
    grenzen = {
        const.CONF_RADIUS_KM: (const.MIN_RADIUS_KM, const.MAX_RADIUS_KM),
        const.CONF_LANDMARK_MAX: (const.MIN_LANDMARK_MAX, const.MAX_LANDMARK_MAX),
        const.CONF_PASS_MIN_ALT: (const.MIN_PASS_MIN_ALT, const.MAX_PASS_MIN_ALT),
        const.CONF_PASS_DAYS: (const.MIN_PASS_DAYS, const.MAX_PASS_DAYS),
        const.CONF_SCAN_MINUTES: (const.MIN_SCAN_MINUTES, const.MAX_SCAN_MINUTES),
    }
    for sleutel, (laag, hoog) in grenzen.items():
        waarde = const.OPTION_DEFAULTS[sleutel]
        assert laag <= waarde <= hoog, f"{sleutel}={waarde} valt buiten [{laag}, {hoog}]"


def test_de_standaardsatellieten_zijn_leesbaar(hemel, const):
    nummers = hemel.parse_satelliet_ids(const.DEFAULT_SATELLITES)
    assert 25544 in nummers, "het ISS hoort er standaard bij te staan"
    assert len(nummers) >= 1


def test_het_optiescherm_valt_terug_op_de_standaard(hemel, const):
    """Onzin in de opslag mag de coordinator niet omver halen."""
    class NepEntry:
        options = {const.CONF_RADIUS_KM: "geen getal",
                   const.CONF_SCAN_MINUTES: None}

    coordinator = hemel.StarsCoordinator.__new__(hemel.StarsCoordinator)
    coordinator.entry = NepEntry()
    assert coordinator._opt(const.CONF_RADIUS_KM) == const.DEFAULT_RADIUS_KM
    assert coordinator._opt(const.CONF_SCAN_MINUTES) == const.DEFAULT_SCAN_MINUTES
    assert coordinator._opt(const.CONF_SATELLITES) == const.DEFAULT_SATELLITES
