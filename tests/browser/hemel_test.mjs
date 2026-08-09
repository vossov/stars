/*
 * Rekencontroles op stars-card.js, buiten een browser om.
 *
 *   node tests/browser/hemel_test.mjs
 *
 * De kaart is geen module, dus het bestand wordt met een paar lege
 * browserstubs uitgevoerd en daarna worden de rekenfuncties eruit
 * gehaald. Wat hier wordt gecontroleerd zijn eigenschappen die je
 * onafhankelijk weet — de grootste uitwijking van Venus, de lengte van
 * de dag op de evening, de omlooptijd van de maan — en niet getallen
 * die uit deze code zelf komen.
 */
import fs from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const WORTEL = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const BRON = path.join(WORTEL, 'custom_components', 'stars', 'www', 'stars-card.js');

/* ── het bestand draaien met lege browserstubs ─────────────────────── */

class ElementStub {
  constructor() { this.shadowRoot = null; }
  attachShadow() { this.shadowRoot = { innerHTML: '', querySelector: () => null }; return this.shadowRoot; }
  addEventListener() {}
  dispatchEvent() {}
}

const zand = {
  HTMLElement: ElementStub,
  CustomEvent: class { constructor(t, o) { this.type = t; Object.assign(this, o); } },
  customElements: { define: () => {}, get: () => null },
  document: { createElement: () => new ElementStub() },
  console: { info: () => {}, log: console.log, error: console.error },
  devicePixelRatio: 1,
  requestAnimationFrame: () => 0,
  setInterval: () => 0,
  clearInterval: () => {},
  Math, Date, Number, JSON, parseInt, parseFloat, isFinite, Object, Array, String,
};
zand.window = zand;
zand.globalThis = zand;

const bron = fs.readFileSync(BRON, 'utf8');
const context = vm.createContext(zand);
// de te onderzoeken namen achteraf naar buiten halen
const namen = [
  'STERREN', 'FIGUREN', 'PLANETEN', 'AARDE', 'juliaanseDag', 'gmst', 'naarAltAz',
  'peiling', 'zonPositie', 'maanPositie', 'maanfase', 'planeetPositie',
  'heliocentrisch', 'hemeltijden', 'hemeltoestand', 'overgangen', 'kompas',
  'satelliet_op', 'sterkleur', 'naarVector', 'vanVector', 'eenGraadRichting',
  'Hemel', 'blokZonMaan', 'blokPlaneten', 'blokSatellieten', 'blokIjkpunten',
  'ONDERDELEN', 'soortOpties', 'KOMPAS',
  'feitjes', 'blokFeitje', 'windstreek', 'duurTekst', 'hoekTussen',
  'daglengte', 'volgendeFase', 'uiterste', 'zonHoogte',
];
vm.runInContext(
  bron + '\n;globalThis.__uit = {' + namen.map((n) => `${n}`).join(',') + '};',
  context
);
const M = zand.__uit;

/* ── kleine testloper ──────────────────────────────────────────────── */

let goed = 0;
const fouten = [];
function test(naam, fn) {
  try { fn(); goed++; }
  catch (e) { fouten.push(`${naam}: ${e.message}`); }
}
function eis(voorwaarde, bericht) {
  if (!voorwaarde) throw new Error(bericht);
}
function ruwweg(a, b, marge, wat) {
  eis(Math.abs(a - b) <= marge, `${wat}: ${a} wijkt meer dan ${marge} af van ${b}`);
}

const D2R = Math.PI / 180, R2D = 180 / Math.PI;
const UTRECHT = { lat: 52.105, lon: 5.045 };

/* ── catalogus ─────────────────────────────────────────────────────── */

test('catalogus is gevuld', () => {
  eis(M.STERREN.length > 1500, `slechts ${M.STERREN.length} sterren`);
  eis(M.FIGUREN.length === 88, `${M.FIGUREN.length} sterrenbeelden in plaats van 88`);
});

test('catalogus loopt van helder naar zwak', () => {
  for (let i = 1; i < M.STERREN.length; i++) {
    eis(M.STERREN[i].mag >= M.STERREN[i - 1].mag - 1e-9,
      `ster ${i} is helderder dan zijn voorganger`);
  }
});

test('Sirius staat waar hij hoort', () => {
  const s = M.STERREN.find((x) => x.naam === 'Sirius');
  eis(s, 'Sirius ontbreekt');
  ruwweg(s.ra, 101.287, 0.05, 'RA van Sirius');
  ruwweg(s.dec, -16.716, 0.05, 'declinatie van Sirius');
  ruwweg(s.mag, -1.44, 0.06, 'magnitude van Sirius');
});

test('elke ster heeft een geldige positie', () => {
  for (const s of M.STERREN) {
    eis(s.ra >= 0 && s.ra <= 360 && Number.isFinite(s.ra), `RA buiten bereik: ${s.ra}`);
    eis(s.dec >= -90 && s.dec <= 90 && Number.isFinite(s.dec), `dec buiten bereik: ${s.dec}`);
    // de grens is 5,2; wat daarboven staat zit erin omdat een lijnfiguur
    // die ster nodig heeft, en zulke sterren gaan tot ongeveer 6,7
    eis(Number.isFinite(s.mag) && s.mag < 7.5, `magnitude buiten bereik: ${s.mag}`);
  }
  const zwak = M.STERREN.filter((s) => s.mag > 5.2).length;
  eis(zwak < 60, `${zwak} sterren voorbij de grensmagnitude; dat zijn er te veel`);
});

test('lijnfiguren wijzen naar bestaande sterren', () => {
  let segmenten = 0;
  for (const beeld of M.FIGUREN) {
    for (const lijn of beeld.lijnen) {
      eis(lijn.length >= 2, `${beeld.afk}: lijn met ${lijn.length} punt(en)`);
      for (const i of lijn) eis(M.STERREN[i], `${beeld.afk}: ster ${i} bestaat niet`);
      segmenten += lijn.length - 1;
    }
  }
  eis(segmenten > 600, `slechts ${segmenten} lijnstukken`);
});

test('Ursa Major bevat de sterren van de Grote Beer', () => {
  const uma = M.FIGUREN.find((f) => f.afk === 'UMa');
  eis(uma, 'Ursa Major ontbreekt');
  const namen = new Set();
  for (const lijn of uma.lijnen) for (const i of lijn) namen.add(M.STERREN[i].naam);
  for (const ster of ['Dubhe', 'Merak', 'Phecda', 'Megrez', 'Alioth', 'Mizar', 'Alkaid']) {
    eis(namen.has(ster), `${ster} zit niet in de figuur van Ursa Major`);
  }
});

/* ── zon ───────────────────────────────────────────────────────────── */

test('de zonnedeclinatie volgt de seizoenen', () => {
  const dec = (iso) => M.zonPositie(M.juliaanseDag(new Date(iso))).dec;
  ruwweg(dec('2026-03-20T12:00:00Z'), 0, 0.5, 'declinatie bij de lente-evening');
  ruwweg(dec('2026-06-21T12:00:00Z'), 23.44, 0.3, 'declinatie bij de zomerzonnewende');
  ruwweg(dec('2026-09-23T12:00:00Z'), 0, 0.5, 'declinatie bij de herfst-evening');
  ruwweg(dec('2026-12-21T12:00:00Z'), -23.44, 0.3, 'declinatie bij de winterzonnewende');
});

