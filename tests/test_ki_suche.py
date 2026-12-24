"""Angebote aus eigenen Dateien und über die KI des Nutzers – keine eingebauten Abrufe."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.rezepte.angebote import DATA_CACHE, Standort, hole_angebote, vorab_lesen
from custom_components.rezepte.angebote.ki_suche import DATA_SPEICHER, auswerten, beleg

KI = ["ai_task.test"]


def _angebot(**extra) -> dict:
    heute = dt_util.now().date()
    return {
        "name": "Butter", "menge": "250 g", "preis": "0,99", "statt": 1.99, "gueltig_ab": heute.isoformat(),
        "gueltig_bis": (heute + timedelta(days=5)).isoformat(), "quelle": "https://www.beispiel.de/prospekt", **extra,
    }  # fmt: skip


def test_kein_abruf_von_supermarktseiten() -> None:
    """Bis die Märkte zustimmen, darf im Code keine Adresse eines Markts stehen."""
    ordner = Path(__file__).parent.parent / "custom_components" / "rezepte"
    text = "\n".join(d.read_text(encoding="utf-8").lower() for d in ordner.rglob("*.py"))
    for adresse in ("penny.de", "lidl.de", "leaflets", "aldi-nord.de", "aldi-sued.de", "rewe.de", "kaufland.de", "edeka.de", "netto-online"):
        assert adresse not in text, adresse


def test_beleg() -> None:
    assert beleg(" https://www.beispiel.de/a ") == "https://www.beispiel.de/a"
    for x in ("", None, "Prospekt", "ftp://a.de/x", "https://localhost/x", "https://www.supermarktcheck.de/x", "https://[kaputt"):
        assert beleg(x) == "", x


def test_auswerten() -> None:
    heute = dt_util.now().date()
    tag = lambda n: (heute + timedelta(days=n)).isoformat()  # noqa: E731
    a = auswerten(
        {"angebote": [
            _angebot(), _angebot(),  # doppelt
            _angebot(name="Ohne Beleg", quelle=""), _angebot(name="Ohne Ende", gueltig_bis=""),
            _angebot(name="Vorbei", gueltig_ab=tag(-9), gueltig_bis=tag(-2)), _angebot(name="Ewig", gueltig_bis=tag(200)),
            _angebot(name="Ohne Preis", preis=None), _angebot(name="Milch", statt=0.5, hinweis="mit App"), "Unsinn",
        ]}, "penny", heute,
    )  # fmt: skip
    assert [(x.name, x.preis, x.statt, x.hinweis) for x in a] == [
        ("Butter", 0.99, 1.99, "laut KI"), ("Milch", 0.99, None, "mit App, laut KI")]  # fmt: skip
    assert auswerten({"angebote": "nichts"}, "penny", heute) == []


async def test_suche_speichern_und_neu(hass: HomeAssistant, eingerichtet, ki_und_liste) -> None:
    aufrufe, antwort = ki_und_liste
    antwort["wert"] = {"angebote": [_angebot()]}
    ort = Standort(plz="30159")
    (penny,) = await hole_angebote(hass, ["penny"], ort, KI)
    assert [a.name for a in penny.angebote] == ["Butter"] and not penny.fehler
    auftrag = aufrufe["ki"][0]["instructions"]
    assert "Angebote von Penny in Deutschland für einen Markt nahe der Postleitzahl 30159" in auftrag
    hass.data.pop(DATA_CACHE)
    hass.data.pop(DATA_SPEICHER)  # wie nach einem Neustart
    assert (await hole_angebote(hass, ["penny"], ort, KI))[0].angebote and len(aufrufe["ki"]) == 1
    await vorab_lesen(hass, ["penny"], ort, KI, neu=True)
    assert len(aufrufe["ki"]) == 2


async def test_nichts_gefunden_und_ohne_freigabe(hass: HomeAssistant, eingerichtet, ki_und_liste) -> None:
    entry, _ = eingerichtet
    aufrufe, antwort = ki_und_liste
    antwort["wert"] = {"angebote": [_angebot(quelle="")]}
    for _i in range(2):
        (penny,) = await hole_angebote(hass, ["penny"], Standort(), KI)
        assert not penny.angebote and "keine belegten Angebote" in penny.fehler
    assert len(aufrufe["ki"]) == 1  # 6 Stunden nicht noch einmal fragen
    with patch("custom_components.rezepte.async_register_card"):
        hass.config_entries.async_update_entry(entry, options={"preise_freigabe": False})
        await hass.async_block_till_done()
    hass.data.pop(DATA_CACHE)
    (penny,) = await hole_angebote(hass, ["penny"], Standort(), KI)
    await vorab_lesen(hass, ["penny"], Standort(), KI, neu=True)
    assert "ist aus" in penny.fehler and len(aufrufe["ki"]) == 1


async def test_eigene_angebote_haben_vorrang(hass: HomeAssistant, eingerichtet, ki_und_liste) -> None:
    heute = dt_util.now().date()
    ordner = Path(hass.config.path("rezepte", "angebote"))
    ordner.mkdir(parents=True, exist_ok=True)
    bis, alt = (f"{heute + timedelta(days=n):%d.%m.%Y}" for n in (3, -1))
    (ordner / "a.csv").write_text(
        "markt;name;menge;preis;statt;gueltig_ab;gueltig_bis\n"
        f"Lidl;Butter;250 g;0,88;2,69;{heute.isoformat()};{bis}\nlidl;Alt;1 kg;1;;;{alt}\nNixda;X;;1;;;\nlidl;Ohne Preis;;;;;\n",
        encoding="utf-8-sig",
    )
    (lidl,) = await hole_angebote(hass, ["lidl"], Standort(), KI)
    assert [(a.name, a.preis, a.statt, a.gueltig_ab) for a in lidl.angebote] == [("Butter", 0.88, 2.69, heute)]
    assert ki_und_liste[0]["ki"] == []


async def test_sonntags(hass: HomeAssistant, eingerichtet) -> None:
    async def zeit(wann: datetime) -> None:
        async_fire_time_changed(hass, wann)
        await hass.async_block_till_done()

    def um(tag, stunde: int) -> datetime:
        return dt_util.as_utc(datetime.combine(tag, time(stunde), dt_util.get_default_time_zone()))

    with (
        patch("custom_components.rezepte.vorab_lesen", new=AsyncMock()) as vorab,
        patch("custom_components.rezepte.preise.auffrischen", new=AsyncMock()) as preise,
    ):
        await zeit(dt_util.utcnow() + timedelta(minutes=6))
        assert preise.call_count == 1 and vorab.call_args.args[1] == ["penny", "rewe"] and vorab.call_args.args[4] is False
        heute = dt_util.now().date()
        sonntag = heute + timedelta(days=(6 - heute.weekday()) % 7 or 7)
        vorab.reset_mock()
        await zeit(um(sonntag, 6))
        assert vorab.call_count == 1 and vorab.call_args.args[4] is True and preise.call_count == 2
        await zeit(um(sonntag + timedelta(days=1), 6))
        assert vorab.call_count == 1
