"""Dienste rezepte.aus_fotos, aus_link, angebote_holen, aus_angeboten, was_kostet (mit Antwort für die Karte) und preise_auffrischen."""

from __future__ import annotations

import asyncio
import secrets
from dataclasses import replace
from datetime import date, timedelta

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from . import plaene, preise
from .angebote import MAERKTE, MarktAngebote, Standort, hole_angebote
from .angebote.modell import euro
from .bilder import bildsuche
from .const import (
    CONF_ANZAHL,
    CONF_BUDGET,
    CONF_ERNAEHRUNG,
    CONF_GEMINI_KEY,
    CONF_GERAETE,
    CONF_KCAL_TAG,
    CONF_KINDER,
    CONF_KOCHZEIT,
    CONF_MAERKTE,
    CONF_OHNE,
    CONF_PERSONEN,
    CONF_PLZ,
    CONF_SCHWERPUNKTE,
    CONF_TODO,
    CONF_ZIEL,
    DOMAIN,
    KCAL_MAX,
    KCAL_MIN,
    MAX_FOTOS,
    NAME_MUSTER,
    PLZ_MUSTER,
    SERVICE_ANGEBOTE_HOLEN,
    SERVICE_AUS_ANGEBOTEN,
    SERVICE_AUS_FOTOS,
    SERVICE_AUS_LINK,
    SERVICE_ERGAENZEN,
    SERVICE_PREISE_AUFFRISCHEN,
    SERVICE_WAS_KOSTET,
)
from .ergaenzen import MAX_JE_AUFRUF, ergaenze
from .erkennen import anweisung_fotos, anweisung_seite, beschreibung, frage_ki, ki_entitaeten, speichere
from .haushalt import ERNAEHRUNG, GERAETE, OHNE, SCHWERPUNKTE, ZIELE, Haushalt
from .kosten import MAX_ZUTATEN, auftrag, berechnen, gilt_am
from .media import foto_ordner, media_id, speichern
from .naehrwerte import setze_kopf
from .vorschlaege import anweisung, auswerten, eigene_rezepte, kosten, nummerieren
from .webseite import hole_seite

SCHEMA_FOTOS = vol.Schema(
    {
        vol.Required("fotos"): vol.All(cv.ensure_list_csv, [vol.Match(NAME_MUSTER)], vol.Length(min=1, max=MAX_FOTOS)),
        vol.Optional("ersetzen"): cv.string,
    }
)
SCHEMA_LINK = vol.Schema({vol.Required("url"): vol.All(cv.string, vol.Length(min=4, max=2000))})
SCHEMA_ANGEBOTE = vol.Schema(
    {
        vol.Optional("maerkte"): vol.All(cv.ensure_list_csv, [vol.In(list(MAERKTE))], vol.Length(min=1)),
        vol.Optional("plz"): vol.All(cv.string, vol.Match(PLZ_MUSTER)),
    }
)
# Haushalt-Felder ohne Standardwert: was fehlt, kommt aus „Konfigurieren → Haushalt“
SCHEMA_AUS_ANGEBOTEN = SCHEMA_ANGEBOTE.extend(
    {
        vol.Optional(CONF_PERSONEN): vol.All(vol.Coerce(int), vol.Range(min=1, max=12)),
        vol.Optional(CONF_KINDER): vol.All(vol.Coerce(int), vol.Range(min=0, max=11)),
        vol.Optional(CONF_ANZAHL): vol.All(vol.Coerce(int), vol.Range(min=1, max=7)),
        vol.Optional(CONF_BUDGET): vol.All(vol.Coerce(float), vol.Range(min=0, max=2000)),
        vol.Optional(CONF_GERAETE): vol.All(cv.ensure_list_csv, [vol.In(list(GERAETE))]),
        vol.Optional(CONF_ERNAEHRUNG): vol.In(list(ERNAEHRUNG)),
        vol.Optional(CONF_SCHWERPUNKTE): vol.All(cv.ensure_list_csv, [vol.In(list(SCHWERPUNKTE))]),
        vol.Optional(CONF_OHNE): vol.All(cv.ensure_list_csv, [vol.In(list(OHNE))]),
        vol.Optional(CONF_ZIEL): vol.In(list(ZIELE)),
        vol.Optional(CONF_KCAL_TAG): vol.Any(vol.All(vol.Coerce(int), vol.In([0])), vol.All(vol.Coerce(int), vol.Range(min=KCAL_MIN, max=KCAL_MAX))),
        vol.Optional(CONF_KOCHZEIT): vol.Any(vol.All(vol.Coerce(int), vol.In([0])), vol.All(vol.Coerce(int), vol.Range(min=10, max=240))),
        vol.Optional("ausschliessen", default=[]): vol.All(cv.ensure_list, [cv.string], vol.Length(max=40)),
        vol.Optional("wunsch", default=""): vol.All(cv.string, vol.Length(max=300)),
        vol.Optional("eigene_rezepte", default=True): cv.boolean,
        vol.Optional("speichern", default=False): cv.boolean,
        vol.Optional("ab"): cv.date,  # Woche ab diesem Tag planen (auch im Voraus)
    }
)
SCHEMA_ERGAENZEN = vol.Schema(
    {vol.Required("rezepte"): vol.All(cv.ensure_list, [cv.string], vol.Length(min=1, max=MAX_JE_AUFRUF))}
)
SCHEMA_WAS_KOSTET = SCHEMA_ANGEBOTE.extend(
    {
        vol.Optional("titel", default=""): vol.All(cv.string, vol.Length(max=300)),
        vol.Required("zutaten"): vol.All(
            cv.ensure_list, [vol.All(cv.string, vol.Length(max=300))], vol.Length(min=1, max=MAX_ZUTATEN)
        ),
    }
)
OHNE_PROSPEKT = (
    "Für diese Woche gibt es keine Angebote – der Plan rechnet mit Normalpreisen. Sobald welche da sind, kannst du die "
    "Woche neu planen."
)


