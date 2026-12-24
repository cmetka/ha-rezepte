"""Eigene Angebote aus CSV-Dateien im Konfigurationsordner: rezepte/angebote/*.csv."""

from __future__ import annotations

import csv
import io
import logging
from datetime import date, datetime
from pathlib import Path

from homeassistant.core import HomeAssistant

from ..const import DOMAIN
from .modell import Angebot, preis_aus

_LOGGER = logging.getLogger(__name__)
DATA_EIGENE = f"{DOMAIN}_eigene_angebote"


def tag_aus(x: object) -> date | None:
    """'2026-12-28' oder '28.12.2026' -> Datum."""
    for muster in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(str(x or "").strip(), muster).date()
        except ValueError:
            continue
    return None


def zeilen_lesen(text: str, maerkte: dict[str, str]) -> list[Angebot]:
    """CSV -> Angebote. `markt` ist der Schlüssel oder der Name; Zeilen ohne Markt, Name oder Preis fallen weg."""
    schluessel = {**{k.casefold(): k for k in maerkte}, **{n.casefold(): k for k, n in maerkte.items()}}
    angebote: list[Angebot] = []
    for z in csv.DictReader(io.StringIO(text), delimiter=";"):
        w = {k: " ".join(str(v or "").split()) for k, v in z.items() if k and not isinstance(v, list)}
        markt, preis = schluessel.get(w.get("markt", "").casefold()), preis_aus(w.get("preis"))
        if not markt or not preis or not w.get("name"):
            continue
        angebote.append(
            Angebot(
                markt, w["name"][:120], preis, marke=w.get("marke", "")[:60], menge=w.get("menge", "")[:60],
                grundpreis=w.get("grundpreis", "")[:60], statt=preis_aus(w.get("statt")),
                kategorie=w.get("kategorie", "")[:60], gueltig_ab=tag_aus(w.get("gueltig_ab")),
                gueltig_bis=tag_aus(w.get("gueltig_bis")), hinweis=w.get("hinweis", "")[:80],
            )
        )  # fmt: skip
    return angebote


def _lesen(ordner: Path, stempel: tuple | None, maerkte: dict[str, str]) -> tuple[tuple, list[Angebot] | None]:
    """Nur neu lesen, wenn sich etwas geändert hat (sonst None). Läuft im Hintergrund-Thread."""
    dateien = sorted(ordner.glob("*.csv")) if ordner.is_dir() else []
    neu = tuple((d.name, d.stat().st_mtime_ns, d.stat().st_size) for d in dateien)
    if neu == stempel:
        return neu, None
    angebote: list[Angebot] = []
    for datei in dateien:
        try:
            angebote += zeilen_lesen(datei.read_text(encoding="utf-8-sig"), maerkte)
        except (OSError, UnicodeDecodeError, csv.Error) as err:
            _LOGGER.warning("Eigene Angebote %s nicht lesbar: %s", datei.name, err)
    return neu, angebote


async def eigene_angebote(hass: HomeAssistant, maerkte: dict[str, str]) -> list[Angebot]:
    """Alle eigenen Angebote, auch kommende und abgelaufene."""
    d = hass.data.setdefault(DATA_EIGENE, {"stempel": None, "angebote": []})
    ordner = Path(hass.config.path("rezepte", "angebote"))
    try:
        d["stempel"], neu = await hass.async_add_executor_job(_lesen, ordner, d["stempel"], maerkte)
    except OSError as err:
        _LOGGER.warning("Eigene Angebote nicht lesbar: %s", err)
        return d["angebote"]
    if neu is not None:
        d["angebote"] = neu
    return d["angebote"]
