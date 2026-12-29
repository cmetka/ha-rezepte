"""Netto-Prospekt ueber KaufDa (Bonial) auslesen und in die Preisliste mergen.

Quelle: interner Bonial-Content-API (derselbe Endpunkt, den kaufda.de
im Browser benutzt):
    https://content-viewer-be.kaufda.de/v1/brochures/{uuid}/pages
        ?partner=kaufda_web&brochureKey=&lat=...&lng=...

Ablauf:
  1. Aktive Netto-Brochure aus der kaufda-SEO-Seite (SSR/Next-JSON)
     aufloesen (immer die gueltige Wochen-Ausgabe).
  2. Alle Seiten/Angebote der Brochure laden.
  3. Auf Rezept-Zutaten mappen ( dieselbe Logik wie prospekte_export.py:
     Def-Keys aus RecipeGenerator.kt + synonyme.json + Ignorierliste).
  4. Netto-Zeilen der SECTION "offerte" in marktpreise.csv ERSETZEN
     (alte Netto-Offerten fliegen raus, neue kommen rein);
     der Rest der CSV bleibt unveraendert.

Lauf: Teil des Samstagslaufs (nach prospekte_export.py, vor dem
GitHub-Publish und dem HA-Import).
"""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ORT = Path("/opt/data/Apps/ha-rezepte/Preisdaten")
SYNC = Path("/opt/data/Apps/RezepteApp-Sync")
ZIEL = SYNC / "marktpreise.csv"
BERICHT = ORT / "kaufda_bericht.json"

SEO_SEITE = "https://www.kaufda.de/Netto-Marken-Discount/Sortiment"
PAGES_URL = ("https://content-viewer-be.kaufda.de/v1/brochures/{uuid}/pages"
             "?partner=kaufda_web&brochureKey=&lat={lat}&lng={lng}")
# Fallback (standen gemeint: laufend fortgefuehrte Netto-Brochure)
FALLBACK_UUID = "cf784ebf-0a64-4fdd-9324-f7e64a14910d"
LAST_GOOD = ORT / ".kaufda_netto_uuid"
LAT, LNG = "52.3106", "9.7570"          # Gehrden
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120 Safari/537.36")
NETTO_MARKT = "netto"


def _spec(name: str, pfad: Path):
    spec = importlib.util.spec_from_file_location(name, pfad)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)            # type: ignore[union-attr]
    return mod


PE = _spec("prospekte_export", ORT / "prospekte_export.py")