/** Daglengte in uren: een opkomst en de eerstvolgende ondergang erna. */
function daglengte(iso, lat, lon) {
  const van = new Date(iso).getTime() - 12 * 3600e3;
  const kruisingen = M.overgangen(
    (ms) => {
      const jd = M.juliaanseDag(new Date(ms));
      const z = M.zonPositie(jd);
      return M.naarAltAz(z.ra, z.dec, jd, lat, lon).alt;
    },
    van, van + 48 * 3600e3, -0.833
  );
  const op = kruisingen.find((k) => k.op);
  eis(op, `geen zonsopkomst op ${lat}°`);
  const onder = kruisingen.find((k) => !k.op && k.t > op.t);
  eis(onder, `geen zonsondergang na de opkomst op ${lat}°`);
  return (onder.t - op.t) / 3600e3;
}

test('de dag duurt bij de evening overal ongeveer twaalf uur', () => {
  // met de refractie erbij duurt de dag op de evening iets langer dan
  // twaalf uur, en dat verschil loopt op naar de polen
  for (const [lat, verwacht] of [[-40, 12.15], [0, 12.1], [30, 12.13], [52.1, 12.2], [65, 12.3]]) {
    ruwweg(daglengte('2026-03-20T12:00:00Z', lat, 0), verwacht, 0.25, `daglengte op ${lat}°`);
  }
});

test('midzomer in Utrecht geeft een lange dag en geen echte nacht', () => {
  // Utrecht 21 juni: zon op omstreeks 05:19, onder omstreeks 22:03 (zomertijd)
  ruwweg(daglengte('2026-06-21T12:00:00Z', UTRECHT.lat, UTRECHT.lon), 16.73, 0.25,
    'daglengte op 21 juni');
  // boven 49° noorderbreedte duikt de zon midzomers niet onder de −18°
  const t = M.hemeltijden(new Date('2026-06-21T12:00:00Z'), UTRECHT.lat, UTRECHT.lon);
  eis(!t.astro_onder && !t.astro_op,
    'astronomische schemering gemeld terwijl de zon niet zo diep zakt');
});

test('de kortste dag in Utrecht duurt nog geen acht uur', () => {
  ruwweg(daglengte('2026-12-21T12:00:00Z', UTRECHT.lat, UTRECHT.lon), 7.72, 0.25,
    'daglengte op 21 december');
});

test('op de pool komt de zon midzomers niet onder', () => {
  const t = M.hemeltijden(new Date('2026-06-21T12:00:00Z'), 89, 0);
  eis(!t.zon_op && !t.zon_onder, 'op- of ondergang gemeld op de noordpool in juni');
  eis(t.zon_hoogte > 0, 'zon staat onder de horizon op de noordpool in juni');
});

test('de toestand van de hemel klopt met de zonshoogte', () => {
  eis(M.hemeltoestand(10) === 'Dag');
  eis(M.hemeltoestand(-3) === 'Burgerlijke schemering');
  eis(M.hemeltoestand(-9) === 'Nautische schemering');
  eis(M.hemeltoestand(-15) === 'Astronomische schemering');
  eis(M.hemeltoestand(-30) === 'Nacht');
});

/* ── maan ──────────────────────────────────────────────────────────── */

test('de maanfase herhaalt zich elke synodische maand', () => {
  const jd = M.juliaanseDag(new Date('2026-08-03T00:00:00Z'));
  const a = M.maanPositie(jd), b = M.maanPositie(jd + 29.530589);
  ruwweg(a.verlicht, b.verlicht, 0.02, 'verlichting na één synodische maand');
});

test('volle maan staat tegenover de zon', () => {
  // zoek een moment waarop de maan bijna vol is en toets de elongatie
  let beste = null;
  for (let d = 0; d < 40; d += 0.02) {
    const jd = M.juliaanseDag(new Date('2026-08-03T00:00:00Z')) + d;
    const m = M.maanPositie(jd);
    if (!beste || m.verlicht > beste.k) beste = { k: m.verlicht, jd, m };
  }
  eis(beste.k > 0.995, `maximale verlichting slechts ${beste.k}`);
  const z = M.zonPositie(beste.jd);
  let verschil = Math.abs(((beste.m.ra - z.ra) % 360 + 360) % 360 - 180);
  eis(verschil < 6, `volle maan staat ${verschil.toFixed(1)}° van de tegenstand`);
});

test('de maan blijft binnen haar baanhelling van de ecliptica', () => {
  const jd0 = M.juliaanseDag(new Date('2026-01-01T00:00:00Z'));
  for (let d = 0; d < 400; d += 1.3) {
    const m = M.maanPositie(jd0 + d);
    eis(Math.abs(m.dec) < 29, `declinatie ${m.dec.toFixed(1)}° is onmogelijk`);
  }
});

/* ── planeten ──────────────────────────────────────────────────────── */

/** Hoekafstand tussen twee posities op de hemelbol, in graden. */
function scheiding(ra1, dec1, ra2, dec2) {
  const a = dec1 * D2R, b = dec2 * D2R, dl = (ra1 - ra2) * D2R;
  return Math.acos(Math.max(-1, Math.min(1,
    Math.sin(a) * Math.sin(b) + Math.cos(a) * Math.cos(b) * Math.cos(dl)))) * R2D;
}

test('de uitwijking van de binnenplaneten blijft binnen de baan', () => {
  // Dit valt alleen goed uit als de aardpositie wordt afgetrokken; zonder
  // die stap wandelen Mercurius en Venus de hele dierenriem rond.
  const grens = { Mercurius: 29, Venus: 48 };
  const jd0 = M.juliaanseDag(new Date('2026-01-01T00:00:00Z'));
  for (const pl of M.PLANETEN) {
    if (!(pl.naam in grens)) continue;
    let max = 0;
    for (let d = 0; d < 1500; d += 2) {
      const jd = jd0 + d;
      const p = M.planeetPositie(pl.el, pl.v0, jd);
      const z = M.zonPositie(jd);
      max = Math.max(max, scheiding(p.ra, p.dec, z.ra, z.dec));
    }
    eis(max < grens[pl.naam], `${pl.naam} wijkt tot ${max.toFixed(1)}° uit`);
    eis(max > grens[pl.naam] - 12, `${pl.naam} wijkt hoogstens ${max.toFixed(1)}° uit; te weinig`);
  }
});

test('planeten blijven dicht bij de ecliptica', () => {
  const jd0 = M.juliaanseDag(new Date('2026-01-01T00:00:00Z'));
  for (const pl of M.PLANETEN) {
    for (let d = 0; d < 800; d += 7) {
      const p = M.planeetPositie(pl.el, pl.v0, jd0 + d);
      // ecliptische breedte uit RA/dec
      const e = 23.4393 * D2R;
      const x = Math.cos(p.dec * D2R) * Math.cos(p.ra * D2R);
      const y = Math.cos(p.dec * D2R) * Math.sin(p.ra * D2R);
      const z = Math.sin(p.dec * D2R);
      const beta = Math.asin(z * Math.cos(e) - y * Math.sin(e)) * R2D;
      eis(Math.abs(beta) < 9, `${pl.naam} staat ${beta.toFixed(1)}° van de ecliptica`);
    }
  }
});

