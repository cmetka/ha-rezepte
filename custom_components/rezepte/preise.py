"""Normalpreise für Zutaten, die nicht im Angebot sind – eine kleine Preisdatenbank.

Die Rezepte brauchen mehr als die Angebote: Zwiebeln, Sahne, Nudeln … Damit der Wochenplan jede Zutat mit Preis
zeigt, kennt die Integration für rund 150 übliche Zutaten einen Normalpreis.

- Für jede Zutat steht hier ein Richtwert: ein üblicher Discounter-Normalpreis, von Hand gepflegt.
- Eigene Preise aus rezepte/preise/*.csv haben Vorrang.
- Wer möchte, gibt frei, dass die eigene KI (ai_task) aktuelle Normalpreise im Internet sucht. Gefragt wird nur nach
  Zutaten ohne eigenen Preis, danach alle 4 Wochen im Sonntags-Lauf. Es zählen nur Preise mit Adresse der Seite, die
  ungefähr zum Richtwert passen. Gespeichert wird in .storage (rezepte.preise).
- Die Integration selbst ruft keine Seiten der Supermärkte ab.
- Die KI bekommt die Liste nummeriert (P1, P2 …) und nennt je Zutat nur Nummer und benutzte Menge – den Preis
  rechnet die Integration selbst aus.
"""

from __future__ import annotations

import asyncio
import csv
import io
import logging
import math
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .angebote import MAERKTE, freigegeben
from .angebote.ki_suche import REGELN, beleg
from .angebote.modell import Angebot, euro, preis_aus
from .const import CONF_BEVORZUGT, CONF_MAERKTE, CONF_REIHENFOLGE, DOMAIN, NUR_LISTE
from .erkennen import frage_ki, ki_entitaeten

_LOGGER = logging.getLogger(__name__)

QUELLE = "KI-Suche"
RICHTWERT = "Richtwert"
SPEICHER_SCHLUESSEL = f"{DOMAIN}.preise"
DATA_PREISE = f"{DOMAIN}_preise"
DATA_LISTE = f"{DOMAIN}_preisliste"
ALTER = timedelta(days=28)  # so alt darf die Datenbank werden, bevor der Sonntags-Lauf sie auffrischt
JE_ANFRAGE = 30  # so viele Zutaten bekommt die KI auf einmal
SEKUNDEN_JE_ANFRAGE = 40  # Schätzung für die Restzeit, bis die erste Anfrage gemessen ist
NEUER_VERSUCH = 6 * 3600  # Sekunden: so oft darf die Karte eine erste Suche anstoßen, die nichts gebracht hat
LISTE_STAND = 2  # erhöhen, wenn gespeicherte Preise nicht mehr gelten sollen (2: Suche über die KI)
EINHEIT = {"g": "g", "ml": "ml", "st": "Stück"}


class Zutat(NamedTuple):
    """Eine Zutat der Preisdatenbank."""

    name: str  # so heißt sie für die KI
    richtwert: float  # üblicher Normalpreis der Packung …
    packung: str  # … für diese Packung
    ml_je_g: float | None = None  # Instantbrühe: so viel fertige Brühe ergibt 1 g Pulver