def _eintrag(hass: HomeAssistant) -> ConfigEntry:
    eintraege = hass.config_entries.async_loaded_entries(DOMAIN)
    if not eintraege:
        raise ServiceValidationError("Rezepte ist nicht eingerichtet.")
    return eintraege[0]


def _cfg(entry: ConfigEntry) -> dict:
    return {**entry.data, **entry.options}


async def _angebote(hass: HomeAssistant, cfg: dict, daten: dict) -> list[MarktAngebote]:
    """Märkte und PLZ aus dem Aufruf, sonst aus den Optionen."""
    maerkte = daten.get("maerkte") or [m for m in cfg.get(CONF_MAERKTE) or [] if m in MAERKTE]
    if not maerkte:
        raise ServiceValidationError("Keine Supermärkte gewählt – in der Karte oder unter Konfigurieren auswählen.")
    plz = daten.get("plz") or cfg.get(CONF_PLZ) or None
    return await hole_angebote(hass, list(dict.fromkeys(maerkte)), Standort(plz=plz), ki_entitaeten(cfg))


async def _nicht_wiederholen(hass: HomeAssistant, ab: date) -> list[str]:
    """Titel der Gerichte aus Vor-, aktueller und Folgewoche: sie sollen sich nicht binnen 14 Tagen wiederholen.

    Die aktuelle Woche ist dabei, ersetzt zu werden – ihre alten Gerichte zählen mit.
    """
    titel: list[str] = []
    for woche in (ab - timedelta(days=7), ab, ab + timedelta(days=7)):
        plan = await plaene.holen(hass, plaene.montag(woche).isoformat())
        for v in (plan or {}).get("vorschlaege") or []:
            t = str(v.get("titel") or "").strip() if isinstance(v, dict) else ""
            if t:
                titel.append(t)
    return list(dict.fromkeys(titel))[-80:]


def fuer_woche(m: MarktAngebote, ab: date) -> MarktAngebote:
    """Nur Angebote, die in der Woche ab `ab` (7 Tage) gelten – für Pläne im Voraus."""
    bis = ab + timedelta(days=6)
    return replace(
        m,
        angebote=[
            a
            for a in m.angebote
            if (a.gueltig_bis is None or a.gueltig_bis >= ab) and (a.gueltig_ab is None or a.gueltig_ab <= bis)
        ],
    )


