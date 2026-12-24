"""Datenmodell der Angebote der Supermärkte."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime


def euro(betrag: float) -> str:
    """1.5 -> '1,50 €'"""
    return f"{betrag:.2f}".replace(".", ",") + " €"


def preis_aus(x: object) -> float | None:
    """Preis aus Text oder Zahl: '4.49²', '1,29 €', 0.99 -> Zahl; Unsinn oder 0 -> None."""
    if isinstance(x, bool) or x is None:
        return None
    m = re.search(r"\d+(?:[.,]\d{1,2})?", str(x))
    if not m:
        return None
    wert = float(m[0].replace(",", "."))
    return round(wert, 2) if 0 < wert < 1000 else None


@dataclass(frozen=True)
class Standort:
    """Wo eingekauft wird – für Ketten mit regionalen Angeboten."""

    plz: str | None = None


@dataclass
class Angebot:
    """Ein Artikel aus dem Prospekt."""

    markt: str  # Schlüssel der Kette, z. B. "penny"
    name: str  # "Hähnchenbrustfilet"
    preis: float  # Angebotspreis in Euro
    marke: str = ""
    menge: str = ""  # "1 kg", "500-g-Packung"
    grundpreis: str = ""  # "1 kg = 7,99 €"
    statt: float | None = None  # Normalpreis, falls die Quelle ihn nennt
    kategorie: str = ""  # Warengruppe der Quelle, z. B. "Fleisch & Wurst"
    gueltig_bis: date | None = None
    bild: str = ""
    gueltig_ab: date | None = None
    hinweis: str = ""  # z. B. "mit Lidl Plus", "Preis je kg", "ab 24.12."

    def zeile(self) -> str:
        """Kurzform für die KI und den Rezepttext: 'Hähnchenbrustfilet (Marke, 1 kg) 7,99 € statt 10,99 €'."""
        extra = ", ".join(x for x in (self.marke, self.menge) if x)
        text = self.name + (f" ({extra})" if extra else "") + " " + euro(self.preis)
        if self.statt and self.statt > self.preis:
            text += f" statt {euro(self.statt)}"
        if self.hinweis:
            text += f" ({self.hinweis})"
        return text

    def als_dict(self) -> dict:
        return {
            "markt": self.markt,
            "name": self.name,
            "preis": self.preis,
            "marke": self.marke,
            "menge": self.menge,
            "grundpreis": self.grundpreis,
            "statt": self.statt,
            "kategorie": self.kategorie,
            "gueltig_bis": self.gueltig_bis.isoformat() if self.gueltig_bis else None,
            "bild": self.bild,
            "gueltig_ab": self.gueltig_ab.isoformat() if self.gueltig_ab else None,
            "hinweis": self.hinweis,
        }

    @classmethod
    def aus_dict(cls, d: dict) -> Angebot:
        """Gegenstück zu als_dict (für den Zwischenspeicher auf der Platte)."""

        def tag(x: str | None) -> date | None:
            return date.fromisoformat(x) if x else None

        return cls(
            markt=d["markt"],
            name=d["name"],
            preis=float(d["preis"]),
            marke=d.get("marke") or "",
            menge=d.get("menge") or "",
            grundpreis=d.get("grundpreis") or "",
            statt=d.get("statt"),
            kategorie=d.get("kategorie") or "",
            gueltig_bis=tag(d.get("gueltig_bis")),
            bild=d.get("bild") or "",
            gueltig_ab=tag(d.get("gueltig_ab")),
            hinweis=d.get("hinweis") or "",
        )


@dataclass
class MarktAngebote:
    """Ergebnis für eine Kette: Angebote oder ein Fehlertext."""

    markt: str
    name: str
    angebote: list[Angebot] = field(default_factory=list)
    stand: datetime | None = None
    fehler: str = ""

    def als_dict(self, mit_angeboten: bool = True) -> dict:
        d: dict = {
            "markt": self.markt,
            "name": self.name,
            "anzahl": len(self.angebote),
            "stand": self.stand.isoformat() if self.stand else None,
            "fehler": self.fehler or None,
        }
        if mit_angeboten:
            d["angebote"] = [a.als_dict() for a in self.angebote]
        return d
