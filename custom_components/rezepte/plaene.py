"""Wochenpläne: je Woche (Montag) die geplanten Gerichte, die Haken der Einkaufsliste und eigene Artikel.

Gespeichert in Home Assistant (.storage/rezepte.plaene), damit alle Geräte der Familie denselben Plan sehen.
Den Inhalt eines Plans legt die Karte fest; hier wird er nur geprüft, aufbewahrt und für die Übersicht gekürzt.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN

SPEICHER_SCHLUESSEL = f"{DOMAIN}.plaene"
DATA_PLAENE = f"{DOMAIN}_plaene"
BEHALTEN = timedelta(weeks=26)  # ältere Wochen fallen beim nächsten Speichern weg
VORAUS = timedelta(weeks=8)  # so weit im Voraus lässt sich planen


def montag(tag: date) -> date:
    return tag - timedelta(days=tag.weekday())


def woche_pruefen(text: str) -> date:
    """'2026-12-21' -> date; ValueError, wenn es kein Montag im erlaubten Zeitraum ist."""
    tag = date.fromisoformat(text)
    if tag.weekday() != 0:
        raise ValueError("Eine Woche beginnt am Montag.")
    heute = montag(dt_util.now().date())
    if not heute - BEHALTEN <= tag <= heute + VORAUS:
        raise ValueError("Diese Woche liegt zu weit in der Vergangenheit oder Zukunft.")
    return tag


async def _laden(hass: HomeAssistant) -> dict[str, Any]:
    if (d := hass.data.get(DATA_PLAENE)) is not None:
        return d
    store: Store = Store(hass, 1, SPEICHER_SCHLUESSEL)
    gespeichert = await store.async_load() or {}
    plaene = gespeichert.get("plaene") if isinstance(gespeichert, dict) else None
    d = {"store": store, "plaene": plaene if isinstance(plaene, dict) else {}}
    hass.data[DATA_PLAENE] = d
    return d


def _zahl(x: Any) -> float:
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def kurz(woche: str, plan: dict) -> dict[str, Any]:
    """Was die Übersicht „Meine Wochenpläne“ braucht."""
    gerichte = [v for v in plan.get("vorschlaege") or [] if isinstance(v, dict)]
    return {
        "woche": woche,
        "anzahl": len(gerichte),
        "summe": round(sum(_zahl(v.get("kosten") or v.get("angebote_summe")) for v in gerichte), 2),
        "maerkte": [str(m) for m in plan.get("maerkte") or []][:10],
        "gerichte": [{"titel": str(v.get("titel") or ""), "kategorie": str(v.get("kategorie") or "")} for v in gerichte],
        "geaendert": plan.get("geaendert"),
    }


async def liste(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Alle gespeicherten Wochen, neueste zuerst."""
    plaene = (await _laden(hass))["plaene"]
    return [kurz(w, plaene[w]) for w in sorted(plaene, reverse=True)]


async def holen(hass: HomeAssistant, woche: str) -> dict[str, Any] | None:
    return (await _laden(hass))["plaene"].get(woche)


async def speichern(hass: HomeAssistant, woche: str, plan: dict[str, Any]) -> dict[str, Any]:
    d = await _laden(hass)
    grenze = (montag(dt_util.now().date()) - BEHALTEN).isoformat()
    d["plaene"] = {w: p for w, p in d["plaene"].items() if w >= grenze}
    d["plaene"][woche] = {**plan, "geaendert": dt_util.now().isoformat()}
    await d["store"].async_save({"plaene": d["plaene"]})
    return kurz(woche, d["plaene"][woche])


async def loeschen(hass: HomeAssistant, woche: str) -> None:
    d = await _laden(hass)
    if d["plaene"].pop(woche, None) is not None:
        await d["store"].async_save({"plaene": d["plaene"]})
