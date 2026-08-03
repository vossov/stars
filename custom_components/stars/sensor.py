"""De sensor van Stars.

De kaart tekent de hemel zelf: sterren, planeten, zon en maan zijn pure
wiskunde en horen niet elke tien minuten door een server te worden
uitgerekend. Wat een browser níét goed kan, gebeurt hier:

  * ijkpunten op de horizon — stations, torens, toppen en plaatsen uit
    OpenStreetMap, één keer per maand opgehaald en bewaard, zodat niet
    elke browser Overpass opnieuw lastigvalt;
  * satellieten — baangegevens van Celestrak, met sgp4 doorgerekend tot
    een spoor voor de komende twee uur en een lijst zichtbare passages.

Alles degradeert netjes. Valt Overpass uit, dan blijven de ijkpunten leeg
en tekent de kaart de horizon zonder namen. Valt Celestrak uit, dan
verdwijnen de satellieten en blijft de rest staan. Er wordt niets
verzonnen: geen geraden posities, geen passages zonder baangegevens.
"""
from __future__ import annotations

import asyncio
import logging
import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import aiohttp

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)

from .const import (
    CONF_EXTRA_LANDMARKS,
    CONF_LANDMARK_MAX,
    CONF_PASS_DAYS,
    CONF_PASS_MIN_ALT,
    CONF_RADIUS_KM,
    CONF_SATELLITES,
    CONF_SCAN_MINUTES,
    DOMAIN,
    IJKPUNTEN_DAGEN,
    NAME,
    OPSLAG_IJKPUNTEN,
    OPSLAG_TLE,
    OPSLAG_VERSIE,
    OPTION_DEFAULTS,
    OPZET_IJKPUNTEN,
    TLE_UREN,
    VERSION,
)

_LOGGER = logging.getLogger(__name__)

AGENT = f"HomeAssistant-stars/{VERSION} (+https://github.com/vossov/stars)"

# Overpass draait op vrijwilligerswerk. We vragen hooguit één keer per
# maand iets, en dan nog met een tweede adres als het eerste plat ligt.
OVERPASS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)
CELESTRAK = "https://celestrak.org/NORAD/elements/gp.php"
# 'visual' zijn de satellieten die met het blote oog te zien zijn,
# 'stations' de bemande stations. Samen dekken ze wat mensen willen zien.
CELESTRAK_GROEPEN = ("visual", "stations")

AARDSTRAAL_KM = 6378.137
AFPLATTING = 1 / 298.257223563
E2 = AFPLATTING * (2 - AFPLATTING)

# Een passage telt vanaf tien graden: lager sta je meestal tegen daken en
# bomen aan te kijken.
HORIZON_GRAAD = 10.0
# De waarnemer moet in het donker staan, anders zie je niets.
DONKER_GRAAD = -6.0

SPOOR_UREN = 2
SPOOR_STAP_S = 20
PASSAGE_STAP_S = 60

D2R = math.pi / 180
R2D = 180 / math.pi


# ══ pure rekenfuncties ═══════════════════════════════════════════════
# Alles hieronder werkt zonder Home Assistant en zonder netwerk, en wordt
# in tests/ los gecontroleerd.


def afstand_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Grootcirkelafstand over een bolvormige aarde."""
    p1, p2 = lat1 * D2R, lat2 * D2R
    dp = (lat2 - lat1) * D2R
    dl = (lon2 - lon1) * D2R
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0088 * math.asin(min(1.0, math.sqrt(a)))


def peiling(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Ware peiling van het eerste naar het tweede punt, in graden."""
    p1, p2 = lat1 * D2R, lat2 * D2R
    dl = (lon2 - lon1) * D2R
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.atan2(x, y) * R2D + 360) % 360


def juliaanse_dag(moment: datetime) -> float:
    """Juliaanse dag uit een moment met tijdzone."""
    return moment.timestamp() / 86400.0 + 2440587.5


def gmst_rad(jd: float) -> float:
    """Greenwich-sterrentijd in radialen."""
    t = (jd - 2451545.0) / 36525.0
    graden = (
        280.46061837
        + 360.98564736629 * (jd - 2451545.0)
        + 0.000387933 * t * t
        - t * t * t / 38710000.0
    )
    return ((graden % 360) + 360) % 360 * D2R


def zon_ra_dec(jd: float) -> tuple[float, float, float]:
    """Rechte klimming, declinatie (graden) en afstand (km) van de zon."""
    n = jd - 2451545.0
    L = (280.460 + 0.9856474 * n) % 360
    g = ((357.528 + 0.9856003 * n) % 360) * D2R
    lam = (L + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)) * D2R
    eps = 23.4392911 * D2R
    ra = (math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam)) * R2D + 360) % 360
    dec = math.asin(math.sin(eps) * math.sin(lam)) * R2D
    ae = 1.00014 - 0.01671 * math.cos(g) - 0.00014 * math.cos(2 * g)
    return ra, dec, ae * 149597870.7


