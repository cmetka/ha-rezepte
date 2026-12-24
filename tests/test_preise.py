"""Preisdatenbank: Mengen lesen, Normalpreis wählen, Abruf mit Fortschritt und jede Zutat mit Preis im Vorschlag."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util

from custom_components.rezepte import preise
from custom_components.rezepte.angebote import QUELLEN, Angebot
from custom_components.rezepte.const import DOMAIN
from custom_components.rezepte.haushalt import Haushalt
from custom_components.rezepte.preise import (
    GRUNDZUTATEN,
    NAMEN,
    RICHTWERT,
    Grundpreis,
    angebot_je_einheit,
    grundpreis_aus,
    menge_aus,
    richtwerte,
)
from custom_components.rezepte.vorschlaege import anweisung, auswerten, posten

from .test_angebote import BeispielQuelle


@pytest.mark.parametrize(
    ("text", "erwartet"),
    [
        ("400-g-Pckg.", (400, "g")),
        ("je 500-g-Packung", (500, "g")),
        ("1,5 l", (1500, "ml")),
        ("6 x 1,5 l", (9000, "ml")),
        ("4 x 150 g", (600, "g")),
        ("je 1.000 g", (1000, "g")),
        ("2 x 1.500 ml", (3000, "ml")),
        ("1.5 l", (1500, "ml")),
        ("0,36 KG/ATG", (360, "g")),
        ("Tafel 100 Gramm", (100, "g")),
        ("circa 1 kg/Stück", (1000, "g")),
        ("10 Stück", (10, "st")),
        ("Eier aus Bodenhaltung, 18er-Packung", (18, "st")),
        ("Gurke, Stück", (1, "st")),
        ("je Bund", (1, "st")),
        ("lose", None),
        ("", None),
    ],
)
def test_menge_aus(text: str, erwartet) -> None:
    assert menge_aus(text) == erwartet


def test_grundpreis_und_angebot_je_einheit() -> None:
    assert grundpreis_aus("3,45 €/1 kg") == pytest.approx((0.00345, "g"))
    assert grundpreis_aus("1 kg = 7,99 €") == pytest.approx((0.00799, "g"))
    assert grundpreis_aus("(1 KG Preis = 6,13 €)") == pytest.approx((0.00613, "g"))
    assert grundpreis_aus("1 l = 1,98 €") == pytest.approx((0.00198, "ml"))
    assert grundpreis_aus("0,50 €/Stück") == (0.5, "st")
    assert grundpreis_aus("1.000 g = 5,55 €") == pytest.approx((0.00555, "g"))
    assert grundpreis_aus("1 kg = 3.98") == pytest.approx((0.00398, "g"))
    assert grundpreis_aus("") is None
    assert angebot_je_einheit(Angebot("penny", "Hack", 4.0, menge="500-g-Packung")) == (0.008, "g")
    assert angebot_je_einheit(Angebot("penny", "Hack", 4.0, grundpreis="1 kg = 8,00 €")) == pytest.approx((0.008, "g"))
    assert angebot_je_einheit(Angebot("penny", "Paprika", 1.49)) is None
    # Penny schreibt große Packungen mit Tausenderpunkt
    assert angebot_je_einheit(Angebot("penny", "XXL Gouda", 5.55, menge="je 1.000 g")) == pytest.approx((0.00555, "g"))


def test_grundzutaten_vollstaendig() -> None:
    assert len(NAMEN) == len(GRUNDZUTATEN) >= 140  # Namen eindeutig
    rw = richtwerte()
    assert set(rw) == set(NAMEN)  # jede Zutat hat einen Richtwert mit lesbarer Packung
    assert rw["Gemüsebrühe"].einheit == "ml" and rw["Gemüsebrühe"].menge == 6300
    assert rw["Gemüsebrühe"].packung == "126 g (ergibt ca. 6,3 l)"
    assert rw["Eier"] == Grundpreis("Eier", "Eier", 2.49, 10, "st", "10 Stück", RICHTWERT)


async def test_ohne_freigabe_kein_abruf(hass: HomeAssistant, eingerichtet) -> None:
    """Ohne Freigabe stoßen weder die Karte noch der Dienst einen Abruf an."""
    entry, _ = eingerichtet
    aufrufe: list[int] = []

    async def abrufen(*args):
        aufrufe.append(1)
        return {}

    with patch("custom_components.rezepte.async_register_card"), patch.object(preise, "abrufen", abrufen):
        hass.config_entries.async_update_entry(entry, options={**entry.options, "preise_freigabe": False})
        await hass.async_block_till_done()
        s = await preise.status(hass, starten=True)
        with pytest.raises(ServiceValidationError, match="nicht freigegeben"):
            await hass.services.async_call(DOMAIN, "preise_auffrischen", {}, blocking=True, return_response=True)
        await hass.async_block_till_done()
    assert not aufrufe and not s["freigabe"] and not s["laeuft"] and not s["versucht"]


# ---------- Zutaten mit Preis im Vorschlag ----------

GRUND = {
    "P1": Grundpreis("Zwiebeln", "Zwiebeln", 1.79, 2000, "g", "2 kg", RICHTWERT),
    "P2": Grundpreis("Schlagsahne", "Schlagsahne 200 g", 0.89, 200, "g", "200 g"),
    "P3": Grundpreis("Eier", "Eier, 10er", 2.50, 10, "st", "10 Stück"),
}
NUMMERN = {
    "A1": Angebot("penny", "Schweinefilet", 7.77, menge="1 kg"),
    "A2": Angebot("penny", "Paprika", 1.49),
}


def test_posten() -> None:
    namen = {"penny": "Penny"}
    p = posten({"text": "400 g Schweinefilet", "nr": "a1", "menge": 400}, NUMMERN, GRUND, namen)
    assert p == {
        "text": "400 g Schweinefilet", "preis": 3.11, "quelle": "angebot", "markt": "penny", "markt_name": "Penny",
        "packung": "Schweinefilet (1 kg) 7,77 €", "abteilung": "",
    }  # fmt: skip
    assert posten({"text": "2 Paprika", "nr": "A2", "menge": 2}, NUMMERN, GRUND, namen)["preis"] == 2.98  # Packungen
    assert posten({"text": "1 Paprika", "nr": "A2"}, NUMMERN, GRUND, namen)["preis"] == 1.49
    z = posten({"text": "1 Zwiebel", "nr": "P1", "menge": 150}, NUMMERN, GRUND, namen)
    assert (z["preis"], z["quelle"], z["herkunft"], z["packung"]) == (0.13, "normal", RICHTWERT, "2 kg 1,79 €")
    assert posten({"text": "2 Eier", "nr": "P3", "menge": "2"}, NUMMERN, GRUND, namen)["preis"] == 0.5
    assert posten({"text": "1 Prise Salz", "nr": "", "preis": 0.01}, NUMMERN, GRUND, namen)["quelle"] == "geschaetzt"
    assert posten({"text": "Wasser", "nr": "X9"}, NUMMERN, GRUND, namen)["preis"] is None
    assert posten("200 ml Sahne", NUMMERN, GRUND, namen) == {"text": "200 ml Sahne", "preis": None, "quelle": "", "packung": "", "abteilung": ""}
    # Menge offensichtlich in der falschen Einheit (Gramm statt Stück): höchstens die Packung
    assert posten({"text": "3 Eier", "nr": "P3", "menge": 150}, NUMMERN, GRUND, namen)["preis"] == 2.5
    assert posten({"text": "", "nr": "P1"}, NUMMERN, GRUND, namen) is None


def test_auswerten_jede_zutat_mit_preis() -> None:
    h = Haushalt(personen=2)
    a = {
        "rezepte": [
            {
                "titel": "Schweinefilet in Sahnesoße",
                "kategorie": "Hauptgericht",
                "zutaten": [
                    {"text": "400 g Schweinefilet", "nr": "A1", "menge": 400},
                    {"text": "1 Zwiebel", "nr": "P1", "menge": 150},
                    {"text": "200 g Schlagsahne", "nr": "P2", "menge": 200},
                    {"text": "Salz, Pfeffer", "nr": "", "preis": 0.05},
                ],
                "schritte": ["Anbraten.", "Sahne dazu."],
                "kosten": 99,
            },
            {"eigenes_rezept": "lasagne", "zutaten": [{"text": "1 Zwiebel", "nr": "P1", "menge": 100}], "schritte": []},
        ]
    }
    (v, eigen), _ = auswerten(a, NUMMERN, {"penny": "Penny"}, {"lasagne": "Lasagne"}, h, GRUND)
    assert [p["preis"] for p in v["posten"]] == [3.11, 0.13, 0.89, 0.05]
    assert v["kosten"] == 4.18 and v["angebote_summe"] == 3.11  # die Schätzung der KI (99) zählt nicht mehr
    assert v["zutaten"] == ["400 g Schweinefilet", "1 Zwiebel", "200 g Schlagsahne", "Salz, Pfeffer"]
    assert [x["name"] for x in v["angebote"]] == ["Schweinefilet"]
    assert "## Zutaten\n- 400 g Schweinefilet\n- 1 Zwiebel\n" in v["text"]
    assert "Kosten für 2 Personen (anteilig, Stand " in v["text"] and "): ca. 4,18 €\n" in v["text"]
    assert eigen["titel"] == "Lasagne" and eigen["kosten"] == 0.09 and eigen["text"] == ""


def test_anweisung_mit_normalpreisen() -> None:
    auftrag = anweisung(NUMMERN, {"penny": "Penny"}, Haushalt(personen=3), grund=GRUND)
    assert "A1 | Penny | Schweinefilet (1 kg) 7,77 € | – | Menge in g" in auftrag
    assert "A2 | Penny | Paprika 1,49 € | – | Menge in Packungen" in auftrag
    assert "----- NORMALPREISE" in auftrag
    assert "P1 | Zwiebeln | 2 kg | 1,79 € | Menge in g" in auftrag
    assert "P3 | Eier | 10 Stück | 2,50 € | Menge in Stück" in auftrag
    assert "ALLE Zutaten für 3 Personen" in auftrag and '"nr": "A12"' in auftrag
    assert "kosten:" not in auftrag  # Preise rechnet die Integration selbst


async def test_dienst_rechnet_mit_der_datenbank(hass: HomeAssistant, eingerichtet, ki_und_liste) -> None:
    aufrufe, antwort = ki_und_liste
    eier = next(n for n, g in preise.nummerieren(richtwerte()).items() if g.name == "Eier")
    antwort["wert"] = {
        "rezepte": [
            {
                "titel": "Paprika-Rührei",
                "zutaten": [
                    {"text": "6 Eier", "nr": eier, "menge": 6},
                    {"text": "2 Paprika", "nr": "A2", "menge": 2},
                ],
                "schritte": ["Braten."],
            }
        ]
    }
    with patch.dict(QUELLEN, {"penny": BeispielQuelle([Angebot("penny", "Hähnchen", 4.99), Angebot("penny", "Paprika", 1.49)])}):
        r = await hass.services.async_call(
            DOMAIN, "aus_angeboten", {"maerkte": ["penny"]}, blocking=True, return_response=True
        )
    auftrag = aufrufe["ki"][0]["instructions"]
    assert f"\n{eier} | Eier | 10 Stück | 2,49 € | Menge in Stück\n" in auftrag  # Richtwert ohne abgerufene Preise
    (v,) = r["vorschlaege"]
    assert [(p["preis"], p["quelle"]) for p in v["posten"]] == [(1.49, "normal"), (2.98, "angebot")]
    assert r["summe"] == 4.47 and r["preise"]["stand"] is None


async def test_preise_frueherer_quellen_entfallen(hass: HomeAssistant, hass_storage) -> None:
    """Gespeicherte Preise einer entfernten Quelle verschwinden beim Laden – auch aus der Datei."""
    milch = Grundpreis("Milch", "Milch 1 l", 0.95, 1000, "ml", "1 l")
    alt = Grundpreis("Ketchup", "ketchup 500ml", 0.01, 500, "ml", "500 ml", "Aldi Süd")
    stand = dt_util.utcnow().isoformat()
    hass_storage[preise.SPEICHER_SCHLUESSEL] = {
        "version": 1,
        "key": preise.SPEICHER_SCHLUESSEL,
        "data": {"liste": preise.LISTE_STAND, "stand": stand, "preise": [milch.als_dict(), alt.als_dict()]},
    }
    db = await preise.grundpreise(hass)
    assert db["Milch"] == milch and db["Ketchup"].quelle == RICHTWERT
    s = await preise.status(hass)
    assert (s["gefunden"], s["stand"]) == (1, stand)
    assert hass_storage[preise.SPEICHER_SCHLUESSEL]["data"]["preise"] == [milch.als_dict()]


async def test_dienst_preise_auffrischen(hass: HomeAssistant, eingerichtet) -> None:
    """rezepte.preise_auffrischen holt sofort neu – auch eine frische Datenbank; läuft schon ein Abruf, kein zweiter."""
    los = asyncio.Event()
    aufrufe: list[int] = []

    async def aldi(hass, ki, markt, zutaten, fortschritt):
        aufrufe.append(1)
        fortschritt(1, 2)
        await los.wait()
        return {"Milch": preise.Grundpreis("Milch", "Milch 1 l", 0.95, 1000, "ml", "1 l")}

    with patch.object(preise, "abrufen", aldi):
        a = await hass.services.async_call(DOMAIN, "preise_auffrischen", {}, blocking=True, return_response=True)
        assert a["preise"]["laeuft"]
        while not aufrufe:  # die Suche liest vorher die eigene Preisliste
            await asyncio.sleep(0.01)
        b = await hass.services.async_call(DOMAIN, "preise_auffrischen", {}, blocking=True, return_response=True)
        assert b["preise"]["laeuft"] and len(aufrufe) == 1  # kein zweiter Abruf daneben
        los.set()
        await hass.async_block_till_done()
        s = await preise.status(hass)
        assert not s["laeuft"] and s["gefunden"] == 1 and s["stand"]
        # Datenbank ist jetzt frisch – der Dienst holt trotzdem neu
        await hass.services.async_call(DOMAIN, "preise_auffrischen", {}, blocking=True, return_response=True)
        await hass.async_block_till_done()
    assert len(aufrufe) == 2


def _antwort(nr: int, preis, packung: str, quelle: str = "https://www.beispielmarkt.de/x") -> dict:
    return {"nr": nr, "artikel": "Artikel", "packung": packung, "preis": preis, "quelle": quelle}


def test_ki_preise_nur_belegt_und_plausibel() -> None:
    z = [NAMEN[n] for n in ("Zwiebeln", "Eier", "Gemüsebrühe", "Milch", "Butter")]
    g = preise.preise_aus_antwort(
        {"preise": [
            _antwort(1, "1,99 €", "2 kg"),
            _antwort(2, 2.79, "10 Stück", ""),  # ohne Beleg
            _antwort(3, 0.99, "126 g"),
            _antwort(4, 25, "1 l"),  # viel zu teuer
            _antwort(5, 1.59, "250 g", "https://www.supermarktcheck.de/butter"),  # hat widersprochen
            _antwort(9, 1, "1 kg"), "Unsinn", {"nr": "x"},
        ]}, z,
    )  # fmt: skip
    assert {n: (x.preis, x.menge, x.einheit, x.quelle) for n, x in g.items()} == {
        "Zwiebeln": (1.99, 2000, "g", preise.QUELLE), "Gemüsebrühe": (0.99, 6300, "ml", preise.QUELLE)}  # fmt: skip
    assert preise.preise_aus_antwort({"preise": None}, z) == {}


async def test_ki_preise_suchen_und_speichern(hass: HomeAssistant, eingerichtet, ki_und_liste, hass_storage) -> None:
    aufrufe, antwort = ki_und_liste
    antwort["wert"] = {"preise": []}
    assert not await preise.auffrischen(hass)
    assert len(aufrufe["ki"]) == 1  # nichts Belegtes: nicht weiterfragen
    s = await preise.status(hass, starten=True)  # erst in ein paar Stunden wieder
    assert s["versucht"] and not s["laeuft"] and s["gesamt"] == 5
    antwort["wert"] = {"preise": [_antwort(1, 1.99, "2 kg")]}
    assert await preise.auffrischen(hass)
    auftrag = aufrufe["ki"][1]["instructions"]
    assert "1 | Zwiebeln | 2 kg" in auftrag and "am besten bei Penny" in auftrag and "NICHTS aus dem Gedächtnis" in auftrag
    assert (await preise.grundpreise(hass))["Zwiebeln"].quelle == preise.QUELLE
    assert not await preise.auffrischen(hass)  # jünger als 4 Wochen
    hass.data.pop(preise.DATA_PREISE)  # Neustart
    assert (await preise.grundpreise(hass))["Zwiebeln"].preis == 1.99


async def test_eigene_preise_werden_nicht_gesucht(hass: HomeAssistant, eingerichtet, ki_und_liste) -> None:
    ordner = Path(hass.config.path("rezepte", "preise"))
    ordner.mkdir(parents=True, exist_ok=True)
    zeilen = [f"{z.name};;1;1000;g" for z in GRUNDZUTATEN]
    (ordner / "x.csv").write_text("zutat;markt;preis;menge;einheit\n" + "\n".join(zeilen), encoding="utf-8")
    assert not await preise.auffrischen(hass, immer=True)
    assert ki_und_liste[0]["ki"] == []
