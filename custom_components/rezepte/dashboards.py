"""Legt beim Einrichten automatisch das Dashboard „Rezepte“ an.

Folgt dem Muster, mit dem Home Assistant selbst das Karten-Dashboard „map“
anlegt: Speicher-Dashboard über die Lovelace-Dashboards-Sammlung erzeugen,
Panel in die Seitenleiste registrieren und eine Startansicht mit der
Rezepte-Karte speichern. Bereitet nur an, wenn es noch nicht existiert —
bestehende Dashboards werden nie angetastet.
"""

from __future__ import annotations

import logging

from homeassistant.components.frontend import async_register_built_in_panel
from homeassistant.components.lovelace import LOVELACE_DATA
from homeassistant.components.lovelace.const import (
    CONF_ALLOW_SINGLE_WORD,
    CONF_ICON,
    CONF_REQUIRE_ADMIN,
    CONF_SHOW_IN_SIDEBAR,
    CONF_TITLE,
    CONF_URL_PATH,
    DEFAULT_ICON,
    MODE_STORAGE,
)
from homeassistant.components.lovelace.dashboard import DashboardsCollection, LovelaceStorage
from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

URL_PATH = "rezepte"
TITEL = "Rezepte"
ICON = "mdi:silverware-fork-knife"
DATA_DASHBOARD_ERSTELLT = f"{DOMAIN}_dashboard_erstellt"

STARTANSICHT = {
    "views": [
        {
            "title": TITEL,
            "type": "panel",
            "cards": [{"type": "custom:rezepte-card"}],
        }
    ]
}


async def async_rezepte_dashboard(hass: HomeAssistant) -> None:
    """Dashboard einmalig anlegen; Fehler blockieren die Einrichtung nie."""
    if hass.data.get(DATA_DASHBOARD_ERSTELLT):
        return
    try:
        await _anlegen(hass)
    except Exception:
        _LOGGER.warning(
            "Konnte das Rezepte-Dashboard nicht anlegen, Versuch beim nächsten Start erneut",
            exc_info=True,
        )
        return
    hass.data[DATA_DASHBOARD_ERSTELLT] = True


async def _anlegen(hass: HomeAssistant) -> None:
    lovelace = hass.data.get(LOVELACE_DATA)
    if lovelace is None:
        _LOGGER.debug("Lovelace ist nicht geladen, Rezepte-Dashboard entfällt")
        return
    if URL_PATH in lovelace.dashboards:
        return  # existiert schon – nichts ändern

    sammlung = DashboardsCollection(hass)
    await sammlung.async_load()
    items = list(sammlung.async_items())
    vorhanden = [i for i in items if i.get(CONF_URL_PATH) == URL_PATH]
    if vorhanden:
        item = vorhanden[0]
    else:
        item = await sammlung.async_create_item(
            {
                CONF_ALLOW_SINGLE_WORD: True,
                CONF_ICON: ICON,
                CONF_TITLE: TITEL,
                CONF_URL_PATH: URL_PATH,
            }
        )

    speicher = LovelaceStorage(hass, item)
    lovelace.dashboards[URL_PATH] = speicher

    async_register_built_in_panel(
        hass,
        "lovelace",
        frontend_url_path=URL_PATH,
        require_admin=item.get(CONF_REQUIRE_ADMIN, False),
        show_in_sidebar=item.get(CONF_SHOW_IN_SIDEBAR, True),
        sidebar_title=item.get(CONF_TITLE, TITEL),
        sidebar_icon=item.get(CONF_ICON, DEFAULT_ICON),
        config={"mode": MODE_STORAGE},
        update=False,
    )

    try:
        konfig = await speicher.async_load(False)
    except Exception:
        konfig = None
    if not konfig or not konfig.get("views"):
        await speicher.async_save(dict(STARTANSICHT))
    _LOGGER.info("Rezepte-Dashboard wurde angelegt: /%s", URL_PATH)


async def async_rezepte_dashboard_entfernen(hass: HomeAssistant) -> None:
    """Merker leeren (Dashboard selbst bleibt wie beim HA-eigenen „map“ erhalten)."""
    hass.data.pop(DATA_DASHBOARD_ERSTELLT, None)