def zon_hoogte(jd: float, lat: float, lon: float) -> float:
    """Hoogte van de zon boven de horizon, in graden."""
    ra, dec, _ = zon_ra_dec(jd)
    lst = (gmst_rad(jd) * R2D + lon + 360) % 360
    ha = (((lst - ra) + 360) % 360) * D2R
    d, p = dec * D2R, lat * D2R
    sin_alt = math.sin(d) * math.sin(p) + math.cos(d) * math.cos(p) * math.cos(ha)
    return math.asin(max(-1.0, min(1.0, sin_alt))) * R2D


def hemeltoestand(zon_alt: float) -> str:
    """Hoe donker het is, in woorden. Dit is de toestand van de sensor."""
    if zon_alt > -0.833:
        return "Dag"
    if zon_alt > -6:
        return "Burgerlijke schemering"
    if zon_alt > -12:
        return "Nautische schemering"
    if zon_alt > -18:
        return "Astronomische schemering"
    return "Nacht"


def zon_eci(jd: float) -> tuple[float, float, float]:
    """Zonvector in het equatoriale stelsel, in kilometers."""
    ra, dec, r = zon_ra_dec(jd)
    ra_r, dec_r = ra * D2R, dec * D2R
    return (
        r * math.cos(dec_r) * math.cos(ra_r),
        r * math.cos(dec_r) * math.sin(ra_r),
        r * math.sin(dec_r),
    )


def waarnemer_ecef(lat: float, lon: float, hoogte_m: float) -> tuple[float, float, float]:
    """Positie van de waarnemer op de ellipsoïde (WGS84), in kilometers."""
    p, l = lat * D2R, lon * D2R
    h = (hoogte_m or 0.0) / 1000.0
    n = AARDSTRAAL_KM / math.sqrt(1 - E2 * math.sin(p) ** 2)
    return (
        (n + h) * math.cos(p) * math.cos(l),
        (n + h) * math.cos(p) * math.sin(l),
        (n * (1 - E2) + h) * math.sin(p),
    )


def teme_naar_ecef(r: tuple[float, float, float], jd: float) -> tuple[float, float, float]:
    """Draai van het satellietstelsel naar een aardvast stelsel.

    Poolbeweging wordt weggelaten; die is enkele tientallen meters en
    verdwijnt volledig in de onnauwkeurigheid van de baangegevens zelf.
    """
    th = gmst_rad(jd)
    c, s = math.cos(th), math.sin(th)
    return (r[0] * c + r[1] * s, -r[0] * s + r[1] * c, r[2])


def topocentrisch(
    r_ecef: tuple[float, float, float],
    lat: float,
    lon: float,
    hoogte_m: float,
) -> tuple[float, float, float]:
    """Hoogte, azimut (graden) en afstand (km) vanaf de waarnemer."""
    ox, oy, oz = waarnemer_ecef(lat, lon, hoogte_m)
    dx, dy, dz = r_ecef[0] - ox, r_ecef[1] - oy, r_ecef[2] - oz
    p, l = lat * D2R, lon * D2R
    sp, cp, sl, cl = math.sin(p), math.cos(p), math.sin(l), math.cos(l)
    oost = -sl * dx + cl * dy
    noord = -sp * cl * dx - sp * sl * dy + cp * dz
    omhoog = cp * cl * dx + cp * sl * dy + sp * dz
    afstand = math.sqrt(dx * dx + dy * dy + dz * dz)
    alt = math.asin(max(-1.0, min(1.0, omhoog / afstand))) * R2D if afstand else 0.0
    az = (math.atan2(oost, noord) * R2D + 360) % 360
    return alt, az, afstand


def in_zonlicht(r_eci: tuple[float, float, float], jd: float) -> bool:
    """Staat de satelliet in de zon, of in de schaduw van de aarde?

    Cilindrische benadering: geen halfschaduw, geen afplatting. Vlak bij
    de schaduwrand kan dit er dus naast zitten; midden in een passage
    niet.
    """
    zx, zy, zz = zon_eci(jd)
    lengte = math.sqrt(zx * zx + zy * zy + zz * zz) or 1.0
    sx, sy, sz = zx / lengte, zy / lengte, zz / lengte
    proj = r_eci[0] * sx + r_eci[1] * sy + r_eci[2] * sz
    if proj > 0:
        return True                       # aan de zonzijde van de aarde
    px = r_eci[0] - proj * sx
    py = r_eci[1] - proj * sy
    pz = r_eci[2] - proj * sz
    return math.sqrt(px * px + py * py + pz * pz) > AARDSTRAAL_KM


