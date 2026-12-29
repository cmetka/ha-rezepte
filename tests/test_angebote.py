"""Rezepte aus Angeboten: Ketten, Zwischenspeicher, Dienste, KI-Auftrag und Auswertung – mit Test-Quelle."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from custom_components.rezepte.angebote import DATA_CACHE, MAERKTE, QUELLEN, Angebot, Standort, hole_angebote
from custom_components.rezepte.angebote.quelle import AngebotsQuelle, KeineAngebote
from custom_components.rezepte.const import (
    CONF_AI_TASK,
    CONF_ANZAHL,
    CONF_BUDGET,
    CONF_ERNAEHRUNG,
    CONF_GERAETE,
    CONF_MAERKTE,
    CONF_OHNE,
    CONF_PERSONEN,
    CONF_PLZ,
    CONF_PREISE_FREIGABE,
    CONF_SCHWERPUNKTE,
    CONF_TODO,
    DOMAIN,
)
from custom_components.rezepte.haushalt import Haushalt


class BeispielQuelle(AngebotsQuelle):
    """Liefert feste Angebote und merkt sich die Aufrufe."""

    markt = "penny"
    name = "Penny"

    def __init__(self, angebote: list[Angebot] | Exception) -> None:
        self.angebote = angebote
        self.aufrufe: list[Standort] = []
        self.ki: list[list[str]] = []

    async def hole(self, hass: HomeAssistant, standort: Standort, ki: Sequence[str] = (), neu: bool = False) -> list[Angebot]:
        self.aufrufe.append(standort)
        self.ki.append(list(ki))
        if isinstance(self.angebote, Exception):
            raise self.angebote
        return self.angebote


def _angebote() -> list[Angebot]:
    heute = dt_util.now().date()
    return [
        Angebot("penny", "Hähnchenbrustfilet", 4.99, menge="1 kg", statt=6.99, gueltig_bis=heute + timedelta(days=3)),
        Angebot("penny", "Paprika rot", 1.49),
        Angebot("penny", "Herrensocken", 3.99, kategorie="Non-Food"),
        Angebot("penny", "Gestern-Joghurt", 0.39, gueltig_bis=heute - timedelta(days=1)),
    ]


KI_VORSCHLAEGE = {
    "rezepte": [
        {
            "titel": "Hähnchen-Paprika-Pfanne",
            "kategorie": "Hauptgericht",
            "portionen": 3,
            "zeit": "25 Min.",
            "zutaten": ["600 g Hähnchenbrust", "2 Paprika", "Salz"],
            "schritte": ["Anbraten.", "Paprika dazu."],
            "tipp": "Mit Reis.",
            "angebote": ["A1", "a2", "A99", "A1"],
            "kosten": "7,50",
            "eigenes_rezept": "",
        },
        {"titel": "egal", "eigenes_rezept": "lasagne", "angebote": [], "zutaten": [], "schritte": []},
        {"titel": "", "angebote": ["A1"]},
    ],
    "hinweis": "",
}


def test_ketten() -> None:
    assert list(MAERKTE) == ["penny", "lidl", "aldi_nord", "aldi_sued", "rewe", "kaufland", "netto"]
    assert MAERKTE["aldi_sued"] == "Aldi Süd"


async def test_zwischenspeicher_und_ablauf(hass: HomeAssistant) -> None:
    quelle = BeispielQuelle(_angebote())
    ort = Standort(plz="30159")
    with patch.dict(QUELLEN, {"penny": quelle}):
        erst = await hole_angebote(hass, ["penny"], ort)
        await hole_angebote(hass, ["penny"], ort)
        assert len(quelle.aufrufe) == 1
        assert [a.name for a in erst[0].angebote] == ["Hähnchenbrustfilet", "Paprika rot", "Herrensocken"]
        hass.data[DATA_CACHE][("penny", ort)].stand -= timedelta(hours=7)
        await hole_angebote(hass, ["penny"], ort)
        assert len(quelle.aufrufe) == 2
        await hole_angebote(hass, ["penny"], Standort(plz="10115"))
        assert len(quelle.aufrufe) == 3


async def test_kaputte_quelle_stoert_andere_nicht(hass: HomeAssistant) -> None:
    with patch.dict(QUELLEN, {"penny": BeispielQuelle(RuntimeError("kaputt")), "rewe": BeispielQuelle(KeineAngebote("Rewe: nichts"))}):
        penny, rewe = await hole_angebote(hass, ["penny", "rewe"], Standort())
    assert penny.fehler == "Penny: Angebote gerade nicht verfügbar."
    assert rewe.fehler == "Rewe: nichts"
    assert [k[0] for k in hass.data[DATA_CACHE]] == ["rewe"]  # „nichts gefunden“ wird gemerkt, ein Absturz nicht


async def test_aus_angeboten(hass: HomeAssistant, eingerichtet, ki_und_liste) -> None:
    aufrufe, antwort = ki_und_liste
    antwort["wert"] = KI_VORSCHLAEGE
    quelle = BeispielQuelle(_angebote())
    with patch.dict(QUELLEN, {"penny": quelle, "rewe": BeispielQuelle(KeineAngebote("Rewe: nichts"))}):
        r = await hass.services.async_call(
            DOMAIN,
            "aus_angeboten",
            {"personen": 3, "anzahl": 2, "ernaehrung": "alles", "wunsch": " schnell "},
            blocking=True,
            return_response=True,
        )
        assert quelle.aufrufe == [Standort(plz="30159")]
        assert quelle.ki == [["ai_task.test", "ai_task.test"]]  # Haupt-KI und (ohne Ausweiche) nochmal die Haupt-KI

        auftrag = aufrufe["ki"][0]["instructions"]
        assert "Plane 2 verschiedene Gerichte für 3 Personen" in auftrag
        assert "Wünsche des Haushalts: schnell" in auftrag
        assert "A1 | Penny | Hähnchenbrustfilet (1 kg) 4,99 € statt 6,99 €" in auftrag
        assert "A3 | Penny | Herrensocken 3,99 € | Non-Food" in auftrag
        assert "Gestern-Joghurt" not in auftrag
        assert "- Lasagne: 500 g Hackfleisch, 1 Zwiebel" in auftrag

        neu, eigen = r["vorschlaege"]
        assert [a["name"] for a in neu["angebote"]] == ["Hähnchenbrustfilet", "Paprika rot"]
        assert neu["angebote"][0]["markt_name"] == "Penny"
        assert neu["angebote_summe"] == 6.48
        assert neu["kosten"] == 7.5
        assert neu["portionen"] == 3 and not neu["eigenes_rezept"]
        bis = (dt_util.now().date() + timedelta(days=3)).strftime("%d.%m.")
        assert neu["text"].startswith("Kategorie: Hauptgericht\nPortionen: 3\nZeit: 25 Min.\n")
        assert "Quelle: Vorschlag aus den Angeboten (Penny)\n" in neu["text"]
        assert "## Tipp\nMit Reis.\n\nKosten für 3 Personen (anteilig, Stand " in neu["text"]
        assert "): ca. 7,50 €\n🏷️ Im Angebot (Stand " in neu["text"]  # alte Antwort ohne Preise je Zutat
        assert f"Penny: Hähnchenbrustfilet (1 kg) 4,99 € statt 6,99 € – bis {bis}\nPenny: Paprika rot 1,49 €\n" in neu["text"]
        assert eigen["titel"] == "Lasagne" and eigen["eigenes_rezept"] and eigen["text"] == ""
        assert r["hinweis"] == "Rewe: nichts"
        assert aufrufe["add"] == []

        r = await hass.services.async_call(
            DOMAIN, "aus_angeboten", {"maerkte": "penny", "speichern": True, "eigene_rezepte": False},
            blocking=True, return_response=True,
        )
    assert len(quelle.aufrufe) == 1  # aus dem Zwischenspeicher
    assert "EIGENE REZEPTE" not in aufrufe["ki"][1]["instructions"]
    assert [a["item"] for a in aufrufe["add"]] == ["Hähnchen-Paprika-Pfanne"]
    # ohne eigene Rezepte ist "lasagne" unbekannt und ohne Zutaten -> kein Vorschlag
    assert [(v["titel"], v["gespeichert"]) for v in r["vorschlaege"]] == [("Hähnchen-Paprika-Pfanne", True)]


async def test_ki_ohne_vorschlag(hass: HomeAssistant, eingerichtet, ki_und_liste) -> None:
    _, antwort = ki_und_liste
    antwort["wert"] = {"rezepte": [], "hinweis": "Diese Woche nur Non-Food."}
    with patch.dict(QUELLEN, {"penny": BeispielQuelle(_angebote())}), pytest.raises(HomeAssistantError, match="Non-Food"):
        await hass.services.async_call(DOMAIN, "aus_angeboten", {"maerkte": ["penny"]}, blocking=True, return_response=True)


async def test_einrichtung_mit_haushalt(hass: HomeAssistant) -> None:
    with patch("custom_components.rezepte.async_setup_entry", return_value=True), patch(
        "custom_components.rezepte.async_setup", return_value=True
    ):
        r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_TODO: "todo.rezepte", CONF_AI_TASK: "ai_task.x"})
        assert r["step_id"] == "haushalt"
        haushalt = {
            CONF_MAERKTE: ["lidl", "kaufland"],
            CONF_PERSONEN: 4,
            CONF_BUDGET: 70,
            CONF_GERAETE: ["herd", "heissluftfritteuse"],
            CONF_ERNAEHRUNG: "flexitarisch",
            CONF_OHNE: ["fisch"],
        }
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {**haushalt, CONF_PLZ: "301"})
        assert r["type"] is FlowResultType.FORM and r["step_id"] == "haushalt" and r["errors"] == {CONF_PLZ: "plz"}
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {**haushalt, CONF_PLZ: "30159"})
        assert r["type"] is FlowResultType.CREATE_ENTRY
        assert r["data"] == {CONF_TODO: "todo.rezepte", CONF_AI_TASK: "ai_task.x", **haushalt, CONF_PLZ: "30159", CONF_PREISE_FREIGABE: True}


async def test_haushalt_konfigurieren(hass: HomeAssistant, eingerichtet) -> None:
    """Haushalt ändern lässt die Listen in Ruhe; geleerte Felder gelten als leer, nicht als alter Wert."""
    entry, _ = eingerichtet
    r = await hass.config_entries.options.async_init(entry.entry_id)
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "haushalt"})
    assert r["step_id"] == "haushalt"
    with patch("custom_components.rezepte.async_register_card"):
        r = await hass.config_entries.options.async_configure(
            r["flow_id"], {CONF_PERSONEN: 3.0, CONF_ANZAHL: 4.0, CONF_SCHWERPUNKTE: ["keto"]}
        )
        await hass.async_block_till_done()
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_MAERKTE] == [] and entry.options[CONF_PLZ] == "" and entry.options[CONF_BUDGET] == ""
    assert CONF_TODO not in entry.options
    h = Haushalt.aus({**entry.data, **entry.options})
    assert (h.personen, h.anzahl, h.budget, h.schwerpunkte) == (3, 4, None, ["keto"])
    with pytest.raises(HomeAssistantError, match="Keine Supermärkte"):
        await hass.services.async_call(DOMAIN, "angebote_holen", {}, blocking=True, return_response=True)


def test_meal_prep_regel() -> None:
    """„Meal Prep & Vorkochen“ gibt der KI die Regeln fürs Vorkochen mit: Haltbarkeit, Boxen, Tipp zum Aufwärmen."""
    from custom_components.rezepte.vorschlaege import regeln

    text = " ".join(regeln(Haushalt.aus({CONF_SCHWERPUNKTE: ["vorkochen"]}, {})))
    assert "Meal Prep" in text and "3–4 Tage" in text and "aufwärmt" in text


def test_haushalt_mit_kindern() -> None:
    """Kinder zählen mit, essen aber weniger: die KI rechnet mit Erwachsenen-Portionen."""
    from custom_components.rezepte.vorschlaege import regeln

    h = Haushalt.aus({CONF_PERSONEN: 4, "kinder": 2}, {})
    assert (h.personen, h.kinder, h.erwachsene, h.esser) == (4, 2, 2, 3.5)
    assert h.fuer() == "4 Personen (2 Erwachsene, 2 Kinder)"
    assert "Davon 2 Kinder: Kinderportionen sind kleiner – Mengen und Kosten für etwa 3,5 Erwachsenen-Portionen" in " ".join(
        regeln(h)
    )
    assert Haushalt.aus({CONF_PERSONEN: 2, "kinder": 5}, {}).kinder == 1  # mindestens eine Person ist erwachsen
    assert Haushalt.aus({CONF_PERSONEN: 1, "kinder": 1}, {}).fuer() == "1 Person"
    assert Haushalt.aus({CONF_PERSONEN: 3, "kinder": 1}, {}).fuer() == "3 Personen (2 Erwachsene, 1 Kind)"
    assert not any("Kinder" in r for r in regeln(Haushalt.aus({CONF_PERSONEN: 3}, {})))


async def test_woche_im_voraus(hass: HomeAssistant, eingerichtet, ki_und_liste) -> None:
    """Woche im Voraus: nur Angebote, die dann gelten – ohne Prospekt plant die KI mit Normalpreisen."""
    aufrufe, antwort = ki_und_liste
    antwort["wert"] = {
        "rezepte": [
            {
                **KI_VORSCHLAEGE["rezepte"][0],
                "beschreibung": "  Saftig und schnell.\n",
                "merkmale": ["Schnell", "schnell", "unbekannt", "eintopf"],
                "zutaten": [
                    {"text": "600 g Hähnchenbrust", "nr": "", "preis": 6, "abteilung": "fleisch_fisch"},
                    {"text": "Salz", "abteilung": "Gewuerze"},
                    {"text": "1 Sack Glück", "abteilung": "zauberei"},
                ],
            }
        ],
        "hinweis": "",
    }
    heute = dt_util.now().date()
    naechste = heute + timedelta(days=7 - heute.weekday())
    with patch.dict(QUELLEN, {"penny": BeispielQuelle(_angebote())}):
        r = await hass.services.async_call(
            DOMAIN,
            "aus_angeboten",
            {"maerkte": ["penny"], "anzahl": 1, "personen": 3, "kinder": 1, "ab": naechste.isoformat(),
             "eigene_rezepte": False},
            blocking=True,
            return_response=True,
        )
    auftrag = aufrufe["ki"][0]["instructions"]
    # „Paprika rot“ hat kein Ablaufdatum und bleibt; das Hähnchen gilt nur bis in 3 Tagen
    assert ("Penny | Hähnchenbrustfilet" in auftrag) == (heute + timedelta(days=3) >= naechste)
    assert "Penny | Paprika rot 1,49 €" in auftrag
    assert "Plane 1 verschiedene Gerichte für 3 Personen (2 Erwachsene, 1 Kind) aus den aktuellen" in auftrag
    assert r["ab"] == naechste.isoformat() and r["mit_angeboten"]
    v = r["vorschlaege"][0]
    assert v["beschreibung"] == "Saftig und schnell."
    assert v["merkmale"] == ["schnell", "eintopf"]
    assert [p["abteilung"] for p in v["posten"]] == ["fleisch_fisch", "gewuerze", ""]
    assert v["tipp"] == "Mit Reis."

    # Keine Angebote: kein Fehler, sondern Plan mit Normalpreisen
    ohne = [Angebot("penny", "Brot", 0.99, gueltig_bis=heute + timedelta(days=1))]
    hass.data.pop(DATA_CACHE, None)  # Angebote liegen sonst 6 Stunden im Zwischenspeicher
    with patch.dict(QUELLEN, {"penny": BeispielQuelle(ohne)}):
        r = await hass.services.async_call(
            DOMAIN, "aus_angeboten", {"maerkte": ["penny"], "anzahl": 1, "ab": naechste.isoformat()},
            blocking=True, return_response=True,
        )
    auftrag = aufrufe["ki"][1]["instructions"]
    assert "Für diese Woche gibt es keine Angebote: plane günstig mit den Normalpreisen" in auftrag
    assert "----- ANGEBOTE" not in auftrag and "Brot 0,99" not in auftrag
    assert not r["mit_angeboten"] and r["hinweis"].startswith("Für diese Woche gibt es keine Angebote")

    # auch diese Woche: ohne Angebote mit Normalpreisen planen
    hass.data.pop(DATA_CACHE, None)
    with patch.dict(QUELLEN, {"penny": BeispielQuelle([])}):
        r = await hass.services.async_call(
            DOMAIN, "aus_angeboten", {"maerkte": ["penny"], "ab": heute.isoformat()}, blocking=True, return_response=True
        )
    assert r["vorschlaege"] and not r["mit_angeboten"]


def test_haushalt_aus() -> None:
    aufruf = {CONF_PERSONEN: 5, CONF_BUDGET: 0, CONF_GERAETE: [], CONF_ERNAEHRUNG: "vegan"}
    optionen = {
        CONF_PERSONEN: 2,
        CONF_ANZAHL: "4",
        CONF_BUDGET: 50,
        CONF_GERAETE: ["herd"],
        CONF_SCHWERPUNKTE: "viel_fleisch, keto, quatsch",
        CONF_OHNE: ["ei", "ei", "nix"],
    }
    h = Haushalt.aus(aufruf, optionen)
    # Aufruf gewinnt (auch 0 = kein Limit und [] = alle Geräte), sonst Optionen; Unbekanntes fällt weg
    assert h.als_dict() == {
        "personen": 5,
        "kinder": 0,
        "anzahl": 4,
        "budget": None,
        "geraete": [],
        "ernaehrung": "vegan",
        "schwerpunkte": ["keto"],  # „viel Fleisch“ passt nicht zu vegan
        "ohne": ["ei"],
        "ziel": "egal",
        "kcal_tag": None,
        "kochzeit": None,
    }
    assert Haushalt.aus({CONF_PERSONEN: 99, CONF_ANZAHL: "", CONF_BUDGET: "45,50", CONF_ERNAEHRUNG: "keto"}).als_dict() == {
        **Haushalt().als_dict(),
        "budget": 45.5,
    }


async def test_wochenplan_mit_budget_und_vorlieben(hass: HomeAssistant, eingerichtet, ki_und_liste) -> None:
    aufrufe, antwort = ki_und_liste
    gericht = KI_VORSCHLAEGE["rezepte"][0]
    antwort["wert"] = {
        "rezepte": [
            {
                **gericht,
                "kosten": 9,
                "geraete": ["herd", "Backofen", "toaster"],
                "naehrwerte": {"kcal": "512", "kohlenhydrate": "12 g", "eiweiss": 41.4, "fett": None},
            },
            {**gericht, "titel": "Ofengemüse", "angebote": ["A2"], "kosten": None, "geraete": [], "naehrwerte": "viel"},
        ],
        "hinweis": "",
    }
    with patch.dict(QUELLEN, {"penny": BeispielQuelle(_angebote())}):
        r = await hass.services.async_call(
            DOMAIN,
            "aus_angeboten",
            {
                "maerkte": ["penny"],
                "personen": 4,
                "anzahl": 2,
                "budget": 10,
                "geraete": ["herd", "heissluftfritteuse"],
                "ernaehrung": "flexitarisch",
                "schwerpunkte": ["keto", "schnell"],
                "ohne": ["fisch", "schwein"],
                "ausschliessen": ["Lasagne", "Chili"],
                "eigene_rezepte": False,
            },
            blocking=True,
            return_response=True,
        )
    auftrag = aufrufe["ki"][0]["instructions"]
    assert "Plane 2 verschiedene Gerichte für 4 Personen" in auftrag
    assert "Vorhandene Küchengeräte: Herd, Heißluftfritteuse. Nur Gerichte, die sich allein damit" in auftrag
    assert "Flexitarisch: überwiegend vegetarisch" in auftrag
    assert "Keto/Low Carb: höchstens 25 g Kohlenhydrate pro Portion" in auftrag
    assert "Schnell: höchstens 30 Minuten" in auftrag
    assert "Strikt ohne: Fisch; Schweinefleisch (auch Speck" in auftrag
    assert "Budget: höchstens 10,00 € für alle 2 Gerichte zusammen (im Schnitt ca. 5,00 € pro Gericht für 4 Personen)" in auftrag
    assert "Diese Gerichte gab es in den letzten bzw. kommenden 14 Tagen schon im Plan – nicht noch einmal vorschlagen: Lasagne; Chili" in auftrag
    assert "- portionen: 4." in auftrag

    pfanne, ofen = r["vorschlaege"]
    assert pfanne["geraete"] == ["herd", "backofen"] and pfanne["geraete_fehlen"] == ["backofen"]
    assert pfanne["naehrwerte"] == {"kcal": 512, "kohlenhydrate": 12, "eiweiss": 41, "fett": None, "ballaststoffe": None}
    assert "\nNährwerte: 512 kcal · Kohlenhydrate 12 g · Eiweiß 41 g · pro Portion (geschätzt)\n" in pfanne["text"]
    assert "Geräte: Herd, Backofen\n🏷️ Im Angebot" in pfanne["text"]
    assert ofen["kosten"] is None and ofen["angebote_summe"] == 1.49 and ofen["naehrwerte"] is None
    assert ofen["geraete_fehlen"] == []
    # 9 € geschätzt + 1,49 € nur aus den Angeboten
    assert (r["summe"], r["budget"], r["rest"]) == (10.49, 10.0, -0.49)
    assert "über dem Budget" not in r["hinweis"]  # bis 50 Cent drüber zählt noch als passend
    assert r["haushalt"]["personen"] == 4 and r["haushalt"]["ohne"] == ["fisch", "schwein"]

    antwort["wert"]["rezepte"][0]["kosten"] = 14
    with patch.dict(QUELLEN, {"penny": BeispielQuelle(_angebote())}):
        r = await hass.services.async_call(
            DOMAIN, "aus_angeboten", {"maerkte": ["penny"], "budget": 10, "eigene_rezepte": False},
            blocking=True, return_response=True,
        )
    assert r["hinweis"] == (
        "Nur 2 von 5 Gerichten passen – mit „Weiteres Gericht“ nachlegen. Zusammen ca. 15,49 € – 5,49 € über dem Budget."
    )
    # ohne Angabe im Aufruf: Haushalt aus der Einrichtung (hier nichts gesetzt -> Standard)
    auftrag = aufrufe["ki"][1]["instructions"]
    assert "Plane 5 verschiedene Gerichte für 2 Personen" in auftrag
    assert "Küchengeräte" not in auftrag.split("Felder je Gericht")[0] and "Strikt ohne" not in auftrag

    # liefert die KI mehr als gewünscht, wird auf die Anzahl gekürzt
    with patch.dict(QUELLEN, {"penny": BeispielQuelle(_angebote())}):
        r = await hass.services.async_call(
            DOMAIN, "aus_angeboten", {"maerkte": ["penny"], "anzahl": 1, "eigene_rezepte": False},
            blocking=True, return_response=True,
        )
    assert [v["titel"] for v in r["vorschlaege"]] == ["Hähnchen-Paprika-Pfanne"] and r["hinweis"] == ""


async def test_haushalt_von_der_karte(hass: HomeAssistant, eingerichtet, hass_ws_client) -> None:
    entry, _ = eingerichtet
    ws = await hass_ws_client(hass)
    with patch("custom_components.rezepte.async_register_card"):
        await ws.send_json(
            {
                "id": 1,
                "type": "rezepte/haushalt_speichern",
                "maerkte": ["lidl"],
                "personen": 3,
                "budget": 55.5,
                "geraete": ["mikrowelle"],
                "ernaehrung": "pescetarisch",
                "ohne": ["nuesse"],
            }
        )
        r = await ws.receive_json()
        await hass.async_block_till_done()
    assert r["success"]
    assert r["result"]["maerkte"] == ["lidl"]
    assert r["result"]["haushalt"] == {
        "personen": 3,
        "kinder": 0,
        "anzahl": 5,
        "budget": 55.5,
        "geraete": ["mikrowelle"],
        "ernaehrung": "pescetarisch",
        "schwerpunkte": [],
        "ohne": ["nuesse"],
        "ziel": "egal",
        "kcal_tag": None,
        "kochzeit": None,
    }
    assert {**entry.data, **entry.options}[CONF_PLZ] == "30159"  # PLZ nur über Konfigurieren (Admin)

    with patch("custom_components.rezepte.async_register_card"):
        await ws.send_json({"id": 2, "type": "rezepte/haushalt_speichern", "budget": None})
        r = await ws.receive_json()
        await hass.async_block_till_done()
    assert r["result"]["haushalt"]["budget"] is None and r["result"]["haushalt"]["personen"] == 3

    await ws.send_json({"id": 3, "type": "rezepte/haushalt_speichern", "ernaehrung": "keto"})
    r = await ws.receive_json()
    assert not r["success"]