@callback
def async_register_services(hass: HomeAssistant) -> None:
    """Dienste anmelden."""

    async def aus_fotos(call: ServiceCall) -> ServiceResponse:
        cfg = _cfg(_eintrag(hass))
        fotos: list[str] = call.data["fotos"]
        ordner = foto_ordner(hass)
        fehlend = [f for f in fotos if not await hass.async_add_executor_job((ordner / f"{f}.jpg").is_file)]
        if fehlend:
            raise ServiceValidationError(f"Foto nicht gefunden: {', '.join(fehlend)}")
        anhaenge = [{"media_content_id": media_id(f), "media_content_type": "image/jpeg"} for f in fotos]
        a = await frage_ki(hass, ki_entitaeten(cfg), "Rezept aus Foto", anweisung_fotos(len(fotos)), anhaenge)
        titel, hinweis, text = beschreibung(a, [f"Fotos: {', '.join(fotos)}"])
        if not titel:
            raise HomeAssistantError(hinweis or "Auf dem Foto wurde kein Rezept erkannt.")
        text = setze_kopf(text, {"Bildsuche": bildsuche(a.get("bild_suche"), titel)})
        titel = await speichere(hass, cfg[CONF_TODO], titel, text)
        if alt := call.data.get("ersetzen"):
            await hass.services.async_call(
                "todo", "remove_item", {"entity_id": cfg[CONF_TODO], "item": alt}, blocking=True
            )
        return {"titel": titel, "hinweis": hinweis}

    async def aus_link(call: ServiceCall) -> ServiceResponse:
        cfg = _cfg(_eintrag(hass))
        seite = await hole_seite(hass, call.data["url"], cfg.get(CONF_GEMINI_KEY) or None)
        a = await frage_ki(
            hass, ki_entitaeten(cfg), "Rezept aus Link", anweisung_seite(seite.art, seite.quelle, seite.daten)
        )
        q = str(a.get("quelle") or "").strip().replace("\n", " ")
        kopf = [f"Quelle: {seite.quelle}" + (f" – {q}" if q and q.lower() not in seite.quelle.lower() else "")]
        kopf.append(f"Link: {seite.url}")
        if seite.bild:
            name = dt_util.now().strftime("%Y%m%d%H%M%S") + "-" + secrets.token_hex(2) + "-1"
            await hass.async_add_executor_job(speichern, foto_ordner(hass), name, seite.bild)
            kopf.append(f"Fotos: {name}")
        titel, hinweis, text = beschreibung(a, kopf)
        if not titel:
            raise HomeAssistantError(hinweis or "Auf der Seite wurde kein Rezept erkannt.")
        text = setze_kopf(text, {"Bildsuche": bildsuche(a.get("bild_suche"), titel)})
        titel = await speichere(hass, cfg[CONF_TODO], titel, text)
        return {"titel": titel, "hinweis": hinweis}

    async def ergaenzen(call: ServiceCall) -> ServiceResponse:
        cfg = _cfg(_eintrag(hass))
        return {"ergaenzt": await ergaenze(hass, cfg[CONF_TODO], ki_entitaeten(cfg), call.data["rezepte"])}

    async def angebote_holen(call: ServiceCall) -> ServiceResponse:
        cfg = _cfg(_eintrag(hass))
        return {"maerkte": [m.als_dict() for m in await _angebote(hass, cfg, call.data)]}

    async def aus_angeboten(call: ServiceCall) -> ServiceResponse:
        cfg = _cfg(_eintrag(hass))
        haushalt = Haushalt.aus(call.data, cfg)
        ab: date | None = call.data.get("ab")
        alle = await _angebote(hass, cfg, call.data)
        if ab is not None:
            alle = [fuer_woche(m, ab) for m in alle]
        fehler = [m.fehler for m in alle if m.fehler]
        nummern = nummerieren(alle)
        namen = {m.markt: m.name for m in alle}
        eigene, eigene_titel = "", {}
        if call.data["eigene_rezepte"]:
            liste = cfg[CONF_TODO]
            antwort = await hass.services.async_call(
                "todo", "get_items", {"entity_id": liste}, blocking=True, return_response=True
            )
            eigene, eigene_titel = eigene_rezepte((antwort or {}).get(liste, {}).get("items", []))
        grund = preise.nummerieren(await preise.grundpreise(hass))
        ausschluss = list(
            dict.fromkeys(
                [
                    *(str(t) for t in call.data["ausschliessen"] or []),
                    *(await _nicht_wiederholen(hass, ab or dt_util.now().date())),
                ]
            )
        )[-80:]
        auftrag = anweisung(
            nummern,
            namen,
            haushalt,
            wunsch=call.data["wunsch"].strip(),
            eigene=eigene,
            ausschliessen=ausschluss,
            grund=grund,
            rang=preise.prospekt_rang(hass),
        )
        a = await frage_ki(hass, ki_entitaeten(cfg), "Rezepte aus Angeboten", auftrag)
        vorschlaege, ki_hinweis = auswerten(a, nummern, namen, eigene_titel, haushalt, grund)
        if not vorschlaege:
            raise HomeAssistantError(ki_hinweis or "Die KI hat keine Gerichte vorgeschlagen.")
        vorschlaege = vorschlaege[: haushalt.anzahl]  # die KI hält sich nicht immer an die Anzahl
        zu_wenig = len(vorschlaege) < haushalt.anzahl
        if call.data["speichern"]:
            for v in vorschlaege:
                if not v["eigenes_rezept"]:
                    v["titel"] = await speichere(hass, cfg[CONF_TODO], v["titel"], v["text"])
                    v["gespeichert"] = True
        summe = round(sum(kosten(v) for v in vorschlaege), 2)
        hinweise = [*fehler] if nummern else [OHNE_PROSPEKT, *fehler]
        hinweise.append(ki_hinweis)
        if zu_wenig:
            hinweise.append(
                f"Nur {len(vorschlaege)} von {haushalt.anzahl} Gerichten passen – mit „Weiteres Gericht“ nachlegen."
            )
        if haushalt.budget and summe > haushalt.budget + 0.5:
            hinweise.append(f"Zusammen ca. {euro(summe)} – {euro(summe - haushalt.budget)} über dem Budget.")
        return {
            "vorschlaege": vorschlaege,
            "hinweis": " ".join(x for x in hinweise if x),
            "summe": summe,
            "budget": haushalt.budget,
            "rest": round(haushalt.budget - summe, 2) if haushalt.budget else None,
            "haushalt": haushalt.als_dict(),
            "ab": ab.isoformat() if ab else None,
            "mit_angeboten": bool(nummern),
            "maerkte": [m.als_dict(mit_angeboten=False) for m in alle],
            "preise": await preise.status(hass),
        }

    async def was_kostet(call: ServiceCall) -> ServiceResponse:
        """Zutaten eines Rezepts mit den heute gültigen Angeboten und den Normalpreisen durchrechnen."""
        cfg = _cfg(_eintrag(hass))
        heute = dt_util.now().date()
        maerkte = call.data.get("maerkte") or [m for m in cfg.get(CONF_MAERKTE) or [] if m in MAERKTE]
        # ohne gewählte Märkte geht es auch – dann nur mit Normalpreisen
        alle = await _angebote(hass, cfg, call.data) if maerkte else []
        alle = [replace(m, angebote=[a for a in m.angebote if gilt_am(a, heute)]) for m in alle]
        nummern, namen = nummerieren(alle), {m.markt: m.name for m in alle}
        grund = preise.nummerieren(await preise.grundpreise(hass))
        zutaten: list[str] = [" ".join(z.split()) for z in call.data["zutaten"]]
        titel = " ".join(call.data["titel"].split())
        a = await frage_ki(
            hass, ki_entitaeten(cfg), "Preise für ein Rezept", auftrag(titel, zutaten, nummern, grund, namen, preise.prospekt_rang(hass))
        )
        liste = berechnen(a, zutaten, nummern, grund, namen)
        if all(p["preis"] is None for p in liste):
            raise HomeAssistantError("Die KI hat keine Preise geliefert – bitte nochmal versuchen.")
        return {
            "posten": liste,
            "summe": round(sum(p["preis"] or 0 for p in liste), 2),
            "hinweis": " ".join(m.fehler for m in alle if m.fehler),
            "maerkte": [m.als_dict(mit_angeboten=False) for m in alle],
            "stand": dt_util.now().isoformat(),
            "preise": await preise.status(hass),
        }

    async def preise_auffrischen(call: ServiceCall) -> ServiceResponse:
        """Normalpreise sofort neu über die KI suchen – egal wie alt sie sind.

        Läuft im Hintergrund; die Antwort ist der Stand direkt nach dem Start, die Karte zeigt den Fortschritt.
        """
        _eintrag(hass)  # meldet sich, wenn die Integration nicht eingerichtet ist
        if not preise.freigegeben(hass):
            raise ServiceValidationError(
                "Die Preissuche über deine KI ist nicht freigegeben – unter Konfigurieren → „Haushalt & Angebote“ einschalten."
            )
        if not (await preise.status(hass))["laeuft"]:
            hass.async_create_background_task(
                preise.auffrischen(hass, immer=True), f"{DOMAIN}: Normalpreise neu suchen"
            )
            await asyncio.sleep(0)  # den Abruf anlaufen lassen, damit der Stand ihn schon zeigt
        return {"preise": await preise.status(hass)}

    hass.services.async_register(
        DOMAIN, SERVICE_AUS_FOTOS, aus_fotos, schema=SCHEMA_FOTOS, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, SERVICE_AUS_LINK, aus_link, schema=SCHEMA_LINK, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, SERVICE_ERGAENZEN, ergaenzen, schema=SCHEMA_ERGAENZEN, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, SERVICE_ANGEBOTE_HOLEN, angebote_holen, schema=SCHEMA_ANGEBOTE, supports_response=SupportsResponse.ONLY
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_AUS_ANGEBOTEN,
        aus_angeboten,
        schema=SCHEMA_AUS_ANGEBOTEN,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_WAS_KOSTET, was_kostet, schema=SCHEMA_WAS_KOSTET, supports_response=SupportsResponse.ONLY
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_PREISE_AUFFRISCHEN,
        preise_auffrischen,
        schema=vol.Schema({}),
        supports_response=SupportsResponse.OPTIONAL,
    )
