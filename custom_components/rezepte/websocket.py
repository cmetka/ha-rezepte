"""Websocket-Befehle für die Karte.

rezepte/einstellungen: Listen, Fähigkeiten und Haushalt holen.
rezepte/haushalt_speichern: Haushalt (Märkte, Personen, Budget, Geräte, Ernährung) als Standard speichern.
rezepte/preise_status: Stand der Normalpreise, bei der Suche Fortschritt und Restzeit.
rezepte/plaene, rezepte/plan, rezepte/plan_speichern, rezepte/plan_loeschen: Wochenpläne (für alle Geräte gleich).
"""

from __future__ import annotations

import json
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from . import plaene, preise
from .angebote import MAERKTE, markt_infos
from .const import (
    CONF_ANZAHL,
    CONF_BUDGET,
    CONF_EINKAUFSLISTE,
    CONF_ERNAEHRUNG,
    CONF_GEMINI_KEY,
    CONF_GERAETE,
    CONF_KCAL_TAG,
    CONF_KINDER,
    CONF_KOCHLISTE,
    CONF_KOCHZEIT,
    CONF_MAERKTE,
    CONF_OHNE,
    CONF_PERSONEN,
    CONF_PLZ,
    CONF_REIHENFOLGE,
    CONF_SCHWERPUNKTE,
    CONF_TODO,
    CONF_ZIEL,
    DOMAIN,
    KCAL_MAX,
    KCAL_MIN,
    NUR_LISTE,
)
from .haushalt import ERNAEHRUNG, GERAETE, OHNE, SCHWERPUNKTE, ZIELE, Haushalt, auswahl


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_einstellungen)
    websocket_api.async_register_command(hass, ws_haushalt_speichern)
    websocket_api.async_register_command(hass, ws_preise_status)
    websocket_api.async_register_command(hass, ws_plaene)
    websocket_api.async_register_command(hass, ws_plan)
    websocket_api.async_register_command(hass, ws_plan_speichern)
    websocket_api.async_register_command(hass, ws_plan_loeschen)


def _haushalt(cfg: dict) -> dict[str, Any]:
    return {
        "maerkte": [m for m in cfg.get(CONF_MAERKTE) or [] if m in MAERKTE],
        "reihenfolge": preise.rangfolge(cfg),
        "haushalt": Haushalt.aus(cfg).als_dict(),
    }


