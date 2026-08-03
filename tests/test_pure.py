"""Controles op de rekenfuncties in sensor.py.

Er wordt geen netwerk gebruikt en niets uit deze code zelf als
waarheid genomen: de verwachtingen komen uit de meetkunde (een straal die
je kunt narekenen, een hoek die per definitie klopt) of uit natuurkundige
wetten (de derde wet van Kepler).
"""
import math
from datetime import datetime, timedelta, timezone

import pytest

UTRECHT = (52.105, 5.045)


# ── afstand en peiling ──────────────────────────────────────────────

def test_afstand_langs_de_evenaar(hemel):
    """Eén graad is ruim 111 km.

    De berekening gaat uit van een bol met de gemiddelde straal, niet van
    de ellipsoïde; op de evenaar geeft dat 111,19 km waar de werkelijke
    waarde 111,32 km is. Dat verschil van een tiende procent doet er voor
    een peiling naar een station verderop niet toe.
    """
    assert hemel.afstand_km(0, 0, 0, 1) == pytest.approx(111.19, abs=0.05)


def test_afstand_langs_een_meridiaan(hemel):
    assert hemel.afstand_km(52, 5, 53, 5) == pytest.approx(111.19, abs=0.15)


def test_afstand_naar_zichzelf_is_nul(hemel):
    assert hemel.afstand_km(*UTRECHT, *UTRECHT) == 0.0


def test_peiling_wijst_de_goede_kant_op(hemel):
    assert hemel.peiling(52, 5, 53, 5) == pytest.approx(0, abs=0.01)
    assert hemel.peiling(52, 5, 52, 6) == pytest.approx(90, abs=0.5)
    assert hemel.peiling(52, 5, 51, 5) == pytest.approx(180, abs=0.01)
    assert hemel.peiling(52, 5, 52, 4) == pytest.approx(270, abs=0.5)


def test_peiling_blijft_binnen_de_cirkel(hemel):
    for lat in (-70, -20, 0, 40, 75):
        for lon in (-170, -30, 10, 120, 179):
            p = hemel.peiling(*UTRECHT, lat, lon)
            assert 0 <= p < 360


# ── zon ─────────────────────────────────────────────────────────────

def _jd(hemel, iso):
    return hemel.juliaanse_dag(datetime.fromisoformat(iso).replace(tzinfo=timezone.utc))


def test_de_zonnedeclinatie_volgt_de_seizoenen(hemel):
    assert hemel.zon_ra_dec(_jd(hemel, "2026-03-20T12:00:00"))[1] == pytest.approx(0, abs=0.5)
    assert hemel.zon_ra_dec(_jd(hemel, "2026-06-21T12:00:00"))[1] == pytest.approx(23.44, abs=0.3)
    assert hemel.zon_ra_dec(_jd(hemel, "2026-12-21T12:00:00"))[1] == pytest.approx(-23.44, abs=0.3)


def test_de_afstand_tot_de_zon_klopt_met_de_baan(hemel):
    """Perihelium begin januari, aphelium begin juli; ongeveer 1 AE."""
    jan = hemel.zon_ra_dec(_jd(hemel, "2026-01-04T00:00:00"))[2]
    jul = hemel.zon_ra_dec(_jd(hemel, "2026-07-05T00:00:00"))[2]
    assert jan == pytest.approx(147.10e6, rel=0.005)
    assert jul == pytest.approx(152.10e6, rel=0.005)
    assert jan < jul


def test_de_zon_staat_loodrecht_boven_de_keerkring(hemel):
    """Op 21 juni staat de zon ergens op de Kreeftskeerkring in het zenit."""
    jd = _jd(hemel, "2026-06-21T12:00:00")
    ra, dec, _ = hemel.zon_ra_dec(jd)
    # de lengtegraad waar de zon op dat moment precies zuid staat
    lon = (ra - hemel.gmst_rad(jd) * hemel.R2D) % 360
    if lon > 180:
        lon -= 360
    assert hemel.zon_hoogte(jd, dec, lon) == pytest.approx(90, abs=0.05)