GRUNDZUTATEN: list[Zutat] = [
    # Gemüse, Obst, frische Kräuter
    Zutat("Zwiebeln", 1.79, "2 kg"),
    Zutat("Rote Zwiebeln", 1.29, "1 kg"),
    Zutat("Knoblauch", 1.29, "250 g"),
    Zutat("Kartoffeln", 2.79, "2,5 kg"),
    Zutat("Süßkartoffeln", 2.29, "1 kg"),
    Zutat("Möhren", 1.19, "1 kg"),
    Zutat("Paprika", 1.79, "500 g"),
    Zutat("Tomaten", 1.49, "500 g"),
    Zutat("Cherrytomaten", 1.29, "250 g"),
    Zutat("Salatgurke", 0.79, "1 Stück"),
    Zutat("Zucchini", 1.29, "500 g"),
    Zutat("Aubergine", 0.99, "1 Stück"),
    Zutat("Brokkoli", 1.29, "500 g"),
    Zutat("Blumenkohl", 1.99, "1 Stück"),
    Zutat("Champignons", 1.79, "400 g"),
    Zutat("Lauch (Stange)", 0.89, "1 Stück"),
    Zutat("Frühlingszwiebeln (Bund)", 0.69, "1 Stück"),
    Zutat("Spinat (TK)", 0.99, "450 g"),
    Zutat("Babyspinat", 1.29, "150 g"),
    Zutat("Eisbergsalat", 0.99, "1 Stück"),
    Zutat("Rucola", 0.99, "125 g"),
    Zutat("Hokkaido-Kürbis", 1.99, "1 kg"),
    Zutat("Weißkohl", 0.99, "1 kg"),
    Zutat("Rotkohl (Glas)", 0.99, "700 g"),
    Zutat("Mais (Dose)", 0.79, "285 g"),
    Zutat("Erbsen (TK)", 1.69, "1 kg"),
    Zutat("Grüne Bohnen (TK)", 1.69, "1 kg"),
    Zutat("Kidneybohnen (Dose)", 0.79, "255 g"),
    Zutat("Kichererbsen (Dose)", 0.79, "265 g"),
    Zutat("Rote Linsen", 1.49, "500 g"),
    Zutat("Ingwer", 0.99, "150 g"),
    Zutat("Zitronen", 0.39, "1 Stück"),
    Zutat("Limetten", 0.39, "1 Stück"),
    Zutat("Äpfel", 1.99, "1 kg"),
    Zutat("Bananen", 1.49, "1 kg"),
    Zutat("Avocado", 0.99, "1 Stück"),
    Zutat("Petersilie (Bund)", 0.99, "1 Stück"),
    Zutat("Schnittlauch (Bund)", 0.99, "1 Stück"),
    Zutat("Basilikum (Topf)", 1.49, "1 Stück"),
    Zutat("Suppengrün (Bund)", 1.29, "1 Stück"),
    Zutat("Gemüsemischung (TK)", 1.69, "1 kg"),
    # Milchprodukte, Eier, Käse
    Zutat("Milch", 0.99, "1 l"),
    Zutat("Schlagsahne", 0.89, "200 g"),
    Zutat("Kochsahne", 0.79, "250 ml"),
    Zutat("Schmand", 0.79, "200 g"),
    Zutat("Crème fraîche", 0.99, "200 g"),
    Zutat("Saure Sahne", 0.59, "200 g"),
    Zutat("Naturjoghurt", 0.59, "500 g"),
    Zutat("Griechischer Joghurt", 1.29, "500 g"),
    Zutat("Speisequark", 1.19, "500 g"),
    Zutat("Butter", 1.49, "250 g"),
    Zutat("Eier", 2.49, "10 Stück"),
    Zutat("Frischkäse", 0.99, "200 g"),
    Zutat("Mozzarella", 0.79, "125 g"),
    Zutat("Feta / Hirtenkäse", 1.49, "200 g"),
    Zutat("Gouda", 1.99, "400 g"),
    Zutat("Reibekäse", 1.49, "250 g"),
    Zutat("Parmesan / Hartkäse", 2.49, "150 g"),
    Zutat("Halloumi", 2.29, "225 g"),
    # Fleisch, Wurst, Fisch
    Zutat("Hackfleisch gemischt", 5.49, "800 g"),
    Zutat("Rinderhackfleisch", 5.49, "500 g"),
    Zutat("Schweinehackfleisch", 3.49, "800 g"),
    Zutat("Hähnchenbrustfilet", 4.99, "600 g"),
    Zutat("Hähnchenkeulen", 3.99, "1 kg"),
    Zutat("Putenbrust", 6.49, "500 g"),
    Zutat("Schweineschnitzel", 4.49, "500 g"),
    Zutat("Schweinefilet", 7.59, "1 kg"),
    Zutat("Schweinegeschnetzeltes", 4.99, "500 g"),
    Zutat("Hähnchengeschnetzeltes", 4.99, "400 g"),
    Zutat("Rindergulasch", 7.79, "500 g"),
    Zutat("Schweinegulasch", 4.99, "1 kg"),
    Zutat("Speckwürfel", 1.99, "125 g"),
    Zutat("Bacon", 1.39, "150 g"),
    Zutat("Kochschinken", 1.59, "150 g"),
    Zutat("Salami", 1.29, "200 g"),
    Zutat("Bratwurst", 3.49, "400 g"),
    Zutat("Wiener Würstchen", 2.49, "400 g"),
    Zutat("Lachsfilet (TK)", 3.99, "250 g"),
    Zutat("Seelachsfilet (TK)", 6.59, "1 kg"),
    Zutat("Thunfisch (Dose)", 1.29, "185 g"),
    Zutat("Fischstäbchen", 2.49, "450 g"),
    Zutat("Garnelen (TK)", 2.59, "225 g"),
    Zutat("Tofu", 1.99, "400 g"),
    # Nudeln, Reis, Getreide, Brot, Teig
    Zutat("Spaghetti", 0.69, "500 g"),
    Zutat("Penne", 0.69, "500 g"),
    Zutat("Fusilli", 0.69, "500 g"),
    Zutat("Bandnudeln", 1.19, "500 g"),
    Zutat("Lasagneplatten", 0.99, "500 g"),
    Zutat("Spätzle", 1.69, "500 g"),
    Zutat("Gnocchi", 0.99, "500 g"),
    Zutat("Tortellini", 1.49, "300 g"),
    Zutat("Langkornreis", 1.49, "1 kg"),
    Zutat("Basmatireis", 2.49, "1 kg"),
    Zutat("Risottoreis", 1.49, "500 g"),
    Zutat("Couscous", 1.19, "500 g"),
    Zutat("Bulgur", 1.29, "500 g"),
    Zutat("Haferflocken", 0.69, "500 g"),
    Zutat("Weizenmehl", 0.59, "1 kg"),
    Zutat("Paniermehl", 0.79, "400 g"),
    Zutat("Speisestärke", 0.79, "400 g"),
    Zutat("Toastbrot", 1.19, "500 g"),
    Zutat("Brötchen (Aufbacken)", 0.59, "300 g"),
    Zutat("Baguette", 0.65, "250 g"),
    Zutat("Tortilla-Wraps", 1.69, "496 g"),
    Zutat("Blätterteig", 0.95, "275 g"),
    Zutat("Pizzateig", 1.29, "550 g"),
    Zutat("Pommes frites (TK)", 1.59, "1 kg"),
    # Vorrat, Konserven, Saucen
    Zutat("Passierte Tomaten", 0.59, "500 g"),
    Zutat("Gehackte Tomaten (Dose)", 0.69, "400 g"),
    Zutat("Tomatenmark", 0.89, "200 g"),
    Zutat("Kokosmilch", 1.19, "400 ml"),
    Zutat("Gemüsebrühe", 0.99, "126 g", 50),
    Zutat("Hühnerbrühe", 0.99, "126 g", 50),
    Zutat("Olivenöl", 5.49, "750 ml"),
    Zutat("Speiseöl (Raps/Sonnenblume)", 1.69, "1 l"),
    Zutat("Balsamico", 1.49, "500 ml"),
    Zutat("Essig", 0.59, "1 l"),
    Zutat("Senf", 0.59, "250 ml"),
    Zutat("Ketchup", 0.79, "500 ml"),
    Zutat("Mayonnaise", 1.29, "500 ml"),
    Zutat("Sojasauce", 1.49, "250 ml"),
    Zutat("Pesto", 0.99, "190 g"),
    Zutat("Honig", 3.29, "500 g"),
    Zutat("Zucker", 0.99, "1 kg"),
    Zutat("Puderzucker", 0.49, "250 g"),
    Zutat("Vanillezucker", 0.39, "120 g"),
    Zutat("Backpulver", 0.45, "150 g"),
    Zutat("Trockenhefe", 0.49, "42 g"),
    Zutat("Backkakao", 1.49, "250 g"),
    Zutat("Zartbitterschokolade", 0.89, "100 g"),
    Zutat("Gewürzgurken", 1.29, "360 g"),
    Zutat("Oliven", 1.29, "170 g"),
    Zutat("Walnüsse", 1.99, "200 g"),
    Zutat("Mandeln", 2.49, "200 g"),
    Zutat("Erdnüsse", 0.79, "200 g"),
    Zutat("Rosinen", 1.29, "250 g"),
    # Gewürze
    Zutat("Salz", 0.29, "500 g"),
    Zutat("Pfeffer", 0.85, "50 g"),
    Zutat("Paprikapulver", 0.75, "50 g"),
    Zutat("Currypulver", 0.75, "45 g"),
    Zutat("Oregano", 0.75, "12 g"),
    Zutat("Thymian", 0.75, "20 g"),
    Zutat("Kräuter der Provence", 0.75, "20 g"),
    Zutat("Zimt", 0.99, "68 g"),
    Zutat("Muskat", 0.99, "30 g"),
    Zutat("Chiliflocken", 0.99, "40 g"),
    Zutat("Kreuzkümmel", 0.99, "40 g"),
    Zutat("Knoblauchgranulat", 0.95, "90 g"),
    # Wein zum Kochen
    Zutat("Weißwein", 2.49, "750 ml"),
    Zutat("Rotwein", 2.49, "750 ml"),
]  # fmt: skip
NAMEN = {z.name: z for z in GRUNDZUTATEN}