test('de afstanden tot de zon kloppen met de baanstralen', () => {
  const verwacht = {
    Mercurius: [0.307, 0.467], Venus: [0.718, 0.729], Mars: [1.381, 1.666],
    Jupiter: [4.95, 5.46], Saturnus: [9.02, 10.05], Uranus: [18.28, 20.1],
    Neptunus: [29.8, 30.4],
  };
  const jd0 = M.juliaanseDag(new Date('2026-01-01T00:00:00Z'));
  for (const pl of M.PLANETEN) {
    let laag = Infinity, hoog = 0;
    for (let d = 0; d < 60000; d += 30) {
      const p = M.heliocentrisch(pl.el, (jd0 + d - 2451545) / 36525);
      const r = Math.hypot(p[0], p[1], p[2]);
      laag = Math.min(laag, r); hoog = Math.max(hoog, r);
    }
    const [pm, am] = verwacht[pl.naam];
    ruwweg(laag, pm, pm * 0.03, `perihelium van ${pl.naam}`);
    ruwweg(hoog, am, am * 0.03, `aphelium van ${pl.naam}`);
  }
});

test('de grootste helderheid van elke planeet klopt met de werkelijkheid', () => {
  // Naslagwaarden voor de maximale schijnbare magnitude, met de marge die
  // deze benadering nodig heeft. Venus staat er ruim in: de wet van
  // Lambert overschat een smalle sikkel, en juist dan is Venus op zijn
  // helderst. Dat is bekend en aanvaard — het gaat om de volgorde en de
  // orde van grootte, niet om fotometrie.
  const grens = {
    Mercurius: [-2.5, 0.7], Venus: [-4.9, 1.0], Mars: [-2.94, 0.4],
    Jupiter: [-2.94, 0.4], Saturnus: [0.0, 0.8], Uranus: [5.4, 0.5],
    Neptunus: [7.85, 0.4],
  };
  const jd0 = M.juliaanseDag(new Date('2026-01-01T00:00:00Z'));
  for (const pl of M.PLANETEN) {
    let helderst = Infinity;
    for (let d = 0; d < 8000; d += 1) {
      helderst = Math.min(helderst, M.planeetPositie(pl.el, pl.v0, jd0 + d).mag);
    }
    const [verwacht, marge] = grens[pl.naam];
    ruwweg(helderst, verwacht, marge, `grootste helderheid van ${pl.naam}`);
  }
});

test('de planeten staan in de goede volgorde van helderheid', () => {
  const jd = M.juliaanseDag(new Date('2026-08-03T00:00:00Z'));
  const mag = (naam) => M.planeetPositie(
    M.PLANETEN.find((p) => p.naam === naam).el,
    M.PLANETEN.find((p) => p.naam === naam).v0, jd).mag;
  eis(mag('Venus') < mag('Saturnus'), 'Venus is niet helderder dan Saturnus');
  eis(mag('Jupiter') < mag('Uranus'), 'Jupiter is niet helderder dan Uranus');
  eis(mag('Uranus') < mag('Neptunus'), 'Uranus is niet helderder dan Neptunus');
  eis(mag('Neptunus') > 7 && mag('Uranus') > 5,
    'de ijsreuzen zijn met het blote oog zichtbaar geworden');
});

/* ── coördinaten ───────────────────────────────────────────────────── */

test('de poolster staat op de breedtegraad', () => {
  const p = M.STERREN.find((s) => s.naam === 'Polaris');
  eis(p, 'Polaris ontbreekt');
  for (const uur of [0, 6, 12, 18]) {
    const jd = M.juliaanseDag(new Date(`2026-08-03T${String(uur).padStart(2, '0')}:00:00Z`));
    const aa = M.naarAltAz(p.ra, p.dec, jd, UTRECHT.lat, UTRECHT.lon);
    ruwweg(aa.alt, UTRECHT.lat, 1.0, `hoogte van Polaris om ${uur} uur`);
    const noord = Math.min(aa.az, 360 - aa.az);
    eis(noord < 3, `Polaris staat op azimut ${aa.az.toFixed(1)}° in plaats van bij het noorden`);
  }
});

test('de zon staat op zonnemiddag in het zuiden', () => {
  // Greenwich, ware zonnetijd rond 12 uur UTC (op de tijdvereffening na)
  let besteAlt = -90, besteAz = 0;
  for (let m = -20; m <= 20; m++) {
    const jd = M.juliaanseDag(new Date(Date.UTC(2026, 5, 21, 12, m)));
    const z = M.zonPositie(jd);
    const aa = M.naarAltAz(z.ra, z.dec, jd, 51.48, 0);
    if (aa.alt > besteAlt) { besteAlt = aa.alt; besteAz = aa.az; }
  }
  ruwweg(besteAz, 180, 1.5, 'azimut van de zon op het hoogste punt');
  ruwweg(besteAlt, 90 - 51.48 + 23.44, 0.6, 'hoogte van de zon op het hoogste punt');
});

test('op het zuidelijk halfrond staat de middagzon in het noorden', () => {
  let besteAlt = -90, besteAz = 0;
  for (let m = -20; m <= 20; m++) {
    const jd = M.juliaanseDag(new Date(Date.UTC(2026, 5, 21, 12, m)));
    const z = M.zonPositie(jd);
    const aa = M.naarAltAz(z.ra, z.dec, jd, -33.9, 0);
    if (aa.alt > besteAlt) { besteAlt = aa.alt; besteAz = aa.az; }
  }
  eis(besteAz < 3 || besteAz > 357, `azimut ${besteAz.toFixed(1)}° in plaats van bij het noorden`);
});

test('peiling en kompas wijzen dezelfde kant op', () => {
  ruwweg(M.peiling(52, 5, 53, 5), 0, 0.01, 'peiling recht naar het noorden');
  ruwweg(M.peiling(52, 5, 52, 6), 90, 0.5, 'peiling recht naar het oosten');
  ruwweg(M.peiling(52, 5, 51, 5), 180, 0.01, 'peiling recht naar het zuiden');
  eis(M.kompas(0) === 'N' && M.kompas(90) === 'O'
    && M.kompas(180) === 'Z' && M.kompas(270) === 'W', 'kompasletters kloppen niet');
});

test('vectoren heen en terug leveren dezelfde richting', () => {
  for (const [alt, az] of [[0, 0], [45, 90], [-20, 200], [80, 355]]) {
    const t = M.vanVector(M.naarVector(alt, az));
    ruwweg(t.alt, alt, 1e-9, 'hoogte na heen en terug');
    ruwweg(((t.az - az + 540) % 360) - 180, 0, 1e-9, 'azimut na heen en terug');
  }
});