def test_de_toestand_van_de_hemel(hemel):
    assert hemel.hemeltoestand(12) == "Dag"
    assert hemel.hemeltoestand(-0.5) == "Dag"
    assert hemel.hemeltoestand(-3) == "Burgerlijke schemering"
    assert hemel.hemeltoestand(-9) == "Nautische schemering"
    assert hemel.hemeltoestand(-15) == "Astronomische schemering"
    assert hemel.hemeltoestand(-40) == "Nacht"


# ── plaatsbepaling op aarde ─────────────────────────────────────────

def test_de_waarnemer_ligt_op_de_ellipsoide(hemel):
    """Op de evenaar de equatoriale straal, op de pool de polaire."""
    x, y, z = hemel.waarnemer_ecef(0, 0, 0)
    assert (x, y, z) == pytest.approx((6378.137, 0, 0), abs=1e-6)
    x, y, z = hemel.waarnemer_ecef(90, 0, 0)
    assert z == pytest.approx(6356.752, abs=0.001)
    assert math.hypot(x, y) == pytest.approx(0, abs=1e-9)


def test_hoogte_boven_zeeniveau_telt_mee(hemel):
    laag = hemel.waarnemer_ecef(45, 10, 0)
    hoog = hemel.waarnemer_ecef(45, 10, 1000)
    verschil = math.dist(laag, hoog)
    assert verschil == pytest.approx(1.0, abs=1e-6)


def test_de_draaiing_naar_een_aardvast_stelsel_behoudt_de_vorm(hemel):
    jd = _jd(hemel, "2026-08-03T12:00:00")
    r = (4000.0, -3000.0, 5000.0)
    d = hemel.teme_naar_ecef(r, jd)
    assert math.dist((0, 0, 0), d) == pytest.approx(math.dist((0, 0, 0), r), rel=1e-12)
    assert d[2] == r[2]


def test_recht_boven_je_hoofd_is_negentig_graden(hemel):
    """Let op: dat is de loodlijn op de ellipsoïde, niet de lijn naar het
    middelpunt van de aarde. Die twee schelen op onze breedte een vijfde
    graad, dus het punt moet met dezelfde formule worden gemaakt."""
    boven = hemel.waarnemer_ecef(*UTRECHT, 400_000)
    alt, _az, afstand = hemel.topocentrisch(boven, *UTRECHT, 0)
    assert alt == pytest.approx(90, abs=1e-6)
    assert afstand == pytest.approx(400.0, abs=1e-6)


def test_de_azimut_klopt_met_de_windstreken(hemel):
    """Een punt hoog boven een plek verderop, in elk van de vier richtingen."""
    lat, lon = UTRECHT
    for verschuiving, verwacht in (
        ((1.0, 0.0), 0), ((0.0, 1.0), 90), ((-1.0, 0.0), 180), ((0.0, -1.0), 270),
    ):
        doel = hemel.waarnemer_ecef(lat + verschuiving[0], lon + verschuiving[1], 400_000)
        _alt, az, _d = hemel.topocentrisch(doel, lat, lon, 0)
        verschil = (az - verwacht + 540) % 360 - 180
        assert abs(verschil) < 2, f"azimut {az:.1f}° in plaats van {verwacht}°"


def test_onder_de_horizon_geeft_een_negatieve_hoogte(hemel):
    """De tegenvoeter staat per definitie onder de horizon."""
    tegenover = hemel.waarnemer_ecef(-UTRECHT[0], UTRECHT[1] + 180, 400_000)
    alt, _az, _d = hemel.topocentrisch(tegenover, *UTRECHT, 0)
    assert alt < -80


# ── zonlicht en schaduw ─────────────────────────────────────────────

def test_aan_de_zonzijde_staat_een_satelliet_in_het_licht(hemel):
    jd = _jd(hemel, "2026-08-03T12:00:00")
    zon = hemel.zon_eci(jd)
    lengte = math.dist((0, 0, 0), zon)
    naar_de_zon = tuple(c / lengte * 7000 for c in zon)
    assert hemel.in_zonlicht(naar_de_zon, jd) is True


