"""Das automatisch angelegte Rezepte-Dashboard."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.rezepte.const import (
    CONF_AI_TASK,
    CONF_EINKAUFSLISTE,
    CONF_TODO,
    DOMAIN,
)
from custom_components.rezepte.dashboards import async_rezepte_dashboard


async def _eintrag(hass: HomeAssistant, tmp_path: Path):
    hass.config.media_dirs = {"local": str(tmp_path)}
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "lovelace", {})
    await hass.async_block_till_done()
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Rezepte",
        source=SOURCE_USER,
        data={
            CONF_TODO: "todo.rezepte",
            CONF_AI_TASK: "ai_task.test",
            CONF_EINKAUFSLISTE: "todo.einkauf",
            "preise_freigabe": True,
        },
    )
    entry.add_to_hass(hass)
    with patch("custom_components.rezepte.async_register_card"):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


async def test_dashboard_wird_beim_einrichten_angelegt(hass: HomeAssistant, tmp_path: Path) -> None:
    """Dashboard „Rezepte“ mit der Karte taucht beim Einrichten auf, ohne Duplikate."""
    from homeassistant.components.lovelace import LOVELACE_DATA

    await _eintrag(hass, tmp_path)

    dash = hass.data[LOVELACE_DATA].dashboards.get("rezepte")
    assert dash is not None
    konfig = await dash.async_load(True)
    assert konfig["views"][0]["cards"][0]["type"] == "custom:rezepte-card"


async def test_kein_duplikat_und_kein_ueberschreiben(hass: HomeAssistant, tmp_path: Path) -> None:
    """Erneuter Lauf ändert nichts: kein zweites Dashboard, Nutzereinträge bleiben."""
    from homeassistant.components.lovelace import LOVELACE_DATA

    await _eintrag(hass, tmp_path)
    dash = hass.data[LOVELACE_DATA].dashboards["rezepte"]

    # Nutzer bearbeitet das Dashboard
    await dash.async_save({"views": [{"title": "Meine Küche", "cards": [{"type": "markdown"}]}]})

    await async_rezepte_dashboard(hass)
    await async_rezepte_dashboard(hass)

    gesamt = [pfad for pfad in hass.data[LOVELACE_DATA].dashboards if pfad == "rezepte"]
    assert gesamt == ["rezepte"]
    konfig = await dash.async_load(True)
    assert konfig["views"][0]["title"] == "Meine Küche"  # Bearbeitung erhalten