@dataclass(frozen=True)
class Grundpreis:
    """Normalpreis einer Zutat: so viel kostet die günstigste übliche Packung."""

    name: str  # „Zwiebeln“ – so heißt die Zutat für die KI
    artikel: str  # „Speisezwiebeln 2 kg“ – der Artikel der Quelle
    preis: float  # Packungspreis (Normalpreis) in Euro
    menge: float  # Packungsinhalt in g, ml oder Stück
    einheit: str  # "g" | "ml" | "st"
    packung: str  # „2 kg“
    quelle: str = QUELLE  # „KI-Suche“, Markt der eigenen Liste oder „Richtwert“

    @property
    def je_einheit(self) -> float:
        return self.preis / self.menge

    def als_dict(self) -> dict:
        return {k: getattr(self, k) for k in ("name", "artikel", "preis", "menge", "einheit", "packung", "quelle")}

    @classmethod
    def aus_dict(cls, d: dict) -> Grundpreis:
        g = cls(str(d["name"]), str(d["artikel"]), float(d["preis"]), float(d["menge"]), str(d["einheit"]),
                str(d.get("packung") or ""), str(d.get("quelle") or QUELLE))  # fmt: skip
        if g.preis <= 0 or g.menge <= 0 or g.einheit not in EINHEIT:
            raise ValueError(g)
        return g


# ---------- Mengen und Grundpreise aus Text ----------

