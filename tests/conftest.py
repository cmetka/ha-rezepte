"""Gemeinsame Test-Hilfen: Test-KI, Test-To-do-Liste und eingerichtete Integration."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.rezepte.const import (
    CONF_AI_TASK,
    CONF_GEMINI_KEY,
    CONF_KOCHLISTE,
    CONF_MAERKTE,
    CONF_PLZ,
    CONF_PREISE_FREIGABE,
    CONF_TODO,
    DOMAIN,
)

from .hilfen import KI_ANTWORT


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Eigene Integrationen in jedem Test erlauben."""
    yield


@pytest.fixture(autouse=True)
def reine_csv_basis(hass: HomeAssistant):
    """Vor (und nach) jedem Test eine leere CSV-Basis: keine Lecks zwischen Tests."""
    import shutil

    ordner = Path(hass.config.path("rezepte"))
    shutil.rmtree(ordner, ignore_errors=True)
    yield
    shutil.rmtree(ordner, ignore_errors=True)


@pytest.fixture
def ki_und_liste(hass: HomeAssistant):
    """Test-Dienste ai_task.generate_data und todo.get_items/add_item/remove_item."""
    aufrufe: dict[str, list[dict]] = {"ki": [], "add": [], "remove": [], "update": []}
    eintraege: list[dict] = [
        {
            "summary": "Lasagne",
            "uid": "1",
            "description": "Kategorie: Hauptgericht\n\n## Zutaten\n- 500 g Hackfleisch\n- 1 Zwiebel\n\n## Zubereitung\n1. Backen.\n",
        }
    ]
    antwort: dict[str, Any] = {"wert": KI_ANTWORT}

    async def generate(call: ServiceCall):
        aufrufe["ki"].append(dict(call.data))
        return {"conversation_id": "x", "data": "```json\n" + json.dumps(antwort["wert"]) + "\n```"}

    async def get_items(call: ServiceCall):
        return {call.data["entity_id"][0] if isinstance(call.data["entity_id"], list) else call.data["entity_id"]: {"items": eintraege}}

    async def add_item(call: ServiceCall):
        aufrufe["add"].append(dict(call.data))

    async def update_item(call: ServiceCall):
        aufrufe["update"].append(dict(call.data))

    async def remove_item(call: ServiceCall):
        aufrufe["remove"].append(dict(call.data))

    hass.services.async_register("ai_task", "generate_data", generate, supports_response=SupportsResponse.ONLY)
    hass.services.async_register("todo", "get_items", get_items, supports_response=SupportsResponse.ONLY)
    hass.services.async_register("todo", "add_item", add_item)
    hass.services.async_register("todo", "remove_item", remove_item)
    hass.services.async_register("todo", "update_item", update_item)
    return aufrufe, antwort


@pytest.fixture
async def eingerichtet(hass: HomeAssistant, tmp_path: Path):
    """Integration mit Medienordner im Testverzeichnis laden (ohne echte ai_task/todo-Integrationen)."""
    hass.config.media_dirs = {"local": str(tmp_path)}
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Rezepte",
        data={
            CONF_TODO: "todo.rezepte",
            CONF_AI_TASK: "ai_task.test",
            CONF_KOCHLISTE: "todo.koch",
            CONF_GEMINI_KEY: "k",
            CONF_MAERKTE: ["penny", "rewe"],
            CONF_PLZ: "30159",
            CONF_PREISE_FREIGABE: True,
        },
    )
    entry.add_to_hass(hass)
    with patch("custom_components.rezepte.async_register_card"):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry, tmp_path
