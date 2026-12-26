"""Samstags-Prospekt-Lauf (Feature "Angebote in der Planung", v1.4.0).

Liest die aktuellen Prospekt-Angebote aus der HA-Integration
(/config/.storage/rezepte.prospekte) und erzeugt daraus die
Markt-Preisliste fuer die Rezepte-Apps:

  /opt/data/Apps/RezepteApp-Sync/marktpreise.csv

Aufbau (Sections, per Kommentar-Marker):
  # generiert ...      Zeitstempel des Laufs
  # MARKT <id> gueltig_bis <YYYY-MM-DD>   je importiertem Markt
  # SECTION offerte    echte Prospekt-Posten (ungenutzt-Parts laufen ab)
  # SECTION statisch   Basis-Regalpreise (Fuer Zutaten ohne Angebot)

Matching der Prospekt-Namen auf die Rezept-Zutaten (Def-Keys der Apps):
  Stufe A: Schluessel-Tokens im normalisierten Titel (laengster gewinnt)
  Stufe B: kuratierte Aliasse (synonyme.json, erst Nutzerwunsch)
  Stufe C: kein Treffer -> Bericht, keine Listen-Zeile

Lauf: woechentlich Sonnabend 09:00 (Cron). Die Gueltigkeit eines
Angebots endet spaetestens mit gueltig_bis des Prospekts.
"""
from __future__ import annotations

import csv
import json
import re
import subprocess
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ORT = Path("/opt/data/Apps/ha-rezepte/Preisdaten")
SYNC = Path("/opt/data/Apps/RezepteApp-Sync")
KTBUILDER = Path(
    "/opt/data/Apps/RezepteApp-Android/app/src/main/java/"
    "de/cmetka/rezepte/util/RecipeGenerator.kt")
STATIK_CSV = ORT / "statik_basis.csv"       # einmalig aus meine_preise.csv
ZUTATEN_QUELLE = ORT / "meine_preise.csv"
ZIEL = SYNC / "marktpreise.csv"
BERICHT = SYNC / "prospekte_bericht.json"

import os
HA_SSH = ["ssh", "-p", os.environ.get("HA_SSH_PORT", "22222"),
          "-i", os.environ.get("HA_SSH_KEY", "~/.ssh/id_ed25519"),
          f'{os.environ.get("HA_SSH_USER", "hassio")}@{os.environ.get("HA_HOST", "homeassistant.local")}'.replace("~", os.path.expanduser("~"))]

MARKT_MAP = {"aldi nord": "aldi_nord", "aldi-nord": "aldi_nord",
             "aldinord": "aldi_nord", "edeka": "edeka", "lidl": "lidl",
             "netto": "netto", "penny": "penny", "rewe": "rewe"}

# ------------------------------------------------------------ Normalform


def squash(s: str) -> str:
    """Kleinbuchstaben, ohne Umlaut-Varianten/Doppelzeichen-Wildwest."""
    s = unicodedata.normalize("NFKD", s.casefold())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("ß", "ss")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


MENGE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|g|l|ml|stk|stück|stücke)\b",
                      re.IGNORECASE)


def menge_aus(txt: str):
    """Free-Text-Menge -> (normwert in g/ml/st, normaleinheit)."""
    for m in MENGE_RE.finditer(txt or ""):
        roh = m.group(1)
        v = float(roh.replace(",", ".")) if "," in roh else float(roh)
        e = m.group(2).lower()
        if v <= 0:
            continue
        if e == "kg":
            return v * 1000.0, "g"
        if e == "g":
            return v, "g"
        if e == "l":
            return v * 1000.0, "ml"
        if e == "ml":
            return v, "ml"
        return v, "st"
    return None


GRUNDPREIS_RE = re.compile(r"^(?:1\s*)?(kg|l|100\s*[-\s]?g)\s*=\s*([\d.,]+)")


def _num(s: str):
    s = s.strip()
    try:
        return float(s.replace(".", "").replace(",", ".")) \
            if "," in s else float(s)
    except ValueError:
        return None