_ZAHL = r"(\d+(?:[.,]\d+)?)"
_EINHEIT = r"(kg|kilogramm|gramm|g|liter|l|ml|cl)\b"
_FAKTOR = {
    "kg": (1000, "g"), "kilogramm": (1000, "g"), "g": (1, "g"), "gramm": (1, "g"),
    "l": (1000, "ml"), "liter": (1000, "ml"), "ml": (1, "ml"), "cl": (10, "ml"),
}  # fmt: skip
_STUECK = r"(?:st\b\.?|stück|stk\b\.?|stck\b\.?)"


def _zahl(x: str) -> float:
    return float(x.replace(",", "."))


def _klein(text: str) -> str:
    """Kleinschreibung, geschützte Leerzeichen weg und Tausenderpunkte raus: 'je 1.000 g' -> 'je 1000 g'."""
    t = (text or "").lower().replace("\u00a0", " ")
    return re.sub(r"(?<![\d.,])(\d{1,3})\.(\d{3})(?![\d.,])", r"\1\2", t)


def menge_aus(text: str) -> tuple[float, str] | None:
    """Packungsinhalt aus Text: '400-g-Pckg.' -> (400, 'g'), '6 x 1,5 l' -> (9000, 'ml'), '10er-Packung' -> (10, 'st')."""
    t = _klein(text)
    if m := re.search(_ZAHL + r"\s*[x×]\s*" + _ZAHL + r"\s*-?\s*" + _EINHEIT, t):
        faktor, einheit = _FAKTOR[m[3]]
        wert = _zahl(m[1]) * _zahl(m[2]) * faktor
    elif m := re.search(_ZAHL + r"\s*-?\s*" + _EINHEIT, t):
        faktor, einheit = _FAKTOR[m[2]]
        wert = _zahl(m[1]) * faktor
    elif m := re.search(_ZAHL + r"\s*-?\s*" + _STUECK + r"|(\d+)er[- ]?(?:packung|pack|pckg|schale)", t):
        wert, einheit = _zahl(m[1] or m[2]), "st"
    elif re.search(r"(^|[\s,])(je\s+)?(stück|bund|schale|netz|topf)\b", t):
        wert, einheit = 1.0, "st"
    else:
        return None
    return (wert, einheit) if wert > 0 else None


def grundpreis_aus(text: str) -> tuple[float, str] | None:
    """Preis je g, ml oder Stück: '3,45 €/1 kg' -> (0.00345, 'g'), '1 kg = 8,00 €' -> (0.008, 'g')."""
    t = _klein(text)
    if m := re.search(_ZAHL + r"\s*€?\s*/\s*(\d+(?:[.,]\d+)?)?\s*(kg|g|l|ml|stück|st)\b", t):
        preis, menge = _zahl(m[1]), _zahl(m[2]) if m[2] else 1.0
        if m[3] in ("stück", "st"):
            return preis / menge, "st"
        faktor, einheit = _FAKTOR[m[3]]
        return preis / (menge * faktor), einheit
    if m := re.search(_ZAHL + r"\s*(kg|g|l|ml)\s*(?:preis)?\s*=\s*" + _ZAHL, t):
        faktor, einheit = _FAKTOR[m[2]]
        return _zahl(m[3]) / (_zahl(m[1]) * faktor), einheit
    return None


def angebot_je_einheit(a: Angebot) -> tuple[float, str] | None:
    """Preis eines Angebots je g, ml oder Stück – aus der Packungsgröße, sonst aus dem Grundpreis."""
    if packung := menge_aus(a.menge):
        return a.preis / packung[0], packung[1]
    if "je kg" in f"{a.hinweis} {a.menge}".lower():
        return a.preis / 1000, "g"
    return grundpreis_aus(a.grundpreis)


# ---------- Datenbank bauen ----------


def _text(x: Any) -> str:
    return " ".join(str(x or "").split())


def packung_text(menge: float, einheit: str) -> str:
    """(1500, 'ml') -> '1,5 l', (126, 'g') -> '126 g', (18, 'st') -> '18 Stück'."""
    if einheit in ("g", "ml") and menge >= 1000:
        menge, einheit = menge / 1000, {"g": "kg", "ml": "l"}[einheit]
    return f"{menge:g} {EINHEIT.get(einheit, einheit)}".replace(".", ",")


def _umrechnen(z: Zutat, menge: float, einheit: str, packung: str) -> tuple[float, str, str]:
    """Instantbrühe: Gramm Pulver -> Milliliter fertige Brühe."""
    if z.ml_je_g and einheit == "g":
        ml = menge * z.ml_je_g
        return ml, "ml", f"{packung} (ergibt ca. {packung_text(round(ml, -2), 'ml')})"
    return menge, einheit, packung


def richtwerte() -> dict[str, Grundpreis]:
    """Die von Hand gepflegten Richtwerte – für jede Zutat einer."""
    werte: dict[str, Grundpreis] = {}
    for z in GRUNDZUTATEN:
        if inhalt := menge_aus(z.packung):
            menge, einheit, packung = _umrechnen(z, *inhalt, z.packung)
            werte[z.name] = Grundpreis(z.name, z.name, z.richtwert, menge, einheit, packung, RICHTWERT)
    return werte