def test_recht_achter_de_aarde_staat_een_satelliet_in_de_schaduw(hemel):
    jd = _jd(hemel, "2026-08-03T12:00:00")
    zon = hemel.zon_eci(jd)
    lengte = math.dist((0, 0, 0), zon)
    weg_van_de_zon = tuple(-c / lengte * 7000 for c in zon)
    assert hemel.in_zonlicht(weg_van_de_zon, jd) is False


def test_naast_de_schaduwkegel_schijnt_de_zon_nog(hemel):
    """Zeven duizend kilometer opzij, achter de aarde: net buiten de schaduw."""
    jd = _jd(hemel, "2026-08-03T12:00:00")
    zx, zy, zz = hemel.zon_eci(jd)
    lengte = math.hypot(zx, zy, zz)
    s = (zx / lengte, zy / lengte, zz / lengte)
    # een vector loodrecht op de zonrichting
    hulp = (0.0, 0.0, 1.0) if abs(s[2]) < 0.9 else (1.0, 0.0, 0.0)
    dwars = (
        s[1] * hulp[2] - s[2] * hulp[1],
        s[2] * hulp[0] - s[0] * hulp[2],
        s[0] * hulp[1] - s[1] * hulp[0],
    )
    dl = math.hypot(*dwars)
    punt = tuple(-s[i] * 7000 + dwars[i] / dl * 7000 for i in range(3))
    assert hemel.in_zonlicht(punt, jd) is True


# ── Overpass ────────────────────────────────────────────────────────

def test_de_overpass_vraag_is_compleet(hemel):
    vraag = hemel.bouw_overpass_query(52.1, 5.0, 25000)
    assert vraag.startswith("[out:json]")
    assert vraag.rstrip().endswith("out center;")
    assert "around:25000,52.10000,5.00000" in vraag
    for sleutel in ("railway", "natural", "man_made", "place", "historic", "building"):
        assert f'["{sleutel}"~' in vraag
    assert '["name"]' in vraag, "zonder naam is een ijkpunt nutteloos"
    assert vraag.count("(") == vraag.count(")")
    # dorpen, haltes en uitzichtpunten worden niet meer opgevraagd
    for weg in ("village", "halt", "viewpoint", "monument"):
        assert weg not in vraag, f"{weg} wordt nog steeds opgehaald"


def _element(soort, tags, lat=None, lon=None, center=None):
    e = {"type": soort, "id": abs(hash(str(tags))) % 10**8, "tags": tags}
    if lat is not None:
        e["lat"], e["lon"] = lat, lon
    if center:
        e["center"] = {"lat": center[0], "lon": center[1]}
    return e


def test_overpass_wordt_omgezet_naar_peilingen(hemel):
    data = {"elements": [
        _element("node", {"name": "Mast Noord", "man_made": "mast", "height": "120"},
                 52.2, 5.045),
        _element("node", {"name": "Station Zuid", "railway": "station"}, 52.0, 5.045),
        _element("way", {"name": "Kasteel", "historic": "castle"}, center=(52.105, 5.2)),
    ]}
    punten = {p["name"]: p for p in hemel.verwerk_overpass(data, *UTRECHT)}
    assert set(punten) == {"Mast Noord", "Station Zuid", "Kasteel"}
    assert punten["Mast Noord"]["bearing"] == pytest.approx(0, abs=0.1)
    assert punten["Station Zuid"]["bearing"] == pytest.approx(180, abs=0.1)
    assert punten["Kasteel"]["bearing"] == pytest.approx(90, abs=1.0)
    assert punten["Mast Noord"]["kind"] == "toren"
    assert punten["Kasteel"]["distance_km"] > 5


def test_naamloze_en_plaatsloze_elementen_vallen_af(hemel):
    data = {"elements": [
        _element("node", {"railway": "station"}, 52.2, 5.0),          # geen naam
        _element("node", {"name": "Zwevend", "railway": "station"}),   # geen plaats
        _element("node", {"name": "Bankje", "amenity": "bench"}, 52.2, 5.0),  # geen soort
        _element("node", {"name": "Thuis", "place": "city"}, *UTRECHT),       # te dichtbij
    ]}
    assert hemel.verwerk_overpass(data, *UTRECHT) == []


