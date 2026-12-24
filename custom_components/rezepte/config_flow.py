"""Einrichtung und Optionen der Rezepte-Integration.

Einrichtung: 1. Listen & KI, 2. Haushalt & Angebote. Konfigurieren: Menü mit denselben zwei Schritten.
"""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .angebote import MAERKTE
from .const import (
    CONF_AI_TASK,
    CONF_AI_TASK_FALLBACK,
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
    CONF_PREISE_FREIGABE,
    CONF_SCHWERPUNKTE,
    CONF_TODO,
    CONF_ZIEL,
    DOMAIN,
    KCAL_MAX,
    KCAL_MIN,
    PLZ_MUSTER,
)
from .haushalt import ERNAEHRUNG, GERAETE, OHNE, SCHWERPUNKTE, ZIELE, Haushalt

LISTEN_FELDER = (CONF_TODO, CONF_AI_TASK, CONF_AI_TASK_FALLBACK, CONF_KOCHLISTE, CONF_EINKAUFSLISTE, CONF_GEMINI_KEY)
HAUSHALT_FELDER = (
    CONF_PREISE_FREIGABE,
    CONF_MAERKTE,
    CONF_PLZ,
    CONF_PERSONEN,
    CONF_KINDER,
    CONF_ANZAHL,
    CONF_BUDGET,
    CONF_GERAETE,
    CONF_ERNAEHRUNG,
    CONF_SCHWERPUNKTE,
    CONF_OHNE,
    CONF_ZIEL,
    CONF_KCAL_TAG,
    CONF_KOCHZEIT,
)
_MEHRFACH = (CONF_MAERKTE, CONF_GERAETE, CONF_SCHWERPUNKTE, CONF_OHNE)
STANDARD_GERAETE = ["herd", "backofen"]

_TODO = selector.EntitySelector(selector.EntitySelectorConfig(domain="todo"))
_AI = selector.EntitySelector(selector.EntitySelectorConfig(domain="ai_task"))
_KEY = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))
_FREIGABE = selector.BooleanSelector(selector.BooleanSelectorConfig())
_MAERKTE = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[selector.SelectOptionDict(value=k, label=v) for k, v in MAERKTE.items()],
        multiple=True,
        mode=selector.SelectSelectorMode.LIST,
    )
)
_PLZ = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT))
_PERSONEN = selector.NumberSelector(
    selector.NumberSelectorConfig(min=1, max=12, step=1, mode=selector.NumberSelectorMode.BOX)
)
_KINDER = selector.NumberSelector(
    selector.NumberSelectorConfig(min=0, max=11, step=1, mode=selector.NumberSelectorMode.BOX)
)
_ANZAHL = selector.NumberSelector(
    selector.NumberSelectorConfig(min=1, max=7, step=1, mode=selector.NumberSelectorMode.SLIDER)
)
_BUDGET = selector.NumberSelector(
    selector.NumberSelectorConfig(
        min=0, max=2000, step=1, mode=selector.NumberSelectorMode.BOX, unit_of_measurement="€"
    )
)


def _auswahl(tabelle: dict, key: str, mehrfach: bool = True) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=list(tabelle),
            multiple=mehrfach,
            mode=selector.SelectSelectorMode.LIST,
            translation_key=key,
        )
    )


_GERAETE = _auswahl(GERAETE, CONF_GERAETE)
_ERNAEHRUNG = _auswahl(ERNAEHRUNG, CONF_ERNAEHRUNG, mehrfach=False)
_SCHWERPUNKTE = _auswahl(SCHWERPUNKTE, CONF_SCHWERPUNKTE)
_OHNE = _auswahl(OHNE, CONF_OHNE)
_ZIEL = _auswahl(ZIELE, CONF_ZIEL, mehrfach=False)
_KCAL_TAG = selector.NumberSelector(
    selector.NumberSelectorConfig(
        min=KCAL_MIN, max=KCAL_MAX, step=50, mode=selector.NumberSelectorMode.BOX, unit_of_measurement="kcal"
    )
)
_KOCHZEIT = selector.NumberSelector(
    selector.NumberSelectorConfig(
        min=10, max=240, step=5, mode=selector.NumberSelectorMode.BOX, unit_of_measurement="min"
    )
)


def _vorschlag(werte: dict[str, Any], key: str, standard: Any = None) -> vol.Optional:
    return vol.Optional(key, description={"suggested_value": werte.get(key, standard)})


def _schema_listen(werte: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_TODO, default=werte.get(CONF_TODO, vol.UNDEFINED)): _TODO,
            vol.Required(CONF_AI_TASK, default=werte.get(CONF_AI_TASK, vol.UNDEFINED)): _AI,
            _vorschlag(werte, CONF_AI_TASK_FALLBACK): _AI,
            _vorschlag(werte, CONF_KOCHLISTE): _TODO,
            _vorschlag(werte, CONF_EINKAUFSLISTE): _TODO,
            _vorschlag(werte, CONF_GEMINI_KEY): _KEY,
        }
    )


