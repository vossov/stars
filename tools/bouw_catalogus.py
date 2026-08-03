#!/usr/bin/env python3
"""Bouwt de sterrencatalogus die in de Lovelace-kaart wordt ingebed.

De kaart tekent de hemel zelf en heeft daarvoor sterposities nodig. Die
worden hier uit twee openbare bronnen gehaald en tot een compacte tekst
gecomprimeerd, die vervolgens tussen de markeringen in `stars-card.js`
wordt gezet.

Bronnen:

  HYG v41            posities (RA/dec, J2000) en helderheid
  https://github.com/astronexus/HYG-Database

  Stellarium modern  IAU-sternamen en de lijnfiguren van de 88
  https://github.com/Stellarium/stellarium   sterrenbeelden

Gebruik (vraagt netwerk):

    python3 tools/bouw_catalogus.py

Of met eerder gedownloade bestanden:

    python3 tools/bouw_catalogus.py --hyg hyg.csv --stellarium index.json

Er wordt niets verzonnen: sterren zonder positie of helderheid vallen af,
en een lijnfiguur die naar een onbekende ster wijst wordt overgeslagen in
plaats van naar een naburige ster gebogen.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import urllib.request
from pathlib import Path

HYG_URL = (
    "https://raw.githubusercontent.com/astronexus/HYG-Database/"
    "main/hyg/CURRENT/hygdata_v41.csv"
)
STELLARIUM_URL = (
    "https://raw.githubusercontent.com/Stellarium/stellarium/"
    "master/skycultures/modern/index.json"
)

WORTEL = Path(__file__).resolve().parent.parent
KAART = WORTEL / "custom_components" / "stars" / "www" / "stars-card.js"

# Alles wat met het blote oog nog iets voorstelt. Ruimer heeft weinig zin:
# de kaart filtert zelf op de ingestelde grensmagnitude, en elke ster meer
# is tien tekens extra in een bestand dat elke browser ophaalt.
MAX_MAG = 5.2

BEGIN = "/* ── catalogus: gegenereerd door tools/bouw_catalogus.py ── */"
EINDE = "/* ── einde catalogus ── */"

GRIEKS = {
    "Alp": "α", "Bet": "β", "Gam": "γ", "Del": "δ", "Eps": "ε", "Zet": "ζ",
    "Eta": "η", "The": "θ", "Iot": "ι", "Kap": "κ", "Lam": "λ", "Mu": "μ",
    "Nu": "ν", "Xi": "ξ", "Omi": "ο", "Pi": "π", "Rho": "ρ", "Sig": "σ",
    "Tau": "τ", "Ups": "υ", "Phi": "φ", "Chi": "χ", "Psi": "ψ", "Ome": "ω",
}

B36 = "0123456789abcdefghijklmnopqrstuvwxyz"


def b36(getal: int, breedte: int) -> str:
    """Geheel getal als base36 met vaste breedte.

    Vaste breedte, want de kaart leest de tekst met vaste plakjes; dat
    scheelt scheidingstekens en maakt het uitpakken een kwestie van
    `slice`.
    """
    if getal < 0:
        raise ValueError(f"negatief getal past niet: {getal}")
    uit = ""
    while getal:
        getal, rest = divmod(getal, 36)
        uit = B36[rest] + uit
    uit = uit or "0"
    if len(uit) > breedte:
        raise ValueError(f"{uit!r} past niet in {breedte} tekens")
    return uit.rjust(breedte, "0")


def _haal(url: str) -> bytes:
    verzoek = urllib.request.Request(url, headers={"User-Agent": "stars-catalogus/1.0"})
    with urllib.request.urlopen(verzoek, timeout=300) as antwoord:
        return antwoord.read()


def lees_stellarium(pad: Path | None) -> tuple[dict[int, str], list[dict]]:
    """IAU-namen per HIP-nummer en de lijnfiguren per sterrenbeeld."""
    ruw = pad.read_bytes() if pad else _haal(STELLARIUM_URL)
    data = json.loads(ruw)

    namen: dict[int, str] = {}
    for sleutel, opties in (data.get("common_names") or {}).items():
        gevonden = re.fullmatch(r"HIP (\d+)", sleutel.strip())
        if not gevonden or not opties:
            continue
        eerste = opties[0]
        naam = (eerste.get("english") or eerste.get("native") or "").strip()
        if naam:
            namen[int(gevonden.group(1))] = naam

    figuren: list[dict] = []
    for beeld in data.get("constellations") or []:
        # "CON modern UMa" → "UMa"
        afkorting = str(beeld.get("id", "")).split()[-1]
        gemeen = beeld.get("common_name") or {}
        # native is de Latijnse IAU-naam; die is internationaal bruikbaar
        latijn = (gemeen.get("native") or gemeen.get("english") or "").strip()
        lijnen = [
            [int(h) for h in lijn]
            for lijn in (beeld.get("lines") or [])
            if len(lijn) >= 2
        ]
        if afkorting and lijnen:
            figuren.append({"afk": afkorting, "naam": latijn, "lijnen": lijnen})
    return namen, figuren


def lees_hyg(pad: Path | None, extra_hips: set[int]) -> list[dict]:
    """Sterren tot MAX_MAG, aangevuld met wat de lijnfiguren nodig hebben."""
    ruw = pad.read_bytes() if pad else _haal(HYG_URL)
    tekst = io.StringIO(ruw.decode("utf-8", "replace"))

    sterren: list[dict] = []
    for rij in csv.DictReader(tekst):
        try:
            hip = int(rij["hip"]) if rij["hip"] else 0
            mag = float(rij["mag"])
            ra = float(rij["ra"]) * 15.0   # HYG geeft RA in uren
            dec = float(rij["dec"])
        except (TypeError, ValueError):
            continue
        try:
            bv = float(rij["ci"])           # kleurindex B−V, voor de sterkleur
        except (TypeError, ValueError):
            bv = 0.65                       # zonachtig; onbekend is niet blauw
        if rij.get("proper") == "Sol":      # de zon rekent de kaart zelf uit
            continue
        if mag > MAX_MAG and hip not in extra_hips:
            continue
        if not (0.0 <= ra <= 360.0 and -90.0 <= dec <= 90.0):
            continue

        bayer = ""
        letter = (rij.get("bayer") or "").split("-")[0]
        if letter in GRIEKS and rij.get("con"):
            bayer = f"{GRIEKS[letter]} {rij['con']}"

        sterren.append({
            "hip": hip,
            "ra": ra,
            "dec": dec,
            "mag": mag,
            "bv": bv,
            "bayer": bayer,
            "proper": (rij.get("proper") or "").strip(),
        })

    # helderste eerst: de kaart mag de lijst afkappen zonder te sorteren
    sterren.sort(key=lambda s: s["mag"])
    return sterren


def pak(sterren: list[dict], namen: dict[int, str],
        figuren: list[dict]) -> dict[str, str]:
    """Zet de gegevens om in de vier tekenreeksen die de kaart uitpakt."""
    # ── sterren: 11 tekens elk, ra(4) dec(4) mag(2) kleur(1) ─────────
    delen = []
    for s in sterren:
        ra = min(round(s["ra"] * 1000), 360000)
        dec = min(max(round((s["dec"] + 90) * 1000), 0), 180000)
        # magnitude −2,0 tot +6,0 in stappen van 0,01
        mag = min(max(round((s["mag"] + 2.0) * 100), 0), 1295)
        # kleurindex −0,4 tot +2,0 in 36 stappen
        bv = min(max(round((s["bv"] + 0.4) * 35 / 2.4), 0), 35)
        delen.append(b36(ra, 4) + b36(dec, 4) + b36(mag, 2) + b36(bv, 1))
    pak_sterren = "".join(delen)

    plaats = {s["hip"]: i for i, s in enumerate(sterren) if s["hip"]}

    # ── namen: index(3) + naam, gescheiden door ';' ──────────────────
    naam_delen = []
    for i, s in enumerate(sterren):
        naam = namen.get(s["hip"]) or s["proper"]
        if naam:
            naam_delen.append(b36(i, 3) + naam.replace(";", " "))
    pak_namen = ";".join(naam_delen)

    # ── bayer-aanduidingen, alleen waar geen eigennaam staat ─────────
    bayer_delen = [
        b36(i, 3) + s["bayer"]
        for i, s in enumerate(sterren)
        if s["bayer"] and not (namen.get(s["hip"]) or s["proper"])
    ]
    pak_bayer = ";".join(bayer_delen)

    # ── figuren: 'UMa|Ursa Major|<i><i><i>,<i><i>' per sterrenbeeld ──
    fig_delen = []
    overgeslagen = 0
    for beeld in figuren:
        lijnen = []
        for lijn in beeld["lijnen"]:
            indices = [plaats[h] for h in lijn if h in plaats]
            if len(indices) != len(lijn):
                # een onbekende ster: die lijn niet half tekenen
                overgeslagen += 1
                continue
            lijnen.append("".join(b36(i, 3) for i in indices))
        if lijnen:
            fig_delen.append(f"{beeld['afk']}|{beeld['naam']}|" + ",".join(lijnen))
    pak_figuren = ";".join(fig_delen)

    return {
        "sterren": pak_sterren,
        "namen": pak_namen,
        "bayer": pak_bayer,
        "figuren": pak_figuren,
        "_overgeslagen": overgeslagen,
    }


def _js(tekst: str) -> str:
    """Tekst als inhoud van een JavaScript-string tussen enkele aanhalingstekens.

    Sternamen als "Bidelman's Helium Variable Star" bevatten een apostrof;
    zonder ontsnapping loopt het hele bestand stuk.
    """
    return tekst.replace("\\", "\\\\").replace("'", "\\'")


def schrijf(pakket: dict[str, str], aantal: int, kaart: Path) -> None:
    """Vervangt het gemarkeerde blok in de kaart door de nieuwe catalogus."""
    pakket = {k: _js(v) if isinstance(v, str) else v for k, v in pakket.items()}
    blok = "\n".join([
        BEGIN,
        "/* Niet met de hand bijwerken; draai het script opnieuw.",
        f" * Bron: HYG v41 (posities) en Stellarium modern (namen, figuren).",
        f" * {aantal} sterren tot magnitude {MAX_MAG}. */",
        f"const CAT_STERREN = '{pakket['sterren']}';",
        f"const CAT_NAMEN = '{pakket['namen']}';",
        f"const CAT_BAYER = '{pakket['bayer']}';",
        f"const CAT_FIGUREN = '{pakket['figuren']}';",
        EINDE,
    ])

    bron = kaart.read_text(encoding="utf-8")
    begin = bron.find(BEGIN)
    einde = bron.find(EINDE)
    if begin < 0 or einde < 0:
        raise SystemExit(
            f"markeringen niet gevonden in {kaart}; "
            "zet er een leeg blok tussen BEGIN en EINDE neer"
        )
    nieuw = bron[:begin] + blok + bron[einde + len(EINDE):]
    kaart.write_text(nieuw, encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--hyg", type=Path, help="lokale hygdata_v41.csv")
    p.add_argument("--stellarium", type=Path, help="lokale index.json")
    p.add_argument("--kaart", type=Path, default=KAART)
    args = p.parse_args()

    namen, figuren = lees_stellarium(args.stellarium)
    nodig = {h for f in figuren for lijn in f["lijnen"] for h in lijn}
    sterren = lees_hyg(args.hyg, nodig)
    pakket = pak(sterren, namen, figuren)
    schrijf(pakket, len(sterren), args.kaart)

    aantal_namen = pakket["namen"].count(";") + 1 if pakket["namen"] else 0
    aantal_fig = pakket["figuren"].count(";") + 1 if pakket["figuren"] else 0
    grootte = sum(len(pakket[k]) for k in ("sterren", "namen", "bayer", "figuren"))
    print(f"{len(sterren)} sterren, {aantal_namen} namen, "
          f"{aantal_fig} sterrenbeelden, {grootte // 1024} kB")
    if pakket["_overgeslagen"]:
        print(f"{pakket['_overgeslagen']} lijnstuk(ken) overgeslagen: "
              "ster niet in de catalogus", file=sys.stderr)


if __name__ == "__main__":
    main()