def test_wat_geen_herkenningspunt_is_valt_af(hemel):
    """Dorpen, haltes, monumenten en uitzichtpunten zijn richtingen, geen
    objecten aan de horizon; die horen er niet meer bij te zitten."""
    data = {"elements": [
        _element("node", {"name": "Dorpje", "place": "village"}, 52.2, 5.0),
        _element("node", {"name": "Halte", "railway": "halt"}, 52.2, 5.0),
        _element("node", {"name": "Beeld", "historic": "monument"}, 52.2, 5.0),
        _element("node", {"name": "Bankje met uitzicht", "tourism": "viewpoint"}, 52.2, 5.0),
    ]}
    assert hemel.verwerk_overpass(data, *UTRECHT) == []


def test_een_top_wint_van_een_stad_bij_dezelfde_naam(hemel):
    data = {"elements": [
        _element("node", {"name": "Hoogte", "place": "city"}, 52.2, 5.0),
        _element("node", {"name": "Hoogte", "natural": "peak", "ele": "300"}, 52.2, 5.0),
    ]}
    punten = hemel.verwerk_overpass(data, *UTRECHT)
    assert len(punten) == 1
    assert punten[0]["kind"] == "top"


def test_lege_invoer_geeft_een_lege_lijst(hemel):
    assert hemel.verwerk_overpass({}, *UTRECHT) == []
    assert hemel.verwerk_overpass(None, *UTRECHT) == []


# ── hoekhoogte: staat het op je skyline? ────────────────────────────

def test_de_hoekhoogte_is_de_verhouding_van_hoogte_en_afstand(hemel):
    """Honderd meter op een kilometer: bijna 5,7 graden.

    Op die afstand valt de kromming van de aarde nog vrijwel weg, dus de
    uitkomst hoort dicht bij de eenvoudige arctangens te liggen.
    """
    verwacht = math.degrees(math.atan2(100, 1000))
    assert hemel.hoekhoogte(100, 0, 1000) == pytest.approx(verwacht, abs=0.01)


def test_de_kromming_van_de_aarde_telt_mee(hemel):
    """Op 25 km zakt de horizon ongeveer 43 meter weg.

    Een toren van 40 meter is daar dus niet meer te zien, terwijl de kale
    verhouding hoogte/afstand nog een positieve hoek geeft.
    """
    daling = 25000 ** 2 / hemel.KROMMING
    assert daling == pytest.approx(43, abs=3)
    assert hemel.hoekhoogte(40, 0, 25000) < 0
    assert hemel.hoekhoogte(200, 0, 25000) > 0


def test_de_eigen_hoogte_van_de_waarnemer_telt_mee(hemel):
    """De hoek is die vanaf jouw ooghoogte, niet vanaf zeeniveau.

    Ga je zelf hoger staan, dan komt dezelfde top lager in beeld — je kijkt
    er meer op neer. En een top die onder je eigen hoogte ligt, ligt onder
    de horizon.
    """
    vanaf_zee = hemel.hoekhoogte(300, 0, 30000)
    vanaf_heuvel = hemel.hoekhoogte(300, 200, 30000)
    assert vanaf_heuvel < vanaf_zee
    assert hemel.hoekhoogte(300, 400, 30000) < 0


def test_een_lengte_uit_de_tags_wordt_gelezen(hemel):
    assert hemel._meters("112") == pytest.approx(112)
    assert hemel._meters("112 m") == pytest.approx(112)
    assert hemel._meters("112.5m") == pytest.approx(112.5)
    assert hemel._meters("112,5") == pytest.approx(112.5)
    assert hemel._meters("100 ft") == pytest.approx(30.48, abs=0.01)
    assert hemel._meters("100'") == pytest.approx(30.48, abs=0.01)
    assert hemel._meters(None) is None
    assert hemel._meters("") is None
    assert hemel._meters("hoog") is None
    assert hemel._meters("12 stories") is None, "onbekende eenheid is niet te raden"


