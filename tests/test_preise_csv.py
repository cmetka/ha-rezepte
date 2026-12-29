"""Eigene Preisliste: config/rezepte/preise/*.csv, Auswahl nach Markt."""

from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant

from custom_components.rezepte import preise
from custom_components.rezepte.const import CONF_BEVORZUGT, CONF_MAERKTE, CONF_REIHENFOLGE, DOMAIN

KOPF = "zutat;markt;artikel;preis;menge;einheit;packung;normalpreis;angebot_bis\n"
LISTE = KOPF + (
    "Butter;;Butter;1,49;250;g;250 g;;\nButter;Penny;Penny Butter;1,29;250;g;250 g;;\n"
    "Butter;Lidl;Lidl Butter;1,19;250;g;250 g;;\nButter;REWE;Rewe Butter;0,99;250;g;250 g;;\n"
    "Zucchini;;Zucchini;0,10;500;g;500 g;;\nZucchini;Lidl;Zucchini lose;1,29;500;g;500 g;;\n"
    "Birnen;;Birnen;2,49;1000;g;1 kg;;\nKaputt;Lidl;x;abc;1;g;;;\n"
)


def _schreibe(hass: HomeAssistant, text: str, name: str = "meine_liste.csv") -> Path:
    ordner = Path(hass.config.path("rezepte", "preise"))
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / name).write_text(text, encoding="utf-8-sig")
    return ordner / name


def _waehle(hass: HomeAssistant, maerkte: list[str], rang: tuple[str, ...] = ()) -> None:
    e = hass.config_entries.async_entries(DOMAIN)[0]
    hass.config_entries.async_update_entry(e, options={**e.options, CONF_MAERKTE: maerkte, CONF_REIHENFOLGE: list(rang)})


@pytest.mark.parametrize(("maerkte", "rang", "butter"), [
    (["penny", "lidl"], (), "Lidl Butter"),  # günstigster gewählter Markt, REWE ist nicht gewählt
    (["penny", "lidl"], ("netto", "penny", "lidl"), "Penny Butter"),  # Reihenfolge schlägt günstiger, Netto hat keine
    (["penny", "lidl"], ("rewe", "lidl", "penny"), "Lidl Butter"),  # abgewählter Markt zählt nicht
    (["kaufland"], (), "Butter"),  # kein gewählter Markt hat einen Preis: Richtwert der Liste
    ([], (), "Rewe Butter"),
])
async def test_marktwahl(hass: HomeAssistant, eingerichtet, maerkte, rang, butter) -> None:
    _schreibe(hass, LISTE)
    _waehle(hass, maerkte, rang)
    g = await preise.grundpreise(hass)
    assert g["Butter"].artikel == butter


async def test_echter_preis_vor_richtwert_und_neue_zutaten(hass: HomeAssistant, eingerichtet) -> None:
    _schreibe(hass, LISTE)
    _waehle(hass, ["lidl"], ("lidl", "netto"))
    g = await preise.grundpreise(hass)
    assert g["Zucchini"].preis == 1.29
    assert g["Birnen"].quelle == preise.RICHTWERT
    assert "Kaputt" not in g
    assert "Birnen" in [x.name for x in preise.nummerieren(g).values()]
    s = await preise.status(hass)
    assert (s["liste"], s["reihenfolge"]) == (3, ["Lidl", "Netto"])


async def test_abgelaufenes_angebot(hass: HomeAssistant, eingerichtet) -> None:
    gestern = (date.today() - timedelta(days=2)).strftime("%d.%m.%Y")
    morgen = (date.today() + timedelta(days=2)).strftime("%d.%m.%Y")
    _schreibe(hass, KOPF + f"Butter;Lidl;b;0,85;250;g;250 g;0,99;{gestern}\nMilch;Lidl;m;0,50;1000;ml;1 l;0,99;{morgen}\n")
    _waehle(hass, ["lidl"])
    g = await preise.grundpreise(hass)
    assert (g["Butter"].preis, g["Milch"].preis) == (0.99, 0.5)