def grundpreis_zu_fallpreis(gp: str, menge_txt: str, preis: float):
    """Erzwingt Grundpreise/Mengenknicke zu einer (menge, einheit, fallpreis)
    Triade oder gibt None zurueck. Deckt auch Sonderfaelle wie
    menge=='100-g-Preis' ohne '=' mit eigenstaendigem Preis."""
    gp = (gp or "").strip().lower()
    txt = (menge_txt or "").lower()

    m = GRUNDPREIS_RE.match(gp)
    if m:
        ein, wert = m.group(1), _num(m.group(2))
        if wert is None:
            return None
        ein = ein.replace("-", "").replace(" ", "")
        if ein == "100g":        # pro 100 g oder 100 ml
            return 1000.0, "g", wert * 10.0
        if ein == "kg":
            return 1000.0, "g", wert * 10.0
        if ein == "l":
            return 1000.0, "ml", wert
        return None

    if re.search(r"100\s*-?\s*g\s*-?\s*preis", txt):
        return 100.0, "g", preis
    if re.search(r"\bkg\s*-?\s*preis\b", txt):
        return 1000.0, "g", preis
    if re.search(r"\bliter\s*-?\s*preis\b|\bl\s*-?\s*preis\b", txt):
        return 1000.0, "ml", preis
    return None


# ------------------------------------------- Zutaten-Wortschatz (Def-Keys)

TAB_ANFANG = re.compile(r'T_\w+\s*=\s*"""')


def def_keys() -> dict:
    """Aus RecipeGenerator.kt alle Tabellen-Keys lesen.

    Rueckgabe: sq(unicorn)->original (mehrwortige Schluessel erlaubt).
    """
    src = KTBUILDER.read_text(encoding="utf-8")
    out: dict = {}
    for m in TAB_ANFANG.finditer(src):
        ende = src.find('"""', m.end())
        if ende < 0:
            continue
        block = src[m.end():ende]
        for zeile in block.strip().splitlines():
            teile = zeile.strip().split()
            if len(teile) < 3:
                continue
            menge = _num(teile[-2])
            if menge is None or menge <= 0:
                continue
            if _num(teile[-1]) is None:
                continue
            key = " ".join(teile[:-2]).lower()
            sq = squash(key)
            if sq and sq not in out:
                out[sq] = key
    return out


# ------------------------------------------------------------- Synonyme

SYNONYME_DEFAULT = {
    "polpa": "passierte tomaten",
    "passierte tomaten": "passierte tomaten",
    "tomaten fruchtfleisch": "passierte tomaten",
    "tomatenpassata": "passierte tomaten",
    "pelati": "passierte tomaten",
    "stuckige tomaten": "passierte tomaten",
    "haehnchen": "hähnchenbrustfilet",
    "huhn": "hähnchenbrustfilet",
    "puten": "putenbrust",
    "hackfleisch": "hackfleisch gemischt",
    "hack": "hackfleisch gemischt",
    "mett": "hackfleisch gemischt",
    "gyros": "schweinegeschnetzeltes",
    "geschnetzeltes": "hähnchengeschnetzeltes",
    "schnitzel": "schweineschnitzel",
    "kotelett": "schweinekotelett",
    "nacken": "schweinenacken",
    "roulade": "rinderrouladen",
    "gulasch": "rindergulasch",
    "bratwurst": "bratwurst",
    "wiener": "wiener würstchen",
    "knackwurst": "wiener würstchen",
    "crevetten": "garnelen (tk)",
    "shrimps": "garnelen (tk)",
    "gamba": "garnelen (tk)",
    "pangasius": "pangasiusfilet (tk)",
    "kabeljau": "kabeljaufilet (tk)",
    "seelachs": "seelachsfilet (tk)",
    "salmon": "lachsfilet (tk)",
    "tonno": "thunfisch (dose)",
    "tuna": "thunfisch (dose)",
    "mozarella": "mozzarella",
    "halloumi": "halloumi",
    "sheep cheese": "feta / hirtenkäse",
    "schafskaese": "feta / hirtenkäse",
    "gnocchi": "kartoffelknödel",
    "knoedel": "kartoffelknödel",
    "knödel": "kartoffelknödel",
    "spaetzle": "spätzle",
    "blaubeere": "heidelbeeren",
    "mara bonbon": None,
}


def lade_synonyme() -> dict:
    p = ORT / "synonyme.json"
    if p.exists():
        roh = json.loads(p.read_text(encoding="utf-8"))
        return {k: v for k, v in roh.items() if v}
    return {k: v for k, v in SYNONYME_DEFAULT.items() if v}