def test_een_toren_krijgt_zijn_ware_hoekhoogte(hemel):
    """De Domtoren is 112 meter en staat op 5,4 km: ruim een graad."""
    data = {"elements": [_element(
        "way", {"name": "Domtoren", "man_made": "tower", "height": "112"},
        center=(52.0907, 5.1214))]}
    punt = hemel.verwerk_overpass(data, *UTRECHT, 0)[0]
    assert punt["distance_km"] == pytest.approx(5.4, abs=0.3)
    assert punt["elevation_deg"] == pytest.approx(1.15, abs=0.15)


def test_een_bergtop_gebruikt_zijn_hoogte_boven_zeeniveau(hemel):
    """`ele` is de top zelf, en de waarnemer staat er onder."""
    data = {"elements": [_element(
        "node", {"name": "Top", "natural": "peak", "ele": "1500"}, 52.4, 5.045)]}
    punt = hemel.verwerk_overpass(data, *UTRECHT, 100)[0]
    afstand = punt["distance_km"] * 1000
    verwacht = hemel.hoekhoogte(1500, 100, afstand)
    assert punt["elevation_deg"] == pytest.approx(verwacht, abs=0.01)


def test_wat_achter_de_horizon_wegvalt_wordt_weggelaten(hemel):
    """Een lage toren ver weg is aantoonbaar niet te zien; dan tonen we hem niet."""
    data = {"elements": [_element(
        "node", {"name": "Laag en ver", "man_made": "tower", "height": "20"},
        52.4, 5.045)]}
    assert hemel.verwerk_overpass(data, *UTRECHT, 0) == []


def test_zonder_hoogte_blijft_het_punt_staan_als_richting(hemel):
    """Niet weten is iets anders dan weten dat het niet zichtbaar is."""
    data = {"elements": [_element(
        "node", {"name": "Toren zonder maat", "man_made": "tower"}, 52.2, 5.045)]}
    punt = hemel.verwerk_overpass(data, *UTRECHT, 0)[0]
    assert punt["elevation_deg"] is None


def test_een_station_krijgt_geen_hoekhoogte(hemel):
    """De hoogte van een stationsgebouw zegt niets over je skyline."""
    data = {"elements": [_element(
        "node", {"name": "Station", "railway": "station", "height": "30"},
        52.2, 5.045)]}
    assert hemel.verwerk_overpass(data, *UTRECHT, 0)[0]["elevation_deg"] is None


def _kandidaat(naam, peiling_, hoek=None, afstand=10.0, soort="toren", gewicht=80):
    """Een kandidaat zoals verwerk_overpass hem oplevert."""
    return {
        "name": naam, "lat": 52.2, "lon": 5.045, "kind": soort,
        "bearing": peiling_, "distance_km": afstand, "elevation_deg": hoek,
        "_laag": 0 if hoek is not None else 1,
        "_score": hoek if hoek is not None else gewicht,
    }


def test_de_keuze_verdeelt_de_ijkpunten_over_het_kompas(hemel):
    """Twintig punten in het noorden en één in het zuiden: die ene moet mee."""
    kandidaten = [_kandidaat(f"Noord {i}", 1.0 + i * 0.1, 0.5) for i in range(20)]
    kandidaten.append(_kandidaat("Zuid", 180.0, 0.2))
    gekozen = hemel.kies_ijkpunten(kandidaten, 6)
    assert len(gekozen) == 6
    assert "Zuid" in [p["name"] for p in gekozen]


def test_bij_een_laag_maximum_wint_wat_het_hoogst_uitsteekt(hemel):
    """Niet gewoon de eerste sectoren van het kompas pakken.

    Het beste punt staat hier in het westen; met een maximum van twee moet
    het er hoe dan ook bij zitten, ook al ligt het achteraan in de cirkel.
    """
    kandidaten = [
        _kandidaat("Noord laag", 10.0, 0.2),
        _kandidaat("Oost laag", 100.0, 0.3),
        _kandidaat("Zuid laag", 190.0, 0.25),
        _kandidaat("West hoog", 280.0, 4.0),
    ]
    namen = [p["name"] for p in hemel.kies_ijkpunten(kandidaten, 2)]
    assert "West hoog" in namen