def curl(url: str, as_json: bool = True, timeout: int = 40) -> str | dict:
    r = subprocess.run(
        ["curl", "-s", "--max-time", str(timeout), "-A", UA,
         "-H", "Accept: application/json, text/html",
         "-H", "Referer: https://www.kaufda.de/", url],
        capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError(f"curl fehlgeschlagen ({url}): rc={r.returncode}")
    return json.loads(r.stdout) if as_json else r.stdout


# ------------------------------------------------- 1) Brochure aufloesen

def brochure_aufloesen() -> tuple[str, str]:
    """(uuid, titel) der aktuellen Netto-Wochenbrochure."""
    html = curl(SEO_SEITE, as_json=False)
    m = re.search(
        r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
        html, re.S)
    if not m:
        raise RuntimeError("kaufda SEO: kein __NEXT_DATA__ gefunden")
    pp = json.loads(m.group(1))["props"]["pageProps"]
    cand: list[tuple[str, str, str]] = []       # (validFrom, id, titel)
    jetzt = datetime.now(timezone.utc)
    for b in pp.get("pageInformation", {}).get("brochures", {}).get(
            "topRanked", []) or []:
        if b.get("publisher", {}).get("name") != "Netto Marken-Discount":
            continue
        guid = (b.get("contentId") or "").replace("-", "")
        if "-" not in (b.get("contentId") or ""):
            continue                            # nur echte GUIDs
        vu = (b.get("validUntil") or "")[:10]
        vf = (b.get("validFrom") or "")[:10]
        if vu and vu >= jetzt.strftime("%Y-%m-%d"):
            cand.append((vf, b["contentId"], b.get("title") or "",
                         b.get("validUntil") or ""))
    if not cand:
        raise RuntimeError("keine gueltige Netto-Brochure in SEO-Daten")
    cand.sort(reverse=True)
    _, uuid, titel, vu = cand[0]
    return uuid, titel, vu


def brochure_pages(uuid: str) -> dict:
    return curl(PAGES_URL.format(uuid=uuid, lat=LAT, lng=LNG))


# ------------------------------------------------- 3) Zutaten-Mapping

IGNORE_LABELS = ("prospekt", "flyer", "klappe", "gueltig")

# Kuratierte Ausschluesse: Titel-Snippets, die KEINE Einzelzutat sind
ABLEHNEN = (
    "mais hahnchen", "mais hähnchen",        # Fertiggericht
    "hahnchen wrapy", "tortelloni auflauf",
)


def abgelehnt(sq_titel: str) -> bool:
    return any(a in sq_titel for a in ABLEHNEN)


def offers_verarbeiten(pages: dict) -> tuple[list, list]:
    schluessel = PE.def_keys()
    gueltige = set(schluessel.values())
    syn = {PE.squash(k): v for k, v in PE.lade_synonyme().items()
           if v in gueltige}

    gefundene: list = []
    unbestimmt: list = []

    for seite in pages.get("contents", []):
        for wrap in seite.get("offers", []):
            content = wrap.get("content", {}) or {}
            produkte = content.get("products", []) or []
            deals = content.get("deals", []) or []
            if not produkte:
                continue
            prod = produkte[0]
            name = (prod.get("name") or "").strip()
            if not name:
                continue
            marke = (prod.get("brandName") or "").strip()
            beschreibung = " ".join(
                p.get("paragraph", "") for p in
                (prod.get("description") or []) if p.get("paragraph"))
            titel = f"{name} {marke}".strip()
            sq_titel = PE.squash(titel)
            if not sq_titel or PE.ignoriert(sq_titel) or abgelehnt(sq_titel):
                continue

            verkauf = uvp = None
            gp_txt = ""
            for d in deals:
                if d.get("currencyCode") != "EUR":
                    continue
                t = d.get("type", "")
                if t == "SALES_PRICE":
                    verkauf = float(d.get("min") or d.get("max") or 0) or None
                    gp_txt = d.get("priceByBaseUnit") or gp_txt
                elif t in ("REGULAR_PRICE", "RECOMMENDED_RETAIL_PRICE"):
                    uvp = float(d.get("min") or d.get("max") or 0) or None
            if not verkauf:
                continue

            menge_txt = f"{beschreibung}"
            tri = None
            if "preis" not in menge_txt.lower():
                mg = PE.menge_aus(menge_txt)
                if mg:
                    tri = (mg[0], mg[1], verkauf)
            if tri is None:
                alt = PE.grundpreis_zu_fallpreis(gp_txt, menge_txt, verkauf)
                if alt:
                    tri = alt
            if tri is None:
                unbestimmt.append(f"{titel} (Menge unaufloesbar)")
                continue
            menge, einheit, fallpreis = tri

            ziel = None
            beste_ende = -1                        # Position rechts orientiert
            beste_len = 0
            token = set(sq_titel.split())
            for sq_key, orig in sorted(schluessel.items(),
                                       key=lambda kv: -len(kv[0])):
                if not ((len(sq_key) >= 6 and sq_key in sq_titel)
                        or sq_key in token):
                    continue
                # Herdes Nomen steht meist HINTEN im Titel
                ende = sq_titel.rfind(sq_key) + len(sq_key)
                if ende > beste_ende or (ende == beste_ende
                                         and len(sq_key) > beste_len):
                    ziel, beste_ende, beste_len = orig, ende, len(sq_key)
            if ziel is None:
                for sq_syn, val in syn.items():
                    if (len(sq_syn) >= 6 and sq_syn in sq_titel) \
                            or sq_syn in token:
                        ziel = val
                        break
            if ziel is None:
                unbestimmt.append(titel)
                continue

            gefundene.append({
                "zutat": ziel, "markt": NETTO_MARKT,
                "artikel": name[:60].replace(";", ","),
                "preis": f"{fallpreis:g}", "menge": f"{menge:g}",
                "einheit": einheit, "_gp": fallpreis * 100.0 / menge,
                "_titre": sq_titel,
            })
    return gefundene, unbestimmt


# ------------------------------------------------- 4) CSV-Merge

def csv_merge(neu: list, gueltig_bis: str) -> dict:
    zeilen = ZIEL.read_text(encoding="utf-8").splitlines()

    sektion = None                          # None | offerte | statisch
    kopf, offerte, statisch = [], [], []
    markt_headers: list = []
    for z in zeilen:
        if z.startswith("# SECTION"):
            sektion = "offerte" if "offerte" in z else "statisch"
            kopf.append(z)
            continue
        if z.startswith("#"):
            if "gueltig_bis" in z and NETTO_MARKT not in z:
                markt_headers.append(z)
            kopf.append(z)
            continue
        if sektion == "offerte":
            if z.strip():
                teile = z.split(";")
                if len(teile) > 1 and teile[1] != NETTO_MARKT:
                    offerte.append(z)
            elif z == "":
                pass
        elif sektion == "statisch":
            if z.strip():
                statisch.append(z)

    gesehen: dict = {}
    for e in neu:
        k = (e["zutat"], e["einheit"])
        if k not in gesehen or gesehen[k]["_gp"] > e["_gp"]:
            gesehen[k] = e
    netto_rows = sorted(
        (";".join([e["zutat"], e["markt"], e["artikel"], e["preis"],
                   e["menge"], e["einheit"]]) for e in gesehen.values()),
        key=lambda s: s.split(";")[0])

    # MARKT-Headers: alte netto-Zeile entfernen + frische einsortieren
    markt_headers = [h for h in markt_headers if NETTO_MARKT not in h]
    markt_headers.append(f"# MARKT {NETTO_MARKT} gueltig_bis {gueltig_bis}")
    markt_headers.sort()

    jetz = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    aus = [f"# ha-rezepte prospekte-export {jetz} (inkl. KaufDa-Netto)"]
    aus += markt_headers
    aus.append("# SECTION offerte")
    aus += offerte
    aus += netto_rows
    aus.append("# SECTION statisch")
    aus += statisch

    tmp = ZIEL.with_suffix(".csv.tmp")
    tmp.write_text("\n".join(aus) + "\n", encoding="utf-8")
    tmp.replace(ZIEL)
    return {"netto_zeilen": len(netto_rows), "offerte_alt": len(offerte),
            "statisch": len(statisch), "gueltig_bis": gueltig_bis}


# ------------------------------------------------- Haupt

def hauptlauf() -> dict:
    bericht: dict = {"gestartet": datetime.now(timezone.utc).isoformat()}
    try:
        uuid, titel, vu_seo = brochure_aufloesen()
    except Exception as e:
        uuid, titel, vu_seo = FALLBACK_UUID, "Fallback-UUID", None
        bericht["auflaesung_fehler"] = str(e)
    bericht["brochure"] = {"uuid": uuid, "titel": titel,
                           "gueltig_bis": vu_seo}
    LAST_GOOD.write_text(uuid, encoding="utf-8")

    pages = brochure_pages(uuid)
    gefundene, unbestimmt = offers_verarbeiten(pages)
    if not gefundene:
        raise RuntimeError("keine Angebots-Matches — Mapping pruefen!")

    bis = vu_seo
    for seite in pages.get("contents", []):
        for wrap in seite.get("offers", []):
            vu = (wrap.get("validUntil")
                  or ((wrap.get("content") or {}).get("validUntil"))) or ""
            if vu:
                datum = str(vu)[:10]
                if bis is None or datum > bis:
                    bis = datum
    if not bis:
        bis = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    bericht["gueltig_bis"] = bis

    statistik = csv_merge(gefundene, (bis or "")[:10])
    bericht.update(statistik)
    bericht["posten_roh"] = sum(len(s.get("offers", []))
                                for s in pages.get("contents", []))
    bericht["unbestimmt"] = len(unbestimmt)
    bericht["unbestimmt_beispiele"] = unbestimmt[:12]
    bericht["fertig"] = datetime.now(timezone.utc).isoformat()

    BERICHT.write_text(json.dumps(bericht, ensure_ascii=False, indent=1),
                       encoding="utf-8")
    return bericht


if __name__ == "__main__":
    print(json.dumps(hauptlauf(), ensure_ascii=False, indent=1))
