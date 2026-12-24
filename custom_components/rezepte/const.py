"""Konstanten der Rezepte-Integration."""

from __future__ import annotations

DOMAIN = "rezepte"

CONF_TODO = "todo_entity"
CONF_AI_TASK = "ai_task_entity"
CONF_AI_TASK_FALLBACK = "ai_task_fallback_entity"
CONF_KOCHLISTE = "cook_list_entity"
CONF_EINKAUFSLISTE = "shopping_list_entity"
CONF_GEMINI_KEY = "gemini_api_key"
CONF_MAERKTE = "maerkte"
CONF_REIHENFOLGE = "markt_reihenfolge"  # Märkte nach Wichtigkeit, der erste mit Preis zählt
CONF_BEVORZUGT = "markt_bevorzugt"  # bis 2.7: nur ein Markt; gilt noch, solange keine Reihenfolge gespeichert ist
NUR_LISTE = {"netto": "Netto", "edeka": "Edeka"}  # ohne Angebote: nur Preise aus der eigenen Liste
CONF_PLZ = "plz"
CONF_PERSONEN = "personen"
CONF_KINDER = "kinder"  # davon Kinder (kleinere Portionen)
CONF_ANZAHL = "anzahl"  # Gerichte pro Woche
CONF_BUDGET = "budget"  # Euro pro Woche, 0 = kein Limit
CONF_GERAETE = "geraete"
CONF_ERNAEHRUNG = "ernaehrung"
CONF_SCHWERPUNKTE = "schwerpunkte"
CONF_OHNE = "ohne"
CONF_ZIEL = "ziel"
CONF_KCAL_TAG = "kcal_tag"  # pro Tag und Erwachsenem, 0 = keine Vorgabe
CONF_KOCHZEIT = "kochzeit"  # höchstens Minuten je Gericht, 0 = egal
KCAL_MIN = 1500  # darunter plant die Karte nicht: das gehört in ärztliche Hände
KCAL_MAX = 4000
CONF_PREISE_FREIGABE = "preise_freigabe"  # erlaubt der eigenen KI, nach Angeboten und Preisen zu suchen

MEDIA_SUBDIR = "rezepte"
MAX_FOTO_BYTES = 15 * 1024 * 1024
MAX_FOTOS = 10
NAME_MUSTER = r"^[a-z0-9-]{1,60}$"
PLZ_MUSTER = r"^\d{5}$"

KATEGORIEN = (
    "Frühstück", "Vorspeise", "Suppe", "Salat", "Hauptgericht", "Beilage", "Dessert",
    "Kuchen & Gebäck", "Brot", "Getränk", "Snack", "Sauce & Dip", "Sonstiges",
)

SERVICE_AUS_FOTOS = "aus_fotos"
SERVICE_AUS_LINK = "aus_link"
SERVICE_ANGEBOTE_HOLEN = "angebote_holen"
SERVICE_AUS_ANGEBOTEN = "aus_angeboten"
SERVICE_ERGAENZEN = "ergaenzen"
SERVICE_PREISE_AUFFRISCHEN = "preise_auffrischen"
SERVICE_WAS_KOSTET = "was_kostet"