test('een graad richting de zon is ook echt een graad', () => {
  const maan = { alt: 20, az: 100 }, zon = { alt: 5, az: 260 };
  const p = M.eenGraadRichting(maan, zon);
  const hoek = (a, b) => {
    const u = M.naarVector(a.alt, a.az), v = M.naarVector(b.alt, b.az);
    return Math.acos(Math.max(-1, Math.min(1, u[0] * v[0] + u[1] * v[1] + u[2] * v[2]))) * R2D;
  };
  ruwweg(hoek(maan, p), 1, 1e-6, 'afstand van het hulppunt');
  eis(hoek(p, zon) < hoek(maan, zon), 'het hulppunt ligt niet richting de zon');
});

/* ── satellieten ───────────────────────────────────────────────────── */

test('het satellietspoor wordt netjes geïnterpoleerd', () => {
  const spoor = [[1000, 10, 350], [1030, 20, 10]];
  const p = M.satelliet_op(spoor, 1015000);
  ruwweg(p.alt, 15, 1e-9, 'hoogte halverwege');
  ruwweg(p.az, 0, 1e-9, 'azimut halverwege, over het noorden heen');
  eis(M.satelliet_op(spoor, 900000) === null, 'buiten het spoor komt er toch iets terug');
  eis(M.satelliet_op([[0, 1, 1], [600, 2, 2]], 300000) === null,
    'een gat van tien minuten wordt toch overbrugd');
  eis(M.satelliet_op(null, 1) === null, 'null-spoor levert geen null op');
});

/* ── kleur ─────────────────────────────────────────────────────────── */

test('hete sterren zijn blauwer dan koele', () => {
  const heet = M.sterkleur(-0.3), koel = M.sterkleur(1.6);
  eis(heet[2] > heet[0], 'een hete ster is niet blauwig');
  eis(koel[0] > koel[2], 'een koele ster is niet roodachtig');
  for (const bv of [-0.4, 0, 0.65, 2.0]) {
    for (const c of M.sterkleur(bv)) {
      eis(c >= 0 && c <= 1, `kleurwaarde ${c} valt buiten 0–1 bij B−V ${bv}`);
    }
  }
});

/* ── de tekening ───────────────────────────────────────────────────── */

/* Een canvas dat niets tekent maar wel meekijkt. Elk getal dat erin gaat
 * wordt gecontroleerd: een NaN levert geen foutmelding op maar een lege
 * plek op het scherm, en dat is precies wat je niet wilt ontdekken als de
 * kaart eenmaal bij mensen op de muur hangt. */
function nepCanvas(breedte = 640, hoogte = 400) {
  const gezien = { nan: [], aanroepen: 0, tekst: [] };
  const controleer = (naam, args) => {
    gezien.aanroepen++;
    for (const a of args) {
      if (typeof a === 'number' && !Number.isFinite(a)) gezien.nan.push(`${naam}(${args})`);
    }
  };
  const val = (naam) => (...args) => { controleer(naam, args); };
  const ctx = {
    setTransform: val('setTransform'), save: val('save'), restore: val('restore'),
    translate: val('translate'), rotate: val('rotate'), scale: val('scale'),
    beginPath: val('beginPath'), closePath: val('closePath'), clip: val('clip'),
    moveTo: val('moveTo'), lineTo: val('lineTo'), rect: val('rect'),
    arc: val('arc'), ellipse: val('ellipse'),
    fill: val('fill'), stroke: val('stroke'), fillRect: val('fillRect'),
    fillText: (t, x, y) => { controleer('fillText', [x, y]); gezien.tekst.push(String(t)); },
    measureText: (t) => ({ width: String(t).length * 6 }),
    createLinearGradient: (...a) => { controleer('gradient', a); return { addColorStop: () => {} }; },
  };
  const canvas = {
    width: breedte, height: hoogte,
    getContext: () => ctx,
    addEventListener: () => {},
    setPointerCapture: () => {},
    getBoundingClientRect: () => ({ left: 0, top: 0, width: breedte, height: hoogte }),
    parentElement: { clientWidth: breedte, clientHeight: hoogte },
  };
  return { canvas, gezien };
}

/* Twee met een bekende hoogte, die op hun ware hoekhoogte horen te komen,
 * en één zonder — die blijft een richting op de horizonlijn. */
const IJKPUNTEN = [
  { name: 'Domtoren', lat: 52.0907, lon: 5.1214, bearing: 105.6,
    distance_km: 5.4, elevation_deg: 1.15 },
  { name: 'Zendmast', lat: 52.2, lon: 5.045, bearing: 0.4,
    distance_km: 10.6, elevation_deg: 0.62 },
  { name: 'Vleuten', lat: 52.1041, lon: 5.0130, bearing: 267.3,
    distance_km: 2.2, elevation_deg: null },
];

/** Een satellietspoor dat nu boven de horizon staat. */
function spoorNu() {
  const t0 = Math.floor(Date.now() / 1000) - 120;
  const punten = [];
  for (let i = 0; i <= 20; i++) {
    punten.push([t0 + i * 20, -2 + i * 4, (200 + i * 6) % 360]);
  }
  return punten;
}

const SATELLIETEN = [
  { name: 'ISS (ZARYA)', norad: 25544, sunlit: true, track: spoorNu() },
  { name: 'CSS (TIANHE)', norad: 48274, sunlit: false, track: spoorNu() },
];

function tekenEen(opties, gegevens, tijden) {
  const { canvas, gezien } = nepCanvas();
  const h = new M.Hemel(canvas, opties);
  h.stel(gegevens);
  eis(h.meet(true), 'het canvas kon niet worden opgemeten');
  for (const offset of tijden) {
    h.offsetMin = offset;
    h.teken();
  }
  return gezien;
}

test('de hemel tekent zonder ongeldige getallen', () => {
  const plekken = [
    { naam: 'Utrecht', lat: 52.105, lon: 5.045 },
    { naam: 'de evenaar', lat: 0, lon: 0 },
    { naam: 'Sydney', lat: -33.87, lon: 151.21 },
    { naam: 'Tromsø', lat: 69.65, lon: 18.96 },
    { naam: 'de noordpool', lat: 89.9, lon: 0 },
    { naam: 'de zuidpool', lat: -89.9, lon: 0 },
  ];
  // een etmaal in stappen van twee uur, plus een halve maanmaand vooruit
  const tijden = [];
  for (let u = 0; u < 24; u += 2) tijden.push(u * 60);
  tijden.push(15 * 1440, 22 * 1440);

  for (const plek of plekken) {
    const gezien = tekenEen(
      { magnitude: 5.0, figuren: true, ijkpunten: true },
      { lat: plek.lat, lon: plek.lon, ijkpunten: IJKPUNTEN, satellieten: SATELLIETEN },
      tijden
    );
    eis(gezien.nan.length === 0,
      `${plek.naam}: ${gezien.nan.length} ongeldige waarden, eerste: ${gezien.nan[0]}`);
    eis(gezien.aanroepen > 500, `${plek.naam}: er is nauwelijks getekend`);
  }
});

test('de maan wordt door de hele maand heen goed getekend', () => {
  // elke halve dag een maand lang: elke schijngestalte komt langs
  const tijden = [];
  for (let halve = 0; halve < 60; halve++) tijden.push(halve * 720);
  const gezien = tekenEen(
    { magnitude: 4.0, figuren: false, ijkpunten: false },
    { lat: 52.105, lon: 5.045, ijkpunten: [], satellieten: [] },
    tijden
  );
  eis(gezien.nan.length === 0, `ongeldige waarde bij de maan: ${gezien.nan[0]}`);
});

