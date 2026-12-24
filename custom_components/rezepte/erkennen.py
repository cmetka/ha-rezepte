"""KI-Erkennung (ai_task) und Speichern als Rezept in der To-do-Liste."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .bilder import FELD_BILD
from .const import CONF_AI_TASK, CONF_AI_TASK_FALLBACK, KATEGORIEN
from .naehrwerte import FELD_NAEHRWERTE, JSON_NAEHRWERTE, kopfwert

_LOGGER = logging.getLogger(__name__)

SPRACHE = (
    "ALLE Felder auf Deutsch – auch Titel, Zutatennamen, Schritte und Tipps; fremdsprachige Rezepte ins Deutsche "
    "übersetzen, mit in Deutschland üblichen Zutatennamen (z. B. fresh cream = Sahne, all-purpose flour = Weizenmehl) "
    "und Maßen (cups/oz/°F zusätzlich in g/ml/°C). Nur feste Gerichtnamen wie Spaghetti Carbonara oder Tiramisu bleiben."
)
FELDER = (
    "- titel: deutscher Name des Rezepts, ohne Seitenzahl oder Werbezusätze wie „Rezept“ oder „| Chefkoch“.\n"
    f"- kategorie: genau eine aus: {', '.join(KATEGORIEN)}.\n"
    "- portionen: Zahl, wenn angegeben (z. B. 4), sonst null.\n"
    "- zeit: Zeitangaben kurz (z. B. '30 Min. + 1 Std. backen'), sonst ''.\n"
    "- zutaten: Liste von Strings, je Zutat eine Zeile, Menge zuerst ('500 g Mehl', '2 EL Öl', 'Salz'). "
    "Gruppen (z. B. Für den Teig) als eigenen Eintrag '# Für den Teig' davor.\n"
    "- schritte: Zubereitungsschritte in Reihenfolge, je Schritt ein Absatz, ohne Nummer. Wird eine Zutat dazugegeben, "
    "ihre Menge aus der Zutatenliste dazuschreiben, auch wenn sie im Original dort fehlt ('500 g Fleisch in 1 EL Öl "
    "anbraten'). Geht nicht eindeutig hervor, wie viel in diesen Schritt kommt, keine Menge erfinden.\n"
    "- tipp: Tipps/Varianten, sonst ''.\n"
    "- quelle: Buch/Zeitschrift/Autor, falls erkennbar, sonst ''.\n"
    f"{FELD_NAEHRWERTE}\n{FELD_BILD}\n"
    "- hinweis: kurzer Satz, wenn etwas fehlt oder unsicher ist, sonst ''. Ist gar kein Rezept enthalten: "
    "titel '' und hinweis mit Begründung.\n"
    'Antworte NUR mit JSON ohne Erklärung: {"titel": "", "kategorie": "", "portionen": null, "zeit": "", '
    '"zutaten": [], "schritte": [], "tipp": "", "quelle": "", '
    + JSON_NAEHRWERTE
    + ', "bild_suche": [], "hinweis": ""}'
)


def anweisung_fotos(anzahl: int) -> str:
    return (
        f"Die {anzahl} Foto(s) zeigen EIN Kochrezept (Kochbuch, Zeitschrift, Zettel, Bildschirm oder handschriftliche "
        "Karte; mehrere Fotos sind aufeinanderfolgende Seiten desselben Rezepts).\n"
        f"Schreibe das Rezept vollständig und wortgetreu ab. {SPRACHE} Nichts erfinden und nichts weglassen; "
        "unleserliche Stellen mit [?] markieren. Ist auf den Fotos gar kein Rezept zu sehen, titel ''.\n" + FELDER
    )


def anweisung_seite(art: str, quelle: str, daten: str) -> str:
    if art == "video":
        einleitung = (
            f"Unten steht die Mitschrift eines Koch-Videos ({quelle}), die eine KI beim Ansehen erstellt hat. Daraus EIN "
            "Kochrezept übernehmen. Zutaten ohne Mengenangabe OHNE Menge übernehmen (keine Mengen schätzen). Fehlen "
            "Mengen, in hinweis schreiben: 'Aus einem Video – Mengen wurden nicht genannt, bitte nach Gefühl.'"
        )
    else:
        was = "die strukturierten Rezeptdaten" if art == "jsonld" else "der Text"
        einleitung = (
            f"Unten stehen {was} der Webseite {quelle}. Daraus EIN Kochrezept übernehmen. Werbung, Kommentare, "
            "Navigation und andere Rezepte der Seite ignorieren. Steht 'Tipp:' mitten in den Schritten, gehört das in tipp."
        )
    return (
        f"{einleitung}\nVollständig und wortgetreu. {SPRACHE} Nichts erfinden und nichts weglassen.\n"
        f"{FELDER}\n\n----- QUELLE -----\n{daten}"
    )


def _json_aus(text: Any) -> dict:
    if isinstance(text, dict):
        return text
    t = str(text or "")
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b <= a:
        return {}
    try:
        wert = json.loads(t[a : b + 1])
    except ValueError:
        return {}
    return wert if isinstance(wert, dict) else {}


def ki_entitaeten(cfg: dict) -> list[str]:
    """Haupt-KI und Ausweiche (oder zweimal die Haupt-KI) aus den Einstellungen."""
    haupt = cfg[CONF_AI_TASK]
    return [haupt, cfg.get(CONF_AI_TASK_FALLBACK) or haupt]


async def frage_ki(
    hass: HomeAssistant,
    entitaeten: list[str],
    aufgabe: str,
    anweisung: str,
    anhaenge: list[dict] | None = None,
) -> dict:
    """ai_task.generate_data aufrufen: 1. Haupt-KI, 2. Ausweiche (falls gesetzt), 3. Haupt-KI."""
    folge = [entitaeten[0], entitaeten[-1], entitaeten[0]]
    letzter: Exception | None = None
    for versuch, entity_id in enumerate(folge):
        if versuch:
            await asyncio.sleep(3 if versuch == 1 else 10)
        daten: dict[str, Any] = {"task_name": aufgabe, "entity_id": entity_id, "instructions": anweisung}
        if anhaenge:
            daten["attachments"] = anhaenge
        try:
            antwort = await hass.services.async_call(
                "ai_task", "generate_data", daten, blocking=True, return_response=True
            )
        except HomeAssistantError as err:
            letzter = err
            _LOGGER.debug("KI-Versuch %s mit %s fehlgeschlagen: %s", versuch + 1, entity_id, err)
            continue
        ergebnis = _json_aus((antwort or {}).get("data"))
        if ergebnis:
            return ergebnis
        letzter = HomeAssistantError("Die KI hat keine lesbare Antwort geliefert.")
    raise HomeAssistantError(
        f"Die KI hat nicht geantwortet – bitte in ein paar Minuten nochmal. ({letzter})"
    )


def _zeile(x: Any) -> str:
    return str(x or "").strip().replace("\n", " ")


def beschreibung(a: dict, extra_kopf: list[str]) -> tuple[str, str, str]:
    """(titel, hinweis, beschreibung) im Format der Karte."""
    titel = _zeile(a.get("titel"))[:120]
    hinweis = _zeile(a.get("hinweis"))[:200]
    kat = _zeile(a.get("kategorie"))
    kat = kat if kat in KATEGORIEN else "Sonstiges"
    kopf = [f"Kategorie: {kat}"]
    port = a.get("portionen")
    try:
        port = int(float(str(port).strip())) if port not in (None, "") else 0
    except ValueError:
        port = 0
    if port > 0:
        kopf.append(f"Portionen: {port}")
    if zeit := _zeile(a.get("zeit")):
        kopf.append(f"Zeit: {zeit}")
    if werte := kopfwert(a.get("naehrwerte")):
        kopf.append(f"Nährwerte: {werte}")
    kopf += extra_kopf
    kopf.append(f"Erfasst: {dt_util.now().strftime('%d.%m.%Y')}")
    teile = ["\n".join(kopf), "", "## Zutaten"]
    for z in a.get("zutaten") or []:
        z = _zeile(z)
        if z.startswith("#"):
            teile.append(f"### {z.lstrip('# ')}")
        elif z:
            teile.append(f"- {z}")
    teile += ["", "## Zubereitung"]
    nr = 0
    for s in a.get("schritte") or []:
        if s := _zeile(s):
            nr += 1
            teile.append(f"{nr}. {s}")
    if tipp := str(a.get("tipp") or "").strip():
        teile += ["", "## Tipp", tipp]
    if hinweis:
        teile += ["", f"> ⚠️ {hinweis}"]
    return titel, hinweis, "\n".join(teile) + "\n"


async def speichere(hass: HomeAssistant, liste: str, titel: str, text: str) -> str:
    """Als neuen Eintrag anlegen; vorhandene Titel bekommen ' (2)', ' (3)' …"""
    antwort = await hass.services.async_call(
        "todo", "get_items", {"entity_id": liste}, blocking=True, return_response=True
    )
    da = {str(i.get("summary", "")).lower() for i in (antwort or {}).get(liste, {}).get("items", [])}
    frei = titel
    n = 2
    while frei.lower() in da and n < 100:
        frei = f"{titel} ({n})"
        n += 1
    await hass.services.async_call(
        "todo", "add_item", {"entity_id": liste, "item": frei, "description": text}, blocking=True
    )
    return frei