def test_wat_je_kunt_zien_gaat_voor_een_richting(hemel):
    """Een punt met bekende hoogte wint van een punt zonder, ook al is dat
    van een 'betere' soort."""
    kandidaten = [
        _kandidaat("Bekende toren", 10.0, 0.4),
        _kandidaat("Onbekende top", 20.0, None, soort="top", gewicht=90),
    ]
    gekozen = hemel.kies_ijkpunten(kandidaten, 1)
    assert gekozen[0]["name"] == "Bekende toren"


def test_de_keuze_houdt_zich_aan_het_maximum(hemel):
    kandidaten = [_kandidaat(f"P{i}", i * 7.0 % 360, 0.5) for i in range(100)]
    for maximum in (0, 1, 5, 24, 60):
        assert len(hemel.kies_ijkpunten(kandidaten, maximum)) == maximum
    assert hemel.kies_ijkpunten([], 10) == []


def test_de_keuze_geeft_de_hulpvelden_niet_door(hemel):
    """De score is een hulpmiddel bij het kiezen, geen gegeven voor de kaart."""
    gekozen = hemel.kies_ijkpunten([_kandidaat("A", 10.0, 1.2)], 5)[0]
    assert set(gekozen) == set(hemel.VELDEN_IJKPUNT)
    assert not any(s.startswith("_") for s in gekozen)


def test_de_keuze_staat_op_peiling_gesorteerd(hemel):
    kandidaten = [_kandidaat(f"P{i}", b, 0.5)
                  for i, b in enumerate([300.0, 20.0, 190.0, 95.0])]
    peilingen = [p["bearing"] for p in hemel.kies_ijkpunten(kandidaten, 10)]
    assert peilingen == sorted(peilingen)


def test_de_kaart_krijgt_van_elk_ijkpunt_dezelfde_velden(hemel):
    """Eigen ijkpunten en die uit Overpass moeten er hetzelfde uitzien."""
    uit_osm = hemel.kies_ijkpunten([_kandidaat("A", 10.0, 1.2)], 5)[0]
    eigen = hemel.lees_extra_ijkpunten("B; 52.2; 5.045", *UTRECHT)[0]
    assert set(uit_osm) == set(eigen)


# ── eigen ijkpunten ─────────────────────────────────────────────────

def test_eigen_ijkpunten_worden_gelezen(hemel):
    tekst = "Domtoren; 52.0907; 5.1214\n# een opmerking\n\nMolen, 52.2, 5.045\n"
    punten = hemel.lees_extra_ijkpunten(tekst, *UTRECHT)
    assert [p["name"] for p in punten] == ["Domtoren", "Molen"]
    assert punten[1]["bearing"] == pytest.approx(0, abs=1.0)
    assert all(p["kind"] == "eigen" for p in punten)


def test_onleesbare_eigen_ijkpunten_worden_overgeslagen(hemel):
    tekst = "\n".join([
        "Zonder coördinaten",
        "Half; 52.1",
        "Onzin; abc; def",
        "Buiten bereik; 200; 5",
        "Goed; 52.2; 5.0",
    ])
    punten = hemel.lees_extra_ijkpunten(tekst, *UTRECHT)
    assert [p["name"] for p in punten] == ["Goed"]


def test_lege_tekst_geeft_geen_ijkpunten(hemel):
    assert hemel.lees_extra_ijkpunten("", *UTRECHT) == []
    assert hemel.lees_extra_ijkpunten(None, *UTRECHT) == []


# ── satellieten ─────────────────────────────────────────────────────

def test_norad_nummers_worden_uit_de_tekst_gehaald(hemel):
    assert hemel.parse_satelliet_ids("25544,48274, 20580") == [25544, 48274, 20580]
    assert hemel.parse_satelliet_ids("25544 25544") == [25544], "dubbel telt één keer"
    assert hemel.parse_satelliet_ids("iss=25544") == [25544]
    assert hemel.parse_satelliet_ids("") == []
    assert hemel.parse_satelliet_ids(None) == []
    assert hemel.parse_satelliet_ids("0, 9999999") == [], "buiten bereik valt af"


