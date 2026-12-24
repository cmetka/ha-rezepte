"""„Was kostet das heute?“: Auftrag, Preise je Zutat und Dienst."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from custom_components.rezepte.angebote import QUELLEN, Angebot
from custom_components.rezepte.const import CONF_MAERKTE, DOMAIN
from custom_components.rezepte.kosten import berechnen, gilt_am
from custom_components.rezepte.preise import nummerieren, richtwerte

from .test_angebote import BeispielQuelle

GRUND = nummerieren(richtwerte())
NR = {g.name: n for n, g in GRUND.items()}


def test_gilt_am() -> None:
    tag = dt_util.now().date()
    eins = timedelta(days=1)
    assert gilt_am(Angebot("penny", "x", 1), tag)
    assert gilt_am(Angebot("penny", "x", 1, gueltig_ab=tag, gueltig_bis=tag), tag)
    assert not gilt_am(Angebot("penny", "x", 1, gueltig_ab=tag + eins), tag)
    assert not gilt_am(Angebot("penny", "x", 1, gueltig_bis=tag - eins), tag)


def test_berechnen() -> None:
    nummern = {
        "A1": Angebot("penny", "Hackfleisch", 4.0, menge="500 g", hinweis="mit App"),
        "A2": Angebot("penny", "Braten", 8.0, hinweis="Preis je kg"),
    }
    zutaten = ["750 g Hack", "1,5 kg Braten", "1 Zwiebel", "1 l Wasser", "1 Msp. Safran", "Unbekanntes"]
    antwort = {
        "zutaten": [
            {"i": 5, "nr": "", "preis": 0.5, "packung_preis": "3,99 €"},
            {"i": 1, "nr": "a1", "menge": 750},
            {"i": 2, "nr": "A2", "menge": 1500},
            {"i": 3, "nr": NR["Zwiebeln"], "menge": 150},
            {"i": 4, "nr": "", "preis": 0},
            {"i": 99, "nr": "A1", "menge": 1},
            "Unsinn",
        ]
    }
    hack, braten, zwiebel, wasser, safran, fehlt = berechnen(antwort, zutaten, nummern, GRUND, {"penny": "Penny"})
    # Text immer aus dem Rezept, Reihenfolge wie im Rezept
    assert hack["text"] == "750 g Hack"
    assert (hack["preis"], hack["packung_preis"], hack["anteil"], hack["artikel"]) == (6.0, 4.0, 1.5, "A1")
    assert hack["markt_name"] == "Penny" and hack["hinweis"] == "mit App"
    # nach Gewicht: genau die Menge, keine Packung
    assert (braten["preis"], braten["packung_preis"], braten["anteil"]) == (12.0, None, None)
    assert zwiebel["quelle"] == "normal" and zwiebel["preis"] == 0.13 and zwiebel["packung_preis"] == 1.79
    assert 0 < zwiebel["anteil"] < 0.1
    assert (wasser["preis"], wasser["quelle"]) == (0.0, "gratis")
    assert (safran["preis"], safran["packung_preis"], safran["quelle"]) == (0.5, 3.99, "geschaetzt")
    assert fehlt["preis"] is None and fehlt["artikel"] == "Z6"


async def _aufruf(hass: HomeAssistant, **daten) -> dict:
    return await hass.services.async_call(DOMAIN, "was_kostet", daten, blocking=True, return_response=True)


async def test_dienst(hass: HomeAssistant, eingerichtet, ki_und_liste) -> None:
    aufrufe, antwort = ki_und_liste
    antwort["wert"] = {"zutaten": [{"i": 1, "nr": "A1", "menge": 250}, {"i": 2, "nr": NR["Zwiebeln"], "menge": 150}]}
    gestern = dt_util.now().date() - timedelta(days=1)
    quelle = BeispielQuelle(
        [Angebot("penny", "Altes Hack", 1.0, menge="500 g", gueltig_bis=gestern), Angebot("penny", "Hack", 4.0, menge="500 g")]
    )
    with patch.dict(QUELLEN, {"penny": quelle}):
        r = await _aufruf(hass, titel="Lasagne", maerkte=["penny"], zutaten=["250 g Hackfleisch", "1  Zwiebel"])
    auftrag = aufrufe["ki"][0]["instructions"]
    assert "1 | 250 g Hackfleisch\n2 | 1 Zwiebel" in auftrag
    assert "A1 | Penny | Hack (500 g) 4,00 €" in auftrag and "Altes Hack" not in auftrag
    assert r["summe"] == 2.13 and [p["anteil"] for p in r["posten"]][0] == 0.5
    # am Rezept wird nichts geändert
    assert not aufrufe["add"] and not aufrufe["update"] and not aufrufe["remove"]


async def test_dienst_ohne_maerkte_und_ohne_antwort(hass: HomeAssistant, eingerichtet, ki_und_liste) -> None:
    entry, _ = eingerichtet
    hass.config_entries.async_update_entry(entry, options={CONF_MAERKTE: []})
    await hass.async_block_till_done()  # Integration lädt mit den neuen Optionen neu
    aufrufe, antwort = ki_und_liste
    antwort["wert"] = {"zutaten": [{"i": 1, "nr": NR["Zwiebeln"], "menge": 150}]}
    r = await _aufruf(hass, zutaten=["1 Zwiebel"])
    assert r["summe"] == 0.13 and r["maerkte"] == []
    assert "ANGEBOTE (" not in aufrufe["ki"][0]["instructions"]
    antwort["wert"] = {"zutaten": []}
    with pytest.raises(HomeAssistantError, match="keine Preise"):
        await _aufruf(hass, zutaten=["1 Zwiebel"])