def anweisung(zutaten: list[Zutat], markt: str) -> str:
    """Auftrag an die KI des Nutzers: belegte Normalpreise suchen."""
    liste = "\n".join(f"{i} | {z.name} | {z.packung}" for i, z in enumerate(zutaten, 1))
    return (
        f"Gesucht sind aktuelle Normalpreise (keine Angebote) von Lebensmitteln in Deutschland, am besten bei {markt}, "
        f"sonst bei einem anderen Discounter: je Zutat die günstigste übliche Packung.\n{REGELN}\n"
        "Felder je Preis: nr (Nummer aus der Liste), artikel, packung (z. B. '500 g', '1 l', '10 Stück'), preis (Zahl in "
        "Euro), quelle. Zutaten ohne gefundenen Preis weglassen.\n"
        'Antworte NUR mit JSON: {"preise": [{"nr": 1, "artikel": "", "packung": "", "preis": 0, "quelle": ""}]}\n\n'
        f"----- ZUTATEN (Nummer | Zutat | übliche Packung) -----\n{liste}"
    )


def preise_aus_antwort(antwort: dict, zutaten: list[Zutat]) -> dict[str, Grundpreis]:
    """Nur belegte Preise, die ungefähr zum Richtwert passen – die KI kann sich irren."""
    richt, gefunden = richtwerte(), {}
    liste = antwort.get("preise")
    for x in liste if isinstance(liste, list) else []:
        if not isinstance(x, dict) or not str(x.get("nr") or "").strip().isdigit():
            continue
        nr, preis, packung = int(str(x["nr"]).strip()), preis_aus(x.get("preis")), _text(x.get("packung"))[:40]
        inhalt = menge_aus(packung)
        if not 1 <= nr <= len(zutaten) or not preis or not inhalt or not beleg(x.get("quelle")):
            continue
        z = zutaten[nr - 1]
        menge, einheit, packung = _umrechnen(z, *inhalt, packung)
        g = Grundpreis(z.name, _text(x.get("artikel"))[:80] or z.name, preis, round(menge, 3), einheit, packung)
        r = richt[z.name]
        if g.einheit == r.einheit and 0.3 <= g.je_einheit / r.je_einheit <= 3:
            gefunden[z.name] = g
    return gefunden


async def abrufen(
    hass: HomeAssistant,
    ki: list[str],
    markt: str,
    zutaten: list[Zutat],
    fortschritt: Callable[[int, int], None] | None = None,
) -> dict[str, Grundpreis]:
    """Die KI des Nutzers nach Normalpreisen fragen, JE_ANFRAGE Zutaten auf einmal. Findet sie nichts, hört es auf."""
    teile = [zutaten[i : i + JE_ANFRAGE] for i in range(0, len(zutaten), JE_ANFRAGE)]
    gefunden: dict[str, Grundpreis] = {}
    for i, teil in enumerate(teile, 1):
        try:
            neu = preise_aus_antwort(await frage_ki(hass, ki, "Normalpreise", anweisung(teil, markt)), teil)
        except HomeAssistantError as err:
            _LOGGER.debug("Normalpreise: %s", err)
            break
        if not neu:  # kein Internet oder nichts Belegtes: weitere Anfragen kosten nur
            break
        gefunden |= neu
        if fortschritt:
            fortschritt(i, len(teile))
    return gefunden


# ---------- Speicher und Lauf ----------


def _aus_liste(eintraege: Any) -> dict[str, Grundpreis]:
    preise: dict[str, Grundpreis] = {}
    for d in eintraege if isinstance(eintraege, list) else []:
        try:
            g = Grundpreis.aus_dict(d)
        except (KeyError, TypeError, ValueError):
            continue
        if g.name in NAMEN and g.quelle == QUELLE:  # Preise früherer Quellen nicht weiterverwenden
            preise[g.name] = g
    return preise


async def _laden(hass: HomeAssistant) -> dict:
    """{'stand', 'abgerufen', 'store', 'lauf'} – die Preise aus der KI-Suche."""
    if (d := hass.data.get(DATA_PREISE)) is not None:
        return d
    store: Store = Store(hass, 1, SPEICHER_SCHLUESSEL)
    gespeichert = await store.async_load() or {}
    stand, abgerufen = "", {}
    if isinstance(gespeichert, dict) and gespeichert.get("liste") == LISTE_STAND:
        abgerufen = _aus_liste(gespeichert.get("preise"))
        stand = str(gespeichert.get("stand") or "") if abgerufen else ""
    d = {"stand": stand, "abgerufen": abgerufen, "store": store, "lauf": None, "versuch": None}
    hass.data[DATA_PREISE] = d
    if abgerufen and len(abgerufen) < len(gespeichert["preise"]):  # Aussortiertes auch aus der Datei löschen
        await _speichern(d)
    return d


