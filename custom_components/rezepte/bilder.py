"""Suchbegriffe für Fotos der Gerichte.

Die Fotos selbst sucht die Karte im Browser bei Wikimedia Commons (freie Lizenzen, kein API-Schlüssel): Anfragen von
Servern lehnt die Suche dort oft als überlastet ab. Im Rezeptkopf steht dafür „Bildsuche: …“, bis die Karte „Bild“ und
„Bildnachweis“ eingetragen hat.
"""

from __future__ import annotations

import re
from typing import Any

FELD_BILD = (
    "- bild_suche: 1–3 Suchbegriffe für ein Foto des FERTIGEN Gerichts bei Wikimedia Commons, vom genauen zum "
    "allgemeinen, je 1–3 Wörter: üblicher englischer Name des Gerichts, ohne Beilagen und Adjektive "
    '(z. B. ["red braised pork", "braised pork belly"] oder ["pea soup"]); bei typisch deutschen Gerichten der '
    "deutsche Name."
)


def begriffe_aus(x: Any, titel: str = "") -> list[str]:
    """Suchbegriffe der KI, zuletzt der Titel des Rezepts."""
    if isinstance(x, str):
        x = x.split(",")
    roh = [*(x if isinstance(x, list) else []), titel]
    sauber = [" ".join(re.sub(r"[^\w\s-]", " ", str(b or "")).split())[:80] for b in roh]
    return list(dict.fromkeys(b for b in sauber if b))[:4]


def bildsuche(x: Any, titel: str = "") -> str:
    """Wert der Kopfzeile „Bildsuche:“, z. B. 'red braised pork, braised pork belly'."""
    return ", ".join(begriffe_aus(x, titel))
