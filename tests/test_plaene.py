"""Wochenpläne: speichern, auflisten, holen, löschen – für alle Geräte gleich."""

from __future__ import annotations

from datetime import date, timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.rezepte import plaene


def _montag(wochen: int = 0) -> str:
    heute = dt_util.now().date()
    return (heute - timedelta(days=heute.weekday()) + timedelta(weeks=wochen)).isoformat()


PLAN = {
    "von": "x",
    "maerkte": ["lidl", "aldi_sued"],
    "vorschlaege": [
        {"titel": "Chili sin Carne", "kategorie": "Hauptgericht", "kosten": 6.2},
        {"titel": "Ofengemüse", "kategorie": "Hauptgericht", "kosten": None, "angebote_summe": 2.5},
        "kaputt",
    ],
    "gekauft": ["obst_gemuese|zwiebel|g"],
}


async def test_keine_wiederholung_innerhalb_14_tagen(hass: HomeAssistant, eingerichtet) -> None:
    """Gerichte aus Vor- und Folgewoche fließen in den Ausschluss für die neue Planung ein."""
    from custom_components.rezepte.services import _nicht_wiederholen

    vor, diese, nach = _montag(-1), _montag(), _montag(1)
    await plaene.speichern(hass, vor, {"vorschlaege": [{"titel": "Erbsensuppe"}, {"titel": "Erbsensuppe"}, "kaputt"]})
    await plaene.speichern(hass, diese, {"vorschlaege": [{"titel": "Lasagne"}]})
    await plaene.speichern(hass, nach, {"vorschlaege": [{"titel": "Chili"}]})

    tag = date.fromisoformat(diese)
    assert await _nicht_wiederholen(hass, tag) == ["Erbsensuppe", "Lasagne", "Chili"]
    # Mittwoch derselben Woche: derselbe Montag, keine Duplikate
    assert await _nicht_wiederholen(hass, tag + timedelta(days=3)) == ["Erbsensuppe", "Lasagne", "Chili"]


async def test_wochenplaene(hass: HomeAssistant, eingerichtet, hass_ws_client) -> None:
    ws = await hass_ws_client(hass)
    diese, naechste = _montag(), _montag(1)

    await ws.send_json({"id": 1, "type": "rezepte/plan", "woche": diese})
    r = await ws.receive_json()
    assert r["success"] and r["result"] == {"woche": diese, "plan": None}

    await ws.send_json({"id": 2, "type": "rezepte/plan_speichern", "woche": diese, "plan": PLAN})
    r = await ws.receive_json()
    assert r["success"]
    kurz = r["result"]["plan"]
    assert (kurz["woche"], kurz["anzahl"], kurz["summe"], kurz["maerkte"]) == (diese, 2, 8.7, ["lidl", "aldi_sued"])
    assert kurz["gerichte"][0] == {"titel": "Chili sin Carne", "kategorie": "Hauptgericht"}

    await ws.send_json({"id": 3, "type": "rezepte/plan_speichern", "woche": naechste, "plan": {"vorschlaege": []}})
    assert (await ws.receive_json())["success"]

    await ws.send_json({"id": 4, "type": "rezepte/plaene"})
    r = await ws.receive_json()
    assert [p["woche"] for p in r["result"]["plaene"]] == [naechste, diese]

    await ws.send_json({"id": 5, "type": "rezepte/plan", "woche": diese})
    r = await ws.receive_json()
    assert r["result"]["plan"]["gekauft"] == ["obst_gemuese|zwiebel|g"] and r["result"]["plan"]["geaendert"]

    # bleibt über einen Neustart erhalten (aus .storage)
    hass.data.pop(plaene.DATA_PLAENE)
    assert (await plaene.holen(hass, diese))["maerkte"] == ["lidl", "aldi_sued"]

    await ws.send_json({"id": 6, "type": "rezepte/plan_loeschen", "woche": naechste})
    assert (await ws.receive_json())["success"]
    assert [p["woche"] for p in await plaene.liste(hass)] == [diese]


async def test_wochenplan_pruefungen(hass: HomeAssistant, eingerichtet, hass_ws_client) -> None:
    ws = await hass_ws_client(hass)
    dienstag = (dt_util.now().date() - timedelta(days=dt_util.now().date().weekday() - 1)).isoformat()
    for i, (woche, plan) in enumerate(
        [(dienstag, {}), (_montag(30), {}), (_montag(-40), {}), (_montag(), {"x": "a" * 400_001})], start=1
    ):
        await ws.send_json({"id": i, "type": "rezepte/plan_speichern", "woche": woche, "plan": plan})
        r = await ws.receive_json()
        assert not r["success"] and r["error"]["code"] == "invalid_format", woche


async def test_alte_wochen_fallen_weg(hass: HomeAssistant, eingerichtet) -> None:
    d = await plaene._laden(hass)
    d["plaene"]["2000-01-03"] = {"vorschlaege": []}
    await plaene.speichern(hass, _montag(), {"vorschlaege": []})
    assert [p["woche"] for p in await plaene.liste(hass)] == [_montag()]