def _schema_haushalt(werte: dict[str, Any]) -> vol.Schema:
    std = Haushalt()
    return vol.Schema(
        {
            vol.Required(CONF_PREISE_FREIGABE, default=bool(werte.get(CONF_PREISE_FREIGABE))): _FREIGABE,
            _vorschlag(werte, CONF_MAERKTE): _MAERKTE,
            _vorschlag(werte, CONF_PLZ): _PLZ,
            _vorschlag(werte, CONF_PERSONEN, std.personen): _PERSONEN,
            _vorschlag(werte, CONF_KINDER, std.kinder): _KINDER,
            _vorschlag(werte, CONF_ANZAHL, std.anzahl): _ANZAHL,
            _vorschlag(werte, CONF_BUDGET): _BUDGET,
            _vorschlag(werte, CONF_GERAETE, STANDARD_GERAETE): _GERAETE,
            _vorschlag(werte, CONF_ERNAEHRUNG, std.ernaehrung): _ERNAEHRUNG,
            _vorschlag(werte, CONF_SCHWERPUNKTE): _SCHWERPUNKTE,
            _vorschlag(werte, CONF_OHNE): _OHNE,
            _vorschlag(werte, CONF_ZIEL, std.ziel): _ZIEL,
            vol.Optional(CONF_KCAL_TAG, description={"suggested_value": werte.get(CONF_KCAL_TAG) or None}): _KCAL_TAG,
            vol.Optional(CONF_KOCHZEIT, description={"suggested_value": werte.get(CONF_KOCHZEIT) or None}): _KOCHZEIT,
        }
    )


def _pruefen_listen(werte: dict[str, Any]) -> dict[str, str]:
    fehler: dict[str, str] = {}
    listen = [werte.get(CONF_KOCHLISTE), werte.get(CONF_EINKAUFSLISTE)]
    if werte.get(CONF_TODO) in [x for x in listen if x]:
        fehler["base"] = "same_list"
    return fehler


def _pruefen_haushalt(werte: dict[str, Any]) -> dict[str, str]:
    fehler: dict[str, str] = {}
    plz = str(werte.get(CONF_PLZ) or "").strip()
    if plz and not re.match(PLZ_MUSTER, plz):
        fehler[CONF_PLZ] = "plz"
    return fehler


def _vollstaendig(felder: tuple[str, ...], user_input: dict[str, Any]) -> dict[str, Any]:
    """Geleerte Felder ausdrücklich leer speichern – sonst käme der Wert aus der ersten Einrichtung zurück."""
    return {k: user_input.get(k, [] if k in _MEHRFACH else "") for k in felder}


class RezepteConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einrichtung über die Oberfläche."""

    VERSION = 1

    def __init__(self) -> None:
        self._listen: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        fehler: dict[str, str] = {}
        if user_input is not None:
            fehler = _pruefen_listen(user_input)
            if not fehler:
                self._listen = user_input
                return await self.async_step_haushalt()
        return self.async_show_form(step_id="user", data_schema=_schema_listen(user_input or {}), errors=fehler)

    async def async_step_haushalt(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        fehler: dict[str, str] = {}
        if user_input is not None:
            fehler = _pruefen_haushalt(user_input)
            if not fehler:
                return self.async_create_entry(title="Rezepte", data={**self._listen, **user_input})
        return self.async_show_form(
            step_id="haushalt", data_schema=_schema_haushalt(user_input or {}), errors=fehler
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return RezepteOptionsFlow()


class RezepteOptionsFlow(OptionsFlow):
    """Listen & KI oder Haushalt & Angebote nachträglich ändern."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=["listen", "haushalt"])

    def _werte(self) -> dict[str, Any]:
        """Gespeicherte Werte fürs Formular; leer gespeicherte Textfelder nicht als '' vorschlagen."""
        werte = {k: v for k, v in {**self.config_entry.data, **self.config_entry.options}.items() if v != ""}
        if isinstance(werte.get(CONF_MAERKTE), list):  # Ketten, die es nicht mehr gibt (Edeka bis 2.0), weglassen
            werte[CONF_MAERKTE] = [m for m in werte[CONF_MAERKTE] if m in MAERKTE]
        return werte

    def _speichern(self, felder: tuple[str, ...], user_input: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(data={**self.config_entry.options, **_vollstaendig(felder, user_input)})

    async def async_step_listen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        fehler: dict[str, str] = {}
        if user_input is not None:
            fehler = _pruefen_listen(user_input)
            if not fehler:
                return self._speichern(LISTEN_FELDER, user_input)
        return self.async_show_form(
            step_id="listen", data_schema=_schema_listen(user_input or self._werte()), errors=fehler
        )

    async def async_step_haushalt(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        fehler: dict[str, str] = {}
        if user_input is not None:
            fehler = _pruefen_haushalt(user_input)
            if not fehler:
                return self._speichern(HAUSHALT_FELDER, user_input)
        return self.async_show_form(
            step_id="haushalt", data_schema=_schema_haushalt(user_input or self._werte()), errors=fehler
        )