TLE = """TESTSAT
1 25544U 98067A   26034.50000000  .00016717  00000-0  10270-3 0  9005
2 25544  51.6400 208.9163 0002000  69.9862 314.5297 15.50000000    05
TWEEDE
1 20580U 90037B   26034.20000000  .00000900  00000-0  40000-4 0  9993
2 20580  28.4700 288.8000 0002500 321.7000  38.3000 15.09000000    07
"""


def test_baangegevens_worden_op_nummer_gerangschikt(hemel):
    tle = hemel.parse_tle(TLE)
    assert set(tle) == {25544, 20580}
    assert tle[25544]["name"] == "TESTSAT"
    assert tle[25544]["line1"].startswith("1 25544U")
    assert tle[20580]["line2"].startswith("2 20580")


def test_rommel_tussen_de_baangegevens_verstoort_niets(hemel):
    rommel = "Error: service unavailable\n" + TLE
    assert set(hemel.parse_tle(rommel)) == {25544, 20580}
    assert hemel.parse_tle("") == {}
    assert hemel.parse_tle(None) == {}
    assert hemel.parse_tle("alleen een naam\n1 kapot") == {}


sgp4 = pytest.importorskip("sgp4", reason="sgp4 is nodig voor de baanberekening")


@pytest.fixture(scope="module")
def satrec(hemel):
    from sgp4.api import Satrec
    gegevens = hemel.parse_tle(TLE)[25544]
    return Satrec.twoline2rv(gegevens["line1"], gegevens["line2"])


def test_de_baanregels_worden_zonder_fout_gelezen(hemel, satrec):
    """Slaagt dit niet, dan staan de kolommen in de testregels verkeerd."""
    moment = datetime(2026, 2, 3, 12, 0, tzinfo=timezone.utc)
    jd, fr = hemel._jd_fr(moment)
    fout, r, v = satrec.sgp4(jd, fr)
    assert fout == 0
    assert all(math.isfinite(c) for c in r + v)


def test_de_baanstraal_klopt_met_de_derde_wet_van_kepler(hemel, satrec):
    """Bij 15,5 omlopen per dag hoort een halve lange as van ongeveer 6790 km."""
    mu = 398600.4418                     # km³/s², standaard zwaartekrachtparameter
    omlopen_per_dag = 15.5
    n = omlopen_per_dag * 2 * math.pi / 86400.0
    a = (mu / (n * n)) ** (1 / 3)
    assert a == pytest.approx(6790, abs=25)

    moment = datetime(2026, 2, 3, 12, 0, tzinfo=timezone.utc)
    for minuten in range(0, 95, 5):
        jd, fr = hemel._jd_fr(moment + timedelta(minutes=minuten))
        fout, r, _v = satrec.sgp4(jd, fr)
        assert fout == 0
        straal = math.dist((0, 0, 0), r)
        assert straal == pytest.approx(a, abs=40)


def test_de_omlooptijd_klopt_met_de_baanregels(hemel, satrec):
    """Na één omloop staat de satelliet weer op dezelfde plek."""
    moment = datetime(2026, 2, 3, 12, 0, tzinfo=timezone.utc)
    omloop_s = 86400.0 / 15.5
    jd0, fr0 = hemel._jd_fr(moment)
    _f, r0, _v = satrec.sgp4(jd0, fr0)
    jd1, fr1 = hemel._jd_fr(moment + timedelta(seconds=omloop_s))
    _f, r1, _v = satrec.sgp4(jd1, fr1)
    assert math.dist(r0, r1) < 60, "na één omloop staat hij ergens anders"


def test_de_hoogte_boven_de_grond_past_bij_een_lage_baan(hemel, satrec):
    moment = datetime(2026, 2, 3, 12, 0, tzinfo=timezone.utc)
    for minuten in range(0, 90, 7):
        jd, fr = hemel._jd_fr(moment + timedelta(minutes=minuten))
        _f, r, _v = satrec.sgp4(jd, fr)
        hoogte = math.dist((0, 0, 0), r) - hemel.AARDSTRAAL_KM
        assert 380 < hoogte < 440