async def test_aenderung_und_loeschen_der_datei(hass: HomeAssistant, eingerichtet) -> None:
    datei = _schreibe(hass, KOPF + "Zucker;Penny;p;0,89;1000;g;1 kg;;\n")
    _waehle(hass, ["penny"])
    assert (await preise.grundpreise(hass))["Zucker"].preis == 0.89
    _schreibe(hass, KOPF + "Zucker;Penny;p;0,95;1000;g;1 kg;;\n")
    os.utime(datei, ns=(1, 1_500_000_000_000_000_000))
    assert (await preise.grundpreise(hass))["Zucker"].preis == 0.95
    datei.unlink()
    assert (await preise.grundpreise(hass))["Zucker"].quelle != "Penny"


async def test_websocket_reihenfolge(hass: HomeAssistant, eingerichtet, hass_ws_client) -> None:
    _waehle(hass, ["lidl", "rewe", "aldi_nord"])
    e = hass.config_entries.async_entries(DOMAIN)[0]
    hass.config_entries.async_update_entry(e, options={**e.options, CONF_BEVORZUGT: "lidl"})
    assert preise.markt_wahl(hass)[1] == ["Lidl"]  # Einstellung aus 2.7 gilt weiter
    c = await hass_ws_client(hass)
    rang = ["lidl", "netto", "rewe", "edeka", "aldi_nord"]
    await c.send_json_auto_id({"type": "rezepte/haushalt_speichern", "markt_reihenfolge": rang})
    assert (await c.receive_json())["result"]["reihenfolge"] == rang
    assert preise.prospekt_rang(hass) == "Lidl, dann Netto, dann Rewe, dann Aldi Nord"
    await c.send_json_auto_id({"type": "rezepte/haushalt_speichern", "markt_reihenfolge": ["quatsch"]})
    assert not (await c.receive_json())["success"]


async def test_mehrere_listenpreise(hass: HomeAssistant, eingerichtet) -> None:
    """quelle = Liste: Angebot, dann der Listenpreis nahe am Richtwert, dann der Preis der App."""
    gestern, morgen = ((date.today() + timedelta(days=t)).strftime("%d.%m.%Y") for t in (-1, 1))
    _schreibe(hass, "zutat;markt;artikel;preis;menge;einheit;normalpreis;angebot_bis;quelle\n" + (
        "Butter;;r;1,39;250;g;;;\nButter;Lidl;a;0,89;250;g;;;Liste\nButter;Lidl;b;1,29;250;g;;;Liste\n"
        f"Butter;Lidl;Marke;0,79;250;g;2,69;{gestern};App\n"
        "Zucker;;r;0,99;1000;g;;;\nZucker;Lidl;a;0,95;1000;g;;;Liste\n"
        f"Zucker;Lidl;Marke;0,49;1000;g;;{morgen};App\n"
        "Hefe;;r;0,49;42;g;;;\nHefe;Lidl;Hefeweizen;2,69;3000;ml;;;Liste\n"
        "Burger;;r;1,29;4;st;;;\nBurger;Lidl;a;0,99;300;g;;;Liste\nBurger;Lidl;b;4,99;500;g;;;Liste\n"
        "Mehl;;r;0,69;1000;g;;;\nMehl;Lidl;a;9,99;1000;g;;;Liste\nMehl;Lidl;App;0,75;1000;g;0,75;;App\n"
    ))
    _waehle(hass, ["lidl"], ("lidl",))
    g = await preise.grundpreise(hass)
    assert {n: g[n].preis for n in ("Butter", "Zucker", "Hefe", "Burger", "Mehl")} == {
        "Butter": 1.29, "Zucker": 0.49, "Hefe": 0.49, "Burger": 0.99, "Mehl": 0.75}
