"""Basis für eine Angebotsquelle – eine Supermarktkette."""

from __future__ import annotations

from collections.abc import Sequence

from homeassistant.core import HomeAssistant

from .modell import Angebot, Standort


class KeineAngebote(Exception):
    """Es gibt gerade keine Angebote; der Text sagt dem Nutzer, warum."""


class AngebotsQuelle:
    """Liefert die laufenden Angebote einer Kette. Abgelaufenes filtert `hole_angebote` selbst heraus."""

    markt: str = ""  # Schlüssel, z. B. "penny" (steht in den Optionen und Dienstaufrufen)
    name: str = ""  # Anzeigename, z. B. "Penny"

    async def hole(
        self, hass: HomeAssistant, standort: Standort, ki: Sequence[str] = (), neu: bool = False
    ) -> list[Angebot]:
        """Angebote holen. `ki`: ai_task-Entitäten (Haupt-KI, Ausweiche). `neu`: Gespeichertes nicht verwenden."""
        raise NotImplementedError
