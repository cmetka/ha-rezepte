// Rezepte-Karte der Integration „Rezepte“ (https://github.com/cmetka/ha-rezepte)
// Fotos -> POST /api/rezepte/foto -> Dienst rezepte.aus_fotos (KI über ai_task) -> To-do-Liste
// Link/YouTube -> Dienst rezepte.aus_link -> To-do-Liste
// Angebote -> Dienst rezepte.aus_angeboten -> Vorschläge -> auf Wunsch in die To-do-Liste
// Konfiguration (alles optional, sonst aus den Einstellungen der Integration):
//   type: custom:rezepte-card
//   entity: todo.rezepte        einkaufsliste: todo.einkauf        kochliste: todo.kochplan

const KATEGORIE_ICON = {
  "Frühstück": "🥐", "Vorspeise": "🥟", "Suppe": "🍲", "Salat": "🥗", "Hauptgericht": "🍝",
  "Beilage": "🥔", "Dessert": "🍮", "Kuchen & Gebäck": "🎂", "Brot": "🍞", "Getränk": "🥤",
  "Snack": "🥨", "Sauce & Dip": "🥫", "Sonstiges": "🍽️",
};

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const euro = (x) => Number(x || 0).toFixed(2).replace(".", ",") + " €";
const MIN_REST = 2;   // darunter gilt das Wochenbudget als ausgeschöpft: weiteres Gericht ohne Limit

// "520 kcal · Kohlenhydrate 12 g · Fett 20 g · pro Portion (geschätzt)" -> {kcal, kohlenhydrate, …, je, geschaetzt}
const NAEHR = [["kcal", /(\d+)\s*kcal/i], ["eiweiss", /eiweiß\s*(\d+)/i], ["kohlenhydrate", /kohlenhydrate\s*(\d+)/i],
  ["fett", /fett\s*(\d+)/i], ["ballaststoffe", /ballaststoffe\s*(\d+)/i]];
