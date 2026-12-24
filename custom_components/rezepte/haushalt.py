"""Haushalt: Personen (davon Kinder), Wochenbudget, Küchengeräte und Ernährung.

Standard aus „Konfigurieren → Haushalt“ (oder der Karte), je Aufruf überschreibbar.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .const import (
    CONF_ANZAHL,
    CONF_BUDGET,
    CONF_ERNAEHRUNG,
    CONF_GERAETE,
    CONF_KCAL_TAG,
    CONF_KINDER,
    CONF_KOCHZEIT,
    CONF_OHNE,
    CONF_PERSONEN,
    CONF_SCHWERPUNKTE,
    CONF_ZIEL,
    KCAL_MAX,
    KCAL_MIN,
)

# Schlüssel -> (Name, Symbol)
GERAETE: dict[str, tuple[str, str]] = {
    "herd": ("Herd", "🔥"),
    "backofen": ("Backofen", "♨️"),
    "heissluftfritteuse": ("Heißluftfritteuse", "💨"),
    "mikrowelle": ("Mikrowelle", "📡"),
    "kuechenmaschine": ("Küchenmaschine (Thermomix & Co.)", "🤖"),
    "schnellkochtopf": ("Schnellkochtopf", "⏲️"),
    "grill": ("Grill", "🍖"),
}

# Schlüssel -> (Name, Symbol, Regel für die KI)
ERNAEHRUNG: dict[str, tuple[str, str, str]] = {
    "alles": ("Alles", "🍽️", ""),
    "flexitarisch": ("Flexitarisch", "🥗", "Flexitarisch: überwiegend vegetarisch, Fleisch oder Fisch höchstens in jedem dritten Gericht."),
    "pescetarisch": ("Pescetarisch", "🐟", "Pescetarisch: kein Fleisch; Fisch und Meeresfrüchte sind erlaubt."),
    "vegetarisch": ("Vegetarisch", "🥕", "Vegetarisch: kein Fleisch, kein Fisch."),
    "vegan": ("Vegan", "🌱", "Vegan: keine tierischen Produkte (auch kein Ei, keine Milch, kein Honig)."),
}

SCHWERPUNKTE: dict[str, tuple[str, str, str]] = {
    "keto": ("Keto / Low Carb", "🥑", "Keto/Low Carb: höchstens 25 g Kohlenhydrate pro Portion; kein Brot, keine Nudeln, kein Reis, keine Kartoffeln, kein Zucker."),
    "ballaststoffreich": ("Ballaststoffreich", "🌾", "Ballaststoffreich: mindestens 8 g Ballaststoffe pro Portion (Hülsenfrüchte, Vollkorn, viel Gemüse)."),
    "eiweissreich": ("Eiweißreich / High Protein", "💪", "Eiweißreich: mindestens 30 g Eiweiß pro Portion."),
    "viel_fleisch": ("Viel Fleisch", "🥩", "Fleischbetont: in den meisten Gerichten Fleisch als Hauptzutat."),
    "leicht": ("Leicht", "🪶", "Leicht: höchstens 600 kcal pro Portion."),
    "schnell": ("Schnell", "⚡", "Schnell: höchstens 30 Minuten Gesamtzeit."),
    "kinder": ("Kinderfreundlich", "🧒", "Kinderfreundlich: mild gewürzt, bekannte Zutaten, nichts Scharfes."),
    "vorkochen": (
        "Meal Prep & Vorkochen",
        "📦",
        "Meal Prep: Gerichte, die man an einem Kochtag vorbereitet und portionsweise in Boxen abfüllt. Sie halten "
        "3–4 Tage im Kühlschrank und lassen sich aufwärmen oder kalt essen – nichts, was dabei matschig oder trocken "
        "wird (z. B. Paniertes, angemachter Blattsalat, Spiegelei). Dieselben Grundzutaten dürfen in mehreren Gerichten "
        "vorkommen, damit Packungen aufgebraucht werden. Im Tipp: wie lange es hält und wie man es aufwärmt.",
    ),
}

# Ziele gelten für gesunde Erwachsene; bewusst nur maßvolle Vorgaben
ZIELE: dict[str, tuple[str, str, str]] = {
    "egal": ("Kein Ziel", "🍽️", ""),
    "abnehmen": (
        "Abnehmen",
        "⚖️",
        "Ziel Abnehmen: maßvoll kalorienreduziert und trotzdem sättigend – viel Gemüse, mindestens 30 g Eiweiß pro "
        "Portion, ballaststoffreich, wenig Zucker und versteckte Fette. Keine Crash-Diät, keine Mini-Portionen.",
    ),
    "muskeln": (
        "Muskeln aufbauen / erhalten",
        "💪",
        "Ziel Muskelaufbau und -erhalt: mindestens 35 g Eiweiß pro Portion aus guten Quellen, dazu genug Energie.",
    ),
    "halten": ("Gewicht halten", "🎯", "Ziel Gewicht halten: ausgewogene Gerichte mit Eiweiß, Gemüse und Sattmachern."),
}

OHNE: dict[str, tuple[str, str, str]] = {
    "fisch": ("Fisch", "🐟", "Fisch"),
    "meeresfruechte": ("Meeresfrüchte", "🦐", "Meeresfrüchte (Garnelen, Muscheln, Tintenfisch)"),
    "schwein": ("Schweinefleisch", "🐖", "Schweinefleisch (auch Speck, Schinken, Salami, Gelatine)"),
    "alkohol": ("Alkohol", "🍷", "Alkohol (auch nicht zum Ablöschen)"),
    "laktose": ("Laktose", "🥛", "Laktose (laktosefreie Milchprodukte sind erlaubt)"),
    "gluten": ("Gluten", "🌾", "Gluten (kein Weizen, Dinkel, Roggen, Gerste; glutenfreie Alternativen nehmen)"),
    "nuesse": ("Nüsse", "🥜", "Nüsse und Erdnüsse"),
    "ei": ("Ei", "🥚", "Ei"),
}

# Merkmale, die die KI je Gericht nennt (Schildchen in der Karte) – kurz gehalten
MERKMALE: dict[str, tuple[str, str]] = {
    "schnell": ("Schnell", "⚡"),
    "eiweissreich": ("Eiweißreich", "💪"),
    "keto": ("Low Carb", "🥑"),
    "ballaststoffreich": ("Ballaststoffreich", "🌾"),
    "leicht": ("Leicht", "🪶"),
    "kinder": ("Für Kinder", "🧒"),
    "vorkochen": ("Meal Prep", "📦"),
    "viel_fleisch": ("Fleisch", "🥩"),
    "vegetarisch": ("Vegetarisch", "🥕"),
    "vegan": ("Vegan", "🌱"),
    "eintopf": ("Ein Topf", "🍲"),
}

# Abteilungen im Supermarkt: so sortiert die Einkaufsliste der Karte
ABTEILUNGEN: dict[str, tuple[str, str]] = {
    "obst_gemuese": ("Obst & Gemüse", "🥦"),
    "fleisch_fisch": ("Fleisch & Fisch", "🥩"),
    "kuehlregal": ("Kühlregal", "🧀"),
    "brot": ("Brot & Backwaren", "🥖"),
    "vorrat": ("Vorrat", "🥫"),
    "tiefkuehl": ("Tiefkühl", "🧊"),
    "gewuerze": ("Gewürze, Öl & Saucen", "🧂"),
    "sonstiges": ("Sonstiges", "🛒"),
}

ANTEIL_GERICHT = 0.35  # Anteil einer Hauptmahlzeit am Tagesbedarf
FLEISCHLOS = ("pescetarisch", "vegetarisch", "vegan")
KIND_ANTEIL = 2 / 3  # so viel isst ein Kind im Vergleich zu einem Erwachsenen (grob)
LISTEN_FELDER = (CONF_GERAETE, CONF_SCHWERPUNKTE, CONF_OHNE)


def auswahl() -> dict[str, list[dict[str, str]]]:
    """Alle Wahlmöglichkeiten für die Karte (Schlüssel, Name, Symbol)."""
    return {
        name: [{"id": k, "name": v[0], "icon": v[1]} for k, v in tabelle.items()]
        for name, tabelle in (
            ("geraete", GERAETE),
            ("ernaehrung", ERNAEHRUNG),
            ("schwerpunkte", SCHWERPUNKTE),
            ("ohne", OHNE),
            ("ziele", ZIELE),
            ("merkmale", MERKMALE),
            ("abteilungen", ABTEILUNGEN),
        )
    }


def _ganzzahl(x: Any, kleinste: int, groesste: int) -> int | None:
    try:
        wert = int(float(str(x).replace(",", ".")))
    except ValueError:
        return None
    return wert if kleinste <= wert <= groesste else None


def _liste(x: Any, erlaubt: dict) -> list[str]:
    if isinstance(x, str):
        x = [t.strip() for t in x.split(",")]
    return [k for k in dict.fromkeys(x or []) if k in erlaubt]


@dataclass
class Haushalt:
    """Für wen, mit welchem Budget und womit gekocht wird."""

    personen: int = 2  # alle, die mitessen
    kinder: int = 0  # davon Kinder; mindestens eine Person ist erwachsen
    anzahl: int = 5  # Gerichte pro Woche
    budget: float | None = None  # Euro für alle Gerichte zusammen; None = kein Limit
    geraete: list[str] = field(default_factory=list)  # leer = keine Einschränkung
    ernaehrung: str = "alles"
    schwerpunkte: list[str] = field(default_factory=list)
    ohne: list[str] = field(default_factory=list)
    ziel: str = "egal"
    kcal_tag: int | None = None  # pro Erwachsenem; None = keine Vorgabe
    kochzeit: int | None = None  # höchstens so viele Minuten je Gericht; None = egal

    @classmethod
    def aus(cls, *quellen: dict) -> Haushalt:
        """Die erste Quelle mit einem Wert gewinnt (z. B. Dienstaufruf vor Optionen). Ungültiges wird ignoriert."""

        def wert(key: str) -> Any:
            for q in quellen:
                if q.get(key) is not None:
                    return q[key]
            return None

        std = cls()
        budget: float | None = None
        try:
            budget = float(str(wert(CONF_BUDGET)).replace(",", "."))
        except ValueError:
            pass
        ernaehrung = wert(CONF_ERNAEHRUNG)
        personen = _ganzzahl(wert(CONF_PERSONEN), 1, 12) or std.personen
        h = cls(
            personen=personen,
            kinder=min(_ganzzahl(wert(CONF_KINDER), 0, 11) or 0, personen - 1),
            anzahl=_ganzzahl(wert(CONF_ANZAHL), 1, 7) or std.anzahl,
            budget=round(budget, 2) if budget and budget > 0 else None,
            geraete=_liste(wert(CONF_GERAETE), GERAETE),
            ernaehrung=ernaehrung if ernaehrung in ERNAEHRUNG else std.ernaehrung,
            schwerpunkte=_liste(wert(CONF_SCHWERPUNKTE), SCHWERPUNKTE),
            ohne=_liste(wert(CONF_OHNE), OHNE),
            ziel=ziel if (ziel := wert(CONF_ZIEL)) in ZIELE else std.ziel,
            kcal_tag=_ganzzahl(wert(CONF_KCAL_TAG), KCAL_MIN, KCAL_MAX),
            kochzeit=_ganzzahl(wert(CONF_KOCHZEIT), 10, 240),
        )
        if h.ernaehrung in FLEISCHLOS and "viel_fleisch" in h.schwerpunkte:
            h.schwerpunkte.remove("viel_fleisch")  # widerspricht sich – die Ernährungsform gewinnt
        return h

    @property
    def erwachsene(self) -> int:
        return self.personen - self.kinder

    @property
    def esser(self) -> float:
        """Erwachsenen-Portionen, auf halbe gerundet: Kinder essen weniger."""
        return round((self.erwachsene + self.kinder * KIND_ANTEIL) * 2) / 2

    @property
    def kcal_gericht(self) -> int | None:
        """Richtwert je Hauptmahlzeit und Erwachsenem, auf 10 kcal gerundet."""
        return round(self.kcal_tag * ANTEIL_GERICHT / 10) * 10 if self.kcal_tag else None

    def fuer(self) -> str:
        """'4 Personen (2 Erwachsene, 2 Kinder)' – ohne Kinder nur '2 Personen'."""
        if not self.kinder:
            return "1 Person" if self.personen == 1 else f"{self.personen} Personen"
        erw = "1 Erwachsener" if self.erwachsene == 1 else f"{self.erwachsene} Erwachsene"
        kind = "1 Kind" if self.kinder == 1 else f"{self.kinder} Kinder"
        return f"{self.personen} Personen ({erw}, {kind})"

    def als_dict(self) -> dict:
        return asdict(self)