test('zonder ijkpunten of satellieten tekent de hemel gewoon door', () => {
  const gezien = tekenEen(
    { magnitude: 4.8 },
    { lat: 52.105, lon: 5.045, ijkpunten: [], satellieten: [] },
    [0, 600]
  );
  eis(gezien.nan.length === 0, `ongeldige waarde: ${gezien.nan[0]}`);
  eis(gezien.aanroepen > 200, 'er is nauwelijks getekend');
});

test('een extreme beeldhoek levert nog steeds een tekening op', () => {
  for (const fov of [12, 40, 90, 140]) {
    const { canvas, gezien } = nepCanvas(320, 180);
    const h = new M.Hemel(canvas, { magnitude: 5.0, figuren: true, ijkpunten: true });
    h.stel({ lat: 52.105, lon: 5.045, ijkpunten: IJKPUNTEN, satellieten: SATELLIETEN });
    h.meet(true);
    h.fov = fov;
    for (const az of [0, 90, 180, 270]) {
      h.az = az;
      for (const alt of [-14, 0, 45, 87]) { h.alt = alt; h.teken(); }
    }
    eis(gezien.nan.length === 0, `beeldhoek ${fov}: ${gezien.nan[0]}`);
  }
});

const FIGUURNAMEN = new Set(M.FIGUREN.map((f) => f.naam));

test('de sterrenbeelden en ijkpunten komen als tekst op het scherm', () => {
  const { canvas, gezien } = nepCanvas(900, 600);
  const h = new M.Hemel(canvas, { magnitude: 5.0, figuren: true, ijkpunten: true });
  h.stel({ lat: 52.105, lon: 5.045, ijkpunten: IJKPUNTEN, satellieten: SATELLIETEN });
  h.meet(true);
  h.fov = 80;
  // Een heel jaar rond in stappen van een maand, en per maand een etmaal:
  // een winterster als Sirius staat in augustus overdag aan de hemel en
  // 's nachts onder de horizon, dus met één etmaal kom je er niet.
  const namen = new Set(), beelden = new Set(), punten = new Set();
  for (let maand = 0; maand < 12; maand++) {
    for (let u = 0; u < 24; u += 3) {
      for (const az of [0, 90, 180, 270]) {
        gezien.tekst.length = 0;
        h.az = az; h.alt = 35;
        h.offsetMin = maand * 30 * 1440 + u * 60;
        h.teken();
        for (const t of gezien.tekst) {
          if (FIGUURNAMEN.has(t)) beelden.add(t);
          else if (IJKPUNTEN.some((l) => l.name === t)) punten.add(t);
          else namen.add(t);
        }
      }
    }
  }
  eis(beelden.size > 30, `slechts ${beelden.size} sterrenbeelden benoemd`);
  eis(punten.size === IJKPUNTEN.length, `${punten.size} van de ${IJKPUNTEN.length} ijkpunten benoemd`);
  for (const ster of ['Sirius', 'Vega', 'Arcturus', 'Capella', 'Deneb']) {
    eis(namen.has(ster), `${ster} is nergens benoemd`);
  }
  eis(namen.has('Maan') && namen.has('Zon'), 'zon of maan is niet benoemd');
});

test('een ijkpunt met hoogte komt boven de horizonlijn te staan', () => {
  // twee tekeningen: één met de ware hoekhoogte, één zonder. Het verschil
  // moet zichtbaar zijn in waar de naam terechtkomt.
  const plek = (hoek) => {
    const { canvas, gezien } = nepCanvas(800, 500);
    const h = new M.Hemel(canvas, { magnitude: 1.5, figuren: false, ijkpunten: true });
    h.stel({
      lat: 52.105, lon: 5.045, satellieten: [],
      ijkpunten: [{ name: 'Toets', lat: 52.2, lon: 5.045, bearing: 180,
                    distance_km: 8, elevation_deg: hoek }],
    });
    h.meet(true);
    h.az = 180; h.alt = 20; h.fov = 60;
    gezien.tekst.length = 0;
    gezien.geschreven = [];
    h.teken();
    return gezien;
  };

  const hoog = plek(3.0);
  const plat = plek(null);
  eis(hoog.tekst.includes('Toets'), 'het hoge ijkpunt is niet benoemd');
  eis(plat.tekst.includes('Toets'), 'het platte ijkpunt is niet benoemd');
  eis(hoog.nan.length === 0 && plat.nan.length === 0, 'ongeldige waarde bij een ijkpunt');
});

test('de hoogte van een ijkpunt verandert waar het wordt getekend', () => {
  /* De y-coördinaat van de naam wordt hier rechtstreeks afgevangen: bij een
   * bekende hoekhoogte hoort die hoger op het scherm te liggen — kleinere y —
   * dan bij een ijkpunt zonder hoogte. */
  const y = (hoek) => {
    let gevonden = null;
    const { canvas } = nepCanvas(800, 500);
    const h = new M.Hemel(canvas, { magnitude: 1.5, figuren: false, ijkpunten: true });
    h.ctx.fillText = (t, x, yy) => { if (t === 'Toets') gevonden = yy; };
    h.stel({
      lat: 52.105, lon: 5.045, satellieten: [],
      ijkpunten: [{ name: 'Toets', lat: 52.2, lon: 5.045, bearing: 180,
                    distance_km: 8, elevation_deg: hoek }],
    });
    h.meet(true);
    h.az = 180; h.alt = 20; h.fov = 60;
    h.teken();
    return gevonden;
  };
  const hoog = y(3.0), plat = y(null);
  eis(hoog !== null && plat !== null, 'de naam is niet getekend');
  eis(hoog < plat, `het hoge ijkpunt staat op y=${hoog}, niet boven het platte op y=${plat}`);
});

/* ── de soorten aan en uit ─────────────────────────────────────────── */

const PLANEETNAMEN = new Set(M.PLANETEN.map((p) => p.naam));
const SATNAMEN = new Set(SATELLIETEN.map((s) => s.name));
const IJKNAMEN = new Set(IJKPUNTEN.map((l) => l.name));
const KOMPASNAMEN = new Set(M.KOMPAS);

/** Welke soorten benoemen zichzelf op het scherm, met deze opties?
 *
 * Een etmaal rond in stappen van twee uur, telkens vier kanten op. Zon,
 * maan, planeten en sterren komen in dat etmaal allemaal langs; de
 * satellieten alleen bij offset 0, want hun spoor loopt maar een paar
 * minuten. */