# ── Overpass ────────────────────────────────────────────────────────

# Wat een ijkpunt bruikbaar maakt is niet wát het is, maar of je het van
# je stoep af ziet staan. Een station op een kilometer gaat schuil achter
# de huizen; een mast op vijftien kilometer steekt boven de daken uit.
# Daarom wordt er in de eerste plaats op hoekhoogte gekozen, en pas als
# die onbekend is op deze soorten.
#
# Het gewicht geldt alleen voor die terugval. Dorpen, haltes, monumenten
# en uitzichtpunten staan er niet meer tussen: dat zijn richtingen, geen
# herkenningspunten.
SOORTEN: tuple[tuple[str, str, str, int], ...] = (
    ("natural", "^(peak|volcano)$", "top", 90),
    ("man_made", "^(lighthouse)$", "vuurtoren", 85),
    ("man_made", "^(tower|communications_tower|mast)$", "toren", 80),
    ("man_made", "^(chimney)$", "schoorsteen", 75),
    ("man_made", "^(water_tower)$", "watertoren", 70),
    ("man_made", "^(windmill|obelisk)$", "bouwwerk", 60),
    ("building", "^(church|cathedral|chapel)$", "kerk", 55),
    ("historic", "^(castle)$", "kasteel", 50),
    # Stations en plaatsnamen blijven als bodem in de lijst staan: in een
    # vlakke, boomrijke omgeving is een richting beter dan niets.
    ("railway", "^(station)$", "station", 25),
    ("place", "^(city)$", "stad", 20),
    ("place", "^(town)$", "plaats", 15),
)

# Alleen deze soorten worden op hun ware hoogte gezet als OpenStreetMap
# die kent; bij een station zegt de hoogte van het gebouw niets.
HOOG_GENOEG_OM_TE_ZIEN = {"top", "vuurtoren", "toren", "schoorsteen",
                          "watertoren", "bouwwerk", "kerk", "kasteel"}

# Onder deze hoekhoogte staat iets niet op je skyline. Een tiende graad is
# zes boogminuten: nog goed te zien, maar minder is een speldenknop.
MIN_HOEKHOOGTE = 0.1

# De aarde kromt weg onder de horizon, en de dampkring buigt het licht een
# stukje terug. Bij de gebruikelijke refractiefactor 1,13 daalt een punt op
# afstand d met d²/(2·1,13·R) — op 25 km is dat al 43 meter, genoeg om een
# lage toren volledig achter de horizon te laten verdwijnen.
KROMMING = 2 * 1.13 * 6371000.0

# Acht sectoren van vijfenveertig graden. Ruimer dan de vierentwintig van
# eerder, want er worden er nu veel minder getoond en dan is spreiding over
# de windstreken genoeg.
SECTOR_GRADEN = 45


def _meters(waarde) -> float | None:
    """Een lengte uit een OSM-tag, in meters. Onleesbaar geeft None terug."""
    if waarde is None:
        return None
    tekst = str(waarde).strip().replace(",", ".")
    if not tekst:
        return None
    getal = re.match(r"^-?\d+(?:\.\d+)?", tekst)
    if not getal:
        return None
    meters = float(getal.group(0))
    rest = tekst[getal.end():].strip().lower()
    if rest.startswith("'") or rest.startswith("ft") or rest.startswith("feet"):
        meters *= 0.3048
    elif rest and not rest.startswith("m"):
        return None                       # onbekende eenheid: niet gokken
    return meters


def hoekhoogte(top_m: float, waarnemer_m: float, afstand_m: float) -> float | None:
    """Hoe hoog iets boven de horizon uitsteekt, in graden.

    De kromming van de aarde en de refractie zitten erin verwerkt, zodat
    iets wat in werkelijkheid achter de horizon wegvalt ook een negatieve
    hoek krijgt.
    """
    if afstand_m <= 0:
        return None
    daling = afstand_m * afstand_m / KROMMING
    zichtbaar = top_m - waarnemer_m - daling
    return math.atan2(zichtbaar, afstand_m) * R2D


def bouw_overpass_query(lat: float, lon: float, straal_m: int) -> str:
    """De Overpass-vraag om alles met een naam binnen de straal."""
    regels = []
    for sleutel, patroon, _soort, _gewicht in SOORTEN:
        for vorm in ("node", "way"):
            if vorm == "way" and sleutel in ("place", "railway"):
                continue          # plaatsen en stations staan als knoop
            if vorm == "node" and sleutel == "building":
                continue          # een gebouw is altijd een vlak
            regels.append(
                f'  {vorm}(around:{straal_m},{lat:.5f},{lon:.5f})'
                f'["{sleutel}"~"{patroon}"]["name"];'
            )
    binnenwerk = "\n".join(regels)
    # `out center` geeft knopen hun eigen coördinaten en wegen hun
    # middelpunt, in beide gevallen met de tags erbij
    return f"[out:json][timeout:90];\n(\n{binnenwerk}\n);\nout center;"