IGNORIEREN = (
    "erdinger", "weizen", "pilsener", "radler", "bier mix", "wein ",
    "vin de france", "grand sud", "secco", "sekt", "gin", "whisky",
    "rum", "vodka", "cola", "limonade", "brause", "saft", "wasser",
    "energy", "iced", "kaffee", "espresso", "tee", "gruner tee",
    "honig fluessig suss", "baby", "tierfutter", "katzen", "hunde",
    "windel", "waschmittel", "weichspuler", "spulmittel", "glasspur",
    "toiletten", "zahnpasta", "shampoo", "dusch", "deo", "kroken",
    "hackfleisch gewurz", "schinken roh", "salame", "chorizo",
    "prosciutto", "serrano", "parmigiano", "grana padano", "pecorino",
    "nutella", "nussnougat", "keks", "gebäck", "geback", "waffel",
    "thomy", "maggi", "knorr", "tabasco", "sojasauce", "ketchup",
    "senf", "essig", "oel olivenöl", "olivenöl", "olivenol",
)


def ignoriert(sq_title: str) -> bool:
    return any(squash(i) in sq_title or sq_title in squash(i)
               for i in IGNORIEREN if i)


# ------------------------------------------------------- Statik-Basisdatei


AUSNAHMEN_KURZ = ("saft", "dressing", "cornflakes", "muesli", "müsli",
                  "croissant", "brioche", "chips", "kringel",
                  "kekse", "kaugummi", "bonbons", "lutscher",
                  "milchschnitte", "puddingpulver", "backmischung",
                  "erfrischungsgetraenk", "limonade", "smoothie")


def statik_erzeugen() -> list:
    """Basis-Regalpreise aus meine_preise.csv als CSV-Liste
    (einmalig generiert; danach wird nur noch statik_basis.csv gelesen)."""
    zeilen: list = []
    if not ZUTATEN_QUELLE.exists():
        return zeilen
    with ZUTATEN_QUELLE.open(encoding="utf-8") as f:
        rdr = csv.reader(f, delimiter=";")
        header = next(rdr)
        ix = {n.strip(): i for i, n in enumerate(header)}
        for r in rdr:
            if len(r) < len(header):
                continue
            zutat = r[ix["zutat"]].strip()
            markt = MARKT_MAP.get(r[ix["markt"]].strip().lower())
            preis = _num(r[ix["preis"]])
            mg = menge_aus(
                f"{r[ix['menge']].strip()} {r[ix['einheit']].strip()}")
            if not zutat or not markt or not preis or preis <= 0 or not mg:
                continue
            menge, einheit = mg
            zeilen.append({"zutat": zutat, "markt": markt,
                           "artikel": r[ix["artikel"]].strip(),
                           "preis": f"{preis:g}",
                           "menge": f"{menge:g}", "einheit": einheit})
    beste: dict = {}
    sq_pool = None
    for z in zeilen:
        sq_key = squash(z["zutat"])
        sq_art = squash(z.get("artikel", ""))
        toks = set(sq_art.split())
        plausibel = (len(sq_key) >= 6 and sq_key in sq_art) or sq_key in toks
        ist_nebenrolle = any(squash(a) in sq_art for a in AUSNAHMEN_KURZ)
        if not plausibel or ist_nebenrolle:
            continue  # Artikel ist als Ganzes nicht DIE Zutat
        k = (sq_key, z["markt"], z["einheit"])
        gp = float(z["preis"]) * 100.0 / float(z["menge"])
        if k not in beste or beste[k]["_gp"] > gp:
            z["_gp"] = gp
            beste[k] = z
    resultat = [{k: z[k] for k in ("zutat", "markt", "artikel", "preis",
                                   "menge", "einheit")}
                for z in beste.values()]
    with STATIK_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, delimiter=";", fieldnames=[
            "zutat", "markt", "artikel", "preis", "menge", "einheit"])
        w.writeheader()
        for z in resultat:
            w.writerow(z)
    return resultat


def statik_laden() -> list:
    if not STATIK_CSV.exists():
        return statik_erzeugen()
    with STATIK_CSV.open(encoding="utf-8") as f:
        return [z for z in csv.DictReader(f, delimiter=";")
                if z.get("zutat") and z.get("markt")]


# ------------------------------------------------------------ Hauptroutine