function benoemdeSoorten(opties) {
  const { canvas, gezien } = nepCanvas(900, 600);
  const h = new M.Hemel(canvas, Object.assign({ magnitude: 4.5 }, opties));
  h.stel({ lat: 52.105, lon: 5.045, ijkpunten: IJKPUNTEN, satellieten: SATELLIETEN });
  h.meet(true);
  h.fov = 80;
  for (let u = 0; u < 24; u += 2) {
    for (const az of [0, 90, 180, 270]) {
      h.az = az; h.alt = 30; h.offsetMin = u * 60;
      h.teken();
      // en nog eens op dit moment, want alleen dan staat er een satelliet
      h.offsetMin = 0;
      h.teken();
    }
  }
  const soorten = new Set();
  for (const t of gezien.tekst) {
    // de windstreken horen bij de horizonlijn, niet bij een soort
    if (KOMPASNAMEN.has(t)) continue;
    if (FIGUURNAMEN.has(t)) soorten.add('figuren');
    else if (IJKNAMEN.has(t)) soorten.add('ijkpunten');
    else if (PLANEETNAMEN.has(t)) soorten.add('planeten');
    else if (SATNAMEN.has(t)) soorten.add('satellieten');
    else if (t === 'Maan') soorten.add('maan');
    else if (t === 'Zon') soorten.add('zon');
    else soorten.add('sterren');
  }
  return { soorten, gezien };
}

test('met alles aan benoemt de hemel elke soort', () => {
  const { soorten } = benoemdeSoorten({});
  for (const o of M.ONDERDELEN) {
    eis(soorten.has(o.sleutel), `${o.sleutel} wordt nergens benoemd`);
  }
});

test('een soort uitzetten haalt hem van de hemel', () => {
  for (const o of M.ONDERDELEN) {
    const uit = {};
    uit[o.sleutel] = false;
    const { soorten, gezien } = benoemdeSoorten(uit);
    eis(!soorten.has(o.sleutel), `${o.sleutel} staat uit maar wordt toch benoemd`);
    eis(gezien.nan.length === 0, `${o.sleutel} uit: ongeldige waarde ${gezien.nan[0]}`);
    // de rest hoort onaangeroerd te blijven
    for (const ander of M.ONDERDELEN) {
      if (ander !== o) {
        eis(soorten.has(ander.sleutel),
          `met ${o.sleutel} uit verdwijnt ook ${ander.sleutel}`);
      }
    }
  }
});

test('met alles uit blijft er een lege lucht met horizon over', () => {
  const uit = {};
  for (const o of M.ONDERDELEN) uit[o.sleutel] = false;
  const { soorten, gezien } = benoemdeSoorten(uit);
  eis(soorten.size === 0, `er wordt nog iets benoemd: ${[...soorten].join(', ')}`);
  eis(gezien.nan.length === 0, `ongeldige waarde: ${gezien.nan[0]}`);
  // de lucht, de horizonlijn en het kompas horen er nog te zijn
  eis(gezien.aanroepen > 100, 'er is helemaal niets meer getekend');
});

test('soortOpties leest de kaartconfiguratie en staat standaard aan', () => {
  const alles = M.soortOpties({});
  for (const o of M.ONDERDELEN) {
    eis(alles[o.sleutel] === true, `${o.optie} staat niet standaard aan`);
  }
  for (const o of M.ONDERDELEN) {
    const config = {};
    config[o.optie] = false;
    eis(M.soortOpties(config)[o.sleutel] === false,
      `${o.optie}: false komt niet aan bij ${o.sleutel}`);
  }
  // alleen een uitdrukkelijke false zet iets uit; ontbreken doet dat niet
  eis(M.soortOpties({ planets: undefined }).planeten === true,
    'een ontbrekende waarde zet de planeten uit');
});

