"""Einrichtung, Upload, Dienste und Websocket – mit Test-KI und Test-To-do-Liste."""

from __future__ import annotations

from io import BytesIO
from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.rezepte.angebote import markt_infos
from custom_components.rezepte.const import (
    CONF_AI_TASK,
    CONF_EINKAUFSLISTE,
    CONF_KOCHLISTE,
    CONF_MAERKTE,
    CONF_PREISE_FREIGABE,
    CONF_TODO,
    DOMAIN,
)
from custom_components.rezepte.preise import GRUNDZUTATEN
from custom_components.rezepte.webseite import Seite

from .hilfen import KI_ANTWORT

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 2000


async def test_config_flow(hass: HomeAssistant) -> None:
    with patch("custom_components.rezepte.async_setup_entry", return_value=True), patch(
        "custom_components.rezepte.async_setup", return_value=True
    ):
        r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        assert r["type"] is FlowResultType.FORM
        r = await hass.config_entries.flow.async_configure(
            r["flow_id"], {CONF_TODO: "todo.rezepte", CONF_AI_TASK: "ai_task.x", CONF_EINKAUFSLISTE: "todo.rezepte"}
        )
        assert r["type"] is FlowResultType.FORM and r["errors"] == {"base": "same_list"}
        r = await hass.config_entries.flow.async_configure(
            r["flow_id"], {CONF_TODO: "todo.rezepte", CONF_AI_TASK: "ai_task.x", CONF_EINKAUFSLISTE: "todo.einkauf"}
        )
        assert r["type"] is FlowResultType.FORM and r["step_id"] == "haushalt"
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {})  # Haushalt ist optional
        assert r["type"] is FlowResultType.CREATE_ENTRY
        assert r["data"] == {CONF_TODO: "todo.rezepte", CONF_AI_TASK: "ai_task.x", CONF_EINKAUFSLISTE: "todo.einkauf", CONF_PREISE_FREIGABE: False}
        r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        assert r["type"] is FlowResultType.ABORT


async def test_options_flow(hass: HomeAssistant, eingerichtet) -> None:
    entry, _ = eingerichtet
    r = await hass.config_entries.options.async_init(entry.entry_id)
    assert r["type"] is FlowResultType.MENU and r["menu_options"] == ["listen", "haushalt"]
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "listen"})
    assert r["type"] is FlowResultType.FORM and r["step_id"] == "listen"
    with patch("custom_components.rezepte.async_register_card"):
        r = await hass.config_entries.options.async_configure(
            r["flow_id"], {CONF_TODO: "todo.rezepte", CONF_AI_TASK: "ai_task.neu"}
        )
        await hass.async_block_till_done()
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_AI_TASK] == "ai_task.neu"
    # geleerte Felder bleiben leer statt auf den Wert der Einrichtung zurückzufallen
    assert entry.options[CONF_KOCHLISTE] == "" and entry.data[CONF_KOCHLISTE] == "todo.koch"
    assert CONF_MAERKTE not in entry.options  # Haushalt unberührt


async def test_upload_und_fotos(hass: HomeAssistant, eingerichtet, ki_und_liste, hass_client) -> None:
    _, ordner = eingerichtet
    aufrufe, _ = ki_und_liste
    client = await hass_client()
    r = await client.post("/api/rezepte/foto", data={"name": "../böse", "image": BytesIO(JPEG)})
    assert r.status == 400
    r = await client.post("/api/rezepte/foto", data={"name": "abc-1", "image": BytesIO(b"kein bild")})
    assert r.status == 415
    r = await client.post("/api/rezepte/foto", data={"name": "abc-1", "image": BytesIO(JPEG)})
    assert r.status == 200, await r.text()
    assert (ordner / "rezepte" / "abc-1.jpg").read_bytes() == JPEG

    antwort = await hass.services.async_call(
        DOMAIN, "aus_fotos", {"fotos": ["abc-1"], "ersetzen": "platz"}, blocking=True, return_response=True
    )
    assert antwort == {"titel": "Lasagne (2)", "hinweis": ""}
    ki = aufrufe["ki"][0]
    assert ki["entity_id"] == "ai_task.test"
    assert ki["attachments"][0]["media_content_id"] == "media-source://media_source/local/rezepte/abc-1.jpg"
    neu = aufrufe["add"][0]
    assert neu["item"] == "Lasagne (2)"
    text = neu["description"]
    assert text.startswith("Kategorie: Hauptgericht\nPortionen: 4\nZeit: 30 Min. + 1 Std. backen\nFotos: abc-1\nErfasst: ")
    assert "## Zutaten\n### Für die Sauce\n- 500 g Hackfleisch\n- 1 Zwiebel\n\n## Zubereitung\n1. Anbraten.\n2. Schichten und backen.\n\n## Tipp\nRuhen lassen.\n" in text
    assert aufrufe["remove"][0]["item"] == "platz"

    with pytest.raises(ServiceValidationError, match="nicht gefunden"):
        await hass.services.async_call(DOMAIN, "aus_fotos", {"fotos": ["fehlt-1"]}, blocking=True, return_response=True)