def test_de_baan_blijft_binnen_de_inclinatie(hemel, satrec):
    """Bij 51,64 graden helling komt de satelliet niet boven die breedte."""
    moment = datetime(2026, 2, 3, 12, 0, tzinfo=timezone.utc)
    hoogste = 0.0
    for minuten in range(0, 200, 2):
        jd, fr = hemel._jd_fr(moment + timedelta(minutes=minuten))
        _f, r, _v = satrec.sgp4(jd, fr)
        ecef = hemel.teme_naar_ecef(r, jd + fr)
        breedte = math.degrees(math.asin(ecef[2] / math.dist((0, 0, 0), ecef)))
        hoogste = max(hoogste, abs(breedte))
    assert hoogste == pytest.approx(51.64, abs=1.5)


def test_het_spoor_bevat_bruikbare_punten(hemel, satrec):
    start = datetime(2026, 2, 3, 12, 0, tzinfo=timezone.utc)
    baan = hemel.satellietbaan(satrec, start, start + timedelta(hours=3), 30, *UTRECHT, 0)
    assert len(baan) > 300
    for moment, alt, az, afstand, zonlicht in baan:
        assert -90 <= alt <= 90
        assert 0 <= az < 360
        # van recht boven je hoofd tot aan de andere kant van de aarde
        assert 380 < afstand < 14000
        # boven de horizon kan een baan op 400 km nooit verder weg staan
        # dan de raaklijn aan de aarde, en dat is ruim 2300 km
        if alt > 0:
            assert afstand < 2400
        assert isinstance(zonlicht, bool)
    # een lage baan komt in drie uur zeker een keer boven de horizon
    assert max(p[1] for p in baan) > 0


def test_passages_worden_alleen_bij_donker_gemeld(hemel, satrec):
    """Overdag zie je niets, hoe hoog de satelliet ook komt."""
    start = datetime(2026, 6, 21, 10, 0, tzinfo=timezone.utc)   # midden op de dag
    baan = hemel.satellietbaan(satrec, start, start + timedelta(hours=6), 60, *UTRECHT, 0)
    assert hemel.zoek_passages(baan, *UTRECHT, 10.0) == []


def test_passages_hebben_een_begin_een_top_en_een_eind(hemel, satrec):
    start = datetime(2026, 2, 3, 0, 0, tzinfo=timezone.utc)
    baan = hemel.satellietbaan(satrec, start, start + timedelta(days=3), 60, *UTRECHT, 0)
    passages = hemel.zoek_passages(baan, *UTRECHT, 10.0)
    for p in passages:
        begin = datetime.fromisoformat(p["start"])
        top = datetime.fromisoformat(p["max_time"])
        eind = datetime.fromisoformat(p["end"])
        assert begin <= top <= eind
        assert timedelta(0) < eind - begin < timedelta(minutes=15)
        assert p["max_altitude"] >= 10
        assert 0 <= p["start_azimuth"] < 360
        assert 0 <= p["end_azimuth"] < 360
        # bij donker, want anders zou je hem niet zien
        assert hemel.zon_hoogte(hemel.juliaanse_dag(top), *UTRECHT) < hemel.DONKER_GRAAD


def test_een_hogere_drempel_laat_minder_passages_over(hemel, satrec):
    start = datetime(2026, 2, 3, 0, 0, tzinfo=timezone.utc)
    baan = hemel.satellietbaan(satrec, start, start + timedelta(days=3), 60, *UTRECHT, 0)
    laag = hemel.zoek_passages(baan, *UTRECHT, 10.0)
    hoog = hemel.zoek_passages(baan, *UTRECHT, 60.0)
    assert len(hoog) <= len(laag)
    assert all(p["max_altitude"] >= 60 for p in hoog)


def test_een_lege_baan_geeft_geen_passages(hemel):
    assert hemel.zoek_passages([], *UTRECHT, 10.0) == []