def verwerk_overpass(
    data: dict, lat: float, lon: float, waarnemer_m: float = 0.0
) -> list[dict]:
    """Zet het antwoord van Overpass om in ijkpunten.

    Elk punt krijgt zijn peiling, zijn afstand, en waar de gegevens het
    toelaten zijn hoekhoogte. Wat aantoonbaar achter de horizon wegvalt
    wordt weggelaten; wat geen hoogte in de gegevens heeft blijft staan als
    richting, want niet weten is iets anders dan weten dat het niet zichtbaar
    is.
    """
    uit: dict[str, dict] = {}
    for element in (data or {}).get("elements", []):
        tags = element.get("tags") or {}
        naam = (tags.get("name") or "").strip()
        if not naam:
            continue

        elat = element.get("lat")
        elon = element.get("lon")
        if elat is None or elon is None:
            midden = element.get("center") or {}
            elat, elon = midden.get("lat"), midden.get("lon")
        if elat is None or elon is None:
            continue

        soort, gewicht = "", 0
        for sleutel, patroon, naam_soort, punt in SOORTEN:
            waarde = tags.get(sleutel)
            if waarde and re.match(patroon, str(waarde)) and punt > gewicht:
                soort, gewicht = naam_soort, punt
        if not gewicht:
            continue

        d = afstand_km(lat, lon, float(elat), float(elon))
        if d < 0.05:
            continue                      # je eigen huis is geen ijkpunt

        hoek = None
        if soort in HOOG_GENOEG_OM_TE_ZIEN:
            zee = _meters(tags.get("ele"))
            boven_grond = _meters(tags.get("height") or tags.get("building:height"))
            top = None
            if zee is not None and boven_grond is not None:
                top = zee + boven_grond
            elif zee is not None:
                top = zee                 # een bergtop: ele ís de top
            elif boven_grond is not None:
                # hoogte boven de grond, en die grond kennen we niet; de
                # aanname is dat hij op onze hoogte ligt
                top = waarnemer_m + boven_grond
            if top is not None:
                hoek = hoekhoogte(top, waarnemer_m, d * 1000.0)
                if hoek < MIN_HOEKHOOGTE:
                    continue              # aantoonbaar niet te zien
                hoek = round(hoek, 3)

        # Wat je kunt zien gaat vóór; daarbinnen wint wat het hoogst
        # uitsteekt. Zonder hoogtegegeven telt de soort, en dan liever iets
        # ver weg, want dat staat eerder op de skyline dan iets om de hoek.
        laag = 0 if hoek is not None else 1
        score = hoek if hoek is not None else gewicht + min(d / 10.0, 5.0)

        bestaand = uit.get(naam)
        if bestaand and (bestaand["_laag"], -bestaand["_score"]) <= (laag, -score):
            continue
        uit[naam] = {
            "name": naam,
            "lat": round(float(elat), 6),
            "lon": round(float(elon), 6),
            "kind": soort,
            "bearing": round(peiling(lat, lon, float(elat), float(elon)), 2),
            "distance_km": round(d, 2),
            "elevation_deg": hoek,
            "_laag": laag,
            "_score": score,
        }
    return list(uit.values())


VELDEN_IJKPUNT = ("name", "lat", "lon", "kind", "bearing", "distance_km",
                  "elevation_deg")


