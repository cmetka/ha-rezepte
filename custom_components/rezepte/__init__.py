"""Rezepte: Rezepte aus Fotos, Webseiten und YouTube-Videos per KI in eine To-do-Liste übernehmen."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_call_later, async_track_time_change
from homeassistant.helpers.typing import ConfigType

from . import preise
from .angebote import MAERKTE, Standort, vorab_lesen
from .card import async_register_card, async_remove_card
from .const import CONF_MAERKTE, CONF_PLZ, CONF_PREISE_FREIGABE, DOMAIN
from .dashboards import async_rezepte_dashboard
from .erkennen import ki_entitaeten
from .http import async_register_http
from .services import async_register_services
from .websocket import async_register_websocket

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type RezepteConfigEntry = ConfigEntry

VORAB_START = timedelta(minutes=5)  # nach einem Neustart nachholen, was noch nicht gespeichert ist
PREISE_START = timedelta(seconds=30)  # Normalpreise: beim ersten Start gleich suchen, sonst nur prüfen
VORAB_TAG = 6  # Sonntag um 6 Uhr: dann sind die Prospekte der neuen Woche erschienen
VORAB_STUNDE = 6


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Dienste, Upload-Adresse und Websocket-Befehl einmalig anmelden."""
    async_register_services(hass)
    async_register_http(hass)
    async_register_websocket(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: RezepteConfigEntry) -> bool:
    """Eintrag laden: Karte bereitstellen und bei Optionsänderung neu laden."""
    await async_register_card(hass)
    await async_rezepte_dashboard(hass)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    cfg = {**entry.data, **entry.options}

    @callback
    def vorab(_jetzt: datetime | None = None, neu: bool = False) -> None:
        """Angebote der Standard-Märkte im Hintergrund über die KI suchen – nur mit Freigabe."""
        maerkte = [m for m in cfg.get(CONF_MAERKTE) or [] if m in MAERKTE]
        if maerkte and cfg.get(CONF_PREISE_FREIGABE):
            entry.async_create_background_task(
                hass,
                vorab_lesen(hass, maerkte, Standort(plz=cfg.get(CONF_PLZ) or None), ki_entitaeten(cfg), neu),
                f"{DOMAIN}: Angebote vorab suchen",
            )

    @callback
    def normalpreise(_jetzt: datetime | None = None) -> None:
        """Normalpreise suchen lassen, wenn sie älter als 4 Wochen sind – nur mit Freigabe."""
        if cfg.get(CONF_PREISE_FREIGABE):
            entry.async_create_background_task(hass, preise.auffrischen(hass), f"{DOMAIN}: Normalpreise suchen")

    @callback
    def sonntags(jetzt: datetime) -> None:
        """Einmal je Woche nach den neuen Angeboten suchen lassen."""
        if jetzt.weekday() == VORAB_TAG:
            vorab(neu=True)
            normalpreise()

    entry.async_on_unload(async_call_later(hass, VORAB_START, vorab))
    entry.async_on_unload(async_call_later(hass, PREISE_START, normalpreise))
    entry.async_on_unload(async_track_time_change(hass, sonntags, hour=VORAB_STUNDE, minute=0, second=0))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: RezepteConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: RezepteConfigEntry) -> bool:
    """Nichts zu entladen – Dienste prüfen bei jedem Aufruf, ob ein Eintrag existiert."""
    return True


async def async_remove_entry(hass: HomeAssistant, entry: RezepteConfigEntry) -> None:
    """Beim Entfernen der Integration die Karten-Ressource wieder austragen."""
    await async_remove_card(hass)
