"""Ablage der Rezeptfotos im lokalen Medienordner (media-source://media_source/local/rezepte/…)."""

from __future__ import annotations

from pathlib import Path

from homeassistant.core import HomeAssistant

from .const import MEDIA_SUBDIR


def foto_ordner(hass: HomeAssistant) -> Path:
    """Ordner für Rezeptfotos: <lokaler Medienordner>/rezepte."""
    basis = hass.config.media_dirs.get("local") or hass.config.path("media")
    return Path(basis) / MEDIA_SUBDIR


def media_id(name: str) -> str:
    """media-source-Adresse eines gespeicherten Fotos."""
    return f"media-source://media_source/local/{MEDIA_SUBDIR}/{name}.jpg"


def ist_bild(daten: bytes) -> bool:
    """JPEG, PNG oder WebP an den ersten Bytes erkennen."""
    return (
        daten[:3] == b"\xff\xd8\xff"
        or daten[:8] == b"\x89PNG\r\n\x1a\n"
        or (daten[:4] == b"RIFF" and daten[8:12] == b"WEBP")
    )


def speichern(ordner: Path, name: str, daten: bytes) -> None:
    """Foto schreiben (läuft im Executor)."""
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / f"{name}.jpg").write_bytes(daten)