async def _speichern(d: dict) -> None:
    await d["store"].async_save(
        {"liste": LISTE_STAND, "stand": d["stand"], "preise": [g.als_dict() for g in d["abgerufen"].values()]}
    )


# ---------- Eigene Preisliste aus CSV ----------

MEINE_QUELLE = "Meine Liste"


def _datum(x: str) -> date | None:
    try:
        return datetime.strptime(x.strip(), "%d.%m.%Y").date()
    except ValueError:
        return None


def _positiv(x: Any) -> float | None:
    try:
        wert = _zahl(_text(x).replace("€", "").strip())
    except ValueError:
        return None
    return wert if 0 < wert < float("inf") else None


class _Zeile(NamedTuple):
    """Eine Zeile der eigenen Liste mit dem, was die Auswahl wissen muss."""

    markt: str  # "" = Richtwert
    preis: Grundpreis
    angebot: bool  # läuft heute
    eigen: bool  # von Hand gepflegt (quelle = Liste): davon darf es je Zutat und Markt mehrere geben
    kategorie: str


def _csv_zeilen(text: str, heute: date) -> dict[str, list[_Zeile]]:
    """CSV -> {Zutat: Zeilen}. Abgelaufene Angebote zählen zum Normalpreis.

    Auch Zutaten, die nicht in GRUNDZUTATEN stehen, werden übernommen. Zeilen ohne Preis oder Menge fallen weg.
    """
    liste: dict[str, list[_Zeile]] = {}
    for zeile in csv.DictReader(io.StringIO(text), delimiter=";"):
        name = " ".join(_text(zeile.get("zutat")).split())[:80]
        preis = _positiv(zeile.get("preis"))
        bis = _datum(_text(zeile.get("angebot_bis")))
        if bis and bis < heute:
            preis = _positiv(zeile.get("normalpreis")) or preis
        if not name or not preis:
            continue
        artikel = _text(zeile.get("artikel")).strip() or name
        packung_roh = _text(zeile.get("packung")).strip()
        menge_roh, einheit_roh = _positiv(zeile.get("menge")), _text(zeile.get("einheit")).strip().lower()
        inhalt = (menge_roh, einheit_roh) if menge_roh and einheit_roh in EINHEIT else (
            menge_aus(packung_roh) or menge_aus(artikel))
        if inhalt is None:
            continue
        menge, einheit, packung = inhalt[0], inhalt[1], packung_roh or packung_text(*inhalt)
        if name in NAMEN:
            menge, einheit, packung = _umrechnen(NAMEN[name], menge, einheit, packung)
        markt = " ".join(_text(zeile.get("markt")).split())
        g = Grundpreis(name, artikel, round(preis, 2), round(menge, 3), einheit, packung, markt or RICHTWERT)
        liste.setdefault(name, []).append(_Zeile(
            markt, g, bool(bis and bis >= heute), _text(zeile.get("quelle")).strip().casefold() == "liste",
            _text(zeile.get("kategorie"))))
    return liste


def _bester_eigener(zeilen: list[_Zeile], richt: Grundpreis | None) -> Grundpreis | None:
    """Aus mehreren Listenpreisen den, der dem Richtwert am nächsten kommt; ganz Unpassendes zählt nicht.

    Lässt sich keiner je Einheit vergleichen (300 g Brötchen, Richtwert für 4 Stück), entscheidet der Packungspreis."""
    if not zeilen:
        return None
    if richt is None:
        return min((z.preis for z in zeilen), key=lambda g: g.je_einheit)
    je: list[tuple[float, Grundpreis]] = []
    packung: list[tuple[float, Grundpreis]] = []
    for z in zeilen:
        g, einheiten = z.preis, {z.preis.einheit, richt.einheit}
        if len(einheiten) == 1 or (einheiten == {"g", "ml"} and z.kategorie.startswith("Milchprodukte")):
            if 0.3 <= (v := g.je_einheit / richt.je_einheit) <= 2.5:
                je.append((abs(math.log(v)), g))
        elif "st" in einheiten and 0.5 <= (v := g.preis / richt.preis) <= 2:
            packung.append((abs(math.log(v)), g))
    treffer = je or packung
    return min(treffer, key=lambda x: x[0])[1] if treffer else None


def _auswahl(zeilen: list[_Zeile]) -> dict[str, Grundpreis]:
    """Je Markt ein Preis: laufendes Angebot, sonst eigener Listenpreis, sonst der Preis der App. "" = Richtwert."""
    je_markt: dict[str, Grundpreis] = {}
    for markt in dict.fromkeys(["", *(z.markt for z in zeilen)]):
        hier = [z for z in zeilen if z.markt == markt]
        guenstigster = lambda x: min((z.preis for z in x), key=lambda g: g.je_einheit, default=None)  # noqa: E731
        eigene = [] if not markt else [z for z in hier if z.eigen and not z.angebot]
        if g := (guenstigster([z for z in hier if z.angebot]) or _bester_eigener(eigene, je_markt.get(""))
                 or guenstigster([z for z in hier if not markt or not z.eigen])):
            je_markt[markt] = g
    return je_markt