async def test_kein_rezept(hass: HomeAssistant, eingerichtet, ki_und_liste, hass_client) -> None:
    _, ordner = eingerichtet
    _, antwort = ki_und_liste
    (ordner / "rezepte").mkdir(parents=True, exist_ok=True)
    (ordner / "rezepte" / "x-1.jpg").write_bytes(JPEG)
    antwort["wert"] = {"titel": "", "hinweis": "Das ist eine Katze."}
    with pytest.raises(HomeAssistantError, match="Katze"):
        await hass.services.async_call(DOMAIN, "aus_fotos", {"fotos": ["x-1"]}, blocking=True, return_response=True)


async def test_aus_link(hass: HomeAssistant, eingerichtet, ki_und_liste) -> None:
    _, ordner = eingerichtet
    aufrufe, antwort = ki_und_liste
    antwort["wert"] = {**KI_ANTWORT, "titel": "Masala Pasta", "quelle": "Unleash the Spice", "hinweis": "Mengen fehlen."}
    seite = Seite("video", "YouTube – Unleash the Spice", "https://www.youtube.com/shorts/2zgNwofnXs8", "Titel: …", JPEG)
    with patch("custom_components.rezepte.services.hole_seite", return_value=seite) as hole:
        antwort_dienst = await hass.services.async_call(
            DOMAIN, "aus_link", {"url": "https://youtu.be/2zgNwofnXs8"}, blocking=True, return_response=True
        )
    assert hole.call_args.args[2] == "k"
    assert antwort_dienst == {"titel": "Masala Pasta", "hinweis": "Mengen fehlen."}
    assert "Mitschrift eines Koch-Videos" in aufrufe["ki"][0]["instructions"]
    text = aufrufe["add"][0]["description"]
    assert "\nQuelle: YouTube – Unleash the Spice\nLink: https://www.youtube.com/shorts/2zgNwofnXs8\nFotos: " in text
    assert "> ⚠️ Mengen fehlen." in text
    bilder = list((ordner / "rezepte").glob("*.jpg"))
    assert len(bilder) == 1 and bilder[0].read_bytes() == JPEG


async def test_websocket(hass: HomeAssistant, eingerichtet, hass_ws_client) -> None:
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "rezepte/einstellungen"})
    r = await ws.receive_json()
    assert r["success"]
    auswahl = r["result"].pop("auswahl")
    preise = r["result"].pop("preise")
    assert preise == {
        "stand": None, "gefunden": 0, "zutaten": len(GRUNDZUTATEN), "quelle": "KI-Suche", "liste": 0, "reihenfolge": [], "freigabe": True, "laeuft": False,
        "erstmals": True, "fertig": 0, "gesamt": 5, "rest": None, "versucht": False,
    }  # fmt: skip
    assert r["result"] == {
        "entity": "todo.rezepte",
        "reihenfolge": [],
        "nur_liste": [{"id": "netto", "name": "Netto"}, {"id": "edeka", "name": "Edeka"}],
        "kochliste": "todo.koch",
        "einkaufsliste": None,
        "youtube": True,
        "maerkte": ["penny", "rewe"],
        "haushalt": {
            "personen": 2,
            "kinder": 0,
            "anzahl": 5,
            "budget": None,
            "geraete": [],
            "ernaehrung": "alles",
            "schwerpunkte": [],
            "ohne": [],
            "ziel": "egal",
            "kcal_tag": None,
            "kochzeit": None,
        },
        "plz": "30159",
        "alle_maerkte": markt_infos(),
    }
    lidl = next(m for m in r["result"]["alle_maerkte"] if m["id"] == "lidl")
    assert lidl == {"id": "lidl", "name": "Lidl"}
    assert list(auswahl) == ["geraete", "ernaehrung", "schwerpunkte", "ohne", "ziele", "merkmale", "abteilungen"]
    assert {"id": "heissluftfritteuse", "name": "Heißluftfritteuse", "icon": "💨"} in auswahl["geraete"]
    assert [x["id"] for x in auswahl["ernaehrung"]] == ["alles", "flexitarisch", "pescetarisch", "vegetarisch", "vegan"]