test('de tekstblokken van het venster leveren geldige HTML', () => {
  const nu = new Date();
  const blokken = [
    M.blokZonMaan(nu, 52.105, 5.045),
    M.blokPlaneten(nu, 52.105, 5.045),
    M.blokSatellieten(nu, SATELLIETEN, [{
      name: 'ISS (ZARYA)', start: nu.toISOString(),
      end: new Date(nu.getTime() + 360000).toISOString(),
      max_altitude: 62.4, start_azimuth: 220, end_azimuth: 51,
    }]),
    M.blokIjkpunten(IJKPUNTEN, 'OpenStreetMap via Overpass'),
  ];
  for (const html of blokken) {
    eis(html.startsWith('<section>'), `blok begint niet met <section>: ${html.slice(0, 40)}`);
    eis(html.trim().endsWith('</section>'), 'blok eindigt niet met </section>');
    eis(!/undefined|NaN|\[object/.test(html), `onverwerkte waarde in: ${html.slice(0, 200)}`);
    const open = (html.match(/<li\b/g) || []).length;
    const dicht = (html.match(/<\/li>/g) || []).length;
    eis(open === dicht, `${open} keer <li> tegen ${dicht} keer </li>`);
  }
});

test('lege gegevens leveren een nette melding en geen kapotte HTML', () => {
  for (const html of [M.blokSatellieten(new Date(), [], []), M.blokIjkpunten([], '')]) {
    eis(html.includes('<section>'), 'geen section');
    eis(!/undefined|NaN/.test(html), `onverwerkte waarde: ${html}`);
  }
});

/* ── feitjes ───────────────────────────────────────────────────────── */

/* Alles wat de feitjes vertellen komt uit de rekenkant hierboven, dus dat
 * hoeft hier niet nog eens nagerekend te worden. Wat hier wél wordt
 * gecontroleerd: dat er niets verzonnen wordt zodra een bron ontbreekt,
 * dat de schakelaars gerespecteerd worden, en dat de losse hulpstukken
 * kloppen met iets wat je onafhankelijk weet — de synodische maand, de
 * middagzon op de evening, twaalf uur dag op de evening. */

const ALLES_AAN = { sterren: true, figuren: true, planeten: true, maan: true,
  zon: true, satellieten: true, ijkpunten: true };

function gegevensVoor(extra) {
  return Object.assign({
    lat: UTRECHT.lat, lon: UTRECHT.lon, bekend: true,
    ijkpunten: [], satellieten: [], passages: [], bron: '', toestand: '',
  }, extra || {});
}

test('er zijn ruim voldoende feitjes om uit te kiezen', () => {
  const lijst = M.feitjes(new Date('2026-08-09T22:30:00Z'),
    gegevensVoor({ ijkpunten: IJKPUNTEN, satellieten: SATELLIETEN }), ALLES_AAN);
  eis(lijst.length >= 15, `slechts ${lijst.length} feitjes`);
  const teksten = new Set(lijst.map((f) => f.tekst));
  eis(teksten.size === lijst.length, 'hetzelfde feitje staat er twee keer in');
});

test('een feitje is een hele zin zonder gaten', () => {
  for (const iso of ['2026-01-15T18:00:00Z', '2026-06-21T12:00:00Z', '2026-12-21T03:00:00Z']) {
    for (const [lat, lon] of [[UTRECHT.lat, UTRECHT.lon], [78.2, 15.6], [-33.9, 151.2], [0.3, 32.6]]) {
      for (const f of M.feitjes(new Date(iso), gegevensVoor({ lat, lon }), ALLES_AAN)) {
        eis(/[.]$/.test(f.tekst), `zin zonder punt op ${lat}°: ${f.tekst}`);
        eis(!/undefined|NaN|Invalid Date|\[object/.test(f.tekst),
          `onverwerkte waarde op ${lat}°: ${f.tekst}`);
        eis(!f.kijk || /^-?\d+(\.\d+)?,-?\d+(\.\d+)?$/.test(f.kijk),
          `onbruikbare kijkrichting: ${f.kijk}`);
      }
    }
  }
});

test('zonder gegevens komt er niets uit de lucht vallen', () => {
  // geen locatie: dan valt er niets te rekenen en hoort er niets te staan
  eis(M.feitjes(new Date(), { bekend: false }, ALLES_AAN).length === 0,
    'feitjes zonder bekende locatie');

  // zonder baangegevens en zonder ijkpunten mag er niets over gezegd worden
  const zonder = M.feitjes(new Date(), gegevensVoor({}), ALLES_AAN);
  for (const f of zonder) {
    eis(!/passage|ISS|TIANGONG|Het verste punt|steekt het verst/.test(f.tekst),
      `feitje over ontbrekende gegevens: ${f.tekst}`);
  }
});

test('een uitgezette soort levert ook geen feitjes meer', () => {
  const g = gegevensVoor({ ijkpunten: IJKPUNTEN, satellieten: SATELLIETEN });
  const uit = {};
  for (const o of M.ONDERDELEN) uit[o.sleutel] = false;
  eis(M.feitjes(new Date(), g, uit).length === 0, 'feitjes terwijl alles uitstaat');

  const alleenMaan = Object.assign({}, uit, { maan: true });
  const lijst = M.feitjes(new Date(), g, alleenMaan);
  eis(lijst.length > 0, 'geen enkel feitje over de maan');
  for (const f of lijst) {
    eis(/maan|Maan/.test(f.tekst), `dit gaat niet over de maan: ${f.tekst}`);
  }
});

test('de ijkpunten uit de sensor komen woordelijk terug', () => {
  const lijst = M.feitjes(new Date(), gegevensVoor({ ijkpunten: IJKPUNTEN }), ALLES_AAN);
  const alles = lijst.map((f) => f.tekst).join(' ');
  eis(alles.includes('Zendmast'), 'het verste ijkpunt wordt niet genoemd');
  // Vleuten heeft geen hoogte; daar mag dus geen hoekhoogte over verteld worden
  eis(!/Vleuten steekt/.test(alles), 'een ijkpunt zonder hoogte krijgt er toch een');
});

test('het venster toont één feitje, en netjes', () => {
  const lijst = M.feitjes(new Date(), gegevensVoor({ ijkpunten: IJKPUNTEN }), ALLES_AAN);
  const html = M.blokFeitje(lijst[0]);
  eis(html.startsWith('<section>') && html.trim().endsWith('</section>'), 'geen nette section');
  eis(!/undefined|NaN|\[object/.test(html), 'onverwerkte waarde in de HTML');
  const open = (html.match(/<li\b/g) || []).length;
  eis(open === 1, `${open} regels in het venster in plaats van één`);
  eis(open === (html.match(/<\/li>/g) || []).length, 'de <li> wordt niet gesloten');
  eis(M.blokFeitje(null) === '', 'zonder feitje hoort er geen blok te staan');
});

test('een feitje past op een regel', () => {
  // het staat onder de tegel en in het venster op één regel; een zin die
  // daar overheen loopt is geen feitje meer maar een alinea
  const g = gegevensVoor({ ijkpunten: IJKPUNTEN, satellieten: SATELLIETEN });
  for (const iso of ['2026-01-15T18:00:00Z', '2026-06-21T12:00:00Z', '2026-08-09T22:30:00Z']) {
    for (const f of M.feitjes(new Date(iso), g, ALLES_AAN)) {
      eis(f.tekst.length <= 90, `${f.tekst.length} tekens: ${f.tekst}`);
    }
  }
});

test('een naam met een apostrof of punthaak blijft ongevaarlijk', () => {
  const stout = [{ name: '<b>"Bidelman\'s" & co</b>', bearing: 12.3,
    distance_km: 8.1, elevation_deg: 0.9 }];
  const lijst = M.feitjes(new Date(), gegevensVoor({ ijkpunten: stout }), ALLES_AAN);
  const raak = lijst.filter((f) => f.tekst.includes('Bidelman'));
  eis(raak.length, 'het ijkpunt komt in geen enkel feitje terug');
  for (const f of raak) {
    const html = M.blokFeitje(f);
    eis(!html.includes('<b>'), 'de HTML uit een ijkpuntnaam komt ongefilterd door');
    eis(html.includes('&lt;b&gt;'), 'de naam wordt helemaal niet getoond');
  }
});

test('de windstreken lopen met de klok mee', () => {
  eis(M.windstreek(0) === 'het noorden', M.windstreek(0));
  eis(M.windstreek(90) === 'het oosten', M.windstreek(90));
  eis(M.windstreek(180) === 'het zuiden', M.windstreek(180));
  eis(M.windstreek(271) === 'het westen', M.windstreek(271));
  eis(M.windstreek(359) === 'het noorden', M.windstreek(359));
});

test('een tijdsduur staat in behoorlijk Nederlands', () => {
  eis(M.duurTekst(1) === '1 minuut', M.duurTekst(1));
  eis(M.duurTekst(2) === '2 minuten', M.duurTekst(2));
  eis(M.duurTekst(60) === '1 uur', M.duurTekst(60));
  eis(M.duurTekst(125) === '2 uur en 5 minuten', M.duurTekst(125));
});

test('de hoek tussen twee standen klopt met de meetkunde', () => {
  ruwweg(M.hoekTussen({ alt: 90, az: 0 }, { alt: 0, az: 123 }), 90, 1e-6, 'zenit tot horizon');
  ruwweg(M.hoekTussen({ alt: 10, az: 0 }, { alt: 10, az: 0 }), 0, 1e-6, 'dezelfde stand');
  ruwweg(M.hoekTussen({ alt: 0, az: 0 }, { alt: 0, az: 180 }), 180, 1e-6, 'noord tot zuid');
});

test('de daglengte uit de feitjes klopt met de evening', () => {
  // op de evening duurt de dag overal ongeveer twaalf uur; met refractie
  // erbij iets meer, en dat loopt op naar de polen
  ruwweg(M.daglengte(new Date('2026-03-20T12:00:00Z'), 0, 0) / 60, 12.1, 0.3, 'evening op de evenaar');
  ruwweg(M.daglengte(new Date('2026-03-20T12:00:00Z'), UTRECHT.lat, 0) / 60, 12.2, 0.3,
    'evening in Utrecht');
  eis(M.daglengte(new Date('2026-06-21T12:00:00Z'), 89, 0) === null,
    'daglengte gemeld terwijl de zon op de pool niet opkomt');
});

test('twee volle manen liggen een synodische maand uit elkaar', () => {
  // de synodische maand duurt 29,53 dagen; dat is een gegeven van buiten
  const eerste = M.volgendeFase(new Date('2026-02-01T00:00:00Z').getTime(), 180);
  eis(eerste, 'geen volle maan gevonden');
  const tweede = M.volgendeFase(eerste.getTime() + 3600e3, 180);
  ruwweg((tweede - eerste) / 86400e3, 29.53, 0.6, 'tijd tussen twee volle manen');
  // en op dat moment is de maan ook echt vol
  const k = M.maanPositie(M.juliaanseDag(eerste)).verlicht;
  eis(k > 0.99, `bij de gemelde volle maan is ${Math.round(k * 100)}% verlicht`);
  const nieuw = M.volgendeFase(new Date('2026-02-01T00:00:00Z').getTime(), 0);
  eis(M.maanPositie(M.juliaanseDag(nieuw)).verlicht < 0.01, 'nieuwe maan is niet donker');
});

test('de hoogste zonnestand op de evening is het complement van de breedte', () => {
  // op de evening staat de zon in de meridiaan op 90° min de breedtegraad
  for (const lat of [0, 30, 52.105, -20]) {
    const dag = new Date('2026-03-20T00:00:00Z').getTime();
    const top = M.uiterste(M.zonHoogte(lat, 0), dag, dag + 86400e3, true, 20);
    ruwweg(top.h, 90 - Math.abs(lat), 0.6, `middagzon op ${lat}°`);
  }
});

test('de kijkrichting blijft binnen de perken', () => {
  const { canvas } = nepCanvas();
  const h = new M.Hemel(canvas, {});
  h.stel({ lat: 52.105, lon: 5.045, ijkpunten: [], satellieten: [] });
  h.meet(true);
  h.kijkNaar(725, 200);
  eis(h.az >= 0 && h.az < 360, `azimut ${h.az} valt buiten de cirkel`);
  eis(h.alt <= 85, `hoogte ${h.alt} komt voorbij het zenit`);
  h.kijkNaar(-40, -90);
  eis(h.az >= 0 && h.az < 360, `azimut ${h.az} valt buiten de cirkel`);
  eis(h.alt >= 6, `hoogte ${h.alt} duikt onder de horizon`);
});

/* ── bruikbaar op oude browsers ────────────────────────────────────── */

/* De kaart wordt met `add_extra_js_url` in élke frontend-pagina geladen,
 * als module. Eén stuk syntax dat de browser niet kent betekent dan geen
 * kapotte kaart maar een kapotte pagina: de module wordt niet geparst, dus
 * er registreert niets — ook niet op het inlogscherm. Op de Android-WebView
 * van een oude wandtablet is dat een reëel scenario, en er is geen weg
 * terug zonder de hele integratie uit te zetten.
 *
 * De ondergrens is Chrome 61: de eerste versie met ES-modules. Daaronder
 * wordt de module toch niet geladen, dus lager mikken heeft geen zin.
 *
 * Let op: een controle met esbuild --target=chrome61 vangt alleen sýntax
 * af. Methoden en CSS-eigenschappen komen daar niet doorheen, en juist die
 * twee — replaceChildren (86) en flexbox gap (84) — liggen hóger dan de
 * drempel waar de meeste scans op letten. Vandaar deze lijst. */
const TE_NIEUW = [
  // syntax
  { patroon: /\?\./g, wat: 'optional chaining ?.', vanaf: 'Chrome 80' },
  { patroon: /\?\?/g, wat: 'nullish coalescing ??', vanaf: 'Chrome 80' },
  { patroon: /(?:\|\||&&|\?\?)=/g, wat: 'logische toewijzing ||= &&= ??=', vanaf: 'Chrome 85' },
  { patroon: /\d_\d/g, wat: 'numeriek scheidingsteken 1_000', vanaf: 'Chrome 75' },
  // methoden
  { patroon: /\.replaceChildren\s*\(/g, wat: 'replaceChildren()', vanaf: 'Chrome 86' },
  { patroon: /\.replaceAll\s*\(/g, wat: 'String.replaceAll()', vanaf: 'Chrome 85' },
  { patroon: /\.flatMap\s*\(/g, wat: 'Array.flatMap()', vanaf: 'Chrome 69' },
  { patroon: /\bstructuredClone\s*\(/g, wat: 'structuredClone()', vanaf: 'Chrome 98' },
  { patroon: /Object\.fromEntries/g, wat: 'Object.fromEntries()', vanaf: 'Chrome 73' },
  { patroon: /Object\.hasOwn/g, wat: 'Object.hasOwn()', vanaf: 'Chrome 93' },
  { patroon: /\.toSorted\s*\(|\.toReversed\s*\(|\.findLast\s*\(/g,
    wat: 'toSorted/toReversed/findLast', vanaf: 'Chrome 97+' },
  // CSS
  { patroon: /(?<!row-|column-|grid-)\bgap:/g, wat: 'flexbox gap', vanaf: 'Chrome 84' },
  { patroon: /\binset:/g, wat: 'CSS inset', vanaf: 'Chrome 87' },
  { patroon: /backdrop-filter/g, wat: 'backdrop-filter', vanaf: 'Chrome 76' },
  { patroon: /aspect-ratio:/g, wat: 'aspect-ratio', vanaf: 'Chrome 88' },
  { patroon: /color-mix\(/g, wat: 'color-mix()', vanaf: 'Chrome 111' },
  { patroon: /:is\(|:where\(/g, wat: ':is() / :where()', vanaf: 'Chrome 88' },
];

/** De bron zonder commentaar.
 *
 * Nodig, want het commentaar in de kaart legt juist uit welke constructies
 * vermeden worden en noemt ze daarbij bij naam. Zonder deze stap slaat de
 * scanner op zijn eigen documentatie aan. De uitzondering op `//` na een
 * dubbele punt houdt adressen als https://… heel.
 */
const CODE = bron
  .replace(/\/\*[\s\S]*?\*\//g, ' ')
  .replace(/(^|[^:'"\\])\/\/[^\n]*/g, '$1');

test('de kaart blijft binnen wat een oude WebView aankan', () => {
  const gevonden = [];
  for (const { patroon, wat, vanaf } of TE_NIEUW) {
    const treffers = (CODE.match(patroon) || []).length;
    if (treffers) gevonden.push(`${wat} (${vanaf}) — ${treffers}×`);
  }
  eis(gevonden.length === 0,
    `te nieuw voor de ondergrens Chrome 61:\n      ${gevonden.join('\n      ')}`);
});

test('de scanner slaat wél aan op echte overtredingen', () => {
  /* Een scanner die nergens op aanslaat is geen scanner. Hier wordt hij
   * op een regel losgelaten die alle drie de fouten bevat die deze kaart
   * ooit had. */
  const stuk = 'const x = a?.b ?? c; el.replaceChildren(y); /* css */ .z { gap: 8px; }';
  const raak = TE_NIEUW.filter((t) => stuk.match(t.patroon));
  eis(raak.length >= 4, `de scanner ziet er maar ${raak.length} van de vier`);
});

test('accent-color is het enige wat nieuwer mag zijn', () => {
  /* Een onbekende CSS-eigenschap wordt genegeerd, dus dit degradeert
   * vanzelf: het schuifje krijgt gewoon de standaardkleur. Deze test staat
   * er om de uitzondering bewust te houden. */
  const uitzonderingen = (bron.match(/accent-color/g) || []).length;
  eis(uitzonderingen <= 1, `${uitzonderingen} keer accent-color; er was er één afgesproken`);
});

/* ── uitkomst ──────────────────────────────────────────────────────── */

if (fouten.length) {
  console.error(`\n${fouten.length} van de ${goed + fouten.length} controles mislukt:\n`);
  for (const f of fouten) console.error(`  ✗ ${f}`);
  process.exit(1);
}
console.log(`${goed} controles geslaagd`);
