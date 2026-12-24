"""Nährwerte, freie Fotos und das Nachtragen bei gespeicherten Rezepten."""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from custom_components.rezepte.bilder import begriffe_aus, bildsuche
from custom_components.rezepte.const import DOMAIN
from custom_components.rezepte.haushalt import Haushalt
from custom_components.rezepte.naehrwerte import kopf, kopfwert, setze_kopf
from custom_components.rezepte.vorschlaege import regeln


def test_kopfwert() -> None:
    n = {"kcal": "512 kcal", "fett": "20,4 g", "eiweiss": 0, "je": "Stück", "geschaetzt": False}
    assert kopfwert(n) == "512 kcal · Eiweiß 0 g · Fett 20 g · pro Stück (laut Rezept)"
    assert kopfwert({"kcal": 100, "je": "Topf"}) == "100 kcal · pro Portion (geschätzt)"
    assert kopfwert(None) == kopfwert({"kcal": None}) == kopfwert({"kcal": -5}) == ""


def test_setze_kopf() -> None:
    text = "Kategorie: Suppe\nBild: alt\n\n## Zutaten\n- Bild: nein\n"
    neu = setze_kopf(text, {"Bild": "neu", "Nährwerte": "1 kcal"})
    assert neu == "Kategorie: Suppe\nBild: neu\nNährwerte: 1 kcal\n\n## Zutaten\n- Bild: nein\n"
    assert setze_kopf(neu, {"Bild": ""}).startswith("Kategorie: Suppe\nNährwerte: 1 kcal\n\n## Zutaten")
    assert setze_kopf("## Zutaten\n- Ei", {"Bild": "x"}) == "Bild: x\n\n## Zutaten\n- Ei"
    assert kopf(neu, "bild") == "neu" and kopf("## Zutaten\nBild: x", "Bild") is None


def test_bildsuche() -> None:
    assert begriffe_aus(["pea soup", "", "pea soup"], "Erbsen: Suppe!") == ["pea soup", "Erbsen Suppe"]
    assert bildsuche("a, b\nBild: x", "") == "a, b Bild x" and bildsuche(None) == ""


async def test_ergaenzen(hass: HomeAssistant, eingerichtet, ki_und_liste) -> None:
    aufrufe, antwort = ki_und_liste
    antwort["wert"] = {"rezepte": [{"nr": 1, "naehrwerte": {"kcal": 700, "fett": 30}, "bild_suche": ["lasagna"]}, {"nr": 7}]}
    r = await hass.services.async_call(
        DOMAIN, "ergaenzen", {"rezepte": ["1", "fehlt"]}, blocking=True, return_response=True
    )
    assert r == {"ergaenzt": ["1"]}
    auftrag = aufrufe["ki"][0]["instructions"]
    assert "=== 1: Lasagne ===" in auftrag and "- 500 g Hackfleisch" in auftrag and "1. Backen." not in auftrag
    neu = aufrufe["update"][0]
    assert neu["item"] == "1"
    assert neu["description"] == (
        "Kategorie: Hauptgericht\nNährwerte: 700 kcal · Fett 30 g · pro Portion (geschätzt)\n"
        "Bildsuche: lasagna, Lasagne\n\n"
        "## Zutaten\n- 500 g Hackfleisch\n- 1 Zwiebel\n\n## Zubereitung\n1. Backen.\n"
    )


def test_ziel_kalorien_kochzeit() -> None:
    h = Haushalt.aus({"ziel": "abnehmen", "kcal_tag": 2000, "kochzeit": "30", "personen": 3, "kinder": 1})
    text = "\n".join(regeln(h))
    assert h.kcal_gericht == 700
    assert "etwa 700 kcal pro Erwachsenen-Portion" in text and "höchstens 30 Minuten Gesamtzeit" in text
    assert "Ziel Abnehmen" in text and "gelten nur für die Erwachsenen" in text
    # zu niedrige Vorgaben und Unsinn zählen nicht, 0 heißt: keine Vorgabe (auch gegen die Optionen)
    assert Haushalt.aus({"kcal_tag": 900}).kcal_tag is None
    h = Haushalt.aus({"kcal_tag": 0, "kochzeit": 0, "ziel": "quatsch"}, {"kcal_tag": 2500, "kochzeit": 20})
    assert (h.kcal_tag, h.kochzeit, h.ziel) == (None, None, "egal")
