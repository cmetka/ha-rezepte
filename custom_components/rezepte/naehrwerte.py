"""Nährwerte pro Portion: aus der KI-Antwort lesen und als Zeile im Rezeptkopf schreiben."""

from __future__ import annotations

from typing import Any

NAEHRWERTE = {
    "kcal": ("kcal", ""),
    "kohlenhydrate": ("Kohlenhydrate", " g"),
    "eiweiss": ("Eiweiß", " g"),
    "fett": ("Fett", " g"),
    "ballaststoffe": ("Ballaststoffe", " g"),
}
BEZUG = ("Portion", "Stück", "100 g", "100 ml")
KEINE_ANGABE = "keine Angabe"

FELD_NAEHRWERTE = (
    "- naehrwerte: Zahlen für kcal, kohlenhydrate, eiweiss, fett, ballaststoffe (in g). Stehen sie im Rezept, diese "
    "übernehmen und geschaetzt = false. Sonst aus Zutaten und Mengen schätzen und geschaetzt = true. "
    f"je: worauf sich die Zahlen beziehen, eines aus: {', '.join(BEZUG)} – normal 'Portion'; bei Kuchen, Gebäck und "
    "Muffins 'Stück' (übliches Stück, nicht der ganze Kuchen); bei Saucen und Dressings '100 g', bei Getränken "
    "'100 ml'. Fehlt die Portionenzahl, übliche Portionsgrößen annehmen. Nur wenn eine Schätzung unsinnig wäre "
    "(z. B. fast alle Mengen fehlen, Hausmittel): null."
)
JSON_NAEHRWERTE = (
    '"naehrwerte": {"kcal": null, "kohlenhydrate": null, "eiweiss": null, "fett": null, "ballaststoffe": null, '
    '"je": "Portion", "geschaetzt": true}'
)


def _zahl(x: Any) -> int | None:
    try:
        wert = float(str(x).lower().replace(",", ".").replace("kcal", "").replace("g", "").strip())
    except ValueError:
        return None
    return round(wert) if 0 <= wert < 10_000 else None


def naehrwerte_aus(x: Any) -> dict[str, int | None] | None:
    """Zahlen aus der KI-Antwort; None, wenn nichts Brauchbares dabei ist."""
    if not isinstance(x, dict):
        return None
    werte = {k: _zahl(x.get(k)) for k in NAEHRWERTE}
    return werte if any(v is not None for v in werte.values()) else None


def naehrwert_zeile(n: dict[str, int | None]) -> str:
    """'520 kcal · Kohlenhydrate 12 g · Eiweiß 38 g …'"""
    return " · ".join(
        f"{n[k]} kcal" if k == "kcal" else f"{name} {n[k]}{einheit}"
        for k, (name, einheit) in NAEHRWERTE.items()
        if n.get(k) is not None
    )


def kopfwert(x: Any) -> str:
    """Wert der Kopfzeile „Nährwerte:“, z. B. '520 kcal · Fett 20 g · pro Portion (geschätzt)'; '' ohne Angaben."""
    if not (n := naehrwerte_aus(x)):
        return ""
    je = x.get("je") if x.get("je") in BEZUG else "Portion"
    herkunft = "laut Rezept" if x.get("geschaetzt") is False else "geschätzt"
    return f"{naehrwert_zeile(n)} · pro {je} ({herkunft})"


def setze_kopf(text: str, werte: dict[str, str]) -> str:
    """Zeilen 'Schlüssel: Wert' im Kopf (bis zur ersten Leerzeile/Überschrift) setzen, ersetzen oder bei '' entfernen."""
    zeilen = text.split("\n")
    ende = next((i for i, z in enumerate(zeilen) if not z.strip() or z.lstrip().startswith(("#", ">"))), len(zeilen))
    kopf, rest = zeilen[:ende], zeilen[ende:]
    for name, wert in werte.items():
        i = next((i for i, z in enumerate(kopf) if z.strip().lower().startswith(f"{name.lower()}:")), None)
        neu = [f"{name}: {wert}"] if wert else []
        if i is not None:
            kopf[i : i + 1] = neu
        else:
            kopf += neu
    if kopf and rest and rest[0].strip():
        rest.insert(0, "")
    return "\n".join(kopf + rest)


def kopf(text: str, name: str) -> str | None:
    """Wert einer Kopfzeile oder None."""
    for z in text.split("\n"):
        if not z.strip() or z.lstrip().startswith("#"):
            return None
        if z.strip().lower().startswith(f"{name.lower()}:"):
            return z.split(":", 1)[1].strip()
    return None