@websocket_api.websocket_command({vol.Required("type"): "rezepte/einstellungen"})
@websocket_api.async_response
async def ws_einstellungen(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    eintraege = hass.config_entries.async_entries(DOMAIN)
    if not eintraege:
        connection.send_error(msg["id"], "not_configured", "Rezepte ist nicht eingerichtet.")
        return
    cfg = {**eintraege[0].data, **eintraege[0].options}
    connection.send_result(
        msg["id"],
        {
            "entity": cfg.get(CONF_TODO),
            "kochliste": cfg.get(CONF_KOCHLISTE) or None,
            "einkaufsliste": cfg.get(CONF_EINKAUFSLISTE) or None,
            "youtube": bool(cfg.get(CONF_GEMINI_KEY)),
            **_haushalt(cfg),
            "plz": cfg.get(CONF_PLZ) or "",
            "alle_maerkte": markt_infos(),
            "nur_liste": [{"id": k, "name": v} for k, v in NUR_LISTE.items()],
            "auswahl": auswahl(),
            "preise": await preise.status(hass),
        },
    )


@websocket_api.websocket_command(
    {vol.Required("type"): "rezepte/preise_status", vol.Optional("starten", default=False): bool}
)
@websocket_api.async_response
async def ws_preise_status(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    connection.send_result(msg["id"], await preise.status(hass, starten=msg["starten"]))


# Bewusst ohne Admin-Pflicht: Haushaltsvorlieben darf jeder in der Familie von der Karte aus
# setzen. Postleitzahl und Listen bleiben unter „Konfigurieren“ (nur Admins).
@websocket_api.websocket_command(
    {
        vol.Required("type"): "rezepte/haushalt_speichern",
        vol.Optional(CONF_MAERKTE): [vol.In(list(MAERKTE))],
        vol.Optional(CONF_REIHENFOLGE): [vol.In([*MAERKTE, *NUR_LISTE])],
        vol.Optional(CONF_PERSONEN): vol.All(vol.Coerce(int), vol.Range(min=1, max=12)),
        vol.Optional(CONF_KINDER): vol.All(vol.Coerce(int), vol.Range(min=0, max=11)),
        vol.Optional(CONF_ANZAHL): vol.All(vol.Coerce(int), vol.Range(min=1, max=7)),
        vol.Optional(CONF_BUDGET): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=2000))),
        vol.Optional(CONF_GERAETE): [vol.In(list(GERAETE))],
        vol.Optional(CONF_ERNAEHRUNG): vol.In(list(ERNAEHRUNG)),
        vol.Optional(CONF_SCHWERPUNKTE): [vol.In(list(SCHWERPUNKTE))],
        vol.Optional(CONF_OHNE): [vol.In(list(OHNE))],
        vol.Optional(CONF_ZIEL): vol.In(list(ZIELE)),
        vol.Optional(CONF_KCAL_TAG): vol.Any(vol.All(vol.Coerce(int), vol.In([0])), vol.All(vol.Coerce(int), vol.Range(min=KCAL_MIN, max=KCAL_MAX))),
        vol.Optional(CONF_KOCHZEIT): vol.Any(vol.All(vol.Coerce(int), vol.In([0])), vol.All(vol.Coerce(int), vol.Range(min=10, max=240))),
    }
)
@callback
def ws_haushalt_speichern(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    eintraege = hass.config_entries.async_entries(DOMAIN)
    if not eintraege:
        connection.send_error(msg["id"], "not_configured", "Rezepte ist nicht eingerichtet.")
        return
    entry = eintraege[0]
    neu = {k: v for k, v in msg.items() if k not in ("id", "type")}
    if CONF_BUDGET in neu and neu[CONF_BUDGET] is None:
        neu[CONF_BUDGET] = 0  # 0 = kein Limit (None würde auf den Wert der Einrichtung zurückfallen)
    hass.config_entries.async_update_entry(entry, options={**entry.options, **neu})
    connection.send_result(msg["id"], _haushalt({**entry.data, **entry.options}))


# ---------- Wochenpläne ----------
# Ebenfalls ohne Admin-Pflicht: planen, tauschen und abhaken darf jeder in der Familie.
MAX_PLAN = 400_000  # Zeichen; ein Plan mit 7 Gerichten hat etwa 40 000

_WOCHE = vol.All(str, vol.Match(r"^\d{4}-\d{2}-\d{2}$"))


def _woche(connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> str | None:
    try:
        return plaene.woche_pruefen(msg["woche"]).isoformat()
    except ValueError as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return None


@websocket_api.websocket_command({vol.Required("type"): "rezepte/plaene"})
@websocket_api.async_response
async def ws_plaene(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    connection.send_result(msg["id"], {"plaene": await plaene.liste(hass)})


@websocket_api.websocket_command({vol.Required("type"): "rezepte/plan", vol.Required("woche"): _WOCHE})
@websocket_api.async_response
async def ws_plan(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    if (woche := _woche(connection, msg)) is not None:
        connection.send_result(msg["id"], {"woche": woche, "plan": await plaene.holen(hass, woche)})


@websocket_api.websocket_command(
    {vol.Required("type"): "rezepte/plan_speichern", vol.Required("woche"): _WOCHE, vol.Required("plan"): dict}
)
@websocket_api.async_response
async def ws_plan_speichern(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    if (woche := _woche(connection, msg)) is None:
        return
    if len(json.dumps(msg["plan"], ensure_ascii=False)) > MAX_PLAN:
        connection.send_error(msg["id"], "invalid_format", "Der Plan ist zu groß.")
        return
    connection.send_result(msg["id"], {"plan": await plaene.speichern(hass, woche, msg["plan"])})


@websocket_api.websocket_command({vol.Required("type"): "rezepte/plan_loeschen", vol.Required("woche"): _WOCHE})
@websocket_api.async_response
async def ws_plan_loeschen(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    if (woche := _woche(connection, msg)) is not None:
        await plaene.loeschen(hass, woche)
        connection.send_result(msg["id"], {"woche": woche})