def _csv_lesen(ordner: Path, stempel: tuple | None, heute: date) -> tuple[tuple, dict | None]:
    """Alle CSVs im Ordner lesen, wenn sich etwas geändert hat (sonst None). Läuft im Hintergrund-Thread."""
    dateien = sorted(ordner.glob("*.csv")) if ordner.is_dir() else []
    neu = (heute, *((d.name, d.stat().st_mtime_ns, d.stat().st_size) for d in dateien))
    if neu == stempel:
        return neu, None
    alle: dict[str, list[_Zeile]] = {}
    for datei in dateien:
        try:
            zeilen = _csv_zeilen(datei.read_text(encoding="utf-8-sig"), heute)
        except (OSError, UnicodeDecodeError, csv.Error) as err:
            _LOGGER.warning("Eigene Preisliste %s nicht lesbar: %s", datei.name, err)
            continue
        for name, z in zeilen.items():
            alle.setdefault(name, []).extend(z)
    return neu, {name: je_markt for name, z in alle.items() if (je_markt := _auswahl(z))}


async def eigene_liste(hass: HomeAssistant) -> dict[str, dict[str, Grundpreis]]:
    """Die CSVs aus config/rezepte/preise/ – neu gelesen nach jeder Änderung und an jedem neuen Tag."""
    d = hass.data.setdefault(DATA_LISTE, {"stempel": None, "liste": {}})
    ordner = Path(hass.config.path("rezepte", "preise"))
    try:
        stempel, liste = await hass.async_add_executor_job(_csv_lesen, ordner, d["stempel"], dt_util.now().date())
    except OSError as err:
        _LOGGER.warning("Eigene Preisliste nicht lesbar: %s", err)
        return d["liste"]
    d["stempel"] = stempel
    if liste is not None:
        d["liste"] = liste
        if liste:
            _LOGGER.info("Eigene Preisliste: %s Zutaten eingelesen", len(liste))
    return d["liste"]


def aus_liste_waehlen(je_markt: dict[str, Grundpreis], maerkte: list[str], reihenfolge: list[str]) -> Grundpreis | None:
    """Preis einer Zutat: erster Markt der Reihenfolge, der sie hat, sonst günstigster gewählter Markt, sonst Richtwert.

    Ohne gewählte Märkte zählen alle. Marktnamen ohne Rücksicht auf Groß- und Kleinschreibung."""
    nach = {m.casefold(): g for m, g in je_markt.items() if m}
    for m in reihenfolge:
        if g := nach.get(m.casefold()):
            return g
    erlaubt = {m.casefold() for m in maerkte}
    if treffer := [g for m, g in nach.items() if not erlaubt or m in erlaubt]:
        return min(treffer, key=lambda g: g.je_einheit)
    return je_markt.get("")


def rangfolge(cfg: dict) -> list[str]:
    """Kürzel der Märkte nach Wichtigkeit. Abgewählte Märkte zählen nicht, Netto und Edeka (nur Liste) immer."""
    gewaehlt = [m for m in cfg.get(CONF_MAERKTE) or [] if m in MAERKTE]
    rang = cfg.get(CONF_REIHENFOLGE) or [cfg.get(CONF_BEVORZUGT)]
    return [m for m in dict.fromkeys(rang) if m in NUR_LISTE or (m in MAERKTE and (not gewaehlt or m in gewaehlt))]


def markt_wahl(hass: HomeAssistant) -> tuple[list[str], list[str]]:
    """(Namen der gewählten Märkte, Namen der Märkte nach Wichtigkeit)."""
    for e in hass.config_entries.async_entries(DOMAIN):
        cfg = {**e.data, **e.options}
        alle = {**MAERKTE, **NUR_LISTE}
        return [MAERKTE[m] for m in cfg.get(CONF_MAERKTE) or [] if m in MAERKTE], [alle[m] for m in rangfolge(cfg)]
    return [], []


def prospekt_rang(hass: HomeAssistant) -> str:
    """Für die KI: 'Lidl, dann Rewe, dann Aldi Nord' – nur Märkte mit Angeboten."""
    return ", dann ".join(m for m in markt_wahl(hass)[1] if m in MAERKTE.values())


async def grundpreise(hass: HomeAssistant) -> dict[str, Grundpreis]:
    """Die Preise nach Namen: eigene Liste, sonst KI-Suche, sonst Richtwerte."""
    maerkte, reihenfolge = markt_wahl(hass)
    eigene = {n: g for n, je_markt in (await eigene_liste(hass)).items()
              if (g := aus_liste_waehlen(je_markt, maerkte, reihenfolge))}
    return {**richtwerte(), **(await _laden(hass))["abgerufen"], **eigene}


async def _gesucht(hass: HomeAssistant) -> list[Zutat]:
    """Zutaten, für die es keinen eigenen Preis gibt."""
    eigene = await eigene_liste(hass)
    return [z for z in GRUNDZUTATEN if z.name not in eigene]


