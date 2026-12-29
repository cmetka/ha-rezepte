"""Angebote der Supermärkte: aus eigenen Dateien, sonst über die KI des Nutzers. Eingebaute Abrufe gibt es nicht."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from ..const import DOMAIN
from .eigene import eigene_angebote
from .ki_suche import KiQuelle, freigegeben
from .modell import Angebot, MarktAngebote, Standort
from .quelle import AngebotsQuelle, KeineAngebote

__all__ = [
    "MAERKTE",
    "QUELLEN",
    "Angebot",
    "MarktAngebote",
    "Standort",
    "freigegeben",
    "hole_angebote",
    "markt_infos",
    "vorab_lesen",
]

_LOGGER = logging.getLogger(__name__)

# Reihenfolge = Reihenfolge in Einrichtung und Karte
MAERKTE: dict[str, str] = {
    "penny": "Penny",
    "lidl": "Lidl",
    "aldi_nord": "Aldi Nord",
    "aldi_sued": "Aldi Süd",
    "rewe": "Rewe",
    "kaufland": "Kaufland",
    "netto": "Netto",
}
QUELLEN: dict[str, AngebotsQuelle] = {k: KiQuelle(k, n) for k, n in MAERKTE.items()}

CACHE_DAUER = timedelta(hours=6)  # auch für „nichts gefunden“: die KI nicht bei jedem Plan neu fragen
DATA_CACHE = f"{DOMAIN}_angebote"


def markt_infos() -> list[dict]:
    """Für die Karte: alle Ketten."""
    return [{"id": k, "name": n} for k, n in MAERKTE.items()]


async def hole_angebote(
    hass: HomeAssistant, maerkte: list[str], standort: Standort, ki: Sequence[str] = (), neu: bool = False
) -> list[MarktAngebote]:
    """Angebote der gewählten Ketten. Eigene Dateien haben Vorrang, sonst sucht die KI; Fehler bleiben bei ihrer Kette.

    `neu`: am Zwischenspeicher vorbei suchen."""
    cache: dict[tuple[str, Standort], MarktAngebote] = hass.data.setdefault(DATA_CACHE, {})
    heute = dt_util.now().date()
    eigene: dict[str, list[Angebot]] = {}
    for a in await eigene_angebote(hass, MAERKTE):
        if a.gueltig_bis is None or a.gueltig_bis >= heute:
            eigene.setdefault(a.markt, []).append(a)

    async def eine(markt: str) -> MarktAngebote:
        jetzt, name = dt_util.utcnow(), MAERKTE[markt]
        if markt in eigene:
            return MarktAngebote(markt, name, eigene[markt], stand=jetzt)
        treffer = cache.get((markt, standort))
        if neu or treffer is None or treffer.stand is None or jetzt - treffer.stand >= CACHE_DAUER:
            try:
                treffer = MarktAngebote(markt, name, await QUELLEN[markt].hole(hass, standort, ki, neu), stand=jetzt)
            except KeineAngebote as err:
                treffer = MarktAngebote(markt, name, stand=jetzt, fehler=str(err))
            except Exception as err:  # noqa: BLE001 – ein Fehler bleibt bei seiner Kette
                _LOGGER.warning("Angebote von %s nicht verfügbar: %s", name, err, exc_info=True)
                return MarktAngebote(markt, name, fehler=f"{name}: Angebote gerade nicht verfügbar.")
            cache[(markt, standort)] = treffer
        gueltig = [a for a in treffer.angebote if a.gueltig_bis is None or a.gueltig_bis >= heute]
        return MarktAngebote(markt, name, gueltig, stand=treffer.stand, fehler=treffer.fehler)

    return list(await asyncio.gather(*(eine(m) for m in maerkte)))


async def vorab_lesen(
    hass: HomeAssistant, maerkte: list[str], standort: Standort, ki: Sequence[str], neu: bool = False
) -> None:
    """Angebote schon im Hintergrund suchen lassen – dann ist der Wochenplan schneller fertig. Nur mit Freigabe."""
    if freigegeben(hass) and (gewaehlt := [m for m in maerkte if m in MAERKTE]):
        await hole_angebote(hass, gewaehlt, standort, ki, neu)
