"""Auswertung von Webseiten und YouTube-Adressen (ohne Netz)."""

from __future__ import annotations

import json

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.rezepte.webseite import _auswerten, youtube_id


@pytest.mark.parametrize(
    ("url", "vid"),
    [
        ("https://www.youtube.com/shorts/2zgNwofnXs8", "2zgNwofnXs8"),
        ("https://youtube.com/shorts/2zgNwofnXs8?si=abc", "2zgNwofnXs8"),
        ("https://www.youtube.com/watch?v=2zgNwofnXs8&t=4", "2zgNwofnXs8"),
        ("https://youtu.be/2zgNwofnXs8", "2zgNwofnXs8"),
        ("https://m.youtube.com/watch?v=2zgNwofnXs8", "2zgNwofnXs8"),
        ("https://www.chefkoch.de/rezepte/1/x.html", None),
        ("https://www.youtube.com/@kanal", None),
    ],
)
def test_youtube_id(url: str, vid: str | None) -> None:
    assert youtube_id(url) == vid


def test_jsonld_rezept() -> None:
    ld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebPage", "name": "x"},
            {
                "@type": ["Recipe"],
                "name": "Lasagne",
                "recipeYield": "4 Portionen",
                "totalTime": "PT1H40M",
                "recipeIngredient": ["500 g Hackfleisch", "1 Zwiebel"],
                "recipeInstructions": [
                    {"@type": "HowToSection", "name": "Sauce", "itemListElement": [{"@type": "HowToStep", "text": "Anbraten."}]},
                    {"@type": "HowToStep", "text": "Schichten &amp; backen."},
                ],
                "image": {"url": "https://bild.example/l.jpg"},
            },
        ],
    }
    html = f'<html><head><script type="application/ld+json">{json.dumps(ld)}</script></head></html>'
    art, daten, bild = _auswerten(html)
    assert art == "jsonld"
    assert "Titel: Lasagne" in daten
    assert "Gesamtzeit: 1 Std. 40 Min." in daten
    assert "- 500 g Hackfleisch" in daten
    assert "- # Sauce" in daten and "- Anbraten." in daten and "- Schichten & backen." in daten
    assert bild == "https://bild.example/l.jpg"


def test_text_ohne_jsonld() -> None:
    text = "Zutaten: 200 g Mehl, 2 Eier. " * 20
    art, daten, bild = _auswerten(
        f'<html><head><meta property="og:image" content="https://b/x.jpg"></head><body><nav>Menü</nav><p>{text}</p></body></html>'
    )
    assert art == "text" and "200 g Mehl" in daten and "Menü" not in daten and bild == "https://b/x.jpg"


def test_leere_seite() -> None:
    with pytest.raises(HomeAssistantError):
        _auswerten("<html><body>Bitte anmelden</body></html>")
