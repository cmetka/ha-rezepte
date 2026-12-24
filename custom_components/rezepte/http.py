"""Foto-Upload der Karte: POST /api/rezepte/foto (angemeldete Benutzer)."""

from __future__ import annotations

import re
from http import HTTPStatus

from aiohttp import web
from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN, MAX_FOTO_BYTES, NAME_MUSTER
from .media import foto_ordner, ist_bild, speichern

_DATA_HTTP = f"{DOMAIN}_http"


@callback
def async_register_http(hass: HomeAssistant) -> None:
    """Upload-Adresse einmalig anmelden."""
    if hass.data.get(_DATA_HTTP):
        return
    hass.http.register_view(RezeptFotoView())
    hass.data[_DATA_HTTP] = True


class RezeptFotoView(HomeAssistantView):
    """Nimmt ein Foto entgegen und legt es als <medien>/rezepte/<name>.jpg ab."""

    url = "/api/rezepte/foto"
    name = "api:rezepte:foto"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        hass = request.app[KEY_HASS]
        if not hass.config_entries.async_entries(DOMAIN):
            return self.json_message("Rezepte ist nicht eingerichtet.", HTTPStatus.SERVICE_UNAVAILABLE)
        if request.content_length and request.content_length > MAX_FOTO_BYTES + 100_000:
            return self.json_message("Foto zu groß.", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        try:
            form = await request.post()
        except ValueError:
            return self.json_message("Foto zu groß.", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        name = str(form.get("name", ""))
        datei = form.get("image")
        if not re.fullmatch(NAME_MUSTER, name) or not isinstance(datei, web.FileField):
            return self.json_message("Ungültige Anfrage.", HTTPStatus.BAD_REQUEST)
        daten = await hass.async_add_executor_job(datei.file.read, MAX_FOTO_BYTES + 1)
        if len(daten) > MAX_FOTO_BYTES:
            return self.json_message("Foto zu groß.", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        if not ist_bild(daten):
            return self.json_message("Das ist kein Bild (JPEG, PNG oder WebP).", HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
        await hass.async_add_executor_job(speichern, foto_ordner(hass), name, daten)
        return self.json({"name": name})
