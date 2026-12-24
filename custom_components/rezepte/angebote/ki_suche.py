"""Angebote über die KI des Nutzers.

Die Integration ruft selbst keine Seiten der Supermärkte ab und bringt keine Preise mit. Wer möchte, gibt frei, dass
die eigene KI (ai_task) nach Angeboten sucht. Dafür muss sie im Internet suchen können. Damit keine erfundenen Preise
im Plan landen, zählt ein Angebot nur mit Preis, Zeitraum und Adresse der Seite, auf der es steht.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any
from urllib.parse import urlsplit

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from ..const import CONF_PREISE_FREIGABE, DOMAIN
from ..erkennen import frage_ki
from .eigene import tag_aus
from .modell import Angebot, Standort, preis_aus
from .quelle import AngebotsQuelle, KeineAngebote

SPEICHER = f"{DOMAIN}.ki_angebote"
DATA_SPEICHER = f"{DOMAIN}_ki_angebote"
FRISCH = timedelta(days=6)  # so lange gilt eine Suche; sonntags wird neu gesucht
MAX_ANGEBOTE = 120
MAX_TAGE = 21  # ein Prospekt gilt höchstens so lange, sonst stimmt das Datum nicht
VORAUS = timedelta(days=14)
GESPERRT = ("supermarktcheck.de",)  # hat der Nutzung seiner Preise widersprochen
HINWEIS = "laut KI"
REGELN = (
    "Suche dafür JETZT im Internet. Nimm nur frei zugängliche Seiten, umgehe keine Sperren und nutze nicht "
    f"{', '.join(GESPERRT)}. Gib nur an, was wirklich auf einer Seite steht, die du gerade gelesen hast, mit ihrer "
    "vollständigen Adresse in quelle. NICHTS aus dem Gedächtnis, nichts schätzen, nichts erfinden. Kannst du nicht im "
    "Internet suchen oder findest nichts, antworte mit einer leeren Liste – das ist richtig und erwünscht."
)


def freigegeben(hass: HomeAssistant) -> bool:
    """Hat der Nutzer erlaubt, dass seine KI nach Preisen sucht?"""
    return any({**e.data, **e.options}.get(CONF_PREISE_FREIGABE) for e in hass.config_entries.async_entries(DOMAIN))


def beleg(x: Any) -> str:
    """Adresse der Seite, wenn sie brauchbar aussieht, sonst ''."""
    try:
        teile = urlsplit(str(x or "").strip())
        host = (teile.hostname or "").lower()
    except ValueError:
        return ""
    if teile.scheme not in ("http", "https") or "." not in host or any(host == g or host.endswith("." + g) for g in GESPERRT):
        return ""
    return teile.geturl()


def anweisung(name: str, plz: str | None, heute: date) -> str:
    ort = f" für einen Markt nahe der Postleitzahl {plz}" if plz else ""
    return (
        f"Heute ist der {heute:%d.%m.%Y}. Gesucht sind die aktuellen Prospekt-Angebote von {name} in Deutschland{ort}, "
        f"nur Lebensmittel und Getränke, gültig heute oder ab spätestens {heute + timedelta(days=7):%d.%m.%Y}.\n{REGELN}\n"
        "Felder je Angebot: name (Artikel), marke, menge (Packung, z. B. '500 g', '1 kg', '1 Stück'), preis (Zahl in "
        "Euro), statt (Normalpreis, falls genannt, sonst null), kategorie, gueltig_ab und gueltig_bis (JJJJ-MM-TT), "
        f"hinweis (z. B. 'mit App'), quelle. Höchstens {MAX_ANGEBOTE} Angebote, Grundzutaten zum Kochen zuerst.\n"
        'Antworte NUR mit JSON: {"angebote": [{"name": "", "marke": "", "menge": "", "preis": 0, "statt": null, '
        '"kategorie": "", "gueltig_ab": "", "gueltig_bis": "", "hinweis": "", "quelle": ""}]}'
    )


def auswerten(antwort: dict, markt: str, heute: date) -> list[Angebot]:
    """Nur belegte Angebote mit Preis und glaubhaftem Zeitraum."""
    angebote: dict[tuple, Angebot] = {}
    liste = antwort.get("angebote")
    for x in liste if isinstance(liste, list) else []:
        if not isinstance(x, dict):
            continue
        t = {k: " ".join(str(x.get(k) or "").split()) for k in ("name", "marke", "menge", "kategorie", "hinweis")}
        preis, ab, bis = preis_aus(x.get("preis")), tag_aus(x.get("gueltig_ab")), tag_aus(x.get("gueltig_bis"))
        if not t["name"] or not preis or not beleg(x.get("quelle")) or not ab or not bis:
            continue
        if bis < heute or ab > heute + VORAUS or not 0 <= (bis - ab).days <= MAX_TAGE:
            continue
        statt = preis_aus(x.get("statt"))
        a = Angebot(
            markt, t["name"][:120], preis, marke=t["marke"][:60], menge=t["menge"][:60],
            statt=statt if statt and statt > preis else None, kategorie=t["kategorie"][:60], gueltig_ab=ab,
            gueltig_bis=bis, hinweis=", ".join(h for h in (t["hinweis"][:60], HINWEIS) if h),
        )  # fmt: skip
        angebote.setdefault((a.name.casefold(), a.marke.casefold(), a.menge.casefold(), a.preis, ab), a)
    return list(angebote.values())[:MAX_ANGEBOTE]


async def _speicher(hass: HomeAssistant) -> tuple[Store, dict]:
    if DATA_SPEICHER not in hass.data:
        store: Store = Store(hass, 1, SPEICHER)
        daten = await store.async_load()
        hass.data[DATA_SPEICHER] = (store, daten if isinstance(daten, dict) else {})
    return hass.data[DATA_SPEICHER]


class KiQuelle(AngebotsQuelle):
    """Eine Kette, nach deren Angeboten die KI des Nutzers sucht."""

    def __init__(self, markt: str, name: str) -> None:
        self.markt, self.name = markt, name

    async def hole(
        self, hass: HomeAssistant, standort: Standort, ki: Sequence[str] = (), neu: bool = False
    ) -> list[Angebot]:
        if not freigegeben(hass):
            raise KeineAngebote(
                f"{self.name}: Keine Angebote – die Suche über deine KI ist aus (Konfigurieren → „Haushalt & Angebote“)."
            )
        if not ki:
            raise KeineAngebote(f"{self.name}: Keine Angebote – es ist keine KI eingetragen.")
        store, daten = await _speicher(hass)
        schluessel, heute = f"{self.markt}|{standort.plz or ''}", dt_util.now().date()
        if not neu and (alt := daten.get(schluessel)):
            stand = dt_util.parse_datetime(alt["stand"])
            angebote = [Angebot.aus_dict(a) for a in alt["angebote"]]
            if stand and dt_util.utcnow() - stand < FRISCH and any(a.gueltig_bis and a.gueltig_bis >= heute for a in angebote):
                return angebote
        try:
            antwort = await frage_ki(hass, list(ki), f"Angebote von {self.name}", anweisung(self.name, standort.plz, heute))
        except HomeAssistantError as err:
            raise KeineAngebote(f"{self.name}: Deine KI hat bei der Suche nach Angeboten nicht geantwortet.") from err
        angebote = auswerten(antwort, self.markt, heute)
        if not angebote:
            raise KeineAngebote(
                f"{self.name}: Deine KI hat keine belegten Angebote gefunden. Sie muss dafür im Internet suchen können."
            )
        daten[schluessel] = {"stand": dt_util.utcnow().isoformat(), "angebote": [a.als_dict() for a in angebote]}
        await store.async_save(daten)
        return angebote