def ha_storage(datei: str) -> dict:
    cmd = HA_SSH + [f"sudo -n cat /config/.storage/{datei}"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    if r.returncode != 0:
        raise RuntimeError(f"HA {datei}: {r.stderr.strip()[:200]}")
    return json.loads(r.stdout)["data"]


def hauptlauf() -> dict:
    schluessel = def_keys()
    gueltige = set(schluessel.values())
    syn = {squash(k): v for k, v in lade_synonyme().items()
           if v in gueltige}
    syn = {k: v for k, v in syn.items() if v}

    daten = ha_storage("rezepte.prospekte")

    posten: list = []
    for schluessel_block, block in daten.items():
        if not isinstance(block, dict):
            continue
        markt = schluessel_block.split(":")[0].strip()
        markt = MARKT_MAP.get(markt.lower(), markt.lower())
        bis = str(block.get("bis") or "").strip()
        for a in block.get("angebote", []) or []:
            if not isinstance(a, dict):
                continue
            posten.append((markt, bis, a))

    offerte: list = []
    unbestimmt: list = []
    gesehen: dict = {}

    for markt, bis, a in posten:
        titel = f"{a.get('name', '')} {a.get('marke', '')}".strip()
        sq_titel = squash(titel)
        if not sq_titel or ignoriert(sq_titel):
            continue
        preis = _num(str(a.get("preis", "")))
        if not preis or preis <= 0:
            continue
        menge_txt = str(a.get("menge", ""))
        gp_txt = str(a.get("grundpreis", ""))

        tri = None
        mg = menge_aus(menge_txt)
        if mg and "preis" not in menge_txt.lower():
            tri = (mg[0], mg[1], preis)
        if tri is None:
            alt = grundpreis_zu_fallpreis(gp_txt, menge_txt, preis)
            if alt:
                tri = alt
        if tri is None:
            unbestimmt.append(f"{titel} (Menge unaufloesbar)")
            continue
        menge, einheit, fallpreis = tri

        ziel = None
        beste_len = 0
        token = set(sq_titel.split())
        for sq_key, orig in sorted(schluessel.items(),
                                   key=lambda kv: -len(kv[0])):
            passt = (len(sq_key) >= 6 and sq_key in sq_titel) or \
                sq_key in token
            if passt and len(sq_key) > beste_len:
                ziel, beste_len = orig, len(sq_key)
        if ziel is None:
            for sq_syn, val in syn.items():
                passts = (len(sq_syn) >= 6 and sq_syn in sq_titel) or \
                    sq_syn in token
                if passts:
                    ziel = val
                    break
        if ziel is None:
            unbestimmt.append(titel)
            continue

        k = (ziel, markt, einheit)
        gp_neu = fallpreis * 100.0 / menge
        alt = gesehen.get(k)
        if alt is None or alt["_gp"] > gp_neu:
            gesehen[k] = {
                "zutat": ziel, "markt": markt,
                "artikel": a.get("name", "")[:60],
                "preis": f"{fallpreis:g}", "menge": f"{menge:g}",
                "einheit": einheit, "gueltig_bis": bis, "_gp": gp_neu,
            }

    offerte = sorted(gesehen.values(),
                     key=lambda x: (x["markt"], x["zutat"]))
    statisch = statik_laden()

    SYNC.mkdir(parents=True, exist_ok=True)
    jetz = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    maerkte = sorted({o["markt"] for o in offerte})
    with ZIEL.open("w", encoding="utf-8", newline="") as f:
        f.write(f"# ha-rezepte prospekte-export {jetz}\n")
        for m in maerkte:
            bis = next(o["gueltig_bis"] for o in offerte if o["markt"] == m)
            f.write(f"# MARKT {m} gueltig_bis {bis}\n")
        f.write("# SECTION offerte\n")
        for o in offerte:
            f.write(";".join([o["zutat"], o["markt"], o["artikel"].replace(
                ";", ","), o["preis"], o["menge"], o["einheit"]]) + "\n")
        f.write("# SECTION statisch\n")
        for z in statisch:
            f.write(";".join([z["zutat"], z["markt"],
                              str(z.get("artikel", "")).replace(";", ","),
                              str(z["preis"]), str(z["menge"]),
                              str(z["einheit"])]) + "\n")

    bericht = {
        "generiert": jetz,
        "prospekt_posten": len(posten),
        "offerte_gematcht": len(offerte),
        "maerkte": maerkte,
        "statisch_zeilen": len(statisch),
        "unbestimmt_gesamt": len(unbestimmt),
        "unbestimmt_beispiele": unbestimmt[:15],
    }
    BERICHT.write_text(json.dumps(bericht, ensure_ascii=False, indent=1),
                       encoding="utf-8")
    return bericht


if __name__ == "__main__":
    print(json.dumps(hauptlauf(), ensure_ascii=False, indent=1))