function parseNaehr(text) {
  if (!text) return null;
  const n = {};
  for (const [k, re] of NAEHR) { const m = text.match(re); if (m) n[k] = +m[1]; }
  if (!Object.keys(n).length) return null;
  n.je = (text.match(/pro\s+(.+?)\s*(?:\(|$)/i) || [])[1] || "Portion";
  n.geschaetzt = !/laut rezept/i.test(text);
  return n;
}

// Nur Fotos von Wikimedia Commons; ohne Nachweis (Urheber · Lizenz · Dateiseite) wird keins gezeigt
const BILD_RE = /^https:\/\/(?:upload|thumb)\.wikimedia\.org\/wikipedia\/commons\/[^\s"'<>?]+$/;
function parseBild(url, nachweis) {
  if (!url || !BILD_RE.test(url)) return null;
  const teile = String(nachweis || "").split(" · ");
  const seite = teile.pop() || "";
  if (teile.length < 2 || !/^https:\/\/commons\.wikimedia\.org\/wiki\/File:/.test(seite)) return null;
  const lizenz = teile.pop();
  return { url, autor: teile.join(" · "), lizenz, seite };
}
const bildUrl = (b, breite) => b.url.replace(/\/\d+px-([^/]*)$/, `/${breite}px-$1`);
const htmlBild = (b, breite) => `<img class="foto" src="${esc(bildUrl(b, breite))}" alt="" loading="lazy" referrerpolicy="no-referrer">`;
const LIZENZ_LINK = (l) => {
  const m = String(l).match(/^cc[ -]by(-sa)?[ -](\d\.\d)/i);
  return m ? `https://creativecommons.org/licenses/by${(m[1] || "").toLowerCase()}/${m[2]}/` : /^cc0/i.test(l) ? "https://creativecommons.org/publicdomain/zero/1.0/" : "";
};
const nachweis = (b) => {
  const l = LIZENZ_LINK(b.lizenz);
  return `<a href="${esc(b.seite)}" target="_blank" rel="noopener noreferrer">Foto: ${esc(b.autor)}</a>, ${l ? `<a href="${l}" target="_blank" rel="noopener noreferrer">${esc(b.lizenz)}</a>` : esc(b.lizenz)}, via Wikimedia Commons`;
};
// Freie Fotos suchen: direkt aus dem Browser bei Wikimedia Commons (offene Schnittstelle, origin=* ohne Anmeldung)
const FREI = /^(cc0\b|public domain$|pd\b|cc[ -]by(-sa)?[ -]\d)/i;
const UNPASSEND = /\b(menu|speisekarte|sign|logo|packag\w*|packung|label|advert\w*|poster|stamp|seeds?|samen|semillas|map|diagram|drawing|factory|book|1[6-9]\d\d)\b/i;
const warte = (ms) => new Promise((ok) => setTimeout(ok, ms));
async function fotosSuchen(begriff, versuche = 2) {
  const p = new URLSearchParams({ action: "query", format: "json", origin: "*", generator: "search", gsrnamespace: "6", gsrlimit: "30",
    gsrsearch: `filetype:bitmap ${begriff}`, prop: "imageinfo", iiprop: "url|size|mime|extmetadata",
    iiextmetadatafilter: "Artist|LicenseShortName", iiurlwidth: "960" });
  const r = await fetch("https://commons.wikimedia.org/w/api.php?" + p, { referrerPolicy: "no-referrer", credentials: "omit" });
  const j = r.ok ? await r.json() : { error: { info: "HTTP " + r.status } };
  if (j.error) {
    if (versuche > 1) { await warte(3000); return fotosSuchen(begriff, versuche - 1); }
    throw new Error("Wikimedia ist gerade überlastet – bitte später nochmal");
  }
  // Der Name des Urhebers kommt als HTML; ein eigenes Dokument liest nur den Text und führt nichts aus
  const text = (x) => (new DOMParser().parseFromString(String((x && x.value) || ""), "text/html").body.textContent || "").replace(/\s+/g, " ").trim();
  return Object.values((j.query && j.query.pages) || {}).sort((a, b) => a.index - b.index).map((s) => {
    const i = (s.imageinfo || [{}])[0], m = i.extmetadata || {}, v = i.width / i.height;
    const b = { url: String(i.thumburl || "").split("?")[0], autor: (text(m.Artist) || "Unbekannt").replace(/ · /g, ", ").slice(0, 80),
      lizenz: text(m.LicenseShortName), seite: String(i.descriptionurl || "").split("?")[0] };
    const gut = /^image\/(jpeg|png|webp)$/.test(i.mime) && i.width >= 800 && v >= 0.7 && v <= 2.2 && FREI.test(b.lizenz) &&
      !UNPASSEND.test(String(s.title).replace(/_/g, " ")) && parseBild(b.url, `${b.autor} · ${b.lizenz} · ${b.seite}`);
    return gut ? b : null;
  }).filter(Boolean).slice(0, 12);
}
// Erstes passendes Foto, möglichst keins, das schon ein anderes Rezept hat; null = nichts gefunden
async function fotoFinden(begriffe, vergeben) {
  for (const b of String(begriffe).split(",").map((x) => x.trim()).filter((x) => x.length > 1).slice(0, 4)) {
    const treffer = await fotosSuchen(b);
    if (treffer.length) { const f = treffer.find((x) => !vergeben.has(x.url)) || treffer[0]; vergeben.add(f.url); return f; }
    await warte(300);
  }
  return null;
}
const bildKopf = (b) => (b ? { Bild: b.url, Bildnachweis: `${b.autor} · ${b.lizenz} · ${b.seite}`, Bildsuche: "" } : { Bild: "keins", Bildnachweis: "", Bildsuche: "" });

const START_FOTOS = {
  rezepte: { url: "https://thumb.wikimedia.org/wikipedia/commons/thumb/7/77/Hellingen_Museum_Rezeptbuch-20250914-RM-160526.jpg/960px-Hellingen_Museum_Rezeptbuch-20250914-RM-160526.jpg",
    autor: "Reinhold Möller Ermell", lizenz: "CC BY-SA 4.0", seite: "https://commons.wikimedia.org/wiki/File:Hellingen_Museum_Rezeptbuch-20250914-RM-160526.jpg" },
  woche: { url: "https://thumb.wikimedia.org/wikipedia/commons/thumb/4/48/Veggies_on_a_cutting_board.jpg/960px-Veggies_on_a_cutting_board.jpg",
    autor: "Robert Loescher", lizenz: "CC BY-SA 4.0", seite: "https://commons.wikimedia.org/wiki/File:Veggies_on_a_cutting_board.jpg" },
};

// Kopfzeilen im Rezepttext setzen, ersetzen oder (Wert leer) entfernen – wie setze_kopf in naehrwerte.py
function setzeKopf(text, werte) {
  const zeilen = text.split("\n");
  let ende = zeilen.findIndex((z) => !z.trim() || /^\s*[#>]/.test(z));
  if (ende < 0) ende = zeilen.length;
  const kopf = zeilen.slice(0, ende), rest = zeilen.slice(ende);
  for (const [name, wert] of Object.entries(werte)) {
    const i = kopf.findIndex((z) => z.trim().toLowerCase().startsWith(name.toLowerCase() + ":"));
    const neu = wert ? [`${name}: ${wert}`] : [];
    if (i >= 0) kopf.splice(i, 1, ...neu); else kopf.push(...neu);
  }
  if (kopf.length && rest.length && rest[0].trim()) rest.unshift("");
  return [...kopf, ...rest].join("\n");
}

function parseRezept(item) {
  const r = { uid: item.uid, titel: item.summary, meta: {}, zutaten: [], schritte: [], tipp: [], hinweis: [], roh: item.description || "" };
  let teil = "meta";
  for (const zeile of r.roh.split("\n")) {
    const z = zeile.trim();
    if (!z) { if (teil === "meta") teil = "frei"; continue; }
    const h = z.match(/^##\s+(.*)$/);
    if (h) {
      const n = h[1].toLowerCase();
      teil = n.startsWith("zutat") ? "zutaten" : n.startsWith("zubereit") ? "schritte" : "tipp";
      continue;
    }
    if (z.startsWith(">")) { r.hinweis.push(z.replace(/^>\s*/, "")); continue; }
    if (teil === "meta") {
      const m = z.match(/^([^:]{2,20}):\s*(.*)$/);
      if (m) { r.meta[m[1].trim().toLowerCase()] = m[2].trim(); continue; }
      teil = "frei";
    }
    if (teil === "zutaten") {
      const g = z.match(/^###\s+(.*)$/);
      if (g) r.zutaten.push({ gruppe: g[1] });
      else r.zutaten.push({ text: z.replace(/^[-*]\s*/, "") });
    } else if (teil === "schritte") {
      r.schritte.push(z.replace(/^\d+[.)]\s*/, ""));
    } else {
      r.tipp.push(z);
    }
  }
  r.kategorie = r.meta.kategorie || "Sonstiges";
  r.unbearbeitet = r.kategorie === "Unbearbeitet";
  r.portionen = parseInt(r.meta.portionen, 10) || 0;
  r.naehr = parseNaehr(r.meta["nährwerte"]);
  r.bild = parseBild(r.meta.bild, r.meta.bildnachweis);
  r.fotos = (r.meta.fotos || "").split(",").map((s) => s.trim()).filter((s) => /^[a-z0-9-]+$/.test(s));
  return r;
}

// "Portionen: N" im Kopfteil (vor der ersten Leerzeile/Überschrift) setzen, ersetzen oder bei 0 entfernen
function setzePortionen(text, n) {
  const zeilen = text.split("\n");
  let ende = zeilen.findIndex((z) => !z.trim() || /^#/.test(z.trim()));
  if (ende < 0) ende = zeilen.length;
  const i = zeilen.slice(0, ende).findIndex((z) => /^\s*portionen\s*:/i.test(z));
  if (i >= 0) {
    if (n) zeilen[i] = `Portionen: ${n}`; else zeilen.splice(i, 1);
  } else if (n) {
    const k = zeilen.slice(0, ende).findIndex((z) => /^\s*kategorie\s*:/i.test(z));
    zeilen.splice(k >= 0 ? k + 1 : 0, 0, `Portionen: ${n}`);
  }
  return zeilen.join("\n");
}

// Menge am Zeilenanfang skalieren ("1/2", "½", "1,5", "2-3", "1 1/2")
const BRUCH = { "½": 0.5, "¼": 0.25, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 0.125 };
function zahl(s) {
  s = s.trim();
  if (BRUCH[s] !== undefined) return BRUCH[s];
  let m = s.match(/^(\d+)\s*([½¼¾⅓⅔⅛])$/); if (m) return +m[1] + BRUCH[m[2]];
  m = s.match(/^(\d+)\s+(\d+)\/(\d+)$/); if (m) return +m[1] + m[2] / m[3];
  m = s.match(/^(\d+)\/(\d+)$/); if (m) return m[1] / m[2];
  return parseFloat(s.replace(",", "."));
}
function schoen(x) {
  if (x >= 10) return String(Math.round(x));
  const r = Math.round(x * 4) / 4, ganz = Math.floor(r), rest = r - ganz;
  const b = { 0.25: "¼", 0.5: "½", 0.75: "¾" }[rest];
  if (b && Math.abs(x - r) < 0.05) return (ganz ? ganz + " " : "") + b;
  return String(Math.round(x * 10) / 10).replace(".", ",");
}
function skaliere(text, f) {
  if (f === 1) return text;
  const re = /^(\d+\s+\d+\/\d+|\d+\s*[½¼¾⅓⅔⅛]|\d+\/\d+|[½¼¾⅓⅔⅛]|\d+(?:[.,]\d+)?)(\s*[-–]\s*(\d+(?:[.,]\d+)?))?/;
  const m = text.match(re);
  if (!m) return text;
  let neu = schoen(zahl(m[1]) * f);
  if (m[3]) neu += "–" + schoen(zahl(m[3]) * f);
  return neu + text.slice(m[0].length);
}

// Preis ist nur ein Richtwert oder von der KI geschätzt (≈)
const ungefaehr = (p) => p.quelle === "geschaetzt" || p.herkunft === "Richtwert";

// „Was kostet das heute?“: an der Kasse zählen ganze Packungen. Brauchen mehrere Zutaten denselben Artikel (Butter für
// Teig und Guss), wird erst zusammengezählt, dann aufgerundet. Bis 5 % über einer Packung reicht die Packung noch.
function kassenSumme(posten, f) {
  const packungen = new Map();
  let summe = 0;
  for (const p of posten) {
    if (p.preis == null) continue;
    if (p.packung_preis == null || p.anteil == null) { summe += p.preis * f; continue; }
    const e = packungen.get(p.artikel) || { preis: p.packung_preis, anteil: 0 };
    e.anteil += p.anteil * f;
    packungen.set(p.artikel, e);
  }
  for (const e of packungen.values()) summe += e.preis * Math.max(1, Math.ceil(e.anteil - 0.05));
  return Math.round(summe * 100) / 100;
}

// ---------- Wochen & Datum (Wochen beginnen montags; Schlüssel = Datum des Montags) ----------
const MONATE = ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sep.", "Okt.", "Nov.", "Dez."];
const TAGE = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"];
const TAGE_LANG = ["Sonntag", "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag"];
const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const ausIso = (s) => { const [j, m, t] = String(s).split("-").map(Number); return new Date(j, m - 1, t); };
const plusTage = (s, n) => { const d = ausIso(s); d.setDate(d.getDate() + n); return iso(d); };
const montagVon = (d = new Date()) => {
  const x = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  x.setDate(x.getDate() - ((x.getDay() + 6) % 7));
  return iso(x);
};
function zeitraum(woche) {
  const a = ausIso(woche), b = ausIso(plusTage(woche, 6));
  return a.getMonth() === b.getMonth()
    ? `${a.getDate()}.–${b.getDate()}. ${MONATE[b.getMonth()]}`
    : `${a.getDate()}. ${MONATE[a.getMonth()]} – ${b.getDate()}. ${MONATE[b.getMonth()]}`;
}
function wocheName(woche) {
  const n = Math.round((ausIso(woche) - ausIso(montagVon())) / (7 * 864e5));
  return n === 0 ? "Diese Woche" : n === 1 ? "Nächste Woche" : n === -1 ? "Letzte Woche" : n > 1 ? `In ${n} Wochen` : `Vor ${-n} Wochen`;
}
const tagKurz = (s) => { const d = ausIso(s); return { wt: TAGE[d.getDay()], tag: d.getDate() }; };
const tagLang = (s) => { const d = ausIso(s); return `${TAGE_LANG[d.getDay()]}, ${d.getDate()}. ${MONATE[d.getMonth()]}`; };

// ---------- Zutaten: Menge und Name trennen, Mengen zusammenzählen ----------
const EINHEITEN = "kg|g|mg|ml|cl|dl|l|EL|TL|Msp\\.?|Prisen?|Pck\\.?|Päckchen|Packungen?|Dosen?|Bund|Stück|Stk\\.?|Scheiben?|Zehen?|Becher|Gläser|Glas|Tassen?|Handvoll|Zweige?|Blätter|Blatt|Köpfe|Kopf|Knollen?|Stangen?|Tüten?|Beutel|Schuss|Spritzer|Würfel";
const ZAHL = "\\d+\\s+\\d+\\/\\d+|\\d+\\s*[½¼¾⅓⅔⅛]|\\d+\\/\\d+|[½¼¾⅓⅔⅛]|\\d+(?:[.,]\\d+)?";
const MENGE_RE = new RegExp(`^((?:ca\\.\\s*)?(?:${ZAHL})(?:\\s*[-–]\\s*(?:${ZAHL}))?(?:\\s*(?:${EINHEITEN})(?![a-zäöüß]))?)\\s+(.+)$`, "i");
const MENGE_TEIL_RE = new RegExp(`^(${ZAHL})(?:\\s*[-–]\\s*(?:${ZAHL}))?\\s*(.*)$`, "i");

function teileZutat(text) {
  const t = String(text || "").trim();
  const m = t.match(MENGE_RE);
  return m ? { menge: m[1].trim(), name: m[2].trim() } : { menge: "", name: t };
}

// ---------- Mengen in der Zubereitung ----------
const EINHEIT_RE = new RegExp(`(^|[^\\wäöüÄÖÜß,./-])(${ZAHL})(\\s*[-–]\\s*(?:${ZAHL}))?(\\s*)(${EINHEITEN})(?![a-zäöüßA-ZÄÖÜ])`, "g");
const wortStamm = (w) => { const k = w.toLowerCase(); return k.length > 3 ? k.replace(/(er|en|n|e|s)$/, "") : k; };
// Hauptwort einer Zutat: "frisches Puten-Fonduefleisch (Lidl)" -> "Fonduefleisch", "Butter zum Braten" -> "Butter"
function hauptwort(name) {
  const kurz = name.replace(/\(.*?\)/g, " ").split(/,|\s(?:zum|zur|für|oder|aus|in|im|mit|nach|und|à)\s/)[0];
  const w = (kurz.match(/[A-ZÄÖÜ][a-zäöüß]+/g) || []).pop();
  return w || "";
}
// Meint das Wort im Text diese Zutat? "Zwiebeln" = Zwiebel, "Fleisch" = Fonduefleisch, "Öl" = Speiseöl
function meint(wort, haupt) {
  const w = wortStamm(wort), h = wortStamm(haupt);
  if (w === h) return true;
  return h.endsWith(w) && (/^öl$/i.test(wort) || (wort.length >= 4 && w.length >= 3));
}
const TEILMENGE = /(hälfte|drittel|viertel|teil|rest|restlich\w*|übrig\w*|etwas|wenig|bisschen|schuss|prise|je)\s+(?:\S+\s+){0,2}$/i;
const ZAHL_DAVOR = new RegExp(`(?:^|[^\\w])(?:${ZAHL})(?:\\s*(?:${EINHEITEN}))?\\s+(?:[a-zäöüß-]+\\s+){0,2}$`);
// Schritte mit Mengen: vorhandene Angaben auf die Portionen umrechnen (`fText`), fehlende hinter die erste Nennung
// setzen („Fleisch (500 g)“). Im Zweifel – Zutat doppelt in der Liste oder aufgeteilt – bleibt der Text, wie er ist.
function schritteMitMengen(schritte, zutaten, f, fText = f) {
  const liste = zutaten.map((t) => ({ ...teileZutat(skaliere(t, f)), haupt: hauptwort(teileZutat(t).name) })).filter((z) => z.haupt);
  const wer = (wort) => {
    const genau = liste.filter((z) => wortStamm(z.haupt) === wortStamm(wort));
    return genau.length ? genau : liste.filter((z) => meint(wort, z.haupt));
  };
  const fertig = new Set();
  const funde = schritte.map((s) => [...s.matchAll(/[A-ZÄÖÜ][a-zäöüß]+(?![a-zäöüß-])/g)].map((m) => ({ wort: m[0], i: m.index, z: wer(m[0]) })).filter((x) => x.z.length));
  // Zutaten, die schon mit Menge oder als Teilmenge vorkommen, nicht ergänzen
  schritte.forEach((s, n) => funde[n].forEach((x) => {
    const davor = s.slice(0, x.i);
    x.zahl = ZAHL_DAVOR.test(davor);
    if (x.zahl || TEILMENGE.test(davor) || /^\s*\((?:ca\.\s*)?[\d½¼¾⅓⅔⅛]/.test(s.slice(x.i + x.wort.length))) x.z.forEach((z) => fertig.add(z));
  }));
  return schritte.map((s, n) => {
    const einf = [];
    for (const x of funde[n]) {
      if (x.zahl && fText !== 1) {  // "1 Zwiebel" ohne Einheit umrechnen; mit Einheit erledigt das EINHEIT_RE
        const m = s.slice(0, x.i).match(new RegExp(`(${ZAHL})(\\s+(?:[a-zäöüß-]+\\s+){0,2})$`));
        if (m) einf.push({ i: m.index, weg: m[1].length, text: skaliere(m[1], fText) });
      }
      const z = x.z.length === 1 ? x.z[0] : null;
      if (!z || !z.menge || fertig.has(z)) continue;
      fertig.add(z);
      einf.push({ i: x.i + x.wort.length, weg: 0, text: ` (${z.menge}${/[a-zäöüß]/i.test(z.menge.replace(/^ca\.\s*/i, "")) ? "" : " Stück"})` });
    }
    // Von hinten nach vorn einsetzen; vorhandene Mengen nur in den Stücken dazwischen umrechnen
    const rechne = (t) => (fText === 1 ? t : t.replace(EINHEIT_RE, (_, vor, a, b, luft, e) => vor + skaliere(a + (b || ""), fText) + luft + e));
    let aus = "", pos = 0;
    for (const e of einf.sort((a, b) => a.i - b.i)) { if (e.i < pos) continue; aus += rechne(s.slice(pos, e.i)) + e.text; pos = e.i + e.weg; }
    return aus + rechne(s.slice(pos));
  });
}

// Für die Einkaufsliste: "Zwiebel (gewürfelt)", "Zwiebeln, fein gehackt" -> "Zwiebel(n)"
// „Käse, gerieben“ → „Käse“; „Salz, Pfeffer“ (zweites Wort groß = zweite Zutat) → „Salz & Pfeffer“
const einkaufsName = (name) => {
  const teile = name.replace(/\s*\(.*?\)/g, "").split(",").map((s) => s.replace(/\s+/g, " ").trim()).filter(Boolean);
  const liste = [teile[0] || ""];
  for (const s of teile.slice(1)) if (/^[A-ZÄÖÜ]/.test(s) && !/\s/.test(s)) liste.push(s); else break;
  return liste.length > 1 ? `${liste.slice(0, -1).join(", ")} & ${liste[liste.length - 1]}` : liste[0];
};
// Schlüssel zum Zusammenzählen: Einzahl und Mehrzahl gleich („Zwiebel“/„Zwiebeln“, „Tomate“/„Tomaten“)
const stammName = (name) => name.toLowerCase().replace(/(?<=[a-zäöüß]{3})(en|n|e|s)$/, "");

function mengenSumme(liste) {
  const summen = new Map(), rest = [];
  for (const roh of liste) {
    const m = roh.replace(/^ca\.\s*/i, "").match(MENGE_TEIL_RE);
    if (!m) { rest.push(roh); continue; }
    let n = zahl(m[1]), e = m[2].trim();
    if (!isFinite(n)) { rest.push(roh); continue; }
    if (/^kg$/i.test(e)) { n *= 1000; e = "g"; } else if (/^l$/i.test(e)) { n *= 1000; e = "ml"; }
    const s = summen.get(e.toLowerCase()) || { n: 0, e };
    s.n += n;
    summen.set(e.toLowerCase(), s);
  }
  return [...[...summen.values()].map(({ n, e }) =>
    e === "g" && n >= 1000 ? `${schoen(n / 1000)} kg` : e === "ml" && n >= 1000 ? `${schoen(n / 1000)} l` : `${schoen(n)}${e ? " " + e : ""}`),
  ...rest].join(" + ");
}

// Abteilung raten, wenn die KI keine genannt hat (ältere Pläne)
const ABTEILUNG_WOERTER = [
  ["gewuerze", /salz|pfeffer|pulver|gewürz|curry|kreuzkümmel|zimt|muskat|oregano|thymian|majoran|kräuter der provence|lorbeer|brühe|fond|öl\b|öl$|olivenöl|rapsöl|essig|sojasauce|sojasoße|senf|ketchup|mayonnaise|honig|zucker|sirup|chiliflocken|vanille|backpulver|hefe|stärke|tomatenmark|sambal|sriracha|worcester/],
  ["tiefkuehl", /\btk\b|tk-|tiefkühl|gefroren/],
  ["fleisch_fisch", /hähnchen|huhn|hühner|pute|puten|rind|schwein|hack|lachs|fisch|forelle|kabeljau|garnele|speck|schinken|wurst|filet|steak|kassler|salami|chorizo|lamm|geschnetzeltes|schnitzel|frikadelle|thunfisch/],
  ["kuehlregal", /milch|sahne|joghurt|quark|käse|mozzarella|feta|parmesan|gouda|butter|\bei(er)?\b|schmand|crème|creme|frischkäse|tofu|ricotta|mascarpone|skyr|hummus|gnocchi|blätterteig|pizzateig|tortellini|maultasch/],
  ["brot", /brot|brötchen|baguette|toast|wrap|tortilla|fladen|naan|pita|semmel|ciabatta|burger-?bun/],
  ["vorrat", /nudel|spaghetti|penne|fusilli|tagliatelle|lasagne|reis|couscous|bulgur|linsen|kichererbsen|mehl|dose|passiert|konserve|haferflocken|quinoa|kokosmilch|bohnen|mais|polenta|nüsse|mandeln|rosinen|paniermehl|semmelbrösel|tomaten, gehackt|stückige tomaten/],
  ["obst_gemuese", /kartoffel|zwiebel|knoblauch|tomate|paprika|gurke|zucchini|möhre|karotte|brokkoli|blumenkohl|spinat|salat|lauch|porree|sellerie|pilz|champignon|aubergine|kürbis|ingwer|zitrone|limette|apfel|banane|beere|petersilie|basilikum|koriander|schnittlauch|dill|minze|kohl|rucola|avocado|erbse|bohne|radieschen|rote bete|fenchel|spargel|mango|orange|birne|chili/],
];
const ABTEILUNGEN_STD = [
  { id: "obst_gemuese", name: "Obst & Gemüse", icon: "🥦" }, { id: "fleisch_fisch", name: "Fleisch & Fisch", icon: "🥩" },
  { id: "kuehlregal", name: "Kühlregal", icon: "🧀" }, { id: "brot", name: "Brot & Backwaren", icon: "🥖" },
  { id: "vorrat", name: "Vorrat", icon: "🥫" }, { id: "tiefkuehl", name: "Tiefkühl", icon: "🧊" },
  { id: "gewuerze", name: "Gewürze, Öl & Saucen", icon: "🧂" }, { id: "sonstiges", name: "Sonstiges", icon: "🛒" },
];
function abteilungRaten(name) {
  const n = name.toLowerCase();
  for (const [abt, re] of ABTEILUNG_WOERTER) if (re.test(n)) return abt;
  return "sonstiges";
}

// ---------- Tellerbild: ein gemaltes Kachelbild statt Foto (Farbe aus dem Titel, Symbol aus dem Gericht) ----------
const TELLER_EMOJI = [
  [/lachs|fisch|forelle|kabeljau|seelachs|thunfisch|scholle/, "🐟"], [/garnele|shrimp|scampi/, "🍤"],
  [/pizza|flammkuchen/, "🍕"], [/burger/, "🍔"], [/taco|wrap|burrito|quesadilla|fajita/, "🌮"],
  [/curry|dal\b|dhal/, "🍛"], [/suppe|eintopf|chili|gulasch|ramen|stew/, "🍲"], [/salat/, "🥗"],
  [/nudel|pasta|spaghetti|penne|lasagne|tortellini|gnocchi|maultasch|spätzle|tagliatelle|orzo/, "🍝"],
  [/risotto|paella|reis|bowl/, "🍚"], [/pfanne|auflauf|gratin|shakshuka|frittata|ofen/, "🥘"],
  [/hähnchen|huhn|chicken|pute|geflügel/, "🍗"], [/steak|rind|schnitzel|frikadelle|hack|braten|kotelett/, "🥩"],
  [/kartoffel|pommes|rösti|wedges/, "🥔"], [/omelett|rührei|spiegelei|\bei(er)?\b/, "🍳"],
  [/brot|sandwich|toast|bagel|baguette/, "🥪"], [/gemüse|zucchini|brokkoli|blumenkohl|kürbis/, "🥦"],
  [/pfannkuchen|crêpe|waffel/, "🥞"],
];
const TELLER_FARBEN = [["#ffe3cf", "#ffb48c"], ["#e4f2da", "#a9d68e"], ["#fdeab9", "#f3c457"], ["#f9dae0", "#ee9fae"],
  ["#dfe7fb", "#9db6ee"], ["#ede0f7", "#c6a2e3"], ["#d9f3ef", "#86d0c2"]];
function teller(v, art, marke = "") {
  let h = 7;
  for (const c of String(v.titel || "")) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  const [f1, f2] = TELLER_FARBEN[h % TELLER_FARBEN.length];
  const t = String(v.titel || "").toLowerCase();
  const e = (TELLER_EMOJI.find(([re]) => re.test(t)) || [])[1] || KATEGORIE_ICON[v.kategorie] || "🍽️";
  return `<span class="teller t-${art}" style="--t1:${f1};--t2:${f2}"><span class="teller-rund">${e}</span>${v.bild && BILD_RE.test(v.bild.url || "") ? htmlBild(v.bild, art === "gross" ? 960 : 330) : ""}${marke}</span>`;
}

const zahlZutaten = (r) => { const n = r.zutaten.filter((z) => z.text).length; return n ? `${n} ${n === 1 ? "Zutat" : "Zutaten"}` : ""; };
const naehrChips = (n) => [n.kcal != null ? `<b>🔥 ${n.kcal} kcal</b>` : "", n.eiweiss != null ? `<i>Eiweiß ${n.eiweiss} g</i>` : "",
  n.kohlenhydrate != null ? `<i>KH ${n.kohlenhydrate} g</i>` : "", n.fett != null ? `<i>Fett ${n.fett} g</i>` : "",
  `<small>pro ${esc(n.je)}</small>`].join("");

// Fortschrittsring (Budget, Einkauf): Umfang bei r = 15,5 ist 97,4
const ring = (pct, klasse = "") => `<span class="ring ${klasse} ${pct > 100 ? "drueber" : ""}"><svg viewBox="0 0 36 36" aria-hidden="true">
  <circle cx="18" cy="18" r="15.5" class="ring-hg"/><circle cx="18" cy="18" r="15.5" class="ring-vg"
  stroke-dasharray="${(Math.min(Math.max(pct, 0), 100) * 0.974).toFixed(1)} 97.4"/></svg><b>${pct}%</b></span>`;

// Märkte ohne Logo: neutrales Kürzel in eigener Farbe
const MARKT_FARBEN = ["#ff7a3d", "#2bb39a", "#6c7ae0", "#e0a63a", "#d9548c", "#4aa3df", "#8a6fd1"];
const kuerzel = (name) => {
  const w = String(name).split(/\s+/).filter(Boolean);
  return w.length > 1 ? (w[0][0] + w[1][0]).toUpperCase() : String(name).slice(0, 2);
};
// Echte Marktlogos: liegen optional unter /local/rezepte/logos/<id>.svg (vom Nutzer selbst abgelegt, keine Markenzeichen im Repo)
const MARKT_LOGOS = ["penny", "lidl", "aldi_nord", "aldi_sued", "rewe", "kaufland", "netto"];
const logoMarkt = (id) => MARKT_LOGOS.includes(String(id)) ? `/local/rezepte/logos/${id}.svg` : "";

class RezepteCard extends HTMLElement {
  setConfig(config) {
    this._cfgKarte = { ...config };
    this._cfg = { ...config };
    // Einstellungen der Integration immer holen (Angebote, Haushalt, YouTube); Listen aus der Karte haben Vorrang
    this._cfgGeladen = false;
    this._cfgHolt = false;
    this._rezepte = [];
    this._suche = "";
    this._kat = "";
    this._offen = null;      // uid des geöffneten Rezepts
    this._plan = null;       // aus dem Wochenplan geöffnet: {uid, posten, personen} – Zutaten mit Preisen
    this._mitPreisen = false;
    this._faktor = 1;
    this._portionen = 0;
    this._seiten = [];       // ausgewählte Fotos (File)
    this._link = "";         // eingetippter Rezept-Link
    this._wach = null;       // Screen-Wake-Lock, solange ein Rezept offen ist (seit 2026-12-21)
    this._wachAus = false;   // von Hand ausgeschaltet
    this._wachZuletzt = Date.now();
    this._kauf = null;       // offene Einkaufs-Abfrage {titel, zutaten:[{text, da}], wahl:Set}
    this._heute = new Map(); // „Was kostet das heute?“ je Rezept-uid: {tag, zutaten, posten, …} oder {laeuft} / {fehler}
    this._status = "";
    this._statusArt = "";
    this._busy = false;
    this._bilder = {};       // foto -> url
    this._bearbeiten = false;
    this._start = true;      // Startseite mit den zwei Kacheln „Meine Rezepte“ und „Was kochen wir diese Woche?“
    this._ang = null;        // offene Ansicht „Kochen mit den Angeboten“ {maerkte:Set, personen, anzahl, …, vorschlaege}
    this._alleMaerkte = [];  // [{id, name}] aus den Einstellungen der Integration
    this._standardMaerkte = [];
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._render();
  }

  connectedCallback() {
    this._sichtbar = () => { if (document.visibilityState === "visible") this._wachPruefen(); };
    document.addEventListener("visibilitychange", this._sichtbar);
    clearInterval(this._wachTakt);
    this._wachTakt = setInterval(() => this._wachPruefen(), 60000);
    this._wachPruefen();
    // Pfeil „Zurück“ in der Kopfzeile von HA: nur einen Schritt in der Karte zurück (seit 2026-12-25).
    // Auf der Startseite der Karte geht der Klick durch, dann geht HA einen Schritt im Verlauf zurück (seit 26.12. ohne back_path).
    window.removeEventListener("click", this._haZurueck, true);
    this._haZurueck = (ev) => {
      if (!this.isConnected || !this.offsetParent) return;
      const pfad = ev.composedPath();
      if (pfad.includes(this)) return;
      if (!pfad.some((el) => el.tagName === "HUI-ROOT")) return;
      if (!pfad.some((el) => /^HA-ICON-BUTTON-(ARROW-)?PREV$/.test(el.tagName || ""))) return;
      if (this._zurueck()) { ev.preventDefault(); ev.stopImmediatePropagation(); }
    };
    window.addEventListener("click", this._haZurueck, true);
    // „Karte ist zu sehen“ alle 20 s als Ereignis an HA (seit 2026-12-26): damit kann eine Automation z. B.
    // den Bildschirmschoner eines Wand-Tablets abschwächen, solange Rezepte offen sind. Nur Admins dürfen
    // Ereignisse auslösen; für alle anderen passiert nichts.
    clearInterval(this._sichtTakt);
    this._sichtTakt = setInterval(() => this._sichtMelden(), 20000);
    setTimeout(() => this._sichtMelden(), 1000);
  }

  _sichtMelden(weg = false) {
    const h = this._hass;
    if (!h || !h.user || !h.user.is_admin || !h.connection) return;
    if (!weg && (document.visibilityState !== "visible" || !this.offsetParent)) return;
    h.callWS({ type: "fire_event", event_type: weg ? "rezepte_karte_verlassen" : "rezepte_karte_sichtbar" }).catch(() => {});
  }

  disconnectedCallback() {
    clearInterval(this._sichtTakt);
    this._sichtMelden(true);
    window.removeEventListener("click", this._haZurueck, true);
    document.removeEventListener("visibilitychange", this._sichtbar);
    clearInterval(this._wachTakt);
    clearTimeout(this._preisTakt);
    this._wachLos();
  }

  // Bildschirm wach halten, solange ein Rezept offen ist; nach 60 Min. ohne Berührung wieder freigeben
  async _wachPruefen() {
    const kochen = !!this._ang && this._ang.ansicht === "kochen";
    const soll = (!!this._offen || kochen) && !this._wachAus && this.isConnected &&
      document.visibilityState === "visible" && Date.now() - this._wachZuletzt < 60 * 60000;
    if (!soll) { this._wachLos(); return; }
    if (this._wach || this._wachHolt || !("wakeLock" in navigator)) return;
    this._wachHolt = true;
    try {
      const w = await navigator.wakeLock.request("screen");
      w.addEventListener("release", () => { if (this._wach === w) { this._wach = null; this._wachAnzeige(); } });
      this._wach = w;
    } catch (e) {
      this._wach = null;
    } finally {
      this._wachHolt = false;
      this._wachAnzeige();
    }
  }

  _wachLos() {
    if (this._wach) { const w = this._wach; this._wach = null; w.release().catch(() => {}); }
    this._wachAnzeige();
  }

  _wachAnzeige() {
    const el = this.shadowRoot && this.shadowRoot.getElementById("wach");
    if (!el) return;
    el.outerHTML = this._htmlWach();
    const neu = this.shadowRoot.getElementById("wach");
    if (neu && neu.tagName === "BUTTON") neu.addEventListener("click", () => this._wachUmschalten());
  }

  _wachUmschalten() {
    this._wachAus = !!this._wach;   // an -> aus, aus -> wieder an
    this._wachZuletzt = Date.now();
    this._wachPruefen();
  }

  _htmlWach() {
    if (!("wakeLock" in navigator)) return `<span id="wach" class="wach aus" title="Dieses Gerät erlaubt das nicht">💤 Bildschirm geht nach Einstellung aus</span>`;
    if (this._wach) return `<button id="wach" class="wach an" title="Tippen zum Ausschalten">🔆 Bildschirm bleibt an</button>`;
    return `<button id="wach" class="wach aus" title="Tippen zum Einschalten">💤 Bildschirm darf ausgehen</button>`;
  }

  set hass(hass) {
    const erst = !this._hass;
    this._hass = hass;
    if (!this._cfg) return;
    if (!this._cfgGeladen) {
      if (!this._cfgHolt) {
        this._cfgHolt = true;
        hass.callWS({ type: "rezepte/einstellungen" }).then((e) => {
          this._cfg = { entity: e.entity, kochliste: e.kochliste, einkaufsliste: e.einkaufsliste, ...this._cfgKarte };
          this._youtube = e.youtube;
          this._alleMaerkte = e.alle_maerkte || [];
          this._standardMaerkte = e.maerkte || [];
          this._reihenfolge = e.reihenfolge || [];
          this._nurListe = e.nur_liste || [];
          this._haushalt = e.haushalt || {};
          this._auswahl = e.auswahl || {};
          this._preise = e.preise || null;
          this._cfgGeladen = true;
          this._marke = undefined;
          this.hass = this._hass;
        }).catch((err) => {
          this._cfgHolt = false;
          if (this._cfgKarte.entity) {
            // ohne Integration: Rezepte aus der Liste der Karte trotzdem anzeigen (ohne Angebote/Haushalt)
            this._cfgGeladen = true;
            this._marke = undefined;
            this.hass = this._hass;
            return;
          }
          this._fehlerLaden = "Integration „Rezepte“ nicht eingerichtet (" + (err.message || err) + ")";
          this._render();
        });
      }
      return;
    }
    const st = hass.states[this._cfg.entity];
    const marke = st ? st.last_updated : "";
    if (erst || marke !== this._marke) { this._marke = marke; this._laden(); }
  }

  getCardSize() { return 8; }

  static getStubConfig() { return {}; }

  _listenName(id, ersatz) {
    const s = id && this._hass && this._hass.states[id];
    return (s && s.attributes.friendly_name) || ersatz;
  }

  // Dienst der Integration aufrufen und die Antwort zurückgeben
  async _dienst(service, daten) {
    const r = await this._hass.callWS({
      type: "call_service", domain: "rezepte", service, service_data: daten, return_response: true,
    });
    return (r && r.response) || {};
  }

  async _laden() {
    if (!this._hass) return;
    try {
      const r = await this._hass.callWS({ type: "todo/item/list", entity_id: this._cfg.entity });
      this._rezepte = (r.items || []).map(parseRezept)
        .sort((a, b) => a.titel.localeCompare(b.titel, "de"));
      this._fehlerLaden = "";  // Liste ist wieder lesbar: alte Meldung weg
    } catch (e) {
      this._fehlerLaden = e.message || String(e);
    }
    this._render();
    this._fotosNachtragen();
  }

  // ---------- Hochladen ----------
  _verkleinern(datei) {
    return new Promise((ok, fehler) => {
      const url = URL.createObjectURL(datei), img = new Image();
      img.onload = () => {
        const max = 2000, f = Math.min(1, max / Math.max(img.width, img.height));
        const c = document.createElement("canvas");
        c.width = Math.round(img.width * f); c.height = Math.round(img.height * f);
        c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(url);
        c.toBlob((b) => (b ? ok(b) : fehler(new Error("JPEG"))), "image/jpeg", 0.88);
      };
      img.onerror = () => fehler(new Error("Bild nicht lesbar"));
      img.src = url;
    });
  }

  _zeige(text, art) { this._status = text; this._statusArt = art || ""; this._render(); }

  _neuerStamm() {
    return new Date().toISOString().replace(/\D/g, "").slice(0, 14) + "-" + Math.random().toString(36).slice(2, 6);
  }

  // Fotos hochladen: <Medienordner>/rezepte/<stamm>-<n>.jpg
  async _hochladen(stamm) {
    const namen = [];
    for (let i = 0; i < this._seiten.length; i++) {
      this._zeige(`⏳ Foto ${i + 1} von ${this._seiten.length} wird geschickt …`);
      const jpg = await this._verkleinern(this._seiten[i]);
      const name = `${stamm}-${i + 1}`;
      const fd = new FormData(); fd.append("name", name); fd.append("image", jpg, "rezept.jpg");
      const r = await this._hass.fetchWithAuth("/api/rezepte/foto", { method: "POST", body: fd });
      if (!r.ok) {
        let t = "HTTP " + r.status;
        try { t = (await r.json()).message || t; } catch (e) { /* egal */ }
        throw new Error(t);
      }
      namen.push(name);
    }
    return namen;
  }

  // Die KI liest die Fotos; altUid = Platzhalter ("Unbearbeitet"), der bei Erfolg entfernt wird
  async _gemini(namen, auftrag, altUid) {
    this._zeige("✨ Die KI liest das Rezept … (dauert meist 10–30 Sekunden)");
    let ergebnis;
    try {
      const daten = { fotos: namen };
      if (altUid) daten.ersetzen = altUid;
      ergebnis = await this._dienst("aus_fotos", daten);
    } catch (e) {
      this._zeige("❌ " + (e.message || e), "err");
      return false;
    }
    this._zeige("✅ Gespeichert: " + ergebnis.titel + (ergebnis.hinweis ? " – " + ergebnis.hinweis : ""), "ok");
    await this._laden();
    const neu = this._rezepte.find((x) => x.titel === ergebnis.titel);
    if (neu) this._oeffne(neu.uid);
    return true;
  }

  async _erkennen() {
    if (!this._seiten.length || this._busy) return;
    this._busy = true;
    try {
      const stamm = this._neuerStamm();
      const namen = await this._hochladen(stamm);
      if (await this._gemini(namen, stamm, null)) this._seiten = [];
    } catch (e) {
      this._zeige("❌ Hat nicht geklappt (" + (e.message || e) + "). Bitte nochmal probieren.", "err");
    } finally {
      this._busy = false;
      this._render();
    }
  }

  // Nur speichern: Platzhalter "Kategorie: Unbearbeitet" – wird später mit der KI erfasst
  async _nurSpeichern() {
    if (!this._seiten.length || this._busy) return;
    this._busy = true;
    try {
      const stamm = this._neuerStamm();
      const namen = await this._hochladen(stamm);
      const jetzt = new Date();
      const zwei = (n) => String(n).padStart(2, "0");
      const datum = `${zwei(jetzt.getDate())}.${zwei(jetzt.getMonth() + 1)}.${jetzt.getFullYear()}`;
      const titel = `📷 Unbearbeitet ${datum} ${zwei(jetzt.getHours())}:${zwei(jetzt.getMinutes())}`;
      await this._hass.callService("todo", "add_item", {
        item: titel,
        description: `Kategorie: Unbearbeitet\nFotos: ${namen.join(", ")}\nErfasst: ${datum}\n\n> Noch nicht erfasst – antippen und „Jetzt erfassen“ wählen.\n`,
      }, { entity_id: this._cfg.entity });
      this._seiten = [];
      this._zeige(`📥 Gespeichert (${namen.length} ${namen.length === 1 ? "Seite" : "Seiten"}). Später antippen und mit der KI erfassen.`, "ok");
      await this._laden();
    } catch (e) {
      this._zeige("❌ Hat nicht geklappt (" + (e.message || e) + "). Bitte nochmal probieren.", "err");
    } finally {
      this._busy = false;
      this._render();
    }
  }

  async _spaeterMitGemini(r) {
    if (this._busy || !r.fotos.length) return;
    this._busy = true;
    try {
      await this._gemini(r.fotos, this._neuerStamm(), r.uid);
    } catch (e) {
      this._zeige("❌ Hat nicht geklappt (" + (e.message || e) + ").", "err");
    } finally {
      this._busy = false;
      this._render();
    }
  }

  // Rezept aus Internet-Link: Seite holen, die KI bringt es ins Rezeptformat
  async _ausLink() {
    const url = (this._link || "").trim();
    if (!url || this._busy) return;
    if (!/^(https?:\/\/)?[\w.-]+\.[a-z]{2,}/i.test(url) && !/https?:\/\//i.test(url)) {
      this._zeige("❌ Das sieht nicht nach einem Link aus (https://…).", "err"); return;
    }
    this._busy = true;
    try {
      this._zeige("🔗 Seite wird gelesen, die KI schreibt das Rezept ab … (meist 10–40 Sekunden)");
      const ergebnis = await this._dienst("aus_link", { url });
      this._link = "";
      this._zeige("✅ Gespeichert: " + ergebnis.titel + (ergebnis.hinweis ? " – " + ergebnis.hinweis : ""), "ok");
      await this._laden();
      const neu = this._rezepte.find((x) => x.titel === ergebnis.titel);
      if (neu) this._oeffne(neu.uid);
    } catch (e) {
      this._zeige("❌ " + (e.message || e), "err");
    } finally {
      this._busy = false;
      this._render();
    }
  }

  // ======================= Wochenplaner: Kochen mit den Angeboten =======================
  // Startwerte = Haushalt aus den Einstellungen. Der Assistent ändert sie für diesen Plan; „Als Standard merken“
  // speichert sie für alle Geräte. Pläne liegen je Woche in Home Assistant (rezepte/plan…), Haken der Einkaufsliste auch.
  _angeboteAuf() {
    const h = this._haushalt || {};
    const ids = new Set(this._alleMaerkte.map((m) => m.id));
    const personen = h.personen || 2;
    const kinder = Math.min(h.kinder || 0, personen - 1);
    this._ang = {
      maerkte: new Set((this._standardMaerkte || []).filter((m) => ids.has(m))),
      reihenfolge: [...(this._reihenfolge || [])],
      erwachsene: personen - kinder,
      kinder,
      anzahl: h.anzahl || 5,
      budget: h.budget || null,
      geraete: new Set(h.geraete || []),
      ernaehrung: h.ernaehrung || "alles",
      schwerpunkte: new Set(h.schwerpunkte || []),
      ohne: new Set(h.ohne || []),
      ziel: h.ziel || "egal",
      kcal_tag: h.kcal_tag || 0,      // pro Tag und Erwachsenem, 0 = keine Vorgabe
      kochzeit: h.kochzeit || 0,      // höchstens Minuten je Gericht, 0 = egal
      wunsch: "",
      eigene: true,
      merken: true,
      ansicht: (this._standardMaerkte || []).length ? "woche" : "assistent",
      schritt: 0,
      woche: montagVon(),
      plan: null,           // Plan der angezeigten Woche
      geladen: false,
      laeuft: false,        // die KI plant gerade die ganze Woche
      plaene: null,         // Übersicht „Meine Wochenpläne“
      gericht: -1,          // offenes Gericht
      faktor: 1,            // Portionen in der Gerichtansicht
      kochschritt: 0,
      neu: "",              // eigener Artikel für die Einkaufsliste
    };
    this._status = "";
    this._render();
    this._preisePruefen(true);
    this._planLaden();
  }

  _personen() { return this._ang.erwachsene + this._ang.kinder; }

  _gerichte() { return (this._ang && this._ang.plan && this._ang.plan.vorschlaege) || []; }

  _kosten(v) { return v.kosten || v.angebote_summe || 0; }

  _summe() { return this._gerichte().reduce((s, v) => s + this._kosten(v), 0); }

  _planPersonen(v) {
    const p = this._ang.plan;
    return (p && p.haushalt && p.haushalt.personen) || (v && v.portionen) || this._personen();
  }

  // Diese Woche ab heute planen, spätere Wochen ab Montag
  _startTag() {
    const a = this._ang, heute = iso(new Date());
    return a.woche <= heute && heute <= plusTage(a.woche, 6) ? heute : a.woche;
  }

  _vergangen() { return plusTage(this._ang.woche, 6) < iso(new Date()); }

  _nachOben() {
    const c = this.shadowRoot && this.shadowRoot.querySelector("ha-card");
    if (c && c.getBoundingClientRect().top < 0) c.scrollIntoView({ block: "start" });
  }

  _ansicht(name, extra) {
    const a = this._ang;
    if (name === "vorlieben") { name = "assistent"; extra = { schritt: 0, ...extra }; }
    Object.assign(a, { ansicht: name }, extra || {});
    this._status = "";
    this._render();
    this._nachOben();
    if (name === "plaene" && !a.plaene) this._plaeneLaden();
  }

  // Genau einen Schritt zurück. false = schon auf der Startseite der Karte (dann darf HA nach Hause).
  _zurueck() {
    const $ = (id) => this.shadowRoot && this.shadowRoot.getElementById(id);
    // Offene Dialoge, Bearbeiten und ein geöffnetes Rezept über ihre eigenen Knöpfe schließen
    for (const id of ["bw-zu", "k-nein", "abbrechen", "zurueck"]) {
      const b = $(id);
      if (b) { b.click(); this._nachOben(); return true; }
    }
    const a = this._ang;
    if (a) {
      if (a.ansicht === "kochen") this._ansicht("gericht");
      else if (a.ansicht === "assistent" && $("a-zurueck")) $("a-zurueck").click();
      else if (a.ansicht !== "woche") this._ansicht("woche");
      else { this._ang = null; this._status = ""; clearTimeout(this._preisTakt); this._render(); this._nachOben(); }
      return true;
    }
    if (!this._start && this._alleMaerkte.length) { this._start = true; this._status = ""; this._render(); this._nachOben(); return true; }
    return false;
  }

  async _planLaden(woche) {
    const a = this._ang;
    if (!a) return;
    if (woche) a.woche = woche;
    a.plan = null;
    a.geladen = false;
    this._render();
    try {
      const r = await this._hass.callWS({ type: "rezepte/plan", woche: a.woche });
      if (this._ang !== a || r.woche !== a.woche) return;
      if (r.plan && (r.plan.vorschlaege || []).length) setTimeout(() => { if (a.plan === r.plan) this._planFotos(a.plan); }, 0);
      a.plan = r.plan || null;
    } catch (e) {
      /* Integration ohne Wochenpläne: dann gilt der Plan nur, solange die Karte offen ist */
    }
    if (this._ang !== a) return;
    a.geladen = true;
    this._render();
  }

  _planSpeichern(verzoegert) {
    const a = this._ang;
    if (!a || !a.plan) return;
    clearTimeout(this._speicherTakt);
    const woche = a.woche, plan = a.plan;
    const los = () => this._hass.callWS({ type: "rezepte/plan_speichern", woche, plan })
      .then(() => { if (this._ang) this._ang.plaene = null; })
      .catch((e) => this._zeige("❌ Plan nicht gespeichert: " + (e.message || e), "err"));
    if (verzoegert) this._speicherTakt = setTimeout(los, 800); else los();
  }

  async _plaeneLaden() {
    const a = this._ang;
    let liste = [];
    try { liste = (await this._hass.callWS({ type: "rezepte/plaene" })).plaene || []; } catch (e) { /* s. o. */ }
    if (this._ang !== a) return;
    a.plaene = liste;
    this._render();
  }

  // ---------- Preisdatenbank ----------
  // Normalpreise sucht die KI des Nutzers – nur mit Freigabe und nur für Zutaten ohne eigenen Preis.
  // Solange zeigt die Planung Fortschritt und Restzeit; gibt es noch keine Datenbank, stößt die Karte den Abruf an.
  _preisePruefen(sofort) {
    clearTimeout(this._preisTakt);
    const p = this._preise;
    if (!this._ang || !p || (!p.laeuft && p.stand)) return;
    this._preisTakt = setTimeout(async () => {
      if (!this._ang || !this._hass) return;
      try {
        this._preise = await this._hass.callWS({ type: "rezepte/preise_status", starten: !this._preise.stand });
      } catch (e) { return; }
      const el = this.shadowRoot && this.shadowRoot.getElementById("preise-info");
      const neu = this._htmlPreise();
      if (el && neu) el.outerHTML = neu; else if (el) el.remove();
      this._preisePruefen(false);
    }, sofort ? 0 : this._preise.laeuft ? 2000 : 30000);
  }

  _normalQuelle() {
    const p = this._preise || {};
    return p.liste ? "aus eurer Preisliste" + (p.reihenfolge && p.reihenfolge.length ? ` (${p.reihenfolge.join(" → ")})` : "") : p.quelle || "";
  }

  _htmlPreise() {
    const p = this._preise;
    if (!p || (!p.laeuft && (p.stand || p.liste))) return "";
    const dauer = (s) => (s >= 90 ? `ca. ${Math.round(s / 60)} Min.` : s > 5 ? `ca. ${Math.round(s / 5) * 5} s` : "wenige Sekunden");
    if (!p.laeuft && p.freigabe === false) {
      return `<div class="hinweis preise" id="preise-info">💶 Der Wochenplan rechnet mit Richtwerten. Aktuelle Preise kann deine KI suchen, wenn sie
        Zugriff aufs Internet hat: Einstellungen → Geräte & Dienste → Rezepte → Konfigurieren → „Haushalt & Angebote“. Oder du legst eine eigene Preisliste an.</div>`;
    }
    if (!p.laeuft) {
      return `<div class="hinweis preise" id="preise-info">💶 ${p.versucht
        ? "Deine KI hat noch keine belegten Preise gefunden. Dafür muss sie im Internet suchen können. Neuer Versuch in ein paar Stunden."
        : `Deine KI sucht gleich zum ersten Mal nach Normalpreisen – das dauert ${dauer(p.gesamt * 40)}.`}
        Bis dahin rechnet der Wochenplan mit Richtwerten.</div>`;
    }
    const pct = p.gesamt ? Math.round((100 * p.fertig) / p.gesamt) : 0;
    return `<div class="hinweis preise" id="preise-info">💶 ${p.erstmals
      ? "<b>Deine KI sucht zum ersten Mal nach Normalpreisen.</b> Bis dahin rechnet der Wochenplan mit Richtwerten."
      : "Die Normalpreise werden aufgefrischt …"}
      <div class="fortschritt"><span style="width:${pct}%"></span></div>
      <small>Noch ${dauer(p.rest)} · ${p.fertig} von ${p.gesamt} Anfragen</small></div>`;
  }

  _angDaten(extra) {
    const a = this._ang;
    return {
      maerkte: this._alleMaerkte.map((m) => m.id).filter((id) => a.maerkte.has(id)),
      personen: this._personen(), kinder: a.kinder, anzahl: a.anzahl, budget: a.budget || 0,
      geraete: [...a.geraete], ernaehrung: a.ernaehrung, schwerpunkte: [...a.schwerpunkte], ohne: [...a.ohne],
      ziel: a.ziel, kcal_tag: a.kcal_tag, kochzeit: a.kochzeit,
      wunsch: a.wunsch.trim(), eigene_rezepte: a.eigene,
      ...extra,
    };
  }

  async _vorschlagen(ohneFrage) {
    const a = this._ang;
    if (!a || this._busy) return;
    if (!a.maerkte.size) { this._ansicht("assistent", { schritt: 0 }); return; }
    if (!ohneFrage && this._gerichte().length && !confirm("Die Woche neu planen? Der bisherige Plan dieser Woche wird ersetzt.")) return;
    const start = this._startTag(), woche = a.woche;
    this._busy = true;
    Object.assign(a, { ansicht: "woche", gericht: -1, laeuft: true });
    this._zeige("Die KI plant eure Woche – meist 20 bis 60 Sekunden. Muss sie erst nach Angeboten suchen, ein paar Minuten.");
    this._nachOben();
    try {
      const r = await this._dienst("aus_angeboten", this._angDaten({ ab: start }));
      if (this._ang !== a || a.woche !== woche) return;
      a.plan = {
        von: start,
        maerkte: this._angDaten().maerkte,
        haushalt: r.haushalt || null,
        budget: a.budget || 0,
        vorschlaege: (r.vorschlaege || []).map((v, i) => ({ ...v, tag: plusTage(start, i) })),
        gekauft: [],
        eigene: (a.plan && a.plan.eigene) || [],
        hinweis: r.hinweis || "",
        mit_angeboten: r.mit_angeboten !== false,
        erstellt: new Date().toISOString(),
      };
      if (r.preise) { this._preise = r.preise; this._preisePruefen(false); }
      this._status = ""; this._statusArt = "";
      this._planSpeichern();
      this._planFotos(a.plan);
    } catch (e) {
      this._status = "❌ " + (e.message || e); this._statusArt = "err";
    } finally {
      a.laeuft = false;
      this._busy = false;
      this._render();
    }
  }

  // Ein Gericht dazu (i < 0) oder Gericht i tauschen – passend zum Budget, das noch frei ist
  async _einGericht(i) {
    const a = this._ang, p = a && a.plan;
    if (!p || this._busy) return;
    const vs = p.vorschlaege, alt = i >= 0 ? vs[i] : null;
    const budget = p.budget || 0;
    const frei = budget ? budget - this._summe() + (alt ? this._kosten(alt) : 0) : 0;
    const tag = alt ? alt.tag : plusTage((vs.length && vs[vs.length - 1].tag) || plusTage(p.von || this._startTag(), -1), 1);
    this._busy = true;
    this._zeige(alt ? `🔄 Suche ein anderes Gericht statt „${alt.titel}“ …` : "➕ Suche noch ein passendes Gericht …");
    try {
      const r = await this._dienst("aus_angeboten", this._angDaten({
        anzahl: 1,
        ab: this._startTag(),
        budget: frei >= MIN_REST ? Math.round(frei * 100) / 100 : 0,
        ausschliessen: vs.map((v) => v.titel).slice(-40),
      }));
      const neu = (r.vorschlaege || [])[0];
      if (!neu) throw new Error(r.hinweis || "Kein passendes Gericht gefunden.");
      if (this._ang !== a || a.plan !== p) return;
      neu.tag = tag;
      if (r.preise) this._preise = r.preise;
      if (alt) vs.splice(i, 1, neu); else vs.push(neu);
      const info = [budget && frei < MIN_REST ? "Das Budget ist schon (fast) ausgeschöpft – das Gericht kommt obendrauf." : "", r.hinweis]
        .filter(Boolean).join(" ");
      this._status = info ? "ℹ️ " + info : (alt ? `🔄 Neu im Plan: „${neu.titel}“` : ""); this._statusArt = info ? "" : "ok";
      this._planSpeichern();
      this._planFotos(a.plan);
    } catch (e) {
      this._status = "❌ " + (e.message || e); this._statusArt = "err";
    } finally {
      this._busy = false;
      this._render();
    }
  }

  _gerichtWeg(i) {
    const p = this._ang.plan, v = p && p.vorschlaege[i];
    if (!v || !confirm(`„${v.titel}“ aus dem Plan nehmen?`)) return;
    p.vorschlaege.splice(i, 1);
    this._planSpeichern();
    this._ansicht("woche", { gericht: -1 });
  }

  async _haushaltSpeichern() {
    if (!this._ang) return;
    const d = this._angDaten();
    try {
      const r = await this._hass.callWS({
        type: "rezepte/haushalt_speichern", maerkte: d.maerkte,
        markt_reihenfolge: this._rang().map((m) => m.id), personen: d.personen, kinder: d.kinder, anzahl: d.anzahl,
        budget: d.budget, geraete: d.geraete, ernaehrung: d.ernaehrung, schwerpunkte: d.schwerpunkte, ohne: d.ohne,
        ziel: d.ziel, kcal_tag: d.kcal_tag, kochzeit: d.kochzeit,
      });
      this._haushalt = r.haushalt; this._standardMaerkte = r.maerkte; this._reihenfolge = r.reihenfolge || [];
      return true;
    } catch (e) {
      this._zeige("❌ Speichern ging nicht: " + (e.message || e), "err");
      return false;
    }
  }

  // Letzter Schritt des Assistenten: merken (wenn gewünscht) und – außer bei „Nur speichern“ – die Woche planen
  async _assistentFertig(planen) {
    const a = this._ang;
    if (this._busy || (a.merken && !(await this._haushaltSpeichern()))) return;
    if (!planen || this._vergangen()) {
      this._ansicht("woche");
      if (a.merken) this._zeige("💾 Gespeichert – gilt jetzt auf allen Geräten.", "ok");
      return;
    }
    this._vorschlagen();
  }

  // ♡: Gericht in die eigenen Rezepte (= Favoriten) übernehmen
  async _vorschlagSpeichern(i) {
    const v = this._gerichte()[i];
    if (!v || v.gespeichert || v.eigenes_rezept || this._busy) return;
    const da = new Set(this._rezepte.map((r) => r.titel.toLowerCase()));
    let titel = v.titel, n = 2;
    while (da.has(titel.toLowerCase()) && n < 100) titel = `${v.titel} (${n++})`;
    this._busy = true;
    try {
      await this._hass.callService("todo", "add_item", { item: titel, description: v.text }, { entity_id: this._cfg.entity });
      v.titel = titel; v.gespeichert = true;
      this._status = `♥ „${titel}“ steht jetzt in deinen Rezepten.`; this._statusArt = "ok";
      this._planSpeichern();
    } catch (e) {
      this._status = "❌ Speichern ging nicht: " + (e.message || e); this._statusArt = "err";
    } finally {
      this._busy = false;
      this._render();
    }
  }

  _vorschlagOeffnen(i) {
    const v = this._gerichte()[i];
    const r = v && this._rezepte.find((x) => x.titel.toLowerCase() === v.titel.toLowerCase());
    if (!r) return;
    this._status = "";
    // „‹ Zum Wochenplan“ im Rezept führt wieder hierher; die Zutaten zeigt es wie im Plan, mit Preisen
    this._oeffne(r.uid, (v.posten || []).length ? { posten: v.posten, personen: this._planPersonen(v) } : null);
  }

  // ---------- Einkaufsliste der Woche ----------
  _abteilungen() {
    const aw = this._auswahl && this._auswahl.abteilungen;
    return aw && aw.length ? aw : ABTEILUNGEN_STD;
  }

  // Alle Zutaten der Woche, gleiche Zutaten zusammengezählt, mit Abteilung und Preis der benutzten Mengen
  _einkaufsPosten() {
    const map = new Map();
    for (const v of this._gerichte()) {
      for (const x of v.posten || []) {
        const { menge, name } = teileZutat(x.text);
        const n = einkaufsName(name) || name;
        const abt = x.abteilung || abteilungRaten(n);
        const key = `${abt}|${stammName(n)}`;
        let e = map.get(key);
        if (!e) { e = { key, abt, name: n, mengen: [], preis: 0, mitPreis: false, ca: false, angebot: "", gerichte: [] }; map.set(key, e); }
        if (menge) e.mengen.push(menge);
        if (x.preis != null) { e.preis += x.preis; e.mitPreis = true; if (ungefaehr(x)) e.ca = true; }
        if (x.quelle === "angebot" && x.markt_name) e.angebot = x.markt_name;
        if (!e.gerichte.includes(v.titel)) e.gerichte.push(v.titel);
      }
    }
    const liste = [...map.values()];
    for (const e of liste) { e.menge = mengenSumme(e.mengen); e.preis = Math.round(e.preis * 100) / 100; }
    return liste.sort((x, y) => x.name.localeCompare(y.name, "de"));
  }

  _einkaufText() {
    const p = this._ang.plan, posten = this._einkaufsPosten();
    const teile = this._abteilungen().map((g) => {
      const l = posten.filter((e) => e.abt === g.id);
      return l.length ? `${g.icon} ${g.name}\n` + l.map((e) => `- ${e.name}${e.menge ? ` (${e.menge})` : ""}`).join("\n") : "";
    }).filter(Boolean);
    if ((p.eigene || []).length) teile.push("✍️ Eigene Artikel\n" + p.eigene.map((e) => `- ${e.text}`).join("\n"));
    return `Einkaufsliste ${zeitraum(this._ang.woche)}\n\n${teile.join("\n\n")}\n\nGeschätzt: ${euro(posten.reduce((s, e) => s + e.preis, 0))}`;
  }

  async _einkaufTeilen() {
    const text = this._einkaufText();
    try {
      if (navigator.share) { await navigator.share({ title: "Einkaufsliste", text }); return; }
      await navigator.clipboard.writeText(text);
      this._zeige("📋 Einkaufsliste kopiert – zum Einfügen in eine Nachricht.", "ok");
    } catch (e) {
      if (e && e.name === "AbortError") return;
      this._zeige("❌ Teilen ging nicht: " + (e.message || e), "err");
    }
  }

  // Was noch nicht abgehakt ist, auf die To-do-Einkaufsliste – ohne Doppelte
  async _einkaufUebertragen() {
    const liste = this._cfg.einkaufsliste, p = this._ang.plan;
    if (!liste || !p || this._busy) return;
    const gekauft = new Set(p.gekauft || []);
    let vorhanden = [];
    try {
      const r = await this._hass.callWS({ type: "todo/item/list", entity_id: liste });
      vorhanden = (r.items || []).filter((i) => i.status === "needs_action").map((i) => i.summary.toLowerCase());
    } catch (e) { /* dann eben ohne Abgleich */ }
    const da = (name) => vorhanden.some((v) => v.includes(name.toLowerCase()));
    const neu = [
      ...this._einkaufsPosten().filter((e) => !gekauft.has(e.key) && !da(e.name)).map((e) => `${e.name}${e.menge ? ` (${e.menge})` : ""}`),
      ...(p.eigene || []).filter((e) => !gekauft.has("eigen|" + e.text) && !da(e.text)).map((e) => e.text),
    ];
    const name = this._listenName(liste, "Einkaufsliste");
    if (!neu.length) { this._zeige(`✅ Alles steht schon auf „${name}“ oder ist abgehakt.`, "ok"); return; }
    if (!confirm(`${neu.length} Artikel auf „${name}“ setzen?\n\n${neu.join("\n")}`)) return;
    this._busy = true;
    try {
      for (const t of neu) await this._hass.callService("todo", "add_item", { item: t }, { entity_id: liste });
      this._status = `🛒 ${neu.length} Artikel stehen jetzt auf „${name}“.`; this._statusArt = "ok";
    } catch (e) {
      this._status = "❌ Einkaufsliste: " + (e.message || e); this._statusArt = "err";
    } finally {
      this._busy = false;
      this._render();
    }
  }

  // ======================= Darstellung des Planers =======================
  _htmlPlaner() {
    const a = this._ang;
    if (a.ansicht === "gericht" && !this._gerichte()[a.gericht]) a.ansicht = "woche";
    if (a.ansicht === "kochen" && !this._gerichte()[a.gericht]) a.ansicht = "woche";
    const inhalt = a.ansicht === "assistent" ? this._htmlAssistent()
      : a.ansicht === "kochen" ? this._htmlKochmodus()
        : a.ansicht === "gericht" ? this._htmlGericht()
          : a.ansicht === "einkauf" ? this._htmlEinkauf()
            : a.ansicht === "plaene" ? this._htmlPlaene()
              : this._htmlWoche();
    return `<div class="planer ${this._busy ? "busy" : ""}">${inhalt}</div>`;
  }

  _htmlStatus() {
    return this._status ? `<div class="status ${this._statusArt}">${esc(this._status)}</div>` : "";
  }

  // Dunkles Band oben: Reiter, Titel und je Ansicht Kacheln
  _htmlBand(titel, unter, extra = "") {
    const a = this._ang;
    const reiter = [["woche", "Woche"], ["einkauf", "Einkauf"], ["plaene", "Pläne"], ["vorlieben", "Vorlieben"]];
    return `<div class="band">
      <div class="band-oben">
        <button class="rund band-zu" id="ang-zu" title="Zur Startseite" aria-label="Zur Startseite">‹</button>
        <nav class="reiter">${reiter.map(([id, name]) =>
          `<button class="${a.ansicht === id ? "an" : ""}" data-reiter="${id}">${name}</button>`).join("")}</nav>
      </div>
      <div class="band-titel"><h1 class="serif">${titel}</h1>${unter ? `<span>${unter}</span>` : ""}</div>
      ${extra}
    </div>`;
  }

  _tags(v, max = 3) {
    const aw = (this._auswahl && this._auswahl.merkmale) || [];
    const name = (id) => { const m = aw.find((x) => x.id === id); return m ? `${m.icon} ${m.name}` : id; };
    const angebote = (v.posten || []).filter((p) => p.quelle === "angebot").length;
    const t = [
      v.eigenes_rezept ? `<span class="schild eigen">📖 Eigenes Rezept</span>` : "",
      angebote ? `<span class="schild angebot">🏷️ ${angebote} im Angebot</span>` : "",
      ...(v.merkmale || []).map((m) => `<span class="schild">${esc(name(m))}</span>`),
    ].filter(Boolean).slice(0, max);
    return t.length ? `<span class="schildchen">${t.join("")}</span>` : "";
  }

  _htmlKacheln() {
    const a = this._ang, p = a.plan, vs = this._gerichte();
    const summe = this._summe(), budget = p.budget || 0;
    const mit = vs.map((v) => v.naehrwerte).filter((x) => x && x.kcal);
    const schnitt = (k) => (mit.length ? Math.round(mit.reduce((s, x) => s + (x[k] || 0), 0) / mit.length) : 0);
    const kcal = schnitt("kcal"), e = schnitt("eiweiss") * 4, kh = schnitt("kohlenhydrate") * 4, f = schnitt("fett") * 9;
    const energie = e + kh + f || 1;
    const balken = (name, wert, klasse) => {
      const pct = Math.round((100 * wert) / energie);
      return `<span class="makro"><small>${name}</small><span class="balken ${klasse}"><i style="width:${pct}%"></i></span><small>${pct}%</small></span>`;
    };
    const maerkte = (p.maerkte || []).map((id) => (this._alleMaerkte.find((m) => m.id === id) || { name: id }).name);
    return `<div class="kacheln">
      <div class="kachel k-budget"><span class="kachel-kopf"><span class="ico-quadrat">💶</span>Budget</span>
        <span class="kachel-zeile"><span class="kachel-wert"><b>${euro(summe)}</b><small>${budget ? `von ${euro(budget)}` : "kein Limit"}</small></span>
        ${budget ? ring(Math.round((100 * summe) / budget)) : ""}</span></div>
      ${kcal ? `<div class="kachel k-naehr"><span class="kachel-kopf"><span class="ico-quadrat">🔥</span>Nährwerte</span>
        <span class="kachel-zeile"><span class="kachel-wert"><b>${kcal}</b><small>kcal Ø je Portion</small></span>
        ${e + kh + f ? `<span class="makros">${balken("Eiweiß", e, "e")}${balken("KH", kh, "k")}${balken("Fett", f, "f")}</span>` : ""}</span></div>` : ""}
      <div class="kachel k-maerkte"><span class="kachel-kopf"><span class="ico-quadrat">🛒</span>${maerkte.length === 1 ? "Markt" : "Märkte"}</span>
        <span class="kachel-wert maerkte">${maerkte.map((m) => `<b>${esc(m)}</b>`).join("") || "–"}</span></div>
    </div>`;
  }

  _htmlWoche() {
    const a = this._ang, p = a.plan, vs = this._gerichte(), n = vs.length;
    const name = wocheName(a.woche);
    const unter = `${zeitraum(a.woche)}${n ? ` · ${n} ${n === 1 ? "Gericht" : "Gerichte"}` : ""}`;
    const heute = montagVon();
    const navi = `<div class="wochenwahl">
      <button class="rund klein" id="woche-zurueck" ${a.woche <= plusTage(heute, -7 * 26) ? "disabled" : ""} title="Woche davor">‹</button>
      <span>${esc(zeitraum(a.woche))}</span>
      <button class="rund klein" id="woche-vor" ${a.woche >= plusTage(heute, 7 * 8) ? "disabled" : ""} title="Woche danach">›</button></div>`;
    let inhalt;
    if (a.laeuft) inhalt = this._htmlPlanen();
    else if (!a.geladen) inhalt = `<div class="laden">Lade den Plan …</div>`;
    else if (!n) inhalt = this._htmlLeerplan();
    else {
      const frei = p.budget ? p.budget - this._summe() : 0;
      inhalt = `<div class="mahlzeiten">${vs.map((v, i) => this._htmlMahl(v, i)).join("")}</div>
        ${this._vergangen() ? "" : `<button class="pille breit" id="ang-dazu">➕ Weiteres Gericht${p.budget && frei >= MIN_REST ? ` · bis ${euro(frei)}` : ""}</button>`}`;
    }
    const einkauf = n ? this._einkaufsPosten().length + (p.eigene || []).length : 0;
    return this._htmlBand(esc(name), esc(unter), n && !a.laeuft ? this._htmlKacheln() : "") + `
      <div class="planer-inhalt">
        <div class="aktionen">
          ${n && !a.laeuft ? `<button class="pille akzent" data-reiter="einkauf">🛒 Einkaufsliste · ${einkauf}</button>` : ""}
          ${n && !a.laeuft && !this._vergangen() ? `<button class="pille" id="ang-neu">🔄 Woche neu planen</button>` : ""}
          ${navi}
        </div>
        ${this._htmlPreise()}
        ${a.laeuft ? "" : this._htmlStatus()}
        ${p && p.hinweis && n && !a.laeuft ? `<div class="hinweis">ℹ️ ${esc(p.hinweis)}</div>` : ""}
        ${inhalt}
      </div>`;
  }

  _htmlPlanen() {
    const a = this._ang;
    return `<div class="planen-laeuft"><div class="pfanne">🍳</div><b class="serif">Eure Woche wird geplant …</b>
        <small>${esc(this._status)}</small></div>
      <div class="mahlzeiten">${Array.from({ length: Math.min(a.anzahl, 4) }, () =>
        `<div class="mahl skelett"><span class="mahl-tag"></span><span class="teller t-klein"></span><span class="mahl-txt"><i></i><i></i><i></i></span></div>`).join("")}</div>`;
  }

  _htmlLeerplan() {
    const a = this._ang;
    if (this._vergangen()) {
      return `<div class="leerplan"><div class="leer-bild">🗓️</div><h2 class="serif">Kein Plan für diese Woche</h2>
        <p>Für ${esc(zeitraum(a.woche))} wurde nichts geplant.</p></div>`;
    }
    const maerkte = this._alleMaerkte.filter((m) => a.maerkte.has(m.id)).map((m) => m.name);
    return `<div class="leerplan">
      <div class="leer-bild">🗓️</div>
      <h2 class="serif">Noch kein Plan für <i>${esc(wocheName(a.woche).toLowerCase())}</i></h2>
      <p>Die KI plant ${a.anzahl} ${a.anzahl === 1 ? "Gericht" : "Gerichte"} für ${this._personen()} ${this._personen() === 1 ? "Person" : "Personen"}${maerkte.length ? ` aus den Angeboten von ${esc(maerkte.join(", "))}` : ""} – passend zu Budget, Küche und Vorlieben.</p>
      ${a.woche > montagVon() ? `<p class="klein grau">Die Angebote gibt es meist erst sonntags davor. Bis dahin rechnet der Plan mit Normalpreisen – du kannst die Woche später mit den Angeboten neu planen.</p>` : ""}
      <button class="gross" id="ang-los">✨ Woche planen</button>
      <button class="textknopf mitte" data-reiter="vorlieben">Vorlieben anpassen</button>
    </div>`;
  }

  // Eigene Rezepte im Plan zeigen das Foto aus dem Rezeptbuch
  _mitBild(v) {
    if (v.bild || !v.eigenes_rezept) return v;
    const r = this._rezepte.find((x) => x.titel.toLowerCase() === String(v.titel).toLowerCase());
    return r && r.bild ? { ...v, bild: r.bild } : v;
  }

  _htmlFoto(v) {
    return `<figure class="grossbild">${teller(v, "gross")}${v.bild && v.bild.seite ? `<figcaption>Symbolfoto · ${nachweis(v.bild)}</figcaption>` : ""}</figure>`;
  }

  _htmlMahl(v, i) {
    const pers = this._planPersonen(v);
    const k = this._kosten(v), t = v.tag ? tagKurz(v.tag) : null;
    const nw = v.naehrwerte || {};
    const meta = [v.zeit ? `⏱ ${esc(v.zeit)}` : "", `👥 ${v.portionen || pers}`, nw.kcal ? `🔥 ${nw.kcal} kcal` : ""].filter(Boolean).join(" · ");
    return `<button class="mahl" data-gericht="${i}">
      <span class="mahl-tag">${t ? `<small>${t.wt}</small><b>${t.tag}</b>` : ""}</span>
      ${teller(this._mitBild(v), "klein", t ? `<span class="tagmarke">${t.wt} ${t.tag}.</span>` : "")}
      <span class="mahl-txt">${this._tags(v)}<b class="serif">${esc(v.titel)}</b>
        ${v.beschreibung ? `<small class="eine-zeile">${esc(v.beschreibung)}</small>` : ""}
        <span class="mahl-meta">${meta}</span></span>
      ${k ? `<span class="mahl-preis"><b>${euro(k / pers)}</b><small>pro Person</small></span>` : ""}
    </button>`;
  }

  _htmlGericht() {
    const a = this._ang, i = a.gericht, v = this._gerichte()[i];
    const pers = this._planPersonen(v), f = a.faktor;
    const port = Math.round(pers * f * 10) / 10;
    const eigen = v.eigenes_rezept ? this._rezepte.find((r) => r.titel.toLowerCase() === v.titel.toLowerCase()) : null;
    const schritte = this._schritteVon(v);
    const tipp = v.tipp || (eigen ? eigen.tipp.join("\n") : "");
    const posten = v.posten || [];
    const kosten = this._kosten(v) * f;
    const nw = v.naehrwerte || {};
    const aw = this._auswahl || {};
    const geraet = (id) => (aw.geraete || []).find((x) => x.id === id) || { name: id, icon: "" };
    const abt = new Map(this._abteilungen().map((x) => [x.id, x.icon]));
    const makro = (name, wert, max, klasse) => wert == null ? "" : `<div class="makro-zeile"><span>${name}</span>
      <span class="balken ${klasse}"><i style="width:${Math.min(100, Math.round((100 * wert) / max))}%"></i></span><b>${wert} g</b></div>`;
    const zutat = (p) => {
      const { menge, name } = teileZutat(skaliere(p.text, f));
      const preis = p.preis == null ? "" : (ungefaehr(p) ? "≈ " : "") + euro(p.preis * f);
      return `<div class="zutat ${p.quelle || "ohne"}"><span class="z-ico">${abt.get(p.abteilung || abteilungRaten(einkaufsName(name))) || "🛒"}</span>
        <span class="z-name">${esc(name)}${p.quelle === "angebot" ? `<small>🏷️ Angebot ${esc(p.markt_name || "")}</small>` : ""}</span>
        <span class="z-menge">${esc(menge)}</span><b class="z-preis">${preis}</b></div>`;
    };
    const gemerkt = v.gespeichert || v.eigenes_rezept;
    return `<div class="leiste">
        <button class="rund" id="g-zu" title="Zurück zur Woche">✕</button>
        ${v.tag ? `<span class="leiste-tag">${esc(tagLang(v.tag))}</span>` : ""}
        ${kosten ? `<span class="preischip"><b>${euro(kosten)}</b><small>${euro(kosten / port)} p. P.</small></span>` : ""}
        <span class="leiste-rechts">
          <button class="rund ${gemerkt ? "an" : ""}" id="g-merken" title="${gemerkt ? "Steht in deinen Rezepten" : "In meine Rezepte übernehmen"}">${gemerkt ? "♥" : "♡"}</button>
          ${this._vergangen() ? "" : `<button class="pille" id="g-tauschen" title="Anderes Gericht statt diesem">⇄<span class="nur-breit"> Tauschen</span></button>
          <button class="rund" id="g-weg" title="Aus dem Plan nehmen">🗑</button>`}
          <button class="pille dunkel" id="g-kochen" ${schritte.length ? "" : "disabled"}>Kochen starten ›</button>
        </span>
      </div>
      <div class="zweispaltig">
        <div class="spalte">
          ${this._htmlFoto(this._mitBild(v))}
          ${this._tags(v, 4)}
          <h1 class="serif gericht-titel">${esc(v.titel)}</h1>
          ${v.beschreibung ? `<p class="unterzeile">${esc(v.beschreibung)}</p>` : ""}
          ${(v.geraete_fehlen || []).length ? `<div class="hinweis">⚠️ Braucht ${v.geraete_fehlen.map((g) => esc(geraet(g).name)).join(", ")} – das habt ihr laut Auswahl nicht.</div>` : ""}
          <div class="werte3">
            <div class="wert"><span class="wert-ico">👥</span><span class="stepper"><button id="g-weniger" title="Weniger Portionen">−</button>
              <b>${String(port).replace(".", ",")}</b><button id="g-mehr" title="Mehr Portionen">+</button></span><small>Portionen</small></div>
            <div class="wert"><span class="wert-ico">⏱</span><b>${esc(v.zeit || "–")}</b><small>Zeit</small></div>
            <div class="wert"><span class="wert-ico">🔥</span><b>${nw.kcal || "–"}</b><small>kcal pro Portion</small></div>
          </div>
          ${nw.eiweiss != null || nw.kohlenhydrate != null || nw.fett != null ? `<div class="karte makros-gross">
            ${makro("Eiweiß", nw.eiweiss, 60, "e")}${makro("Kohlenhydrate", nw.kohlenhydrate, 100, "k")}${makro("Fett", nw.fett, 60, "f")}
            ${nw.ballaststoffe != null ? `<small class="grau">Ballaststoffe ${nw.ballaststoffe} g · alles pro Portion, geschätzt</small>` : `<small class="grau">pro Portion, geschätzt</small>`}</div>` : ""}
          <div class="abschnitt-kopf"><h2 class="serif">Zutaten</h2><small>${posten.length} Zutaten</small></div>
          ${posten.length ? `<div class="karte liste-karte">${posten.map(zutat).join("")}</div>
            <div class="summe-zeile">Zusammen ca. <b>${euro(kosten)}</b> für ${String(port).replace(".", ",")} Portionen</div>
            <div class="legende">Preis der benutzten Menge · 🏷️ im Angebot · ≈ Richtwert oder geschätzt · sonst Normalpreis ${esc(this._normalQuelle())}</div>`
            : `<ul class="zutaten">${(v.zutaten || []).map((z) => `<li>${esc(skaliere(z, f))}</li>`).join("")}</ul>`}
          <div class="row">
            ${eigen ? `<button class="pille" id="g-rezeptbuch">📖 Im Rezeptbuch öffnen</button>` : ""}
            ${this._cfg.kochliste ? `<button class="pille" id="g-kochliste">🍽️ Auf „${esc(this._listenName(this._cfg.kochliste, "Kochliste"))}“</button>` : ""}
          </div>
          ${this._htmlStatus()}
        </div>
        <div class="spalte">
          <div class="abschnitt-kopf"><h2 class="serif">Zubereitung</h2><small>${schritte.length} Schritte${v.zeit ? ` · ${esc(v.zeit)}` : ""}</small></div>
          ${schritte.length ? `<ol class="schrittkarten">${schritte.map((s, n) => `<li><span class="nr">${n + 1}</span><p>${esc(s)}</p></li>`).join("")}</ol>`
            : `<div class="leer">Für dieses Gericht gibt es keine Schritte.</div>`}
          ${tipp ? `<div class="tippbox"><b>💡 Tipp</b><br>${esc(tipp).replace(/\n/g, "<br>")}</div>` : ""}
        </div>
      </div>`;
  }

  _schritteVon(v) {
    const f = this._ang.faktor || 1;
    const zutaten = (v.posten || []).length ? v.posten.map((p) => p.text) : v.zutaten || [];
    if ((v.schritte || []).length) return schritteMitMengen(v.schritte, zutaten, f);
    const r = v.eigenes_rezept && this._rezepte.find((x) => x.titel.toLowerCase() === v.titel.toLowerCase());
    if (!r) return [];
    // Eigenes Rezept: seine Mengen gelten für seine Portionen, die Zutaten des Plans für eure Personen
    const fText = r.portionen ? (this._planPersonen(v) / r.portionen) * f : 1;
    return zutaten.length ? schritteMitMengen(r.schritte, zutaten, f, fText) : r.schritte;
  }

  _htmlKochmodus() {
    const a = this._ang, v = this._gerichte()[a.gericht];
    const schritte = this._schritteVon(v), n = schritte.length;
    const k = Math.min(a.kochschritt, n - 1);
    return `<div class="kochmodus">
      <div class="leiste"><button class="rund" id="k-zu" title="Kochmodus beenden">✕</button>
        <span class="leiste-tag">${esc(v.titel)}</span><span class="leiste-rechts">${this._htmlWach()}</span></div>
      <div class="segmente">${schritte.map((_, i) => `<i class="${i < k ? "fertig" : i === k ? "jetzt" : ""}"></i>`).join("")}</div>
      <div class="koch-nr">Schritt ${k + 1} von ${n}</div>
      <p class="koch-text serif">${esc(schritte[k] || "")}</p>
      <div class="koch-knoepfe">
        <button class="pille" id="k-zurueck" ${k === 0 ? "disabled" : ""}>‹ Zurück</button>
        <button class="gross" id="k-weiter">${k >= n - 1 ? "Fertig – guten Appetit!" : "Weiter ›"}</button>
      </div>
    </div>`;
  }

  _htmlEinkauf() {
    const a = this._ang, p = a.plan;
    if (!p || !this._gerichte().length) {
      return this._htmlBand("Einkaufs<i>liste</i>", esc(zeitraum(a.woche))) + `<div class="planer-inhalt"><div class="leerplan">
        <div class="leer-bild">🛒</div><h2 class="serif">Noch nichts einzukaufen</h2>
        <p>Plane zuerst die Woche – dann steht hier alles, was ihr braucht: nach Abteilungen sortiert und mit Preisen.</p>
        <button class="gross" data-reiter="woche">Zur Woche</button></div></div>`;
    }
    const posten = this._einkaufsPosten();
    const gekauft = new Set(p.gekauft || []);
    const eigene = p.eigene || [];
    const gesamt = posten.length + eigene.length;
    const imWagen = posten.filter((e) => gekauft.has(e.key)).length + eigene.filter((e) => gekauft.has("eigen|" + e.text)).length;
    const summe = posten.reduce((s, e) => s + e.preis, 0), budget = p.budget || 0;
    const maerkte = (p.maerkte || []).map((id) => (this._alleMaerkte.find((m) => m.id === id) || { name: id }).name).join(", ");
    const zeile = (e) => `<label class="artikel ${gekauft.has(e.key) ? "drin" : ""}" title="${esc(e.gerichte.join(", "))}">
        <input type="checkbox" data-kauf="${esc(e.key)}" ${gekauft.has(e.key) ? "checked" : ""}>
        <span class="a-name">${esc(e.name)}${e.angebot ? `<small>🏷️ Angebot ${esc(e.angebot)}</small>` : ""}</span>
        <span class="a-menge">${esc(e.menge)}</span><b class="a-preis">${e.mitPreis ? (e.ca ? "≈ " : "") + euro(e.preis) : ""}</b></label>`;
    const gruppen = this._abteilungen().map((g) => ({ ...g, liste: posten.filter((e) => e.abt === g.id) })).filter((g) => g.liste.length);
    const summen = `<div class="summenkarte">${ring(budget ? Math.round((100 * summe) / budget) : Math.round((100 * imWagen) / (gesamt || 1)), "r-gross")}
      <span class="summen-txt"><small>GESCHÄTZT${budget ? " · VOM BUDGET" : " · IM WAGEN"}</small>
        <b>${euro(summe)}${budget ? ` <small>von ${euro(budget)}</small>` : ""}</b>
        <small>${imWagen} von ${gesamt} im Wagen</small></span></div>`;
    return this._htmlBand("Einkaufs<i>liste</i>", `${gesamt} Artikel · ${esc(zeitraum(a.woche))}${maerkte ? ` · ${esc(maerkte)}` : ""}`, summen) + `
      <div class="planer-inhalt">
        <div class="aktionen">
          <button class="pille" id="e-teilen">📤 Teilen</button>
          ${this._cfg.einkaufsliste ? `<button class="pille akzent" id="e-uebertragen">🛒 Auf „${esc(this._listenName(this._cfg.einkaufsliste, "Einkaufsliste"))}“</button>` : ""}
          ${imWagen ? `<button class="textknopf" id="e-leeren">Haken entfernen</button>` : ""}
        </div>
        ${this._htmlStatus()}
        <div class="karte eigener">
          <div class="lbl-gross">Eigenen Artikel hinzufügen</div>
          <div class="row link"><input id="e-neu" class="suche" type="text" maxlength="80" autocomplete="off" placeholder="z. B. Küchenrolle" value="${esc(a.neu)}">
            <button class="rund akzent" id="e-dazu" title="Hinzufügen">+</button></div>
        </div>
        <div class="einkauf-raster">
          ${gruppen.map((g) => `<div class="abteilung"><div class="abt-kopf"><span class="ico-quadrat">${g.icon}</span>${esc(g.name)}</div>
            <div class="karte liste-karte">${g.liste.map(zeile).join("")}</div></div>`).join("")}
          ${eigene.length ? `<div class="abteilung"><div class="abt-kopf"><span class="ico-quadrat">✍️</span>Eigene Artikel</div>
            <div class="karte liste-karte">${eigene.map((e, i) => `<label class="artikel ${gekauft.has("eigen|" + e.text) ? "drin" : ""}">
              <input type="checkbox" data-kauf="${esc("eigen|" + e.text)}" ${gekauft.has("eigen|" + e.text) ? "checked" : ""}>
              <span class="a-name">${esc(e.text)}</span><button class="x-klein" data-eigen-weg="${i}" title="Entfernen">✕</button></label>`).join("")}</div></div>` : ""}
        </div>
        <div class="legende">Preise der benutzten Mengen, für alle Gerichte zusammengezählt · 🏷️ im Angebot · ≈ Richtwert oder geschätzt</div>
      </div>`;
  }

  _htmlPlaene() {
    const a = this._ang, heute = montagVon(), liste = a.plaene;
    const name = (id) => (this._alleMaerkte.find((m) => m.id === id) || { name: id }).name;
    const karte = (p) => {
      const g = p.gerichte || [];
      return `<button class="plankarte" data-woche="${esc(p.woche)}">
        <span class="plankarte-kopf"><b class="serif">${esc(zeitraum(p.woche))}</b><span class="pfeil">›</span></span>
        <small>${esc(wocheName(p.woche))}${p.summe ? ` · ca. ${euro(p.summe)}` : ""}${(p.maerkte || []).length ? ` · ${esc(p.maerkte.map(name).join(", "))}` : ""}</small>
        <span class="thumbs">${g.slice(0, 4).map((x) => teller(this._mitBild(x), "mini")).join("")}${g.length > 4 ? `<span class="mehr">+${g.length - 4}</span>` : ""}</span>
      </button>`;
    };
    const offen = (w) => `<div class="plan-offen"><span class="ico-quadrat">✦</span>
      <span class="zeile-txt"><b>${esc(wocheName(w))}</b><small>${esc(zeitraum(w))} · noch nicht geplant</small></span>
      <button class="pille akzent klein" data-planen="${w}">Planen</button></div>`;
    let inhalt = `<div class="laden">Lade die Wochenpläne …</div>`;
    if (liste) {
      const nach = new Map(liste.filter((p) => p.anzahl).map((p) => [p.woche, p]));
      const kommend = [1, 2].map((n) => plusTage(heute, 7 * n));
      const rest = [...nach.values()].filter((p) => !kommend.includes(p.woche));
      inhalt = `<div class="lbl-gross">Kommend</div>
        <div class="plan-raster">${kommend.map((w) => (nach.has(w) ? karte(nach.get(w)) : offen(w))).join("")}</div>
        <div class="lbl-gross">Bisher</div>
        <div class="plan-raster">${rest.map(karte).join("") || `<div class="leer">Noch keine anderen Wochen geplant.</div>`}</div>`;
    }
    return this._htmlBand("Meine <i>Wochenpläne</i>", "Im Voraus planen und frühere Wochen wieder ansehen") + `
      <div class="planer-inhalt">${this._htmlStatus()}${inhalt}</div>`;
  }

  // ---------- Assistent: Märkte → Budget & Personen → Küche → Ernährung → Vorlieben ----------
  _htmlAssistent() {
    const a = this._ang, s = a.schritt, n = 5;
    const kopf = [
      ["Euer Markt", "Wo kauft ihr <i>ein</i>?", "Der Plan nutzt die Angebote dieser Märkte. Mehrere sind möglich."],
      ["Wochenbudget", "Euer <i>Budget</i>", "Schieb den Regler auf das, was die Einkäufe für die Woche kosten dürfen."],
      ["Eure Küche", "Was steht in eurer <i>Küche</i>?", "Tippt an, was ihr habt – die KI plant nur Gerichte, die damit gehen."],
      ["Ernährung", "Wie esst <i>ihr</i>?", "Ziel, Kalorien, Ernährungsform und was nie auf den Teller kommt."],
      ["Eure Vorlieben", "Worauf habt ihr <i>Lust</i>?", "Tippt alles an, was passt. Es prägt jede Woche."],
    ][s];
    const inhalt = [() => this._aMaerkte(), () => this._aBudget(), () => this._aKueche(), () => this._aErnaehrung(), () => this._aVorlieben()][s]();
    const weiterAus = s === 0 && !a.maerkte.size;
    const neuPlan = this._gerichte().length;
    return `<div class="assistent">
      <div class="a-kopf">
        <button class="rund" id="a-zurueck" title="Zurück">‹</button>
        <div class="segmente">${Array.from({ length: n }, (_, i) => `<i class="${i < s ? "fertig" : i === s ? "jetzt" : ""}"></i>`).join("")}</div>
        <span class="a-zahl">${s + 1}/${n}</span>
      </div>
      <div class="a-augenbraue">${kopf[0]}</div>
      <h1 class="serif a-titel">${kopf[1]}</h1>
      <p class="a-unter">${kopf[2]}</p>
      <div class="a-inhalt">${inhalt}</div>
      ${this._htmlStatus()}
      <div class="a-fuss">
        ${s < n - 1
          ? `<button class="gross" id="a-weiter" ${weiterAus ? "disabled" : ""}>Weiter ›</button>`
          : `<button class="gross" id="a-fertig">${this._vergangen() ? "Speichern" : neuPlan ? "✨ Woche neu planen" : "✨ Woche planen"}</button>
             ${this._vergangen() ? "" : `<button class="textknopf mitte" id="a-nur-speichern">${a.merken ? "Nur speichern, noch nicht planen" : "Zur Woche, ohne zu planen"}</button>`}`}
      </div>
    </div>`;
  }

  // Gewählte Märkte und die reinen Listen-Märkte in der gespeicherten Reihenfolge, neue hinten
  _rang() {
    const a = this._ang;
    const alle = [...this._alleMaerkte.filter((m) => a.maerkte.has(m.id)), ...(this._nurListe || []).map((m) => ({ ...m, nurListe: true }))];
    const platz = (m) => { const i = a.reihenfolge.indexOf(m.id); return i < 0 ? 99 : i; };
    return alle.map((m, i) => [platz(m), i, m]).sort((x, y) => x[0] - y[0] || x[1] - y[1]).map((x) => x[2]);
  }

  _aMaerkte() {
    const a = this._ang;
    const kacheln = this._alleMaerkte.map((m, i) => {
      const an = a.maerkte.has(m.id);
      const zeichen = logoMarkt(m.id)
        ? `<span class="markt-zeichen logo"><img src="${logoMarkt(m.id)}" alt="" loading="lazy" onerror="this.remove()"></span>`
        : `<span class="markt-zeichen" style="--m:${MARKT_FARBEN[i % MARKT_FARBEN.length]}">${esc(kuerzel(m.name))}</span>`;
      return `<button class="markt ${an ? "an" : ""}" data-markt="${esc(m.id)}">
        ${zeichen}
        <span class="markt-name">${esc(m.name)}</span>
        ${an ? `<span class="haken-marke">✓</span>` : ""}</button>`;
    }).join("");
    const rang = this._rang();
    return `<div class="markt-raster">${kacheln}</div>
      ${a.maerkte.size ? `<div class="karte rang"><b>Reihenfolge der Märkte</b>
        <small>Der oberste zählt zuerst, auch bei den Angeboten. Hat er eine Zutat nicht, ist der nächste dran.</small>
        <ol>${rang.map((m, i) => `<li><span class="rang-nr">${i + 1}</span><span class="rang-name">${esc(m.name)}${m.nurListe ? `<small>ohne Angebote, nur Preise aus eurer Liste</small>` : ""}</span>
          <button data-rang="${i}" data-um="-1" ${i ? "" : "disabled"} aria-label="${esc(m.name)} nach oben">▲</button>
          <button data-rang="${i}" data-um="1" ${i < rang.length - 1 ? "" : "disabled"} aria-label="${esc(m.name)} nach unten">▼</button></li>`).join("")}</ol></div>` : ""}`;
  }

  _aBudget() {
    const a = this._ang, b = a.budget || 0;
    const pct = b ? Math.round((100 * (Math.min(300, Math.max(20, b)) - 20)) / 280) : 0;
    const stepper = (id, wert, min, max) => `<span class="stepper">
      <button data-stufe="${id}" data-um="-1" ${wert <= min ? "disabled" : ""}>−</button><b>${wert}</b>
      <button data-stufe="${id}" data-um="1" ${wert >= max ? "disabled" : ""}>+</button></span>`;
    const kinderfreundlich = a.schwerpunkte.has("kinder");
    return `<div class="budget-gross ${b ? "" : "ohne"}"><span class="glut"></span>
        <b class="serif" id="a-budget-zahl">${b ? Math.round(b) : "∞"}<sup>${b ? "€" : ""}</sup></b>
        <small id="a-budget-unter">${b ? "pro Woche" : "kein Limit"}</small></div>
      <input type="range" class="regler" id="a-budget" min="20" max="300" step="5" value="${b || 80}" style="--p:${b ? pct : 0}%" ${b ? "" : "disabled"}>
      <div class="skala"><span>20 €</span><span>300 €</span></div>
      <div class="schalter-zeile"><span>Kein Limit</span><button class="schalter ${b ? "" : "an"}" id="a-kein-limit" role="switch" aria-checked="${!b}"></button></div>
      <div class="karte personen">
        <div class="zeile"><span class="ico-quadrat">🧑</span><span class="zeile-txt"><b>Erwachsene</b><small>ab etwa 13 Jahren</small></span>
          ${stepper("erwachsene", a.erwachsene, 1, 12 - a.kinder)}</div>
        <div class="zeile"><span class="ico-quadrat">🧒</span><span class="zeile-txt"><b>Kinder</b><small>kleinere Portionen, etwa ⅔</small></span>
          ${stepper("kinder", a.kinder, 0, 12 - a.erwachsene)}</div>
        <div class="zeile"><span class="ico-quadrat">🍽️</span><span class="zeile-txt"><b>Gerichte pro Woche</b><small>Hauptmahlzeiten</small></span>
          ${stepper("anzahl", a.anzahl, 1, 7)}</div>
        <div class="zeile"><span class="zeile-txt"><b>Kinderfreundliche Gerichte</b><small>mild, bekannte Zutaten</small></span>
          <button class="schalter ${kinderfreundlich ? "an" : ""}" id="a-kinderfreundlich" role="switch" aria-checked="${kinderfreundlich}"></button></div>
      </div>`;
  }

  _aKueche() {
    const a = this._ang, g = a.geraete;
    const an = (id) => (g.has(id) ? "an" : "");
    const etikett = (id, x, y, text) => {
      const w = Math.round(text.length * 7 + 22);
      return `<g class="etikett ${an(id)}" data-geraet="${id}" transform="translate(${x} ${y})">
        <rect x="${-w / 2}" y="-12" width="${w}" height="24" rx="12"/><text y="4.5" text-anchor="middle">${text}</text></g>`;
    };
    const glut = (cx, cy, rx, ry) => `<ellipse class="glut" cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}"/>`;
    const svg = `<svg class="kueche" viewBox="0 0 640 380" role="group" aria-label="Küche zum Antippen">
      <defs><radialGradient id="glut-verlauf"><stop offset="0" style="stop-color:var(--rz-akzent);stop-opacity:.6"/>
        <stop offset="1" style="stop-color:var(--rz-akzent);stop-opacity:0"/></radialGradient></defs>
      <rect class="wand" x="0" y="0" width="640" height="380"/>
      <rect class="boden" x="0" y="330" width="640" height="50"/>
      <rect class="fliesen" x="30" y="128" width="490" height="44"/>
      <rect class="holz" x="360" y="112" width="190" height="9" rx="3"/>
      <g class="geraet ${an("mikrowelle")}" data-geraet="mikrowelle">${glut(450, 76, 100, 62)}
        <rect class="treffer" x="372" y="34" width="156" height="80"/>
        <rect class="metall" x="378" y="40" width="144" height="72" rx="9"/>
        <rect class="glas" x="388" y="50" width="92" height="52" rx="6"/>
        <rect class="dunkel" x="488" y="50" width="26" height="52" rx="5"/>
        <circle class="knopf" cx="501" cy="63" r="4"/><circle class="knopf" cx="501" cy="77" r="4"/><rect class="knopf" x="494" y="88" width="14" height="6" rx="3"/></g>
      <rect class="schrank" x="30" y="214" width="490" height="116"/>
      <rect class="tuer" x="236" y="222" width="138" height="100" rx="5"/><rect class="tuer" x="380" y="222" width="134" height="100" rx="5"/>
      <rect class="griff" x="352" y="236" width="5" height="26" rx="2.5"/><rect class="griff" x="397" y="236" width="5" height="26" rx="2.5"/>
      <path class="platte" d="M44 170 H506 L524 206 H26 Z"/>
      <rect class="kante" x="24" y="205" width="502" height="10" rx="3"/>
      <g class="geraet ${an("herd")}" data-geraet="herd">${glut(135, 188, 115, 42)}
        <path class="treffer" d="M56 166 H214 L224 206 H46 Z"/>
        <path class="feld" d="M64 173 H206 L215 202 H55 Z"/>
        <ellipse class="zone" cx="104" cy="180" rx="21" ry="5"/><ellipse class="zone" cx="166" cy="180" rx="21" ry="5"/>
        <ellipse class="zone" cx="99" cy="194" rx="24" ry="6"/><ellipse class="zone" cx="172" cy="194" rx="24" ry="6"/></g>
      <g class="geraet ${an("backofen")}" data-geraet="backofen">${glut(135, 272, 110, 72)}
        <rect class="treffer" x="46" y="218" width="178" height="108"/>
        <rect class="metall" x="48" y="220" width="174" height="104" rx="6"/>
        <rect class="dunkel" x="56" y="226" width="158" height="15" rx="4"/>
        <circle class="knopf hell" cx="72" cy="233.5" r="4"/><circle class="knopf hell" cx="88" cy="233.5" r="4"/>
        <circle class="knopf hell" cx="182" cy="233.5" r="4"/><circle class="knopf hell" cx="198" cy="233.5" r="4"/>
        <rect class="griff" x="70" y="248" width="130" height="5" rx="2.5"/>
        <rect class="glas" x="66" y="258" width="138" height="57" rx="7"/></g>
      <g class="geraet ${an("heissluftfritteuse")}" data-geraet="heissluftfritteuse">${glut(269, 146, 62, 58)}
        <rect class="treffer" x="234" y="100" width="70" height="88"/>
        <rect class="koerper" x="238" y="104" width="62" height="82" rx="20"/>
        <rect class="anzeige" x="250" y="113" width="38" height="9" rx="4.5"/>
        <rect class="lade" x="244" y="134" width="50" height="44" rx="12"/>
        <rect class="griff" x="261" y="149" width="16" height="15" rx="4"/></g>
      <g class="geraet ${an("kuechenmaschine")}" data-geraet="kuechenmaschine">${glut(343, 138, 54, 62)}
        <rect class="treffer" x="314" y="86" width="58" height="102"/>
        <rect class="glas" x="324" y="98" width="38" height="54" rx="7"/>
        <rect class="dunkel" x="325" y="91" width="36" height="9" rx="3"/>
        <path class="koerper hell" d="M318 186 L322 150 H364 L368 186 Z"/>
        <circle class="knopf" cx="343" cy="169" r="7"/></g>
      <g class="geraet ${an("schnellkochtopf")}" data-geraet="schnellkochtopf">${glut(430, 160, 66, 40)}
        <rect class="treffer" x="370" y="124" width="120" height="64"/>
        <rect class="metall" x="392" y="146" width="76" height="40" rx="9"/>
        <path class="metall dunkler" d="M388 148 Q430 122 472 148 Z"/>
        <rect class="dunkel" x="424" y="127" width="12" height="9" rx="2"/>
        <rect class="dunkel" x="372" y="151" width="22" height="7" rx="3.5"/><rect class="dunkel" x="466" y="151" width="22" height="7" rx="3.5"/></g>
      <g class="geraet ${an("grill")}" data-geraet="grill">${glut(588, 262, 62, 84)}
        <rect class="treffer" x="546" y="198" width="84" height="144"/>
        <line class="bein" x1="568" y1="276" x2="556" y2="334"/><line class="bein" x1="608" y1="276" x2="620" y2="334"/>
        <line class="bein" x1="588" y1="282" x2="588" y2="334"/>
        <path class="dunkel" d="M552 252 A36 32 0 0 0 624 252 Z"/>
        <path class="dunkel zwei" d="M552 247 A36 36 0 0 1 624 247 Z"/>
        <rect class="griff" x="580" y="206" width="16" height="6" rx="3"/>
        <circle class="rad" cx="556" cy="334" r="7"/></g>
      ${etikett("mikrowelle", 450, 22, "Mikrowelle")}
      ${etikett("kuechenmaschine", 343, 70, "Küchenmaschine")}
      ${etikett("heissluftfritteuse", 254, 88, "Heißluftfritteuse")}
      ${etikett("herd", 135, 150, "Herd")}
      ${etikett("backofen", 135, 287, "Backofen")}
      ${etikett("schnellkochtopf", 438, 200, "Schnellkochtopf")}
      ${etikett("grill", 588, 186, "Grill")}
    </svg>`;
    const aw = (this._auswahl && this._auswahl.geraete) || [];
    return `${svg}
      <div class="klein grau mitte">${g.size ? `${g.size} ${g.size === 1 ? "Gerät" : "Geräte"} gewählt` : "Nichts gewählt = alles erlaubt"}</div>
      <div class="pillen mitte">${aw.map((x) => `<button class="pille-wahl ${an(x.id)}" data-geraet="${esc(x.id)}">${x.icon} ${esc(x.name)}<span class="pz">${g.has(x.id) ? "✕" : "+"}</span></button>`).join("")}</div>`;
  }

  _pillen(liste, an, attr, gesperrt) {
    return (liste || []).map((x) => {
      const ja = an(x.id), aus = gesperrt && gesperrt(x.id);
      return `<button class="pille-wahl ${ja ? "an" : ""}" data-${attr}="${esc(x.id)}" ${aus ? "disabled" : ""}>${x.icon ? x.icon + " " : ""}${esc(x.name)}<span class="pz">${ja ? "✕" : "+"}</span></button>`;
    }).join("");
  }

  _aErnaehrung() {
    const a = this._ang, aw = this._auswahl || {};
    const k = a.kcal_tag;
    return `<div class="lbl-gross">Ziel</div>
      <div class="pillen">${(aw.ziele || []).map((x) => `<button class="pille-wahl rund-wahl ${a.ziel === x.id ? "an" : ""}" data-ziel="${esc(x.id)}">
        <span class="punkt"></span>${x.icon} ${esc(x.name)}</button>`).join("")}</div>
      <div class="karte personen">
        <div class="zeile"><span class="ico-quadrat">🔥</span><span class="zeile-txt"><b>Kalorien pro Tag vorgeben</b><small>${k ? `ein Gericht hat dann etwa ${Math.round(k * 0.035) * 10} kcal pro Erwachsenem` : "pro Erwachsenem; aus = keine Vorgabe"}</small></span>
          <button class="schalter ${k ? "an" : ""}" id="a-kcal" role="switch" aria-checked="${!!k}" aria-label="Kalorien vorgeben"></button></div>
        ${k ? `<div class="zeile"><span class="zeile-txt"><b>kcal pro Tag</b></span><span class="stepper"><button data-kcal="-100" ${k <= 1500 ? "disabled" : ""}>−</button><b>${k}</b><button data-kcal="100" ${k >= 4000 ? "disabled" : ""}>+</button></span></div>` : ""}
      </div>
      ${a.kinder && (k || a.ziel === "abnehmen") ? `<div class="klein grau">Gilt nur für die Erwachsenen. Kinder bekommen normale Portionen.</div>` : ""}
      <div class="lbl-gross">Ernährungsform</div>
      <div class="pillen">${(aw.ernaehrung || []).map((x) => `<button class="pille-wahl rund-wahl ${a.ernaehrung === x.id ? "an" : ""}" data-ern="${esc(x.id)}">
        <span class="punkt"></span>${x.icon} ${esc(x.name)}</button>`).join("")}</div>
      <div class="lbl-gross">Was soll nie auf den Teller?</div>
      <div class="pillen">${this._pillen(aw.ohne, (id) => a.ohne.has(id), "ohne")}</div>`;
  }

  _aVorlieben() {
    const a = this._ang, aw = this._auswahl || {};
    const fleischlos = ["pescetarisch", "vegetarisch", "vegan"].includes(a.ernaehrung);
    return `<div class="pillen">${this._pillen(aw.schwerpunkte, (id) => a.schwerpunkte.has(id), "schwer", (id) => fleischlos && id === "viel_fleisch")}</div>
      <div class="lbl-gross">Kochzeit</div>
      <div class="pillen">${[[0, "Egal"], [20, "bis 20 Min."], [30, "bis 30 Min."], [45, "bis 45 Min."], [60, "bis 60 Min."]].map(([m, name]) =>
        `<button class="pille-wahl rund-wahl ${a.kochzeit === m ? "an" : ""}" data-zeit="${m}"><span class="punkt"></span>${name}</button>`).join("")}
        ${[0, 20, 30, 45, 60].includes(a.kochzeit) ? "" : `<button class="pille-wahl rund-wahl an"><span class="punkt"></span>bis ${a.kochzeit} Min.</button>`}</div>
      <div class="lbl-gross">Sonst noch was?</div>
      <input id="wunsch" class="suche" type="text" maxlength="300" placeholder="z. B. keine Pilze, gern asiatisch, freitags Fisch …" value="${esc(a.wunsch)}">
      <div class="karte personen">
        <div class="zeile"><span class="zeile-txt"><b>Eigene Rezepte einbeziehen</b><small>passt eines zu den Angeboten, kommt es mit in den Plan</small></span>
          <button class="schalter ${a.eigene ? "an" : ""}" id="a-eigene" role="switch" aria-checked="${a.eigene}"></button></div>
        <div class="zeile"><span class="zeile-txt"><b>Als Standard merken</b><small>gilt dann auf allen Geräten und für die nächsten Wochen</small></span>
          <button class="schalter ${a.merken ? "an" : ""}" id="a-merken" role="switch" aria-checked="${a.merken}"></button></div>
      </div>`;
  }

  // ---------- Bedienung des Planers ----------
  _planerBinden() {
    const a = this._ang, $ = (id) => this.shadowRoot.getElementById(id);
    const neu = () => this._render();
    const alle = (sel, fn) => this.shadowRoot.querySelectorAll(sel).forEach((b) => b.addEventListener("click", (ev) => fn(b, ev)));
    const umschalten = (set, id) => { set.has(id) ? set.delete(id) : set.add(id); neu(); };
    $("ang-zu")?.addEventListener("click", () => { this._ang = null; this._status = ""; clearTimeout(this._preisTakt); this._render(); });
    alle("[data-reiter]", (b) => this._ansicht(b.dataset.reiter));
    // Woche
    $("woche-zurueck")?.addEventListener("click", () => this._planLaden(plusTage(a.woche, -7)));
    $("woche-vor")?.addEventListener("click", () => this._planLaden(plusTage(a.woche, 7)));
    $("ang-los")?.addEventListener("click", () => this._vorschlagen());
    $("ang-neu")?.addEventListener("click", () => this._vorschlagen());
    $("ang-dazu")?.addEventListener("click", () => this._einGericht(-1));
    alle("[data-gericht]", (b) => this._ansicht("gericht", { gericht: +b.dataset.gericht, faktor: 1 }));
    // Gericht
    $("g-zu")?.addEventListener("click", () => this._ansicht("woche"));
    $("g-merken")?.addEventListener("click", () => this._vorschlagSpeichern(a.gericht));
    $("g-tauschen")?.addEventListener("click", () => this._einGericht(a.gericht));
    $("g-weg")?.addEventListener("click", () => this._gerichtWeg(a.gericht));
    $("g-kochen")?.addEventListener("click", () => { this._wachAus = false; this._ansicht("kochen", { kochschritt: 0 }); });
    $("g-rezeptbuch")?.addEventListener("click", () => this._vorschlagOeffnen(a.gericht));
    $("g-kochliste")?.addEventListener("click", () => {
      const v = this._gerichte()[a.gericht];
      if (v) this._zumKochen({ uid: "", titel: v.titel, zutaten: (v.posten || []).map((p) => ({ text: skaliere(p.text, a.faktor) })) });
    });
    const portion = (d) => {
      const pers = this._planPersonen(this._gerichte()[a.gericht]);
      const p = Math.max(1, Math.round(pers * a.faktor) + d);
      a.faktor = p / pers;
      neu();
    };
    $("g-weniger")?.addEventListener("click", () => portion(-1));
    $("g-mehr")?.addEventListener("click", () => portion(1));
    // Kochmodus
    $("k-zu")?.addEventListener("click", () => this._ansicht("gericht"));
    $("k-zurueck")?.addEventListener("click", () => { a.kochschritt = Math.max(0, a.kochschritt - 1); neu(); });
    $("k-weiter")?.addEventListener("click", () => {
      const n = this._schritteVon(this._gerichte()[a.gericht]).length;
      if (a.kochschritt >= n - 1) this._ansicht("gericht"); else { a.kochschritt++; neu(); }
    });
    // Einkauf
    this.shadowRoot.querySelectorAll("input[data-kauf]").forEach((c) => c.addEventListener("change", () => {
      const g = new Set(a.plan.gekauft || []);
      c.checked ? g.add(c.dataset.kauf) : g.delete(c.dataset.kauf);
      a.plan.gekauft = [...g];
      this._planSpeichern(true);
      neu();
    }));
    const dazu = () => {
      const t = a.neu.trim();
      if (!t || !a.plan) return;
      a.plan.eigene = [...(a.plan.eigene || []).filter((e) => e.text !== t), { text: t }];
      a.neu = "";
      this._planSpeichern();
      neu();
    };
    $("e-neu")?.addEventListener("input", (e) => { a.neu = e.target.value; });
    $("e-neu")?.addEventListener("keydown", (e) => { if (e.key === "Enter") dazu(); });
    $("e-dazu")?.addEventListener("click", dazu);
    alle("[data-eigen-weg]", (b, ev) => {
      ev.preventDefault();
      a.plan.eigene.splice(+b.dataset.eigenWeg, 1);
      this._planSpeichern();
      neu();
    });
    $("e-teilen")?.addEventListener("click", () => this._einkaufTeilen());
    $("e-uebertragen")?.addEventListener("click", () => this._einkaufUebertragen());
    $("e-leeren")?.addEventListener("click", () => { a.plan.gekauft = []; this._planSpeichern(); neu(); });
    // Pläne
    alle("[data-woche]", (b) => { a.ansicht = "woche"; this._planLaden(b.dataset.woche); this._nachOben(); });
    alle("[data-planen]", (b) => {
      Object.assign(a, { woche: b.dataset.planen, plan: null, geladen: true });
      this._vorschlagen(true);
    });
    // Assistent
    $("a-zurueck")?.addEventListener("click", () => {
      if (a.schritt > 0) { a.schritt--; this._status = ""; neu(); this._nachOben(); } else if ((this._standardMaerkte || []).length) this._ansicht("woche");
      else { this._ang = null; this._render(); }
    });
    $("a-weiter")?.addEventListener("click", () => {
      a.schritt++; this._status = ""; neu(); this._nachOben();
    });
    $("a-fertig")?.addEventListener("click", () => this._assistentFertig(true));
    $("a-nur-speichern")?.addEventListener("click", () => this._assistentFertig(false));
    alle("[data-markt]", (b) => umschalten(a.maerkte, b.dataset.markt));
    alle("[data-rang]", (b) => {
      const ids = this._rang().map((m) => m.id), i = +b.dataset.rang, j = i + +b.dataset.um;
      [ids[i], ids[j]] = [ids[j], ids[i]];
      a.reihenfolge = ids; neu();
    });
    const regler = $("a-budget");
    regler?.addEventListener("input", () => {
      a.budget = +regler.value;
      regler.style.setProperty("--p", `${Math.round((100 * (a.budget - 20)) / 280)}%`);
      $("a-budget-zahl").innerHTML = `${a.budget}<sup>€</sup>`;
    });
    regler?.addEventListener("change", neu);
    $("a-kein-limit")?.addEventListener("click", () => { a.budget = a.budget ? null : 80; neu(); });
    alle("[data-stufe]", (b) => {
      const f = b.dataset.stufe, d = +b.dataset.um;
      if (f === "anzahl") a.anzahl = Math.min(7, Math.max(1, a.anzahl + d));
      else if (f === "erwachsene") a.erwachsene = Math.min(12 - a.kinder, Math.max(1, a.erwachsene + d));
      else a.kinder = Math.min(12 - a.erwachsene, Math.max(0, a.kinder + d));
      neu();
    });
    $("a-kinderfreundlich")?.addEventListener("click", () => umschalten(a.schwerpunkte, "kinder"));
    alle("[data-geraet]", (b) => umschalten(a.geraete, b.dataset.geraet));
    alle("[data-ern]", (b) => {
      a.ernaehrung = b.dataset.ern;
      if (["pescetarisch", "vegetarisch", "vegan"].includes(a.ernaehrung)) a.schwerpunkte.delete("viel_fleisch");
      neu();
    });
    alle("[data-ziel]", (b) => { a.ziel = b.dataset.ziel; neu(); });
    alle("[data-zeit]", (b) => { a.kochzeit = +b.dataset.zeit; neu(); });
    alle("[data-kcal]", (b) => { a.kcal_tag = Math.min(4000, Math.max(1500, a.kcal_tag + +b.dataset.kcal)); neu(); });
    $("a-kcal")?.addEventListener("click", () => { a.kcal_tag = a.kcal_tag ? 0 : 2000; neu(); });
    alle("[data-ohne]", (b) => umschalten(a.ohne, b.dataset.ohne));
    alle("[data-schwer]", (b) => umschalten(a.schwerpunkte, b.dataset.schwer));
    $("wunsch")?.addEventListener("input", (e) => { a.wunsch = e.target.value; });
    $("a-eigene")?.addEventListener("click", () => { a.eigene = !a.eigene; neu(); });
    $("a-merken")?.addEventListener("click", () => { a.merken = !a.merken; neu(); });
  }

  _planFuer(r) {
    return this._mitPreisen && this._plan && this._plan.uid === r.uid ? this._plan : null;
  }

  // ---------- Detail ----------
  _oeffne(uid, plan = null) {
    this._offen = uid; this._faktor = 1; this._bearbeiten = false;
    this._plan = plan ? { ...plan, uid } : null;
    this._mitPreisen = !!plan;
    const r = this._rezepte.find((x) => x.uid === uid);
    this._portionen = r ? r.portionen : 0;
    this._render();
    if (r) this._bilderLaden(r);
    const top = this.shadowRoot.querySelector("ha-card");
    if (top) top.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  async _bilderLaden(r) {
    for (const f of r.fotos) {
      if (this._bilder[f]) continue;
      try {
        const res = await this._hass.callWS({
          type: "media_source/resolve_media",
          media_content_id: `media-source://media_source/local/rezepte/${f}.jpg`,
        });
        this._bilder[f] = res.url;
      } catch (e) { this._bilder[f] = ""; }
    }
    this._render();
  }

  async _einkaufsliste(r) {
    const liste = this._cfg.einkaufsliste;
    if (!liste) return;
    const gewaehlt = [...this.shadowRoot.querySelectorAll("input.zt:checked")].map((c) => c.dataset.text);
    const alle = [...this.shadowRoot.querySelectorAll("input.zt")].map((c) => c.dataset.text);
    const zutaten = gewaehlt.length ? gewaehlt : alle.length ? alle : r.zutaten.filter((z) => z.text).map((z) => skaliere(z.text, this._faktor));
    if (!confirm(`${zutaten.length} Zutat(en) auf die Einkaufsliste setzen?\n\n${zutaten.join("\n")}`)) return;
    for (const z of zutaten) {
      await this._hass.callService("todo", "add_item", { item: z }, { entity_id: liste });
    }
    this._zeige(`🛒 ${zutaten.length} Zutat(en) auf der Einkaufsliste.`, "ok");
  }

  async _loeschen(r) {
    if (!confirm(`Rezept „${r.titel}“ wirklich löschen?`)) return;
    await this._hass.callService("todo", "remove_item", { item: r.uid }, { entity_id: this._cfg.entity });
    this._offen = null;
    this._zeige(`🗑️ „${r.titel}“ gelöscht.`, "");
    await this._laden();
  }

  async _speichern(r) {
    const titel = this.shadowRoot.getElementById("ed-titel").value.trim();
    let text = this.shadowRoot.getElementById("ed-text").value;
    if (!titel) return;
    // Personen-Feld: nur wenn geändert, die Zeile "Portionen: N" im Kopf setzen bzw. entfernen
    const pf = this.shadowRoot.getElementById("ed-personen");
    const personen = Math.max(0, Math.min(99, parseInt(pf && pf.value, 10) || 0));
    if (pf && personen !== (r.portionen || 0)) text = setzePortionen(text, personen);
    const daten = { item: r.uid, description: text };
    if (titel !== r.titel) daten.rename = titel;
    await this._hass.callService("todo", "update_item", daten, { entity_id: this._cfg.entity });
    this._bearbeiten = false;
    await this._laden();
  }

  // ---------- Darstellung ----------
  _render() {
    if (!this.shadowRoot || !this._cfg) return;
    const offen = this._offen && this._rezepte.find((x) => x.uid === this._offen);
    const fokus = this.shadowRoot.activeElement && this.shadowRoot.activeElement.id;
    const textFeld = ["suche", "link", "wunsch", "e-neu", "bw-text"].includes(fokus);
    const pos = textFeld ? this.shadowRoot.activeElement.selectionStart : null;

    try {
      this.shadowRoot.innerHTML = `<style>${CSS}</style><ha-card>
        ${offen ? this._htmlDetail(offen) : this._ang ? this._htmlPlaner() : !this._cfgGeladen && !this._fehlerLaden ? `<div class="laden">Rezepte werden geladen …</div>` : this._zeigtStart() ? this._htmlStart() : this._htmlListe()}
        ${this._kauf ? this._htmlKauf() : ""}
        ${this._bildwahl ? this._htmlBildwahl() : ""}
      </ha-card>`;
      this._binden(offen);
      this._wachAnzeige();
    } catch (e) {
      console.error("rezepte-card", e);
      this.shadowRoot.innerHTML = `<ha-card style="padding:16px;color:var(--error-color)">Rezepte-Karte: ${esc(e && e.stack || e)}</ha-card>`;
    }

    if (!offen && !(this._ang && this._ang.ansicht === "kochen")) this._wachAus = false;
    this._wachPruefen();
    if (textFeld) {
      const s = this.shadowRoot.getElementById(fokus);
      if (s) { s.focus(); s.setSelectionRange(pos, pos); }
    }
  }

  _htmlUpload() {
    const n = this._seiten.length;
    return `<div class="upload ${this._busy ? "busy" : ""}">
      <div class="row">
        <label class="btn">📷 ${n ? "Weitere Seite" : "Rezept fotografieren"}
          <input id="kamera" type="file" accept="image/*" capture="environment"></label>
        <label class="btn zwei">🖼️ Aus Fotos
          <input id="galerie" type="file" accept="image/*" multiple></label>
      </div>
      ${n ? `<div class="seiten">
          ${this._seiten.map((f, i) => `<div class="seite"><img src="${f._vorschau}"><button class="x" data-weg="${i}" title="entfernen">✕</button><span>${i + 1}</span></div>`).join("")}
        </div>
        <div class="row">
          <button class="btn" id="los">✨ Sofort erkennen (KI)</button>
          <button class="btn zwei" id="nurspeichern">📥 Nur speichern – später</button>
        </div>
        <div class="row"><button class="btn zwei klein" id="verwerfen">✕ Verwerfen (${n} ${n === 1 ? "Seite" : "Seiten"})</button></div>` : `<div class="tipp">Geht über mehrere Seiten: erst alle Seiten fotografieren, dann erkennen oder speichern.</div>
        <div class="row link">
          <input id="link" class="suche" type="text" inputmode="url" autocapitalize="off" spellcheck="false" autocomplete="off" placeholder="${this._youtube ? "🔗 Oder Link einfügen – Rezeptseite oder YouTube …" : "🔗 Oder Link zu einer Rezeptseite einfügen …"}" value="${esc(this._link)}">
          <button class="btn" id="linklos" ${this._link.trim() ? "" : "disabled"}>✨ Holen</button>
        </div>`}
      ${this._status ? `<div class="status ${this._statusArt}">${esc(this._status)}</div>` : ""}
    </div>`;
  }

  // Startseite nur, wenn es beide Bereiche gibt (ohne Integration gibt es keinen Wochenplaner)
  _zeigtStart() { return this._start && this._alleMaerkte.length > 0; }

  _htmlStart() {
    const warten = this._rezepte.filter((r) => r.unbearbeitet).length;
    const n = this._rezepte.length - warten;
    return `<div class="start">
      <button class="start-kachel hell" id="rezepte-auf"><span class="start-foto"><span>📖</span>${htmlBild(START_FOTOS.rezepte, 960)}</span>
        <b class="serif">Meine <i>Rezepte</i></b>
        <span>${n === 1 ? "1 gespeichertes Rezept" : `${n} gespeicherte Rezepte`} – ansehen, suchen und neue erfassen.</span>
        ${warten ? `<em>📥 ${warten} noch nicht erfasst</em>` : ""}
        <span class="hero-knopf">Öffnen ›</span></button>
      <button class="start-kachel" id="angebote-auf"><span class="start-foto"><span>🍳</span>${htmlBild(START_FOTOS.woche, 960)}</span>
        <b class="serif">Was kochen wir <i>diese Woche</i>?</b>
        <span>Gerichte aus den Angeboten – passend zu Budget, Küche und Vorlieben.</span>
        <span class="hero-knopf">Planen ›</span></button>
    </div>
    <div class="nachweis">${nachweis(START_FOTOS.rezepte)} · ${nachweis(START_FOTOS.woche)}</div>
    ${this._fehlerLaden ? `<div class="status err">Liste nicht lesbar: ${esc(this._fehlerLaden)}</div>` : ""}`;
  }

  _htmlListe() {
    const q = this._suche.toLowerCase();
    const warten = this._rezepte.filter((r) => r.unbearbeitet);
    const fertig = this._rezepte.filter((r) => !r.unbearbeitet);
    const kats = [...new Set(fertig.map((r) => r.kategorie))].sort((a, b) => a.localeCompare(b, "de"));
    const treffer = fertig.filter((r) =>
      (!this._kat || r.kategorie === this._kat) &&
      (!q || r.titel.toLowerCase().includes(q) || r.roh.toLowerCase().includes(q)));
    return `
      <div class="kopf">${this._alleMaerkte.length ? `<button class="rund" id="start-zu" title="Zur Startseite" aria-label="Zur Startseite">‹</button>` : ""}<h1>Meine <i>Rezepte</i></h1><span class="anz">${fertig.length}</span></div>
      ${this._htmlUpload()}
      ${warten.length ? `<div class="warten"><b>📥 Noch nicht erfasst (${warten.length})</b>
        <div class="klein grau">Antippen und mit der KI erfassen.</div>
        ${warten.map((r) => `<button class="eintrag" data-uid="${esc(r.uid)}"><span class="ico">📷</span>
          <span class="txt"><b>${esc(r.titel)}</b><small>${r.fotos.length} ${r.fotos.length === 1 ? "Seite" : "Seiten"}</small></span><span class="pfeil">›</span></button>`).join("")}
      </div>` : ""}
      ${fertig.length ? `
        <input id="suche" class="suche" type="search" placeholder="Suchen – Name oder Zutat …" value="${esc(this._suche)}">
        ${this._cfg.kochliste ? `<div class="klein grau wischtipp">👈 Rezept nach links wischen = wollen wir kochen</div>` : ""}
        ${this._htmlErgaenzen(fertig)}
        <div class="chips">
          <button class="chip ${!this._kat ? "an" : ""}" data-kat="">Alle</button>
          ${kats.map((k) => `<button class="chip ${this._kat === k ? "an" : ""}" data-kat="${esc(k)}">${KATEGORIE_ICON[k] || "🍽️"} ${esc(k)}</button>`).join("")}
        </div>
        <div class="liste">
          ${treffer.map((r) => `<div class="wisch">${this._cfg.kochliste ? `<div class="wisch-hg">🍽️ Kochen</div>` : ""}<button class="eintrag gross-eintrag" data-uid="${esc(r.uid)}" data-wisch="${esc(r.uid)}">
              ${teller(r, "klein")}
              <span class="txt"><b>${esc(r.titel)}</b>
                <small>${[esc(r.kategorie), r.meta.zeit ? "⏱ " + esc(r.meta.zeit) : "", r.portionen ? "👥 " + r.portionen : "", zahlZutaten(r)].filter(Boolean).join(" · ")}</small>
                ${r.naehr ? `<span class="naehr-zeile">${naehrChips(r.naehr)}</span>` : ""}</span>
              <span class="pfeil">›</span></button></div>`).join("") || `<div class="leer">Nichts gefunden.</div>`}
        </div>` : `<div class="leer">Noch keine Rezepte – fotografier das erste! 📸</div>`}
      ${this._fehlerLaden ? `<div class="status err">Liste nicht lesbar: ${esc(this._fehlerLaden)}</div>` : ""}`;
  }

  // ---------- Nährwerte und Fotos nachtragen ----------
  _fehltWas(r) { return !r.unbearbeitet && (!r.meta["nährwerte"] || (!r.meta.bild && !r.meta.bildsuche)) && !(this._ergVersucht || new Set()).has(r.uid); }

  _htmlErgaenzen(fertig) {
    if (!this._cfgGeladen || !this._alleMaerkte.length) return "";
    const e = this._erg;
    if (e) {
      return `<div class="hinweis preise">✨ Nährwerte und Fotos werden ergänzt: ${e.fertig} von ${e.gesamt} …
        <small>Bitte die Seite offen lassen. Fertige Rezepte sind schon gespeichert.</small>
        <div class="fortschritt"><span style="width:${Math.round((100 * e.fertig) / e.gesamt)}%"></span></div>
        <button class="textknopf" id="erg-stopp">${e.stopp ? "Wird angehalten …" : "Anhalten"}</button></div>`;
    }
    const n = fertig.filter((r) => this._fehltWas(r)).length;
    return `${this._ergText ? `<div class="hinweis preise">${esc(this._ergText)}</div>` : ""}
      ${n ? `<button class="pille breit" id="erg-los">✨ Nährwerte und Fotos ergänzen (${n} ${n === 1 ? "Rezept" : "Rezepte"})</button>` : ""}`;
  }

  // In kleinen Gruppen: nach jeder ist gespeichert, was fertig ist
  async _ergaenzen() {
    if (this._erg) return;
    const uids = this._rezepte.filter((r) => this._fehltWas(r)).map((r) => r.uid);
    if (!uids.length) return;
    const e = this._erg = { fertig: 0, gesamt: uids.length, stopp: false };
    this._ergVersucht = this._ergVersucht || new Set();
    this._ergText = "";
    let geklappt = 0, fehler = "";
    this._render();
    for (let i = 0; i < uids.length && !e.stopp; i += 5) {
      const teil = uids.slice(i, i + 5);
      try {
        const r = await this._dienst("ergaenzen", { rezepte: teil });
        geklappt += (r.ergaenzt || []).length;
        teil.forEach((u) => this._ergVersucht.add(u));
      } catch (err) {
        fehler = err.message || String(err);
        break;
      }
      e.fertig = Math.min(uids.length, i + 5);
      await this._laden();
    }
    this._erg = null;
    this._ergText = fehler ? `❌ Nach ${geklappt} Rezepten abgebrochen: ${fehler}` : `✅ ${geklappt} Rezepte ergänzt. Nährwerte sind Schätzungen, Fotos sind Symbolfotos.`;
    await this._laden();
  }

  async _naehrNeu(r) {
    if (this._busy) return;
    this._busy = true;
    this._zeige("⏳ Die KI berechnet die Nährwerte …");
    try {
      const a = await this._dienst("ergaenzen", { rezepte: [r.uid] });
      await this._laden();
      this._status = (a.ergaenzt || []).length ? "✅ Nährwerte neu berechnet." : "Die KI hat nichts geliefert – bitte nochmal."; this._statusArt = "ok";
    } catch (e) {
      this._status = "❌ " + (e.message || e); this._statusArt = "err";
    } finally {
      this._busy = false;
      this._render();
    }
  }

  // Rezepte mit „Bildsuche:“ im Kopf bekommen hier ihr Foto; was nicht klappt, kommt beim nächsten Öffnen dran
  async _fotosNachtragen() {
    if (this._fotoLauf || !this._hass || !this._cfg.entity) return;
    this._fotoLauf = true;
    let pause = 0;
    const vergeben = new Set(this._rezepte.filter((r) => r.bild).map((r) => r.bild.url));
    try {
      for (;;) {
        const offen = this._rezepte.filter((r) => r.meta.bildsuche && !r.meta.bild);
        const r = offen[0];
        if (!r || !this.isConnected) break;
        const b = await fotoFinden(r.meta.bildsuche, vergeben);
        const jetzt = this._rezepte.find((x) => x.uid === r.uid);  // inzwischen bearbeitet oder gelöscht?
        if (jetzt && !jetzt.meta.bild) {
          const text = setzeKopf(jetzt.roh, bildKopf(b));
          await this._hass.callService("todo", "update_item", { item: r.uid, description: text }, { entity_id: this._cfg.entity });
          const i = this._rezepte.indexOf(jetzt);
          if (i >= 0) this._rezepte[i] = parseRezept({ uid: r.uid, summary: jetzt.titel, description: text });
          if (!this._bearbeiten) this._render();
        }
        await warte(300);
      }
    } catch (e) {
      console.info("rezepte-card: Fotosuche später nochmal", e);
      pause = 60000;
    } finally {
      setTimeout(() => { this._fotoLauf = false; }, pause);
    }
  }

  // Fotos für frisch geplante Gerichte
  async _planFotos(plan) {
    const a = this._ang, vergeben = new Set(this._gerichte().map((v) => v.bild && v.bild.url).filter(Boolean));
    let neu = false;
    try {
      for (const v of plan.vorschlaege.filter((x) => x.bild_suche && !x.bild)) {
        const b = await fotoFinden(v.bild_suche, vergeben);
        if (this._ang !== a || a.plan !== plan) return;
        if (b) { v.bild = b; if (v.text) v.text = setzeKopf(v.text, bildKopf(b)); neu = true; }
        v.bild_suche = "";
        this._render();
      }
    } catch (e) {
      console.info("rezepte-card: Fotosuche später nochmal", e);
    }
    if (neu) this._planSpeichern();
  }

  // ---------- Foto wählen ----------
  _htmlBildwahl() {
    const w = this._bildwahl;
    return `<div class="dlg-hg"><div class="dlg">
      <h2>Foto aussuchen</h2>
      <div class="klein grau">Freie Fotos von Wikimedia Commons. Englische Namen finden oft mehr, z. B. „pea soup“.</div>
      <div class="row link"><input id="bw-text" class="suche" type="text" value="${esc(w.begriff)}" placeholder="Name des Gerichts">
        <button class="btn" id="bw-los" ${w.laeuft ? "disabled" : ""}>🔍 Suchen</button></div>
      ${w.fehler ? `<div class="status err">${esc(w.fehler)}</div>` : ""}
      ${w.laeuft ? `<div class="laden">Suche Fotos …</div>` : w.treffer ? (w.treffer.length ? `<div class="bw-raster">${w.treffer.map((b, i) =>
        `<button data-bw="${i}" title="${esc(b.autor)} · ${esc(b.lizenz)}">${BILD_RE.test(b.url) ? htmlBild(b, 330) : ""}</button>`).join("")}</div>` : `<div class="leer">Nichts gefunden – probier einen anderen Namen.</div>`) : ""}
      <div class="row"><button class="btn zwei klein" id="bw-keins">Ohne Foto</button><button class="btn zwei klein" id="bw-zu">Abbrechen</button></div>
    </div></div>`;
  }

  async _bildSuchen() {
    const w = this._bildwahl;
    if (!w || w.laeuft || w.begriff.trim().length < 2) return;
    Object.assign(w, { laeuft: true, fehler: "" });
    this._render();
    try { w.treffer = await fotosSuchen(w.begriff.trim().slice(0, 80)); }
    catch (e) { w.fehler = e.message || String(e); }
    w.laeuft = false;
    if (this._bildwahl === w) this._render();
  }

  async _bildSetzen(b) {
    const r = this._rezepte.find((x) => x.uid === this._bildwahl.uid);
    this._bildwahl = null;
    if (!r) { this._render(); return; }
    const text = setzeKopf(r.roh, bildKopf(b));
    try {
      await this._hass.callService("todo", "update_item", { item: r.uid, description: text }, { entity_id: this._cfg.entity });
      await this._laden();
    } catch (e) { this._zeige("❌ Speichern ging nicht: " + (e.message || e), "err"); }
  }

  _htmlNaehr(r) {
    const n = r.naehr;
    if (!n) return `<button class="pille" id="naehr-neu" ${this._busy ? "disabled" : ""}>🔥 Nährwerte berechnen</button>`;
    const balken = (name, wert, max, klasse) => wert == null ? "" : `<div class="makro-zeile"><span>${name}</span>
      <span class="balken ${klasse}"><i style="width:${Math.min(100, Math.round((100 * wert) / max))}%"></i></span><b>${wert} g</b></div>`;
    return `<div class="karte makros-gross naehr-karte">
      <div class="naehr-kopf"><span><b class="serif">${n.kcal ?? "–"}</b> kcal</span><small class="grau">pro ${esc(n.je)} · ${n.geschaetzt ? "geschätzt" : "laut Rezept"}</small></div>
      ${balken("Eiweiß", n.eiweiss, 60, "e")}${balken("Kohlenhydrate", n.kohlenhydrate, 100, "k")}${balken("Fett", n.fett, 60, "f")}${balken("Ballaststoffe", n.ballaststoffe, 30, "e")}
      <button class="textknopf" id="naehr-neu" ${this._busy ? "disabled" : ""}>🔄 Neu berechnen</button></div>`;
  }

  _htmlKauf() {
    const k = this._kauf;
    const n = k.wahl.size;
    return `<div class="dlg-hg"><div class="dlg">
      <div class="dlg-titel">${k.schonDa ? `ℹ️ Steht schon auf „${this._listenName(this._cfg.kochliste, "Kochliste")}“` : `✅ Auf „${this._listenName(this._cfg.kochliste, "Kochliste")}“ gesetzt`}</div>
      <h2>${esc(k.titel)}</h2>
      <div class="dlg-frage">🛒 Was müssen wir dafür kaufen?</div>
      <div class="dlg-knoepfe"><button class="chip" id="k-alle">Alle</button><button class="chip" id="k-keine">Keine</button></div>
      <ul class="kauf">
        ${k.zutaten.map((z, i) => z.gruppe
          ? `<li class="gruppe">${esc(z.gruppe)}</li>`
          : `<li><label><input type="checkbox" data-k="${i}" ${k.wahl.has(i) ? "checked" : ""}> <span>${esc(z.text)}${z.da ? ` <em>· steht schon auf der Einkaufsliste</em>` : ""}</span></label></li>`).join("")}
      </ul>
      <div class="row">
        <button class="btn" id="k-ok" ${n ? "" : "disabled"}>🛒 Auf Einkaufsliste (${n})</button>
        <button class="btn zwei" id="k-nein">Nichts kaufen</button>
      </div>
    </div></div>`;
  }

  // Zutaten aus dem Wochenplan (Mengen für die Personen des Plans) mit dem Preis der benutzten Menge, mitskaliert
  _htmlPlanZutaten(plan, f, port) {
    const preise = plan.posten.map((p) => p.preis == null ? null : Math.round(p.preis * f * 100) / 100);
    const summe = preise.reduce((s, x) => s + (x || 0), 0);
    return `<ul class="zutaten mit-preis">${plan.posten.map((p, i) => {
        const t = skaliere(p.text, f);
        return `<li class="${p.quelle || "ohne"}"><label><input type="checkbox" class="zt" data-text="${esc(t)}"> <span>${p.quelle === "angebot" ? "🏷️ " : ""}${esc(t)}${p.quelle === "angebot" && p.markt_name ? ` <em>${esc(p.markt_name)}</em>` : ""}</span></label>
          <b>${preise[i] == null ? "–" : (ungefaehr(p) ? "≈ " : "") + euro(preise[i])}</b></li>`;
      }).join("")}</ul>
      <div class="plan-summe">Zusammen ca. ${euro(summe)}${port ? ` für ${String(port).replace(".", ",")} Portionen` : ""}</div>
      <div class="legende">Mengen und Preise aus dem Wochenplan · 🏷️ im Angebot · ≈ Richtwert oder geschätzt · sonst Normalpreis ${esc(this._normalQuelle())}</div>`;
  }

  // ---------- „Was kostet das heute?“ ----------
  // Ergebnis nur zeigen, solange es von heute ist und die Zutaten noch dieselben sind
  _heuteFuer(r) {
    const h = this._heute.get(r.uid);
    return h && h.tag === iso(new Date()) && h.zutaten === this._zutatenText(r) ? h : null;
  }

  _zutatenText(r) { return r.zutaten.filter((z) => z.text).map((z) => z.text).join("\n"); }

  async _wasKostet(r) {
    if (this._busy) return;
    const zutaten = this._zutatenText(r);
    const basis = { tag: iso(new Date()), zutaten };
    this._heute.set(r.uid, { ...basis, laeuft: true });
    this._busy = true;
    this._render();
    try {
      const a = await this._dienst("was_kostet", { titel: r.titel.slice(0, 300), zutaten: zutaten.split("\n").map((z) => z.slice(0, 300)) });
      this._heute.set(r.uid, { ...basis, ...a });
    } catch (e) {
      this._heute.set(r.uid, { ...basis, fehler: e.message || String(e) });
    } finally {
      this._busy = false;
      this._render();
    }
  }

  _htmlHeuteZutaten(r, h, f) {
    let i = 0;
    return `<ul class="zutaten mit-preis heute">${r.zutaten.map((z) => {
      if (z.gruppe) return `<li class="gruppe">${esc(z.gruppe)}</li>`;
      const p = h.posten[i++] || { preis: null, quelle: "" };
      const t = skaliere(z.text, f);
      const woher = p.quelle === "angebot" ? `🏷️ ${esc([p.markt_name, p.packung, p.hinweis].filter(Boolean).join(" · "))}`
        : p.quelle === "normal" ? `${p.herkunft && p.herkunft !== "Richtwert" ? esc(p.herkunft) + " · " : ""}Packung ${esc(p.packung)}` : p.quelle === "geschaetzt" ? "geschätzt" : "";
      return `<li class="${p.quelle || "ohne"}"><label><input type="checkbox" class="zt" data-text="${esc(t)}" data-heute="${i - 1}">
        <span>${esc(t)}${woher ? `<em>${woher}</em>` : ""}</span></label>
        <b>${p.preis == null || p.quelle === "gratis" ? "–" : (ungefaehr(p) ? "≈ " : "") + euro(p.preis * f)}</b></li>`;
    }).join("")}</ul>`;
  }

  // Die zwei Beträge; `wahl` = Nummern der angehakten Zutaten (leer = alle)
  _htmlHeuteSummen(h, f, port, wahl = []) {
    const gericht = h.posten.reduce((s, p) => s + (p.preis || 0), 0) * f;
    const kaufen = wahl.length ? h.posten.filter((_, i) => wahl.includes(i)) : h.posten;
    const ohne = h.posten.filter((p) => p.preis == null).length;
    const kaufOhne = kaufen.filter((p) => p.preis == null).length;
    return `<div class="heute-zeile"><span><b>Kosten des Gerichts</b><small>nur die Mengen, die ihr verbraucht${port ? ` · ${euro(gericht / port)} pro Portion` : ""}</small></span>
        <b class="serif">ca. ${euro(gericht)}</b></div>
      <div class="heute-zeile kasse"><span><b>An der Kasse</b><small>ganze Packungen · ${wahl.length ? `nur ${wahl.length === 1 ? "die angehakte Zutat" : `die ${wahl.length} angehakten Zutaten`}` : "wenn ihr nichts davon zu Hause habt"}</small></span>
        <b class="serif">${kaufOhne === kaufen.length ? "–" : `ca. ${euro(kassenSumme(kaufen, f))}`}</b></div>
      ${ohne ? `<div class="legende">${ohne === 1 ? "1 Zutat hat keinen Preis und ist" : `${ohne} Zutaten haben keinen Preis und sind`} nicht mitgerechnet.</div>` : ""}`;
  }

  _htmlHeute(r, f, port) {
    if (!r.zutaten.some((z) => z.text)) return "";
    const h = this._heuteFuer(r);
    const knopf = `<button class="btn zwei klein" id="heute" ${this._busy ? "disabled" : ""}>💶 Was kostet das heute?</button>`;
    if (!h) return knopf;
    if (h.laeuft) return `<div class="karte heute-karte">⏳ Preise von heute werden geholt – meist unter einer Minute. Muss die KI erst nach Angeboten suchen, dauert es ein paar Minuten.</div>`;
    if (h.fehler) return `<div class="status err">❌ ${esc(h.fehler)}</div>${knopf}`;
    const uhr = h.stand ? new Date(h.stand).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" }) : "";
    const normal = h.preise && h.preise.stand ? ` vom ${new Date(h.preise.stand).toLocaleDateString("de-DE")}` : "";
    return `<div class="karte heute-karte">
      <div id="heute-summen">${this._htmlHeuteSummen(h, f, port)}</div>
      <div class="klein grau">👆 Hake oben an, was ihr noch kaufen müsst – dann zählt an der Kasse nur das.</div>
      ${h.hinweis ? `<div class="legende">ℹ️ ${esc(h.hinweis)}</div>` : ""}
      <div class="legende">Stand heute${uhr ? `, ${uhr} Uhr` : ""} · 🏷️ im Angebot · sonst Normalpreis${normal} · ≈ Richtwert oder geschätzt</div>
      <button class="textknopf" id="heute" ${this._busy ? "disabled" : ""}>🔄 Neu berechnen</button></div>`;
  }

  // Rezept auf die Kochliste und danach fragen, was gekauft werden muss
  async _zumKochen(r) {
    const liste = this._cfg.kochliste;
    if (!liste || this._busy) return;
    this._busy = true;
    try {
      const offen = await this._hass.callWS({ type: "todo/item/list", entity_id: liste });
      const schonDa = (offen.items || []).some((i) => i.status === "needs_action" && i.summary.trim().toLowerCase() === r.titel.trim().toLowerCase());
      if (!schonDa) await this._hass.callService("todo", "add_item", { item: r.titel }, { entity_id: liste });
      let vorhanden = [];
      if (this._cfg.einkaufsliste) {
        try {
          const e = await this._hass.callWS({ type: "todo/item/list", entity_id: this._cfg.einkaufsliste });
          vorhanden = (e.items || []).filter((i) => i.status === "needs_action").map((i) => i.summary.toLowerCase());
        } catch (e) { /* nur Hinweis */ }
      }
      const kern = (t) => t.toLowerCase().replace(/\(.*?\)/g, "").split(",")[0]
        .replace(/^[\d\s.,/½¼¾⅓⅔⅛–-]+/, "")
        .replace(/^(g|kg|ml|l|liter|el|tl|msp\.?|prise|pck\.?|päckchen|packung|dose|bund|stück|stk\.?|scheibe\(n\)|zehe\(n\)|becher|glas|tasse|cups?|oz)\b\.?\s*/i, "")
        .replace(/\(n\)|\(s\)|\(e\)/g, "").trim();
      const plan = this._planFuer(r);
      const zeilen = plan ? plan.posten.map((p) => ({ text: skaliere(p.text, this._faktor) })) : r.zutaten;
      const zutaten = zeilen.map((z) => {
        if (z.gruppe) return { gruppe: z.gruppe };
        const k = kern(z.text);
        return { text: z.text, da: k.length > 2 && vorhanden.some((v) => v.includes(k) || (v.length > 2 && k.includes(v))) };
      });
      this._kauf = { titel: r.titel, zutaten, wahl: new Set(), schonDa };
      this._status = "";
    } catch (e) {
      this._zeige(`❌ Konnte nicht auf „${this._listenName(this._cfg.kochliste, "Kochliste")}“ setzen (${e.message || e}).`, "err");
    } finally {
      this._busy = false;
      this._render();
    }
  }

  async _kaufen() {
    const k = this._kauf;
    if (!k) return;
    const zutaten = [...k.wahl].sort((a, b) => a - b).map((i) => k.zutaten[i].text);
    this._kauf = null;
    if (!zutaten.length || !this._cfg.einkaufsliste) { this._zeige(`🍽️ „${k.titel}“ steht auf „${this._listenName(this._cfg.kochliste, "Kochliste")}“.`, "ok"); return; }
    try {
      for (const z of zutaten) await this._hass.callService("todo", "add_item", { item: z }, { entity_id: this._cfg.einkaufsliste });
      this._zeige(`🍽️ „${k.titel}“ steht auf „${this._listenName(this._cfg.kochliste, "Kochliste")}“ · 🛒 ${zutaten.length} ${zutaten.length === 1 ? "Sache" : "Sachen"} auf der Einkaufsliste.`, "ok");
    } catch (e) {
      this._zeige("❌ Einkaufsliste: " + (e.message || e), "err");
    }
  }

  // Wischen nach links auf einem Listeneintrag
  _wischBinden(el) {
    let x0 = 0, y0 = 0, dx = 0, aktiv = false, richtung = "";
    const zurueck = () => { el.style.transition = "transform .2s ease"; el.style.transform = ""; el.parentElement.classList.remove("bereit"); };
    el.addEventListener("touchstart", (e) => {
      const t = e.touches[0]; x0 = t.clientX; y0 = t.clientY; dx = 0; aktiv = true; richtung = ""; el.style.transition = "none";
    }, { passive: true });
    el.addEventListener("touchmove", (e) => {
      if (!aktiv) return;
      const t = e.touches[0]; const ddx = t.clientX - x0, ddy = t.clientY - y0;
      if (!richtung && (Math.abs(ddx) > 8 || Math.abs(ddy) > 8)) richtung = Math.abs(ddx) > Math.abs(ddy) ? "x" : "y";
      if (richtung !== "x") return;
      e.preventDefault();
      dx = Math.min(0, ddx);
      el.style.transform = `translateX(${dx}px)`;
      el.parentElement.classList.toggle("bereit", dx < -90);
    }, { passive: false });
    el.addEventListener("touchend", () => {
      if (!aktiv) return; aktiv = false;
      if (richtung === "x") {
        el._wischte = true; setTimeout(() => { el._wischte = false; }, 400);
        if (dx < -90) {
          el.style.transition = "transform .18s ease"; el.style.transform = "translateX(-100%)";
          const r = this._rezepte.find((x) => x.uid === el.dataset.wisch);
          setTimeout(() => { if (r) this._zumKochen(r); else zurueck(); }, 180);
          return;
        }
      }
      zurueck();
    });
    el.addEventListener("touchcancel", () => { aktiv = false; zurueck(); });
  }

  _htmlDetail(r) {
    if (this._bearbeiten) {
      return `<div class="kopf"><button class="zurueck" id="abbrechen">‹ Abbrechen</button></div>
        <div class="detail">
          <label class="lbl">Titel</label><input id="ed-titel" class="suche" value="${esc(r.titel)}">
          <label class="lbl">👥 Für wie viele Personen?</label>
          <div class="portionen ed-port">
            <button id="ed-weniger" type="button">−</button>
            <input id="ed-personen" type="number" inputmode="numeric" min="0" max="99" step="1" value="${r.portionen || ""}" placeholder="?">
            <button id="ed-mehr" type="button">+</button>
            <span class="klein grau">${r.portionen ? "" : "noch nicht angegeben"}</span>
          </div>
          <label class="lbl">Rezept (Kategorie/Portionen/Zeit oben, dann ## Zutaten mit „- “, ## Zubereitung mit „1. “)</label>
          <textarea id="ed-text">${esc(r.roh)}</textarea>
          <div class="row"><button class="btn" id="speichern">💾 Speichern</button></div>
        </div>`;
    }
    if (r.unbearbeitet) {
      return `<div class="kopf"><button class="zurueck" id="zurueck">${this._ang ? "‹ Zum Wochenplan" : "‹ Alle Rezepte"}</button></div>
        <div class="detail ${this._busy ? "busy" : ""}">
          <h1>${esc(r.titel)}</h1>
          <div class="hinweis">Noch nicht erfasst. Die KI kann es jetzt lesen.</div>
          ${r.fotos.length ? `<div class="fotos">${r.fotos.map((x) => this._bilder[x]
            ? `<a href="${esc(this._bilder[x])}" target="_blank"><img src="${esc(this._bilder[x])}"></a>` : `<div class="ph">📷</div>`).join("")}</div>` : ""}
          ${this._status ? `<div class="status ${this._statusArt}">${esc(this._status)}</div>` : ""}
          <div class="row unten">
            <button class="btn" id="gemini-jetzt">✨ Jetzt mit der KI erfassen</button>
            <button class="btn zwei klein rot" id="loeschen">🗑️ Löschen</button>
          </div>
        </div>`;
    }
    const f = this._faktor;
    const plan = this._planFuer(r);
    const basis = plan ? plan.personen : r.portionen;
    const port = basis ? Math.round(basis * f * 10) / 10 : 0;
    const heute = plan ? null : this._heuteFuer(r);
    return `
      <div class="kopf"><button class="zurueck" id="zurueck">${this._ang ? "‹ Zum Wochenplan" : "‹ Alle Rezepte"}</button>${this._htmlWach()}</div>
      <div class="detail">
        ${r.bild ? this._htmlFoto(r) : ""}
        <h1>${esc(r.titel)}</h1>
        <div class="meta">
          <span>${KATEGORIE_ICON[r.kategorie] || "🍽️"} ${esc(r.kategorie)}</span>
          ${r.meta.zeit ? `<span>⏱ ${esc(r.meta.zeit)}</span>` : ""}
          ${r.portionen ? `<span>👥 ${r.portionen} ${r.portionen === 1 ? "Portion" : "Portionen"}</span>` : ""}
          ${zahlZutaten(r) ? `<span>🧺 ${zahlZutaten(r)}</span>` : ""}
          ${r.meta.quelle ? `<span>📖 ${esc(r.meta.quelle)}</span>` : ""}
          ${/^https?:\/\//i.test(r.meta.link || "") ? `<span><a href="${esc(r.meta.link)}" target="_blank" rel="noopener noreferrer">🔗 Original-Seite</a></span>` : ""}
        </div>
        ${r.fotos.length ? `<div class="fotos">${r.fotos.map((x) => this._bilder[x]
          ? `<a href="${esc(this._bilder[x])}" target="_blank"><img src="${esc(this._bilder[x])}"></a>` : `<div class="ph">📷</div>`).join("")}</div>` : ""}
        ${r.hinweis.map((h) => `<div class="hinweis">${esc(h)}</div>`).join("")}
        ${this._htmlNaehr(r)}

        <div class="abschnitt">
          <h2>Zutaten</h2>
          <div class="portionen">
            <button id="weniger">−</button>
            <span>${port ? `${String(port).replace(".", ",")} Portionen` : (f === 1 ? "Originalmenge" : `× ${String(f).replace(".", ",")}`)}</span>
            <button id="mehr">+</button>
          </div>
        </div>
        ${plan ? this._htmlPlanZutaten(plan, f, port) : heute && heute.posten ? this._htmlHeuteZutaten(r, heute, f) : `<ul class="zutaten">
          ${r.zutaten.map((z) => z.gruppe
            ? `<li class="gruppe">${esc(z.gruppe)}</li>`
            : `<li><label><input type="checkbox" class="zt" data-text="${esc(skaliere(z.text, f))}"> <span>${esc(skaliere(z.text, f))}</span></label></li>`).join("")}
        </ul>`}
        ${this._plan && this._plan.uid === r.uid ? `<button class="textknopf" id="plan-umschalten">${plan
          ? `📖 Zutaten wie im Rezept${r.portionen ? ` (${r.portionen} Portionen)` : ""}`
          : "💶 Zutaten mit Preisen aus dem Wochenplan"}</button>` : ""}
        ${plan ? "" : this._htmlHeute(r, f, port)}
        ${this._cfg.kochliste ? `<button class="btn klein" id="kochen">🍽️ Wollen wir kochen</button>` : ""}
        ${this._cfg.einkaufsliste ? `<button class="btn zwei klein" id="einkauf">🛒 ${"Auf Einkaufsliste (angehakte oder alle)"}</button>` : ""}

        <h2>Zubereitung</h2>
        <ol class="schritte">${schritteMitMengen(r.schritte, plan ? plan.posten.map((p) => p.text) : r.zutaten.filter((z) => z.text).map((z) => z.text), f,
          plan && r.portionen ? (plan.personen / r.portionen) * f : plan ? 1 : f).map((s) => `<li>${esc(s)}</li>`).join("")}</ol>
        ${r.tipp.length ? `<h2>Tipp</h2><div class="tippbox">${r.tipp.map(esc).join("<br>")}</div>` : ""}

        ${this._status ? `<div class="status ${this._statusArt}">${esc(this._status)}</div>` : ""}
        <div class="row unten">
          <button class="btn zwei klein" id="bearbeiten">✏️ Bearbeiten</button>
          <button class="btn zwei klein" id="bild-wahl">🖼️ ${r.bild ? "Anderes Foto" : "Foto suchen"}</button>
          <button class="btn zwei klein rot" id="loeschen">🗑️ Löschen</button>
        </div>
        <div class="klein grau">Erfasst: ${esc(r.meta.erfasst || "–")}</div>
      </div>`;
  }

  _binden(offen) {
    const $ = (id) => this.shadowRoot.getElementById(id);
    if (!this._beruehrtGebunden) {
      this._beruehrtGebunden = true;
      this.shadowRoot.addEventListener("pointerdown", () => { this._wachZuletzt = Date.now(); if (!this._wach) this._wachPruefen(); }, { passive: true });
    }
    const neueFotos = (ev) => {
      const dateien = [...(ev.target.files || [])];
      ev.target.value = "";
      for (const d of dateien) { d._vorschau = URL.createObjectURL(d); this._seiten.push(d); }
      this._status = "";
      this._render();
    };
    $("kamera")?.addEventListener("change", neueFotos);
    $("galerie")?.addEventListener("change", neueFotos);
    $("los")?.addEventListener("click", () => this._erkennen());
    $("nurspeichern")?.addEventListener("click", () => this._nurSpeichern());
    $("verwerfen")?.addEventListener("click", () => { this._seiten = []; this._status = ""; this._render(); });
    this.shadowRoot.querySelectorAll("[data-weg]").forEach((b) => b.addEventListener("click", () => {
      this._seiten.splice(+b.dataset.weg, 1); this._render();
    }));
    $("suche")?.addEventListener("input", (e) => { this._suche = e.target.value; this._render(); });
    $("link")?.addEventListener("input", (e) => {
      this._link = e.target.value;
      const b = $("linklos"); if (b) b.disabled = !this._link.trim();
    });
    $("link")?.addEventListener("keydown", (e) => { if (e.key === "Enter") this._ausLink(); });
    $("linklos")?.addEventListener("click", () => this._ausLink());
    this.shadowRoot.querySelectorAll("[data-kat]").forEach((b) => b.addEventListener("click", () => {
      this._kat = b.dataset.kat; this._render();
    }));
    this.shadowRoot.querySelectorAll("[data-uid]").forEach((b) => b.addEventListener("click", () => { if (!b._wischte) this._oeffne(b.dataset.uid); }));
    if (this._cfg.kochliste) this.shadowRoot.querySelectorAll("[data-wisch]").forEach((b) => this._wischBinden(b));
    if (this._kauf) {
      const k = this._kauf;
      this.shadowRoot.querySelectorAll("input[data-k]").forEach((c) => c.addEventListener("change", () => {
        const i = +c.dataset.k; c.checked ? k.wahl.add(i) : k.wahl.delete(i);
        const b = $("k-ok"); if (b) { b.disabled = !k.wahl.size; b.textContent = `🛒 Auf Einkaufsliste (${k.wahl.size})`; }
      }));
      $("k-alle")?.addEventListener("click", () => { k.zutaten.forEach((z, i) => { if (!z.gruppe) k.wahl.add(i); }); this._render(); });
      $("k-keine")?.addEventListener("click", () => { k.wahl.clear(); this._render(); });
      $("k-ok")?.addEventListener("click", () => this._kaufen());
      $("k-nein")?.addEventListener("click", () => { this._kauf = null; this._zeige(`🍽️ „${k.titel}“ steht auf „${this._listenName(this._cfg.kochliste, "Kochliste")}“.`, "ok"); });
    }
    // Fotos, die nicht laden (offline), ausblenden – dann bleibt der Teller mit Symbol
    this.shadowRoot.querySelectorAll("img.foto").forEach((b) => b.addEventListener("error", () => b.remove()));
    $("erg-los")?.addEventListener("click", () => this._ergaenzen());
    $("erg-stopp")?.addEventListener("click", () => { if (this._erg) this._erg.stopp = true; this._render(); });
    if (this._bildwahl) {
      const w = this._bildwahl;
      $("bw-text")?.addEventListener("input", (e) => { w.begriff = e.target.value; });
      $("bw-text")?.addEventListener("keydown", (e) => { if (e.key === "Enter") this._bildSuchen(); });
      $("bw-los")?.addEventListener("click", () => this._bildSuchen());
      $("bw-keins")?.addEventListener("click", () => this._bildSetzen(null));
      $("bw-zu")?.addEventListener("click", () => { this._bildwahl = null; this._render(); });
      this.shadowRoot.querySelectorAll("[data-bw]").forEach((b) => b.addEventListener("click", () => this._bildSetzen(w.treffer[+b.dataset.bw])));
    }
    $("zurueck")?.addEventListener("click", () => { this._offen = null; this._status = ""; this._render(); });
    $("rezepte-auf")?.addEventListener("click", () => { this._start = false; this._status = ""; this._render(); this._nachOben(); });
    $("start-zu")?.addEventListener("click", () => { this._start = true; this._status = ""; this._render(); this._nachOben(); });
    $("angebote-auf")?.addEventListener("click", () => this._angeboteAuf());
    if (this._ang && !offen) this._planerBinden();
    if (offen) {
      const schritt = (richtung) => {
        const plan = this._planFuer(offen);
        const basis = plan ? plan.personen : offen.portionen;
        if (basis) {
          const p = Math.max(1, Math.round(basis * this._faktor) + richtung);
          this._faktor = p / basis;
        } else {
          const stufen = [0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4];
          const i = stufen.findIndex((x) => Math.abs(x - this._faktor) < 0.01);
          this._faktor = stufen[Math.min(stufen.length - 1, Math.max(0, (i < 0 ? 3 : i) + richtung))];
        }
        this._render();
      };
      $("weniger")?.addEventListener("click", () => schritt(-1));
      $("mehr")?.addEventListener("click", () => schritt(1));
      $("einkauf")?.addEventListener("click", () => this._einkaufsliste(offen));
      $("kochen")?.addEventListener("click", () => this._zumKochen(offen));
      $("plan-umschalten")?.addEventListener("click", () => { this._mitPreisen = !this._mitPreisen; this._faktor = 1; this._render(); });
      $("heute")?.addEventListener("click", () => this._wasKostet(offen));
      const boxen = [...this.shadowRoot.querySelectorAll("input[data-heute]")];
      boxen.forEach((c) => c.addEventListener("change", () => {
        const h = this._heuteFuer(offen), ziel = $("heute-summen");
        if (!h || !h.posten || !ziel) return;
        const port = offen.portionen ? Math.round(offen.portionen * this._faktor * 10) / 10 : 0;
        ziel.innerHTML = this._htmlHeuteSummen(h, this._faktor, port, boxen.filter((x) => x.checked).map((x) => +x.dataset.heute));
      }));
      $("naehr-neu")?.addEventListener("click", () => this._naehrNeu(offen));
      $("bild-wahl")?.addEventListener("click", () => { this._bildwahl = { uid: offen.uid, begriff: offen.titel.split(/\s+[-–/]\s+|\s+(?:mit|aus|vom|in)\s+/)[0], treffer: null }; this._bildSuchen(); });
      $("loeschen")?.addEventListener("click", () => this._loeschen(offen));
      $("gemini-jetzt")?.addEventListener("click", () => this._spaeterMitGemini(offen));
      $("bearbeiten")?.addEventListener("click", () => { this._bearbeiten = true; this._render(); });
      $("abbrechen")?.addEventListener("click", () => { this._bearbeiten = false; this._render(); });
      const pf = $("ed-personen");
      const stelle = (d) => { if (pf) pf.value = Math.max(1, Math.min(99, (parseInt(pf.value, 10) || 0) + d)); };
      $("ed-weniger")?.addEventListener("click", () => stelle(-1));
      $("ed-mehr")?.addEventListener("click", () => stelle(1));
      $("speichern")?.addEventListener("click", () => this._speichern(offen));
    }
  }
}

const CSS = `
  :host { --a: var(--primary-color, #e65100); }
  ha-card { padding: 16px; }
  h1 { font-size: 22px; margin: 0; } h2 { font-size: 17px; margin: 18px 0 8px; }
  .kopf { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; }
  .anz { background: var(--secondary-background-color); border-radius: 12px; padding: 2px 10px; font-size: 13px; color: var(--secondary-text-color); }
  .row { display: flex; gap: 10px; flex-wrap: wrap; margin: 8px 0; }
  .row.link { flex-wrap: nowrap; align-items: center; }
  .row.link .suche { flex: 1; min-width: 0; }
  .row.link .btn { flex: 0 0 auto; padding-left: 16px; padding-right: 16px; }
  .row.link .btn[disabled] { opacity: .45; }
  .meta a { color: inherit; }
  .btn { flex: 1 1 150px; display: flex; align-items: center; justify-content: center; gap: 8px; border: 0;
    padding: 14px 12px; border-radius: 14px; font-size: 16px; font-weight: 600; cursor: pointer; font-family: inherit;
    background: var(--a); color: var(--text-primary-color, #fff); -webkit-tap-highlight-color: transparent; }
  .btn.zwei { background: var(--secondary-background-color); color: var(--primary-text-color); }
  .btn.klein { flex: 0 1 auto; padding: 10px 14px; font-size: 14px; }
  .btn.rot { color: var(--error-color, #c62828); }
  .btn:active { transform: scale(.97); }
  input[type=file] { display: none; }
  .busy .btn, .busy label.btn { opacity: .5; pointer-events: none; }
  .upload { border: 1px dashed var(--divider-color); border-radius: 16px; padding: 10px 12px; margin-bottom: 14px; }
  .tipp, .klein.grau { font-size: 13px; color: var(--secondary-text-color); }
  .status { font-size: 14px; margin-top: 8px; color: var(--secondary-text-color); }
  .status.ok { color: var(--success-color, #2e7d32); } .status.err { color: var(--error-color, #c62828); }
  .seiten { display: flex; gap: 8px; overflow-x: auto; padding: 4px 0; }
  .seite { position: relative; flex: 0 0 auto; }
  .seite img { height: 90px; border-radius: 8px; display: block; }
  .seite span { position: absolute; left: 4px; bottom: 4px; background: rgba(0,0,0,.6); color: #fff; border-radius: 8px; padding: 0 6px; font-size: 12px; }
  .seite .x { position: absolute; right: 2px; top: 2px; border: 0; border-radius: 50%; width: 24px; height: 24px; background: rgba(0,0,0,.6); color: #fff; cursor: pointer; }
  .suche, textarea { width: 100%; box-sizing: border-box; padding: 12px 14px; border-radius: 12px; font-size: 16px; font-family: inherit;
    border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-text-color); }
  textarea { min-height: 380px; font-size: 14px; line-height: 1.4; }
  .lbl { display: block; font-size: 13px; color: var(--secondary-text-color); margin: 10px 0 4px; }
  .chips { display: flex; gap: 6px; overflow-x: auto; padding: 10px 0; }
  .chip { flex: 0 0 auto; border: 1px solid var(--divider-color); background: none; color: var(--primary-text-color);
    border-radius: 18px; padding: 6px 12px; font-size: 14px; cursor: pointer; font-family: inherit; }
  .chip.an { background: var(--a); border-color: var(--a); color: var(--text-primary-color, #fff); }
  .liste { display: flex; flex-direction: column; }
  .eintrag { display: flex; align-items: center; gap: 12px; text-align: left; border: 0; border-bottom: 1px solid var(--divider-color);
    background: none; color: var(--primary-text-color); padding: 12px 4px; cursor: pointer; font-family: inherit; font-size: 16px; }
  .eintrag .ico { font-size: 26px; } .eintrag .txt { flex: 1; display: flex; flex-direction: column; gap: 2px; }
  .eintrag small { color: var(--secondary-text-color); font-size: 13px; } .pfeil { color: var(--secondary-text-color); font-size: 22px; }
  .leer { padding: 20px; text-align: center; color: var(--secondary-text-color); }
  .wisch { position: relative; overflow: hidden; border-bottom: 1px solid var(--divider-color); }
  .wisch .eintrag { position: relative; width: 100%; border-bottom: 0; background: var(--card-background-color, var(--ha-card-background)); touch-action: pan-y; }
  .wisch-hg { position: absolute; inset: 0; display: flex; align-items: center; justify-content: flex-end; padding-right: 20px;
    background: var(--secondary-background-color); color: var(--secondary-text-color); font-weight: 600; transition: background .15s, color .15s; }
  .wisch.bereit .wisch-hg { background: var(--success-color, #43a047); color: #fff; }
  .wischtipp { margin: 6px 2px 2px; }
  .ed-port { justify-content: flex-start; gap: 10px; margin: 4px 0 12px; }
  .ed-port input { width: 64px; text-align: center; font-size: 18px; padding: 8px; border-radius: 10px; border: 1px solid var(--divider-color);
    background: var(--card-background-color); color: var(--primary-text-color); font-family: inherit; }
  .wach { margin-left: auto; border: 0; border-radius: 999px; padding: 6px 12px; font: inherit; font-size: 13px; cursor: pointer; }
  .wach.an { background: color-mix(in srgb, var(--warning-color, #ffa000) 25%, transparent); color: var(--primary-text-color); }
  .wach.aus { background: var(--secondary-background-color); color: var(--secondary-text-color); }
  .dlg-hg { position: fixed; inset: 0; z-index: 10; background: rgba(0,0,0,.5); display: flex; align-items: flex-end; justify-content: center; }
  .dlg { background: var(--card-background-color, #fff); color: var(--primary-text-color); width: 100%; max-width: 560px; max-height: 85vh; overflow-y: auto;
    border-radius: 20px 20px 0 0; padding: 18px 18px calc(18px + env(safe-area-inset-bottom)); box-sizing: border-box; animation: hoch .2s ease-out; }
  @keyframes hoch { from { transform: translateY(40px); opacity: 0; } to { transform: none; opacity: 1; } }
  .dlg h2 { margin: 4px 0 10px; }
  .dlg-titel { color: var(--secondary-text-color); font-size: 14px; }
  .dlg-frage { font-weight: 600; font-size: 17px; margin: 6px 0; }
  .dlg-knoepfe { display: flex; gap: 8px; margin: 6px 0; }
  ul.kauf { list-style: none; padding: 0; margin: 6px 0 10px; }
  ul.kauf li { padding: 8px 0; border-bottom: 1px solid var(--divider-color); }
  ul.kauf li.gruppe { font-weight: 600; border-bottom: 0; padding-top: 12px; }
  ul.kauf label { display: flex; gap: 10px; align-items: center; }
  ul.kauf input { width: 22px; height: 22px; accent-color: var(--a); flex: none; }
  ul.kauf em { color: var(--secondary-text-color); font-size: 13px; }
  .dlg .btn[disabled] { opacity: .45; }
  .zurueck { border: 0; background: none; color: var(--a); font-size: 16px; cursor: pointer; padding: 4px 0; font-family: inherit; }
  .meta { display: flex; flex-wrap: wrap; gap: 6px 14px; color: var(--secondary-text-color); font-size: 14px; margin: 8px 0; }
  .fotos { display: flex; gap: 8px; overflow-x: auto; margin: 10px 0; }
  .fotos img { height: 130px; border-radius: 10px; display: block; }
  .fotos .ph { height: 130px; width: 100px; border-radius: 10px; background: var(--secondary-background-color); display: flex; align-items: center; justify-content: center; }
  .hinweis { background: rgba(255,152,0,.15); border-radius: 10px; padding: 8px 12px; font-size: 14px; margin: 8px 0; }
  .abschnitt { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
  .portionen { display: flex; align-items: center; gap: 10px; margin-top: 10px; font-size: 14px; }
  .portionen button { width: 34px; height: 34px; border-radius: 50%; border: 0; font-size: 20px; cursor: pointer;
    background: var(--secondary-background-color); color: var(--primary-text-color); }
  ul.zutaten { list-style: none; padding: 0; margin: 0 0 10px; }
  ul.zutaten li { padding: 6px 0; border-bottom: 1px solid var(--divider-color); font-size: 16px; }
  ul.zutaten li.gruppe { font-weight: 700; border: 0; padding-top: 12px; color: var(--a); }
  ul.zutaten label { display: flex; gap: 10px; align-items: center; cursor: pointer; }
  ul.zutaten input { width: 20px; height: 20px; accent-color: var(--a); }
  ul.zutaten input:checked + span { text-decoration: line-through; color: var(--secondary-text-color); }
  ol.schritte { padding-left: 22px; margin: 0; } ol.schritte li { padding: 6px 0 8px; line-height: 1.5; font-size: 16px; }
  .tippbox { background: var(--secondary-background-color); border-radius: 10px; padding: 10px 12px; line-height: 1.5; }
  .unten { margin-top: 20px; }
  .warten { background: rgba(255,152,0,.10); border-radius: 14px; padding: 10px 12px; margin-bottom: 14px; }
  .warten .eintrag:last-child { border-bottom: 0; }
  .detail.busy .btn { opacity: .5; pointer-events: none; }
  .btn[disabled] { opacity: .45; }
  .chip[disabled] { opacity: .35; cursor: default; }
  .row.rechts { justify-content: flex-end; margin-top: 0; }
  .hinweis.preise { background: color-mix(in srgb, var(--a) 12%, transparent); }
  .hinweis.preise small { display: block; margin-top: 4px; color: var(--secondary-text-color); }
  .fortschritt { height: 6px; border-radius: 3px; margin-top: 8px; background: color-mix(in srgb, var(--a) 18%, transparent); overflow: hidden; }
  .fortschritt span { display: block; height: 100%; background: var(--a); transition: width .5s; }
  .legende { font-size: 12px; color: var(--secondary-text-color); margin: 2px 0 6px; }
  ul.zutaten.mit-preis li { display: flex; align-items: center; gap: 10px; }
  ul.zutaten.mit-preis label { flex: 1; min-width: 0; }
  ul.zutaten.mit-preis em { color: var(--secondary-text-color); font-style: normal; font-size: 13px; }
  ul.zutaten.mit-preis b { white-space: nowrap; font-variant-numeric: tabular-nums; }
  ul.zutaten.mit-preis li.angebot b { color: var(--a); }
  ul.zutaten.mit-preis li.geschaetzt b, ul.zutaten.mit-preis li.ohne b { color: var(--secondary-text-color); font-weight: 500; }
  ul.zutaten.heute em { display: block; font-size: 12px; }
  .btn[disabled] { opacity: .45; }
  #heute.btn { margin: 4px 0 10px; }
  .heute-karte { padding: 14px 16px; margin: 6px 0 14px; }
  .heute-zeile { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 4px 0 10px; }
  .heute-zeile small { display: block; font-size: 13px; color: var(--secondary-text-color); }
  .heute-zeile > b { font-size: 20px; white-space: nowrap; }
  .heute-zeile.kasse { border-top: 1px solid var(--divider-color); padding-top: 10px; }
  .heute-zeile.kasse > b { font-size: 26px; color: var(--a); }
  .heute-karte .legende { margin: 6px 0 0; } .heute-karte .textknopf { padding: 8px 0 0; }
  .plan-summe { text-align: right; font-weight: 700; margin: 4px 0 2px; }
  .textknopf { display: block; background: none; border: 0; padding: 2px 0 12px; color: var(--a); cursor: pointer; font: inherit; font-size: 14px; }

  /* ---------- Eigenes Erscheinungsbild (seit 2.3): warmes Paprika-Orange, Tinte, Serifen-Überschriften ---------- */
  :host {
    --rz-akzent: #ff7a3d; --rz-akzent-text: #2b1407; --rz-tinte: #24213a; --rz-tinte-text: #f6f1ea;
    --rz-flaeche: color-mix(in srgb, var(--primary-text-color, #222) 4%, var(--card-background-color, #fff));
    --rz-karte: var(--card-background-color, #fff);
    --rz-linie: color-mix(in srgb, var(--primary-text-color, #222) 10%, transparent);
    --rz-weich: color-mix(in srgb, var(--rz-akzent) 16%, transparent);
    --rz-serif: "Iowan Old Style", "Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif;
    --a: var(--rz-akzent);
  }
  ha-card { display: block; background: var(--rz-flaeche); color: var(--primary-text-color); overflow: hidden; container-type: inline-size; }
  h1, h2, .serif { font-family: var(--rz-serif); letter-spacing: -.01em; }
  h1 i, h2 i, .serif i { font-style: italic; color: var(--rz-akzent); }
  .btn { color: var(--rz-akzent-text); border-radius: 16px; }
  .chip.an { color: var(--rz-akzent-text); }
  .grau { color: var(--secondary-text-color); } .mitte { text-align: center; justify-content: center; }
  .start { display: grid; grid-template-columns: 1fr; gap: 14px; }
  @container (min-width: 620px) { .start { grid-template-columns: 1fr 1fr; } }
  .start-kachel { display: flex; flex-direction: column; align-items: flex-start; gap: 8px; min-height: 300px; padding: 22px; border: 1px solid transparent;
    border-radius: 24px; background: var(--rz-tinte); color: var(--rz-tinte-text); cursor: pointer; text-align: left; font: inherit;
    box-shadow: 0 8px 22px -12px rgba(36,33,58,.6); }
  .start-kachel.hell { background: var(--rz-karte); color: var(--primary-text-color); border-color: var(--rz-linie); }
  .start-kachel:active { transform: scale(.98); }
  .start-kachel { overflow: hidden; }
  .start-foto { position: relative; display: flex; align-items: center; justify-content: center; align-self: stretch; height: 190px; margin: -22px -22px 8px; background: var(--rz-weich); font-size: 56px; }
  img.foto { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
  .nachweis, .grossbild figcaption { font-size: 11px; line-height: 1.4; color: var(--secondary-text-color); margin: 8px 2px 0; }
  .nachweis a, .grossbild figcaption a { color: inherit; }
  .grossbild { margin: 0; } .detail .grossbild { margin: 8px 0 12px; } .detail .grossbild .teller { height: clamp(190px, 34cqi, 340px); }
  .teller .tagmarke { z-index: 1; }
  .gross-eintrag { padding: 10px 6px; gap: 14px; } .gross-eintrag .txt { min-width: 0; gap: 4px; } .gross-eintrag .txt > b { font-size: 17px; line-height: 1.25; }
  .naehr-zeile { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 6px; font-size: 12px; }
  .naehr-zeile b, .naehr-zeile i { font-style: normal; font-weight: 600; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--rz-linie); white-space: nowrap; }
  .naehr-zeile b { background: var(--rz-weich); border-color: transparent; }
  .naehr-zeile small { font-size: 11px; }
  .naehr-karte { margin: 12px 0; max-width: 560px; } .naehr-kopf { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
  .naehr-kopf b { font-size: 28px; } .naehr-karte .textknopf { padding: 4px 0 0; }
  .bw-raster { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin: 10px 0; }
  .bw-raster button { position: relative; aspect-ratio: 4/3; border: 0; border-radius: 12px; overflow: hidden; padding: 0; cursor: pointer; background: var(--secondary-background-color); }
  .start-kachel b { font-size: 25px; line-height: 1.15; }
  .start-kachel > span:not([class]) { font-size: 14px; line-height: 1.4; opacity: .8; }
  .start-kachel em { font-style: normal; font-size: 13px; font-weight: 600; border-radius: 999px; padding: 4px 10px; background: rgba(255,152,0,.18); }
  .start-kachel .hero-knopf { margin-top: auto; }
  .hero-knopf { flex: none; background: var(--rz-akzent); color: var(--rz-akzent-text); border-radius: 999px; padding: 10px 16px; font-weight: 700; font-size: 14px; }

  /* Bausteine */
  .rund { flex: none; width: 40px; height: 40px; border-radius: 50%; border: 1px solid var(--rz-linie); background: var(--rz-karte);
    color: var(--primary-text-color); font-size: 18px; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; font-family: inherit; padding: 0; }
  .rund.klein { width: 32px; height: 32px; font-size: 16px; }
  .rund.an { color: #e0435f; } .rund.akzent { background: var(--rz-akzent); border-color: var(--rz-akzent); color: var(--rz-akzent-text); font-size: 22px; }
  .rund[disabled], .pille[disabled], .gross[disabled] { opacity: .4; cursor: default; }
  .pille { display: inline-flex; align-items: center; justify-content: center; gap: 6px; border: 1px solid var(--rz-linie); background: var(--rz-karte);
    color: var(--primary-text-color); border-radius: 999px; padding: 9px 16px; font: inherit; font-size: 14px; font-weight: 600; cursor: pointer; white-space: nowrap; }
  .pille.klein { padding: 6px 12px; font-size: 13px; }
  .pille.akzent { background: var(--rz-akzent); border-color: var(--rz-akzent); color: var(--rz-akzent-text); }
  .pille.dunkel { background: var(--rz-tinte); border-color: var(--rz-tinte); color: var(--rz-tinte-text); }
  .pille.breit { width: 100%; margin-top: 12px; padding: 12px; }
  .gross { display: flex; align-items: center; justify-content: center; gap: 8px; width: 100%; border: 0; border-radius: 16px; padding: 16px; cursor: pointer;
    background: var(--rz-akzent); color: var(--rz-akzent-text); font: inherit; font-size: 16px; font-weight: 700; box-shadow: 0 10px 24px -14px var(--rz-akzent); }
  .pille:active, .gross:active, .rund:active, .mahl:active, .markt:active { transform: scale(.97); }
  .karte { background: var(--rz-karte); border-radius: 18px; border: 1px solid var(--rz-linie); }
  .ico-quadrat { flex: none; width: 30px; height: 30px; border-radius: 9px; display: inline-flex; align-items: center; justify-content: center;
    background: var(--rz-weich); font-size: 16px; }
  .lbl-gross { font-size: 11px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; color: var(--secondary-text-color); margin: 18px 2px 8px; }
  .textknopf.mitte { margin: 10px auto 0; padding: 6px; }
  .laden, .leer { padding: 26px 10px; text-align: center; color: var(--secondary-text-color); }
  .stepper { display: inline-flex; align-items: center; gap: 10px; }
  .stepper button { width: 32px; height: 32px; border-radius: 10px; border: 1px solid var(--rz-linie); background: var(--rz-flaeche);
    color: var(--primary-text-color); font-size: 18px; cursor: pointer; padding: 0; }
  .stepper button[disabled] { opacity: .35; cursor: default; }
  .stepper b { min-width: 20px; text-align: center; font-family: var(--rz-serif); font-size: 19px; }
  .schalter { flex: none; position: relative; width: 46px; height: 28px; border-radius: 14px; border: 0; cursor: pointer; padding: 0;
    background: color-mix(in srgb, var(--primary-text-color) 22%, transparent); transition: background .15s; }
  .schalter::after { content: ""; position: absolute; top: 3px; left: 3px; width: 22px; height: 22px; border-radius: 50%; background: #fff;
    box-shadow: 0 1px 3px rgba(0,0,0,.3); transition: transform .15s; }
  .schalter.an { background: var(--rz-akzent); } .schalter.an::after { transform: translateX(18px); }
  .schalter-zeile { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin: 4px 4px 14px; font-size: 15px; }
  .segmente { flex: 1; display: flex; gap: 5px; }
  .segmente i { flex: 1; height: 4px; border-radius: 2px; background: var(--rz-linie); }
  .segmente i.fertig { background: var(--primary-text-color); } .segmente i.jetzt { background: var(--rz-akzent); }
  .schildchen { display: flex; flex-wrap: wrap; gap: 4px; }
  .schild { font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--rz-linie); background: var(--rz-karte); white-space: nowrap; }
  .schild.angebot { background: var(--rz-weich); border-color: transparent; } .schild.eigen { background: color-mix(in srgb, #2bb39a 18%, transparent); border-color: transparent; }

  /* Teller statt Foto */
  .teller { flex: none; position: relative; display: flex; align-items: center; justify-content: center; border-radius: 16px; overflow: hidden;
    background: radial-gradient(circle at 30% 25%, var(--t1, #eee), var(--t2, #ccc)); }
  .teller-rund { display: flex; align-items: center; justify-content: center; border-radius: 50%; background: rgba(255,255,255,.78);
    box-shadow: 0 4px 10px rgba(0,0,0,.12), inset 0 0 0 5px rgba(255,255,255,.6); }
  .teller.t-klein { width: 84px; height: 84px; } .teller.t-klein .teller-rund { width: 60px; height: 60px; font-size: 30px; }
  .teller.t-mini { width: 46px; height: 46px; border-radius: 11px; } .teller.t-mini .teller-rund { width: 34px; height: 34px; font-size: 17px; box-shadow: none; }
  .teller.t-gross { width: 100%; height: 210px; border-radius: 22px; } .teller.t-gross .teller-rund { width: 140px; height: 140px; font-size: 72px; }
  .tagmarke { display: none; position: absolute; left: 5px; top: 5px; background: rgba(36,33,58,.82); color: #fff; font-size: 10px; font-weight: 700;
    border-radius: 6px; padding: 1px 5px; }

  /* Planer: Band oben */
  ha-card:has(.planer) { padding: 0; }
  .band { background: var(--rz-tinte); color: var(--rz-tinte-text); padding: 14px 16px 16px; border-radius: 0 0 24px 24px; }
  .band-oben { display: flex; align-items: center; gap: 10px; }
  .band .rund { background: rgba(255,255,255,.08); border-color: rgba(255,255,255,.16); color: inherit; }
  .reiter { display: flex; gap: 2px; margin: 0 auto; background: rgba(255,255,255,.08); border-radius: 999px; padding: 3px; overflow-x: auto; scrollbar-width: none; min-width: 0; }
  .reiter::-webkit-scrollbar { display: none; }
  .reiter button { border: 0; background: none; color: inherit; opacity: .75; font: inherit; font-size: 13px; font-weight: 600; padding: 7px 13px; border-radius: 999px; cursor: pointer; white-space: nowrap; }
  .reiter button.an { background: var(--rz-akzent); color: var(--rz-akzent-text); opacity: 1; }
  .band-titel { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 12px; margin: 14px 2px 2px; }
  .band-titel h1 { font-size: 27px; color: inherit; } .band-titel span { font-size: 13px; opacity: .7; }
  .kacheln { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px; margin-top: 14px; }
  .kachel { background: rgba(255,255,255,.07); border: 1px solid rgba(255,255,255,.1); border-radius: 16px; padding: 10px 12px; display: flex; flex-direction: column; gap: 6px; min-width: 0; }
  .kachel-kopf { display: flex; align-items: center; gap: 8px; font-size: 12px; font-weight: 600; opacity: .85; }
  .kachel .ico-quadrat { width: 24px; height: 24px; font-size: 13px; border-radius: 7px; background: rgba(255,255,255,.1); }
  .kachel-zeile { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .kachel-wert { display: flex; flex-direction: column; min-width: 0; }
  .kachel-wert b { font-family: var(--rz-serif); font-size: 22px; } .kachel-wert small { font-size: 11px; opacity: .7; white-space: nowrap; }
  .kachel-wert.maerkte { flex-direction: row; flex-wrap: wrap; gap: 4px 10px; } .kachel-wert.maerkte b { font-size: 17px; }
  .makros { flex: 1; display: flex; flex-direction: column; gap: 3px; min-width: 110px; max-width: 190px; }
  .makro { display: grid; grid-template-columns: 38px minmax(30px, 1fr) 28px; align-items: center; gap: 5px; font-size: 10px; }
  .makro small { opacity: .75; } .makro small:last-child { text-align: right; }
  .balken { height: 5px; border-radius: 3px; background: rgba(127,127,127,.25); overflow: hidden; }
  .balken i { display: block; height: 100%; border-radius: 3px; background: var(--rz-akzent); }
  .balken.k i { background: #f3c457; } .balken.f i { background: #86d0c2; }
  .ring { position: relative; flex: none; width: 52px; height: 52px; display: inline-flex; align-items: center; justify-content: center; }
  .ring svg { position: absolute; inset: 0; transform: rotate(-90deg); }
  .ring circle { fill: none; stroke-width: 3.6; } .ring-hg { stroke: rgba(127,127,127,.28); } .ring-vg { stroke: var(--rz-akzent); stroke-linecap: round; }
  .ring.drueber .ring-vg { stroke: #ff5d6c; }
  .ring b { font-size: 12px; } .ring.r-gross { width: 66px; height: 66px; } .ring.r-gross b { font-size: 15px; }

  .planer-inhalt { padding: 14px 16px 18px; }
  .aktionen { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 8px; }
  .wochenwahl { margin-left: auto; display: flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 600; }
  .aktionen .textknopf { padding: 6px 4px; }

  /* Gerichte der Woche */
  .mahlzeiten { display: flex; flex-direction: column; gap: 10px; margin-top: 8px; }
  .mahl { display: grid; grid-template-columns: 38px 84px minmax(0, 1fr) auto; align-items: center; gap: 12px; width: 100%; text-align: left;
    background: var(--rz-karte); border: 1px solid var(--rz-linie); border-radius: 20px; padding: 10px 14px 10px 8px; cursor: pointer;
    color: var(--primary-text-color); font: inherit; }
  .mahl-tag { display: flex; flex-direction: column; align-items: center; padding: 5px 0; border-radius: 10px; background: var(--rz-weich); color: var(--secondary-text-color); }
  .mahl-tag small { font-size: 11px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; } .mahl-tag b { font-family: var(--rz-serif); font-size: 20px; }
  .mahl-txt { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
  .mahl-txt > b { font-size: 17px; line-height: 1.2; }
  .eine-zeile { color: var(--secondary-text-color); font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .mahl-meta { font-size: 12px; color: var(--secondary-text-color); }
  .mahl-preis { display: flex; flex-direction: column; align-items: flex-end; }
  .mahl-preis b { font-family: var(--rz-serif); font-size: 19px; white-space: nowrap; } .mahl-preis small { font-size: 11px; color: var(--secondary-text-color); white-space: nowrap; }
  @container (max-width: 520px) {
    .mahl { grid-template-columns: 72px minmax(0, 1fr); padding: 8px 12px 8px 8px; gap: 10px; }
    .mahl-tag { display: none; } .mahl .tagmarke { display: block; }
    .teller.t-klein { width: 72px; height: 72px; } .teller.t-klein .teller-rund { width: 52px; height: 52px; font-size: 26px; }
    .mahl-preis { grid-column: 2; flex-direction: row; align-items: baseline; gap: 6px; justify-content: flex-start; margin-top: -2px; }
    .mahl-preis b { font-size: 16px; }
    .wochenwahl { margin-left: 0; width: 100%; justify-content: space-between; }
    .band-titel h1 { font-size: 24px; }
    .band { padding: 12px 12px 14px; }
    .reiter button { padding: 7px 10px; font-size: 12.5px; }
    .kacheln { grid-template-columns: 1fr 1fr; }
    .k-naehr { grid-column: 1 / -1; order: 3; }
    .k-naehr .makros { max-width: none; }
    .planer-inhalt { padding: 12px 12px 16px; }
    .zweispaltig { padding: 12px; }
    .assistent { padding: 14px 14px 16px; }
    .a-titel { font-size: 28px; }
    .zutat, .artikel { padding: 9px 10px; gap: 8px; }
    .leiste { padding: 10px 12px; }
    .leiste-rechts { width: 100%; justify-content: flex-start; }
    .leiste-rechts #g-kochen { margin-left: auto; }
    .nur-breit { display: none; }
    .teller.t-gross { height: 170px; } .teller.t-gross .teller-rund { width: 116px; height: 116px; font-size: 58px; }
    .gericht-titel { font-size: 26px; }
  }
  .mahl.skelett { cursor: default; } .mahl.skelett .teller, .mahl.skelett i, .mahl.skelett .mahl-tag { background: var(--rz-linie); animation: puls 1.2s ease-in-out infinite; }
  .mahl.skelett .mahl-tag { height: 40px; border-radius: 10px; } .mahl.skelett i { display: block; height: 11px; border-radius: 6px; width: 80%; }
  .mahl.skelett i:nth-child(2) { width: 55%; } .mahl.skelett i:nth-child(3) { width: 35%; }
  @keyframes puls { 50% { opacity: .45; } }
  .planen-laeuft { display: flex; flex-direction: column; align-items: center; gap: 6px; text-align: center; padding: 18px 10px 6px; }
  .planen-laeuft b { font-size: 20px; } .planen-laeuft small { color: var(--secondary-text-color); max-width: 420px; }
  .pfanne { font-size: 40px; animation: wackeln 1.4s ease-in-out infinite; transform-origin: 70% 60%; }
  @keyframes wackeln { 25% { transform: rotate(-12deg); } 75% { transform: rotate(8deg); } }
  .leerplan { display: flex; flex-direction: column; align-items: center; text-align: center; gap: 6px; padding: 18px 8px 4px; }
  .leerplan p { margin: 2px 0; color: var(--secondary-text-color); max-width: 460px; } .leerplan .gross { max-width: 360px; margin-top: 12px; }
  .leer-bild { width: 84px; height: 84px; border-radius: 50%; background: var(--rz-weich); display: flex; align-items: center; justify-content: center; font-size: 40px; }

  /* Gericht */
  .leiste { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 14px 16px; border-bottom: 1px solid var(--rz-linie); background: var(--rz-karte); }
  .leiste-tag { font-size: 13px; color: var(--secondary-text-color); font-weight: 600; }
  .leiste-rechts { margin-left: auto; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
  .preischip { display: inline-flex; align-items: baseline; gap: 6px; border-radius: 999px; padding: 6px 12px; background: var(--rz-weich); }
  .preischip b { font-family: var(--rz-serif); font-size: 16px; } .preischip small { font-size: 12px; color: var(--secondary-text-color); }
  .zweispaltig { display: grid; grid-template-columns: 1fr; gap: 18px; padding: 16px; }
  @container (min-width: 760px) { .zweispaltig { grid-template-columns: minmax(0, 1fr) minmax(0, 1.05fr); gap: 22px; } }
  .spalte { min-width: 0; display: flex; flex-direction: column; gap: 10px; }
  .gericht-titel { font-size: 30px; line-height: 1.1; margin: 2px 0 0; }
  .unterzeile { margin: 0; color: var(--secondary-text-color); font-size: 15px; line-height: 1.4; }
  .werte3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
  .wert { display: flex; flex-direction: column; align-items: center; gap: 3px; padding: 10px 6px; background: var(--rz-karte); border: 1px solid var(--rz-linie); border-radius: 16px; text-align: center; }
  .wert > b { font-family: var(--rz-serif); font-size: 18px; } .wert small { font-size: 11px; color: var(--secondary-text-color); } .wert-ico { font-size: 15px; }
  .wert .stepper { gap: 6px; } .wert .stepper button { width: 26px; height: 26px; border-radius: 8px; font-size: 15px; }
  .makros-gross { padding: 10px 14px; display: flex; flex-direction: column; gap: 7px; }
  .makro-zeile { display: grid; grid-template-columns: 110px 1fr 46px; align-items: center; gap: 10px; font-size: 13px; }
  .makro-zeile b { text-align: right; font-variant-numeric: tabular-nums; } .makro-zeile .balken { height: 8px; border-radius: 4px; }
  .abschnitt-kopf { display: flex; align-items: baseline; justify-content: space-between; margin-top: 8px; }
  .abschnitt-kopf h2 { margin: 0; font-size: 22px; } .abschnitt-kopf small { color: var(--secondary-text-color); font-size: 12px; }
  .liste-karte { overflow: hidden; }
  .zutat { display: grid; grid-template-columns: 32px minmax(0, 1fr) auto 64px; align-items: center; gap: 10px; padding: 9px 12px; border-bottom: 1px solid var(--rz-linie); font-size: 15px; }
  .zutat:last-child { border-bottom: 0; }
  .z-ico { width: 32px; height: 32px; border-radius: 10px; background: var(--rz-flaeche); display: flex; align-items: center; justify-content: center; font-size: 17px; }
  .z-name { min-width: 0; } .z-name small { display: block; font-size: 11px; color: var(--secondary-text-color); }
  .z-menge { font-size: 13px; color: var(--secondary-text-color); white-space: nowrap; text-align: right; }
  .z-preis { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .zutat.angebot .z-preis { color: var(--rz-akzent); } .zutat.geschaetzt .z-preis, .zutat.ohne .z-preis { color: var(--secondary-text-color); font-weight: 500; }
  .summe-zeile { text-align: right; font-size: 14px; } .summe-zeile b { font-family: var(--rz-serif); font-size: 17px; }
  ol.schrittkarten { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 10px; }
  ol.schrittkarten li { display: flex; gap: 12px; align-items: flex-start; background: var(--rz-karte); border: 1px solid var(--rz-linie); border-radius: 18px; padding: 12px 14px; }
  ol.schrittkarten .nr { flex: none; width: 30px; height: 30px; border-radius: 50%; background: var(--rz-akzent); color: var(--rz-akzent-text);
    display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 14px; }
  ol.schrittkarten p { margin: 3px 0 0; line-height: 1.55; font-size: 15.5px; }
  .tippbox { background: var(--rz-weich); border-radius: 16px; padding: 12px 14px; line-height: 1.5; }

  /* Kochmodus */
  .kochmodus { min-height: 420px; display: flex; flex-direction: column; }
  .kochmodus .segmente { padding: 14px 16px 0; flex: none; }
  .koch-nr { padding: 18px 18px 0; font-size: 12px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; color: var(--rz-akzent); }
  .koch-text { flex: 1; margin: 8px 18px 20px; font-size: clamp(21px, 4.2cqi, 30px); line-height: 1.4; }
  .koch-knoepfe { display: flex; gap: 10px; padding: 0 16px 18px; } .koch-knoepfe .gross { flex: 1; } .koch-knoepfe .pille { padding: 0 20px; }

  /* Einkauf */
  .summenkarte { display: flex; align-items: center; gap: 14px; margin-top: 14px; background: rgba(255,255,255,.07); border: 1px solid rgba(255,255,255,.1); border-radius: 18px; padding: 12px 14px; }
  .summen-txt { display: flex; flex-direction: column; gap: 2px; } .summen-txt small { font-size: 11px; opacity: .72; letter-spacing: .06em; }
  .summen-txt b { font-family: var(--rz-serif); font-size: 26px; } .summen-txt b small { font-size: 14px; letter-spacing: 0; }
  .eigener { padding: 4px 12px 2px; margin: 10px 0 4px; } .eigener .lbl-gross { margin-top: 10px; }
  .einkauf-raster { columns: 2 320px; column-gap: 14px; }
  .abteilung { break-inside: avoid; margin-top: 14px; }
  .abt-kopf { display: flex; align-items: center; gap: 8px; font-size: 11px; font-weight: 700; letter-spacing: .1em; text-transform: uppercase; color: var(--secondary-text-color); margin: 0 2px 8px; }
  .abt-kopf .ico-quadrat { width: 26px; height: 26px; font-size: 14px; }
  .artikel { display: grid; grid-template-columns: 22px minmax(0, 1fr) auto 62px; align-items: center; gap: 10px; padding: 10px 12px; border-bottom: 1px solid var(--rz-linie); cursor: pointer; font-size: 15px; }
  .artikel:last-child { border-bottom: 0; }
  .artikel input { width: 20px; height: 20px; margin: 0; accent-color: var(--rz-akzent); }
  .a-name small { display: block; font-size: 11px; color: var(--secondary-text-color); }
  .a-menge { font-size: 13px; color: var(--secondary-text-color); white-space: nowrap; text-align: right; }
  .a-preis { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .artikel.drin .a-name, .artikel.drin .a-preis { text-decoration: line-through; color: var(--secondary-text-color); }
  .x-klein { grid-column: 4; justify-self: end; border: 0; background: none; color: var(--secondary-text-color); cursor: pointer; font-size: 15px; }

  /* Wochenpläne */
  .plan-raster { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 10px; }
  .plankarte { display: flex; flex-direction: column; gap: 6px; text-align: left; background: var(--rz-karte); border: 1px solid var(--rz-linie);
    border-radius: 20px; padding: 12px 14px; cursor: pointer; color: var(--primary-text-color); font: inherit; }
  .plankarte-kopf { display: flex; justify-content: space-between; align-items: center; } .plankarte-kopf b { font-size: 18px; }
  .plankarte small { color: var(--secondary-text-color); font-size: 12px; }
  .thumbs { display: flex; gap: 6px; margin-top: 4px; }
  .thumbs .mehr { width: 46px; height: 46px; border-radius: 11px; background: var(--rz-flaeche); display: flex; align-items: center; justify-content: center; font-size: 13px; font-weight: 700; }
  .plan-offen { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border-radius: 20px; border: 1.5px dashed var(--rz-linie); background: var(--rz-karte); }
  .zeile-txt { flex: 1; display: flex; flex-direction: column; gap: 2px; min-width: 0; } .zeile-txt small { font-size: 12px; color: var(--secondary-text-color); }

  /* Assistent */
  .assistent { padding: 16px 18px 18px; display: flex; flex-direction: column; min-height: 520px; }
  .a-kopf { display: flex; align-items: center; gap: 12px; }
  .a-zahl { font-size: 12px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .a-augenbraue { margin: 22px 2px 4px; font-size: 11px; font-weight: 700; letter-spacing: .14em; text-transform: uppercase; color: var(--secondary-text-color); }
  .a-titel { font-size: 32px; line-height: 1.1; margin: 0 2px; }
  .a-unter { margin: 8px 2px 16px; color: var(--secondary-text-color); font-size: 14px; }
  .a-inhalt { flex: 1; }
  .a-fuss { margin-top: 18px; display: flex; flex-direction: column; }
  .markt-raster { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 10px; }
  .markt { position: relative; display: flex; flex-direction: column; align-items: center; gap: 8px; padding: 16px 8px 12px; border-radius: 18px;
    border: 2px solid transparent; background: var(--rz-karte); box-shadow: 0 1px 0 var(--rz-linie), 0 0 0 1px var(--rz-linie); cursor: pointer;
    color: var(--primary-text-color); font: inherit; }
  .markt.an { border-color: var(--primary-text-color); box-shadow: none; background: color-mix(in srgb, var(--rz-akzent) 8%, var(--rz-karte)); }
  .markt small { font-size: 11px; color: var(--secondary-text-color); }
  .markt-zeichen { width: 46px; height: 46px; border-radius: 14px; display: flex; align-items: center; justify-content: center; font-family: var(--rz-serif);
    font-weight: 700; font-size: 18px; color: #fff; background: var(--m); }
  .markt-zeichen.logo { background: transparent; }
  .markt-zeichen.logo img { width: 40px; height: 40px; object-fit: contain; display: block; }
  .markt-name { font-weight: 700; font-size: 15px; }
  .rang { margin-top: 14px; padding: 16px 16px 8px; } .rang small { display: block; margin-top: 3px; color: var(--secondary-text-color); font-weight: 400; }
  .rang ol { list-style: none; margin: 10px 0 0; padding: 0; } .rang li { display: flex; align-items: center; gap: 10px; padding: 8px 0; border-top: 1px solid var(--divider-color); }
  .rang-nr { width: 26px; text-align: center; font-weight: 700; color: var(--rz-akzent); } .rang-name { flex: 1; font-weight: 600; }
  .rang li button { width: 44px; height: 44px; border-radius: 12px; border: 1px solid var(--divider-color); background: transparent; color: var(--primary-text-color); font-size: 14px; cursor: pointer; }
  .rang li button:disabled { opacity: .25; cursor: default; }
  .haken-marke { position: absolute; top: 7px; right: 7px; width: 22px; height: 22px; border-radius: 50%; background: var(--primary-text-color);
    color: var(--rz-karte); font-size: 13px; display: flex; align-items: center; justify-content: center; }
  .budget-gross { position: relative; display: flex; flex-direction: column; align-items: center; margin: 4px 0 14px; }
  .budget-gross .glut { position: absolute; top: 50%; left: 50%; width: 190px; height: 190px; transform: translate(-50%, -58%); border-radius: 50%;
    background: radial-gradient(circle, color-mix(in srgb, var(--rz-akzent) 55%, transparent), transparent 68%); }
  .budget-gross b { position: relative; font-size: 76px; line-height: 1; font-weight: 700; } .budget-gross sup { font-size: 30px; margin-left: 4px; }
  .budget-gross small { position: relative; color: var(--secondary-text-color); font-size: 13px; margin-top: 4px; }
  .budget-gross.ohne .glut { opacity: .35; }
  .regler { -webkit-appearance: none; appearance: none; width: 100%; height: 8px; border-radius: 4px; margin: 8px 0 4px; cursor: pointer;
    background: linear-gradient(90deg, var(--rz-akzent) var(--p, 0%), var(--rz-linie) var(--p, 0%)); }
  .regler::-webkit-slider-thumb { -webkit-appearance: none; width: 26px; height: 26px; border-radius: 50%; background: var(--rz-karte);
    border: 3px solid var(--primary-text-color); box-shadow: 0 2px 6px rgba(0,0,0,.25); }
  .regler::-moz-range-thumb { width: 22px; height: 22px; border-radius: 50%; background: var(--rz-karte); border: 3px solid var(--primary-text-color); }
  .regler:disabled { opacity: .4; }
  .skala { display: flex; justify-content: space-between; font-size: 11px; color: var(--secondary-text-color); margin-bottom: 12px; }
  .karte.personen { padding: 4px 14px; margin-top: 12px; }
  .karte.personen .zeile { display: flex; align-items: center; gap: 12px; padding: 11px 0; border-bottom: 1px solid var(--rz-linie); }
  .karte.personen .zeile:last-child { border-bottom: 0; }
  .pillen { display: flex; flex-wrap: wrap; gap: 8px; }
  .pille-wahl { display: inline-flex; align-items: center; gap: 6px; border-radius: 999px; padding: 9px 10px 9px 14px; font: inherit; font-size: 14px; font-weight: 600;
    background: var(--rz-karte); color: var(--primary-text-color); border: 1.5px solid var(--rz-linie); cursor: pointer; }
  .pille-wahl .pz { width: 20px; height: 20px; border-radius: 50%; border: 1.5px solid var(--rz-linie); display: inline-flex; align-items: center; justify-content: center;
    font-size: 12px; color: var(--secondary-text-color); }
  .pille-wahl.an { background: var(--rz-akzent); border-color: var(--rz-tinte); color: var(--rz-akzent-text); }
  .pille-wahl.an .pz { background: var(--rz-tinte); border-color: var(--rz-tinte); color: #fff; }
  .pille-wahl[disabled] { opacity: .35; cursor: default; }
  .rund-wahl { padding-right: 16px; } .rund-wahl .punkt { width: 16px; height: 16px; border-radius: 50%; border: 2px solid var(--rz-linie); flex: none; }
  .rund-wahl.an .punkt { border-color: var(--rz-tinte); background: radial-gradient(circle, var(--rz-tinte) 45%, transparent 50%); }
  .pillen.mitte { justify-content: center; margin-top: 10px; }
  .assistent .suche { margin-top: 2px; }

  /* Küche zum Antippen (eigene Zeichnung) */
  .kueche { width: 100%; height: auto; display: block; border-radius: 22px; margin: 4px 0 8px; user-select: none; -webkit-tap-highlight-color: transparent; }
  .kueche .wand { fill: color-mix(in srgb, var(--primary-text-color) 5%, var(--rz-karte)); }
  .kueche .boden { fill: color-mix(in srgb, var(--primary-text-color) 9%, var(--rz-karte)); }
  .kueche .fliesen { fill: color-mix(in srgb, var(--primary-text-color) 3%, var(--rz-karte)); }
  .kueche .schrank { fill: color-mix(in srgb, var(--primary-text-color) 7%, var(--rz-karte)); }
  .kueche .tuer { fill: color-mix(in srgb, var(--primary-text-color) 3%, var(--rz-karte)); stroke: var(--rz-linie); }
  .kueche .platte { fill: color-mix(in srgb, var(--primary-text-color) 13%, var(--rz-karte)); }
  .kueche .kante { fill: color-mix(in srgb, var(--primary-text-color) 20%, var(--rz-karte)); }
  .kueche .holz { fill: #c9a27c; }
  .kueche .metall { fill: #d3d6dc; stroke: #b3b8c0; } .kueche .metall.dunkler { fill: #b9bec6; }
  .kueche .glas { fill: #3d4a58; opacity: .85; } .kueche .dunkel { fill: #34363d; } .kueche .dunkel.zwei { fill: #45484f; }
  .kueche .knopf { fill: #8d929b; } .kueche .knopf.hell { fill: #c9ccd2; } .kueche .griff { fill: #9aa0a8; }
  .kueche .koerper { fill: #34363d; } .kueche .koerper.hell { fill: #e9e6e1; stroke: #c9c4bc; } .kueche .lade { fill: #45484f; } .kueche .anzeige { fill: #ff9a5c; }
  .kueche .feld { fill: #2c2e35; } .kueche .zone { fill: none; stroke: #5c606a; stroke-width: 2; }
  .kueche .bein { stroke: #4a4d55; stroke-width: 4; stroke-linecap: round; } .kueche .rad { fill: #4a4d55; }
  .kueche .treffer { fill: transparent; }
  .kueche .geraet, .kueche .etikett { cursor: pointer; }
  .kueche .glut { fill: url(#glut-verlauf); opacity: 0; transition: opacity .2s; pointer-events: none; }
  .kueche .geraet.an .glut { opacity: 1; }
  .kueche .geraet.an .zone { stroke: var(--rz-akzent); }
  .kueche .etikett rect { fill: var(--rz-karte); stroke: var(--rz-linie); }
  .kueche .etikett text { font: 600 12.5px system-ui, sans-serif; fill: var(--primary-text-color); }
  .kueche .etikett.an rect { fill: var(--rz-akzent); stroke: var(--rz-tinte); stroke-width: 1.5; } .kueche .etikett.an text { fill: var(--rz-akzent-text); }
  @container (max-width: 440px) { .kueche .etikett { display: none; } .kueche { margin-bottom: 4px; } }

  .planer.busy .pille, .planer.busy .gross, .planer.busy .mahl, .planer.busy .rund:not(.band-zu) { opacity: .5; pointer-events: none; }
  .planer .hinweis { border-radius: 14px; }
  .planer .status { margin: 6px 2px; }
`;

customElements.define("rezepte-card", RezepteCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "rezepte-card", name: "Rezepte", description: "Rezepte fotografieren, per KI erfassen und anzeigen" });