def _anfragen(zutaten: list[Zutat]) -> int:
    return -(-len(zutaten) // JE_ANFRAGE)


async def auffrischen(hass: HomeAssistant, immer: bool = False) -> bool:
    """Normalpreise über die KI suchen – das erste Mal sofort, danach, wenn sie älter als ALTER sind.

    True, wenn neu gespeichert wurde. Läuft schon eine Suche oder fehlt die Freigabe, passiert nichts.
    """
    d = await _laden(hass)
    stand = dt_util.parse_datetime(d["stand"]) if d["stand"] else None
    if d["lauf"] or not freigegeben(hass) or (not immer and stand and dt_util.utcnow() - stand < ALTER):
        return False
    d["versuch"] = time.monotonic()
    # sofort als laufend melden, noch bevor Dateien gelesen werden
    lauf = d["lauf"] = {"fertig": 0, "gesamt": _anfragen(GRUNDZUTATEN), "start": d["versuch"], "erstmals": not stand}

    def fortschritt(fertig: int, gesamt: int) -> None:
        lauf["fertig"], lauf["gesamt"] = fertig, gesamt

    try:
        if not (zutaten := await _gesucht(hass)):
            return False
        lauf["gesamt"] = _anfragen(zutaten)
        eintrag = hass.config_entries.async_entries(DOMAIN)[0]
        ki = ki_entitaeten({**eintrag.data, **eintrag.options})
        namen, rang = markt_wahl(hass)
        neu = await abrufen(hass, ki, next(iter([*rang, *namen]), "einem Discounter"), zutaten, fortschritt)
        if not neu:
            _LOGGER.info("Normalpreise: Die KI hat keine belegten Preise gefunden – es bleibt beim alten Stand")
            return False
        d["abgerufen"] = {**d["abgerufen"], **neu}
    finally:
        d["lauf"] = None
    d["stand"] = dt_util.utcnow().isoformat()
    await _speichern(d)
    _LOGGER.info("Normalpreise für %s Zutaten über die KI gefunden", len(neu))
    return True


def _rest(lauf: dict) -> int:
    """Geschätzte Sekunden bis zum Ende: aus dem bisherigen Tempo, anfangs aus SEKUNDEN_JE_ANFRAGE."""
    offen = max(0, lauf["gesamt"] - lauf["fertig"])
    tempo = (time.monotonic() - lauf["start"]) / lauf["fertig"] if lauf["fertig"] else SEKUNDEN_JE_ANFRAGE
    return max(1, round(offen * tempo)) if offen else 0


async def status(hass: HomeAssistant, starten: bool = False) -> dict[str, Any]:
    """Für die Karte: Stand der Datenbank und – während eines Abrufs – Fortschritt und Restzeit.

    starten: die erste Suche jetzt anstoßen, wenn es noch keine Preise gibt – nur mit Freigabe und höchstens alle
    NEUER_VERSUCH Sekunden.
    """
    d = await _laden(hass)
    eigene = await eigene_liste(hass)
    freigabe, gesucht = freigegeben(hass), await _gesucht(hass)
    if starten and freigabe and gesucht and not d["stand"] and not d["lauf"] and (
        d["versuch"] is None or time.monotonic() - d["versuch"] > NEUER_VERSUCH
    ):
        d["versuch"] = time.monotonic()
        hass.async_create_background_task(auffrischen(hass), f"{DOMAIN}: Normalpreise suchen")
        await asyncio.sleep(0)  # die Suche meldet sich sofort als laufend
    lauf = d["lauf"]
    return {
        "stand": d["stand"] or None,
        "gefunden": len(d["abgerufen"]),
        "zutaten": len(GRUNDZUTATEN),
        "quelle": QUELLE,
        "liste": len(eigene),  # Zutaten in der eigenen Preisliste (CSV)
        "reihenfolge": markt_wahl(hass)[1],
        "freigabe": freigabe,
        "laeuft": bool(lauf),
        "erstmals": bool(lauf["erstmals"]) if lauf else not d["stand"],
        "fertig": lauf["fertig"] if lauf else 0,
        "gesamt": lauf["gesamt"] if lauf else _anfragen(gesucht),
        "rest": _rest(lauf) if lauf else None,
        "versucht": d["versuch"] is not None,
    }


def nummerieren(preise: dict[str, Grundpreis]) -> dict[str, Grundpreis]:
    """Nummern für die KI: P1, P2 … in der Reihenfolge der Grundzutaten, danach die übrigen der eigenen Liste."""
    namen = [*(n for n in NAMEN if n in preise), *(n for n in preise if n not in NAMEN)]
    return {f"P{i}": preise[n] for i, n in enumerate(namen, 1)}


def zeile(g: Grundpreis) -> str:
    """Für die KI: 'Zwiebeln | 2 kg | 1,79 € | Menge in g'."""
    return f"{g.name} | {g.packung or g.artikel} | {euro(g.preis)} | Menge in {EINHEIT[g.einheit]}"