def kies_ijkpunten(kandidaten: list[dict], maximum: int) -> list[dict]:
    """Kies een handzame verdeling rondom het kompas.

    Acht sectoren, per ronde uit elke sector het beste punt. Zonder die
    spreiding komt alles uit de richting van de dichtstbijzijnde stad en
    blijft de rest van de horizon leeg — maar binnen een ronde gaat het
    best zichtbare punt vóór, zodat een laag maximum niet gewoon de eerste
    sectoren van het kompas pakt.
    """
    if maximum <= 0 or not kandidaten:
        return []

    def rang(p):
        # eerst wat je kunt zien, dan wat het hoogst uitsteekt
        return (p.get("_laag", 1), -p.get("_score", 0), p["distance_km"])

    sectoren: dict[int, list[dict]] = {}
    for k in kandidaten:
        sector = int(k["bearing"] // SECTOR_GRADEN) % (360 // SECTOR_GRADEN)
        sectoren.setdefault(sector, []).append(k)
    for lijst in sectoren.values():
        lijst.sort(key=rang)

    uit: list[dict] = []
    ronde = 0
    while len(uit) < maximum:
        deze_ronde = [lijst[ronde] for lijst in sectoren.values() if ronde < len(lijst)]
        if not deze_ronde:
            break
        deze_ronde.sort(key=rang)
        uit.extend(deze_ronde[:maximum - len(uit)])
        ronde += 1

    uit.sort(key=lambda x: x["bearing"])
    return [{s: p[s] for s in VELDEN_IJKPUNT} for p in uit]


def lees_extra_ijkpunten(tekst: str, lat: float, lon: float) -> list[dict]:
    """Eigen ijkpunten uit de instellingen: `naam; breedte; lengte` per regel.

    Een regel die niet klopt wordt overgeslagen en gelogd; de rest blijft
    gewoon werken.
    """
    uit: list[dict] = []
    for regel in (tekst or "").replace("\r", "\n").split("\n"):
        regel = regel.strip()
        if not regel or regel.startswith("#"):
            continue
        delen = [d.strip() for d in re.split(r"[;,\t]", regel) if d.strip()]
        if len(delen) < 3:
            _LOGGER.warning("IJkpunt overgeslagen, verwacht 'naam; breedte; lengte': %s", regel)
            continue
        naam = delen[0]
        try:
            plat, plon = float(delen[1]), float(delen[2])
        except ValueError:
            _LOGGER.warning("IJkpunt overgeslagen, onleesbare coördinaten: %s", regel)
            continue
        if not (-90 <= plat <= 90 and -180 <= plon <= 180):
            _LOGGER.warning("IJkpunt overgeslagen, coördinaten buiten bereik: %s", regel)
            continue
        uit.append({
            "name": naam,
            "lat": plat,
            "lon": plon,
            "kind": "eigen",
            "bearing": round(peiling(lat, lon, plat, plon), 2),
            "distance_km": round(afstand_km(lat, lon, plat, plon), 2),
            # zonder hoogte in de opgave staat een eigen ijkpunt op de
            # horizonlijn, net als een punt waarvan OSM de hoogte niet kent
            "elevation_deg": None,
        })
    return uit


# ── Celestrak ───────────────────────────────────────────────────────


def parse_satelliet_ids(tekst: str) -> list[int]:
    """NORAD-nummers uit de instellingen; onzin valt eruit."""
    uit: list[int] = []
    for stuk in re.split(r"[^0-9]+", tekst or ""):
        if not stuk:
            continue
        nummer = int(stuk)
        if 1 <= nummer <= 999999 and nummer not in uit:
            uit.append(nummer)
    return uit


def parse_tle(tekst: str) -> dict[int, dict[str, str]]:
    """Drieregelige TLE-tekst naar baangegevens per NORAD-nummer.

    Celestrak levert per satelliet een naamregel met daaronder de twee
    baanregels. Loopt de tekst niet in de pas — een foutmelding ertussen,
    een afgekapt bestand — dan schuift de lezer één regel op tot het weer
    klopt, in plaats van de rest weg te gooien.
    """
    regels = [r.rstrip() for r in (tekst or "").splitlines() if r.strip()]
    uit: dict[int, dict[str, str]] = {}
    i = 0
    while i + 2 < len(regels):
        naam, een, twee = regels[i], regels[i + 1], regels[i + 2]
        if not (een.startswith("1 ") and twee.startswith("2 ")):
            i += 1
            continue
        try:
            norad = int(een[2:7])
        except ValueError:
            i += 3
            continue
        uit[norad] = {"name": naam.strip(), "line1": een, "line2": twee}
        i += 3
    return uit


def _jd_fr(moment: datetime) -> tuple[float, float]:
    """Juliaanse dag gesplitst in dag en breuk, zoals sgp4 het wil."""
    jd = juliaanse_dag(moment)
    dag = math.floor(jd - 0.5) + 0.5
    return dag, jd - dag


def satellietbaan(
    satrec,
    start: datetime,
    einde: datetime,
    stap_s: int,
    lat: float,
    lon: float,
    hoogte_m: float,
) -> list[tuple[datetime, float, float, float, bool]]:
    """Doorloopt de baan en geeft per stap tijd, hoogte, azimut, afstand, zonlicht."""
    uit = []
    moment = start
    while moment <= einde:
        jd, fr = _jd_fr(moment)
        fout, r, _v = satrec.sgp4(jd, fr)
        if fout == 0:
            jd_totaal = jd + fr
            alt, az, afstand = topocentrisch(teme_naar_ecef(r, jd_totaal), lat, lon, hoogte_m)
            uit.append((moment, alt, az, afstand, in_zonlicht(r, jd_totaal)))
        moment += timedelta(seconds=stap_s)
    return uit


def zoek_passages(
    baan: list[tuple[datetime, float, float, float, bool]],
    lat: float,
    lon: float,
    min_hoogte: float,
) -> list[dict]:
    """Zichtbare passages uit een doorgerekende baan.

    Zichtbaar wil zeggen: hoog genoeg boven de horizon, de satelliet in
    het zonlicht, en de waarnemer in het donker. Een passage die daar
    niet aan voldoet wordt niet vermeld — je zou hem toch niet zien.
    """
    passages: list[dict] = []
    huidig: list[tuple[datetime, float, float, float, bool]] = []

    for punt in baan + [None]:
        boven = punt is not None and punt[1] >= HORIZON_GRAAD
        if boven:
            huidig.append(punt)
            continue
        if not huidig:
            continue

        top = max(huidig, key=lambda p: p[1])
        zon = zon_hoogte(juliaanse_dag(top[0]), lat, lon)
        zichtbaar = top[1] >= min_hoogte and top[4] and zon < DONKER_GRAAD
        if zichtbaar:
            passages.append({
                "start": huidig[0][0].isoformat(),
                "max_time": top[0].isoformat(),
                "end": huidig[-1][0].isoformat(),
                "max_altitude": round(top[1], 1),
                "start_azimuth": round(huidig[0][2], 1),
                "end_azimuth": round(huidig[-1][2], 1),
                "distance_km": round(top[3]),
            })
        huidig = []

    return passages


# ══ de coordinator ═══════════════════════════════════════════════════


class StarsCoordinator(DataUpdateCoordinator):
    """Haalt de ijkpunten en de baangegevens op en rekent ze door."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        super().__init__(
            hass,
            _LOGGER,
            name=NAME,
            update_interval=timedelta(minutes=self._opt(CONF_SCAN_MINUTES)),
        )
        self._ijk_opslag = Store(hass, OPSLAG_VERSIE, OPSLAG_IJKPUNTEN)
        self._tle_opslag = Store(hass, OPSLAG_VERSIE, OPSLAG_TLE)
        self._ijkpunten: list[dict] | None = None
        self._ijk_bron = ""
        self._ijk_moment: str | None = None
        self._tle: dict[int, dict[str, str]] = {}
        self._tle_moment: str | None = None

    def _opt(self, sleutel: str):
        """Eén optie, met de standaardwaarde als terugval bij onzin."""
        waarde = dict(self.entry.options).get(sleutel, OPTION_DEFAULTS[sleutel])
        standaard = OPTION_DEFAULTS[sleutel]
        if isinstance(standaard, int) and not isinstance(waarde, bool):
            try:
                return int(waarde)
            except (TypeError, ValueError):
                return standaard
        if isinstance(standaard, str):
            return str(waarde) if waarde is not None else standaard
        return waarde

    # ── ijkpunten ───────────────────────────────────────────────────

    async def _laad_ijkpunten(self, lat: float, lon: float, hoogte: float) -> None:
        """Uit de opslag, of anders bij Overpass."""
        straal = int(self._opt(CONF_RADIUS_KM))
        if self._ijkpunten is None:
            bewaard = await self._ijk_opslag.async_load() or {}
            if self._bruikbaar(bewaard, lat, lon, straal):
                self._ijkpunten = bewaard.get("punten") or []
                self._ijk_bron = bewaard.get("bron", "")
                self._ijk_moment = bewaard.get("moment")
                return
            self._ijkpunten = []

        if self._ijk_moment and self._vers(self._ijk_moment, IJKPUNTEN_DAGEN * 24):
            return

        punten, bron = await self._haal_overpass(lat, lon, straal, hoogte)
        if punten is None:
            return                        # mislukt: houd wat we hadden

        nu = datetime.now(timezone.utc).isoformat()
        self._ijkpunten = punten
        self._ijk_bron = bron
        self._ijk_moment = nu
        await self._ijk_opslag.async_save({
            "lat": round(lat, 4), "lon": round(lon, 4), "straal": straal,
            "opzet": OPZET_IJKPUNTEN,
            "punten": punten, "bron": bron, "moment": nu,
        })

    @staticmethod
    def _bruikbaar(bewaard: dict, lat: float, lon: float, straal: int) -> bool:
        """Slaat de opslag nog op deze plek, deze straal en deze opzet?"""
        if not bewaard or bewaard.get("straal") != straal:
            return False
        if bewaard.get("opzet") != OPZET_IJKPUNTEN:
            # de manier van kiezen is veranderd; oude punten missen velden
            return False
        try:
            verschoven = afstand_km(lat, lon, float(bewaard["lat"]), float(bewaard["lon"]))
        except (KeyError, TypeError, ValueError):
            return False
        # binnen een kilometer verschuift de horizon niet merkbaar
        return verschoven < 1.0

    @staticmethod
    def _vers(moment_iso: str, uren: float) -> bool:
        try:
            toen = datetime.fromisoformat(moment_iso)
        except (TypeError, ValueError):
            return False
        if toen.tzinfo is None:
            toen = toen.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) - toen < timedelta(hours=uren)

    async def _haal_overpass(
        self, lat: float, lon: float, straal_km: int, hoogte: float
    ) -> tuple[list[dict] | None, str]:
        """Vraagt Overpass om alles met een naam in de buurt."""
        vraag = bouw_overpass_query(lat, lon, straal_km * 1000)
        sessie = async_get_clientsession(self.hass)
        for adres in OVERPASS:
            try:
                async with asyncio.timeout(120):
                    async with sessie.post(
                        adres, data=vraag.encode("utf-8"),
                        headers={"User-Agent": AGENT},
                    ) as antwoord:
                        if antwoord.status != 200:
                            _LOGGER.debug("Overpass %s gaf %s", adres, antwoord.status)
                            continue
                        data = await antwoord.json(content_type=None)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
                _LOGGER.debug("Overpass %s mislukt: %s", adres, err)
                continue

            kandidaten = verwerk_overpass(data, lat, lon, hoogte)
            gekozen = kies_ijkpunten(kandidaten, int(self._opt(CONF_LANDMARK_MAX)))
            met_hoogte = sum(1 for p in gekozen if p["elevation_deg"] is not None)
            _LOGGER.info(
                "%s bruikbare ijkpunten binnen %s km, %s getoond waarvan %s "
                "op ware hoogte",
                len(kandidaten), straal_km, len(gekozen), met_hoogte,
            )
            return gekozen, "OpenStreetMap via Overpass"

        _LOGGER.warning("Overpass niet bereikbaar; de horizon blijft zonder namen")
        return None, ""

    # ── satellieten ─────────────────────────────────────────────────

    async def _laad_tle(self, gevraagd: list[int]) -> None:
        """Baangegevens uit de opslag, of anders bij Celestrak."""
        if not gevraagd:
            self._tle = {}
            return

        if not self._tle:
            bewaard = await self._tle_opslag.async_load() or {}
            self._tle = {int(k): v for k, v in (bewaard.get("tle") or {}).items()}
            self._tle_moment = bewaard.get("moment")

        compleet = all(n in self._tle for n in gevraagd)
        if compleet and self._tle_moment and self._vers(self._tle_moment, TLE_UREN):
            return

        sessie = async_get_clientsession(self.hass)
        nieuw: dict[int, dict[str, str]] = {}
        for groep in CELESTRAK_GROEPEN:
            tekst = await self._haal_tekst(
                sessie, CELESTRAK, {"GROUP": groep, "FORMAT": "tle"}
            )
            if tekst:
                nieuw.update(parse_tle(tekst))

        # wat niet in een groep zat, per nummer opvragen
        for nummer in gevraagd:
            if nummer in nieuw:
                continue
            tekst = await self._haal_tekst(
                sessie, CELESTRAK, {"CATNR": str(nummer), "FORMAT": "tle"}
            )
            if tekst:
                nieuw.update(parse_tle(tekst))

        if not nieuw:
            _LOGGER.warning("Celestrak niet bereikbaar; satellieten blijven weg")
            return

        self._tle = {**self._tle, **nieuw}
        self._tle_moment = datetime.now(timezone.utc).isoformat()
        # alleen bewaren wat gevraagd is; de hele 'visual'-groep hoeft niet
        # in .storage te blijven staan
        await self._tle_opslag.async_save({
            "tle": {str(n): self._tle[n] for n in gevraagd if n in self._tle},
            "moment": self._tle_moment,
        })

    async def _haal_tekst(self, sessie, adres: str, params: dict) -> str | None:
        try:
            async with asyncio.timeout(60):
                async with sessie.get(
                    adres, params=params, headers={"User-Agent": AGENT}
                ) as antwoord:
                    if antwoord.status != 200:
                        _LOGGER.debug("%s gaf %s", adres, antwoord.status)
                        return None
                    return await antwoord.text()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            _LOGGER.debug("%s mislukt: %s", adres, err)
            return None

    def _reken_satellieten(
        self, gevraagd: list[int], lat: float, lon: float, hoogte_m: float
    ) -> tuple[list[dict], list[dict]]:
        """Spoor en passages; draait in een aparte draad, want sgp4 blokkeert."""
        try:
            from sgp4.api import Satrec
        except ImportError:
            _LOGGER.warning("Het pakket sgp4 ontbreekt; satellieten blijven weg")
            return [], []

        nu = datetime.now(timezone.utc)
        min_hoogte = float(self._opt(CONF_PASS_MIN_ALT))
        dagen = int(self._opt(CONF_PASS_DAYS))

        satellieten: list[dict] = []
        passages: list[dict] = []

        for nummer in gevraagd:
            gegevens = self._tle.get(nummer)
            if not gegevens:
                continue
            try:
                satrec = Satrec.twoline2rv(gegevens["line1"], gegevens["line2"])
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Baangegevens van %s onbruikbaar: %s", nummer, err)
                continue

            spoor_baan = satellietbaan(
                satrec, nu, nu + timedelta(hours=SPOOR_UREN), SPOOR_STAP_S,
                lat, lon, hoogte_m,
            )
            # alleen wat boven de horizon staat; de kaart springt over de
            # gaten heen en tekent er niets
            spoor = [
                [int(p[0].timestamp()), round(p[1], 2), round(p[2], 2)]
                for p in spoor_baan if p[1] > -2
            ]

            nu_punt = spoor_baan[0] if spoor_baan else None
            satellieten.append({
                "name": gegevens["name"] or f"NORAD {nummer}",
                "norad": nummer,
                "altitude": round(nu_punt[1], 1) if nu_punt else None,
                "azimuth": round(nu_punt[2], 1) if nu_punt else None,
                "distance_km": round(nu_punt[3]) if nu_punt else None,
                "sunlit": bool(nu_punt[4]) if nu_punt else None,
                "track": spoor,
            })

            passage_baan = satellietbaan(
                satrec, nu, nu + timedelta(days=dagen), PASSAGE_STAP_S,
                lat, lon, hoogte_m,
            )
            for passage in zoek_passages(passage_baan, lat, lon, min_hoogte):
                passage["name"] = gegevens["name"] or f"NORAD {nummer}"
                passage["norad"] = nummer
                passages.append(passage)

        passages.sort(key=lambda p: p["start"])
        return satellieten, passages

    # ── de ronde zelf ───────────────────────────────────────────────

    async def _async_update_data(self) -> dict[str, Any]:
        config = self.hass.config
        lat, lon = config.latitude, config.longitude
        hoogte = getattr(config, "elevation", 0) or 0

        if not lat and not lon:
            _LOGGER.warning(
                "Home Assistant heeft geen locatie; zonder plaats valt er "
                "niets te berekenen"
            )
            return {"latitude": None, "longitude": None, "toestand": "Onbekend"}

        await self._laad_ijkpunten(lat, lon, hoogte)

        gevraagd = parse_satelliet_ids(self._opt(CONF_SATELLITES))
        await self._laad_tle(gevraagd)
        satellieten, passages = await self.hass.async_add_executor_job(
            self._reken_satellieten, gevraagd, lat, lon, hoogte
        )

        ijkpunten = list(self._ijkpunten or [])
        ijkpunten += lees_extra_ijkpunten(self._opt(CONF_EXTRA_LANDMARKS), lat, lon)
        ijkpunten.sort(key=lambda p: p["bearing"])

        alt = zon_hoogte(juliaanse_dag(datetime.now(timezone.utc)), lat, lon)
        return {
            "latitude": round(lat, 6),
            "longitude": round(lon, 6),
            "elevation": hoogte,
            "location_name": config.location_name,
            "toestand": hemeltoestand(alt),
            "sun_altitude": round(alt, 2),
            "landmarks": ijkpunten,
            "landmarks_source": self._ijk_bron,
            "landmarks_updated": self._ijk_moment,
            "satellites": satellieten,
            "passes": passages,
            "tle_updated": self._tle_moment,
        }


# ══ de entiteit ══════════════════════════════════════════════════════


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Zet de ene sensor neer die deze integratie levert."""
    coordinator = StarsCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    async_add_entities([StarsSensor(coordinator, entry)])


class StarsSensor(CoordinatorEntity, SensorEntity):
    """De toestand van de hemel, met alles wat de kaart nodig heeft."""

    _attr_has_entity_name = False
    _attr_icon = "mdi:star-four-points-outline"

    def __init__(self, coordinator: StarsCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_name = NAME
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}"

    @property
    def native_value(self) -> str | None:
        """Dag, schemering of nacht — laag genoeg van frequentie voor de
        geschiedenis, en bruikbaar in een automatisering."""
        return (self.coordinator.data or {}).get("toestand")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        gegevens = dict(self.coordinator.data or {})
        gegevens.pop("toestand", None)
        return gegevens
