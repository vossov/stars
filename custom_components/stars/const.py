"""Gedeelde constanten voor Stars.

Staat apart zodat `config_flow.py`, `__init__.py` en `sensor.py` dezelfde
sleutels en standaardwaarden gebruiken zonder elkaar te importeren.
"""
from __future__ import annotations

DOMAIN = "stars"
NAME = "Stars"

# Gelijk aan "version" in manifest.json; hangt achter de kaart-URL zodat de
# browser na een update de nieuwe versie ophaalt. tests/test_repo.py bewaakt
# dat de twee niet uiteenlopen.
VERSION = "0.1.1"

# De meegeleverde Lovelace-kaart, door de integratie zelf geregistreerd.
KAART_BESTAND = "stars-card.js"
KAART_URL = f"/{DOMAIN}/{KAART_BESTAND}"

# Optiesleutels (opgeslagen in ConfigEntry.options)
CONF_RADIUS_KM = "landmark_radius_km"
CONF_LANDMARK_MAX = "landmark_max"
CONF_EXTRA_LANDMARKS = "extra_landmarks"
CONF_SATELLITES = "satellites"
CONF_PASS_MIN_ALT = "pass_min_altitude"
CONF_PASS_DAYS = "pass_days"
CONF_SCAN_MINUTES = "scan_minutes"

# Standaardwaarden
DEFAULT_RADIUS_KM = 25
# Tien is genoeg om je te oriënteren. Meer werd een rommelige horizon vol
# namen waarvan je de richting toch al wist.
DEFAULT_LANDMARK_MAX = 10
DEFAULT_EXTRA_LANDMARKS = ""
# ISS, Tiangong en Hubble: de drie die je met het blote oog goed ziet en
# die overal ter wereld langskomen.
DEFAULT_SATELLITES = "25544,48274,20580"
DEFAULT_PASS_MIN_ALT = 15
DEFAULT_PASS_DAYS = 3
DEFAULT_SCAN_MINUTES = 10

# Grenzen voor het optiescherm. Ruim genoeg om iets zinnigs in te stellen,
# strak genoeg om Overpass en Celestrak niet te overvragen.
MIN_RADIUS_KM = 2
MAX_RADIUS_KM = 120
MIN_LANDMARK_MAX = 0
MAX_LANDMARK_MAX = 60
MIN_PASS_MIN_ALT = 5
MAX_PASS_MIN_ALT = 80
MIN_PASS_DAYS = 1
MAX_PASS_DAYS = 7
MIN_SCAN_MINUTES = 2
MAX_SCAN_MINUTES = 120

OPTION_DEFAULTS: dict[str, object] = {
    CONF_RADIUS_KM: DEFAULT_RADIUS_KM,
    CONF_LANDMARK_MAX: DEFAULT_LANDMARK_MAX,
    CONF_EXTRA_LANDMARKS: DEFAULT_EXTRA_LANDMARKS,
    CONF_SATELLITES: DEFAULT_SATELLITES,
    CONF_PASS_MIN_ALT: DEFAULT_PASS_MIN_ALT,
    CONF_PASS_DAYS: DEFAULT_PASS_DAYS,
    CONF_SCAN_MINUTES: DEFAULT_SCAN_MINUTES,
}

# Opslag in .storage; de ijkpunten veranderen zelden en de baangegevens
# maar een paar keer per dag, dus die overleven een herstart.
OPSLAG_VERSIE = 1
OPSLAG_IJKPUNTEN = f"{DOMAIN}_ijkpunten"
OPSLAG_TLE = f"{DOMAIN}_tle"

# Hoe lang de opgeslagen gegevens meegaan.
IJKPUNTEN_DAGEN = 30
TLE_UREN = 8

# Ophogen zodra de manier van kiezen verandert: bewaarde ijkpunten uit een
# oudere opzet missen dan velden, en worden opnieuw opgehaald in plaats van
# half getoond.
OPZET_IJKPUNTEN = 2
