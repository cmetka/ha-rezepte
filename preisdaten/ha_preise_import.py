#!/usr/bin/env python3
"""Importiert die marktpreise.csv in den Home-Assistant-Rezepte-Ordner.

Liest  SYNC/marktpreise.csv (Pipelinen-Format mit #-Headern),
wandelt ins CSV-Format der rezepte-Integration (config/rezepte/preise/*.csv)
und legt die Datei per SSH (sudo -n tee) in /config/rezepte/preise/marktpreise.csv ab.
Die Integration bemerkt die neue Datei selbst (mtime-Stempel), kein HA-Restart.

Aufruf: python3 ha_preise_import.py   (stdout geht ins samstagslauf.log)
"""
import csv
import hashlib
import io
import subprocess
import sys
from datetime import date
from pathlib import Path

SYNC_CSV = Path("/opt/data/Apps/RezepteApp-Sync/marktpreise.csv")
SSH = ["ssh", "-p", "22222", "-i", "/opt/data/.ssh/id_ed25519",
       "-o", "StrictHostKeyChecking=accept-new",
       "hassio@192.168.178.43"]
ZIEL_REMOTE = "/config/rezepte/preise/marktpreise.csv"

MARKT_NAMEN = {
    "lidl": "Lidl", "netto": "Netto", "aldi_nord": "Aldi Nord",
    "rewe": "Rewe", "penny": "Penny", "edeka": "Edeka", "kaufland": "Kaufland",
}

SPALTEN = ["zutat", "markt", "artikel", "preis", "aktualisiert_am", "menge",
           "einheit", "packung", "normalpreis", "angebot_bis", "hinweis",
           "kategorie", "quelle"]


def lies_sync() -> tuple[dict[str, str], list[dict]]:
    """-> ({markt: gueltig_bis YYYY-MM-DD}, [Datenzeilen])"""
    bis, zeilen, section = {}, [], "statisch"
    for roh in SYNC_CSV.read_text(encoding="utf-8").splitlines():
        roh = roh.strip()
        if not roh:
            continue
        parts = roh.split(";")
        if roh.startswith("#"):
            kopf = roh.lstrip("# ").split()
            if len(kopf) >= 4 and kopf[0] == "MARKT":
                bis[kopf[1]] = kopf[3]
            elif "SECTION" in kopf:
                section = kopf[kopf.index("SECTION") + 1]
            continue
        if parts[0].lower() == "zutat":
            continue
        if len(parts) < 6:
            continue
        zutat, markt, artikel, preis, menge, einheit = parts[:6]
        zeilen.append({
            "zutat": zutat.strip(), "markt": markt.strip(),
            "artikel": artikel.strip(), "preis": preis.strip(),
            "menge": menge.strip(), "einheit": einheit.strip().lower(),
            "section": section,
        })
    return bis, zeilen


def baue_ha_csv(zeilen: list[dict], bis_map: dict[str, str]) -> bytes:
    heute = date.today().strftime("%d.%m.%Y")
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=SPALTEN, delimiter=";", lineterminator="\r\n")
    w.writeheader()
    # Basis: statische Regalpreise je (Zutat, Markt, Einheit) — dient als
    # Normalpreis, sobald ein Angebot abgelaufen ist.
    basis: dict[tuple[str, str, str], tuple[float, float]] = {}
    for z in zeilen:
        if z["section"] != "statisch":
            continue
        try:
            bp, bm = float(z["preis"].replace(",", ".")), float(z["menge"].replace(",", "."))
        except ValueError:
            continue
        if bp > 0 and bm > 0:
            basis[(z["zutat"].casefold(), z["markt"], z["einheit"])] = (bp, bm)
    gueltig = {m: (
        f"{d[8:10]}.{d[5:7]}.{d[0:4]}"  # YYYY-MM-DD -> DD.MM.YYYY
        if (d := bis_map.get(m)) else "")
        for m in MARKT_NAMEN}
    n = 0
    n_np = 0
    for z in zeilen:
        markt_name = MARKT_NAMEN.get(z["markt"], z["markt"].capitalize() or "")
        try:
            preis = float(z["preis"].replace(",", "."))
            menge = float(z["menge"].replace(",", "."))
        except ValueError:
            continue
        if preis <= 0 or menge <= 0:
            continue
        normalpreis = ""
        if z["section"] == "offerte":
            b = basis.get((z["zutat"].casefold(), z["markt"], z["einheit"]))
            if b:
                # Regalpreis auf die Angebotspackung hochgerechnet,
                # damit der Rueckfallpreis je Mengeneinheit stimmt.
                normalpreis = f"{b[0] * menge / b[1]:.2f}".replace(".", ",")
        angebot_bis = gueltig.get(z["markt"], "") if z["section"] == "offerte" else ""
        w.writerow({
            "zutat": z["zutat"],
            "markt": markt_name,
            "artikel": z["artikel"],
            "preis": f"{preis:.2f}".replace(".", ","),
            "aktualisiert_am": heute,
            "menge": f"{menge:g}",
            "einheit": z["einheit"],
            "packung": f"{menge:g} {z['einheit']}",
            "normalpreis": normalpreis,
            "angebot_bis": angebot_bis,
            "hinweis": "Angebot" if angebot_bis else "",
            "kategorie": "",
            "quelle": "",
        })
        n += 1
        if normalpreis:
            n_np += 1
    out = buf.getvalue()
    print(f"HA-CSV gebaut: {n} Zeilen aus {len(zeilen)} Sync-Zeilen "
          f"(Normalpreis gefuellt: {n_np} Angebotszeilen)")
    return out.encode("utf-8-sig")


def hochladen(daten: bytes) -> None:
    r1 = subprocess.run(SSH + ["sudo", "-n", "tee", ZIEL_REMOTE],
                        input=daten, capture_output=True)
    if r1.returncode != 0:
        raise RuntimeError(f"ssh tee failed: {r1.stderr.decode(errors='ignore')[:300]}")
    chk = subprocess.run(["md5sum"], input=daten, capture_output=True)
    lokal = chk.stdout.decode().split()[0]
    r2 = subprocess.run(SSH + [f"md5sum {ZIEL_REMOTE}"], capture_output=True, text=True)
    remote = r2.stdout.strip().split()[0]
    if remote and remote == lokal:
        print(f"Upload OK: {ZIEL_REMOTE} — MD5 stimmt überein ({lokal[:10]}…)")
    else:
        raise RuntimeError(f"MD5-Mismatch lokal={lokal} remote={remote or '?'}")


def main():
    if not SYNC_CSV.exists():
        print(f"FEHLER: {SYNC_CSV} fehlt"); return 1
    bis, zeilen = lies_sync()
    if not zeilen:
        print("FEHLER: keine Datenzeilen gelesen"); return 1
    daten = baue_ha_csv(zeilen, bis)
    hochladen(daten)
    # Sichtbarkeits-Trigger: mtime der übrigen CSVs unangetastet lassen —
    # neue Datei reicht, Stempelvergleich greift (heute+mtimes+sizes).
    return 0


if __name__ == "__main__":
    sys.exit(main())
