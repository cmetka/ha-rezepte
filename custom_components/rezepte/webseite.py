"""Rezepte aus Webseiten (schema.org-JSON-LD oder Seitentext) und YouTube-Videos (Gemini) holen."""

from __future__ import annotations

import asyncio
import html
import ipaddress
import json
import re
import socket
import urllib.parse
from dataclasses import dataclass
from typing import Any

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

MAX_BYTES = 4_000_000
MAX_TEXT = 18_000
UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
)
YT_HOSTS = ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be", "www.youtu.be")
NICHT_UNTERSTUETZT = ("instagram.com", "tiktok.com", "facebook.com", "fb.watch")
GEMINI_MODELLE = ("gemini-3.5-flash-lite", "gemini-flash-latest")
VIDEO_FRAGE = (
    "Dieses Video zeigt ein Kochrezept. Schreibe das Rezept vollständig auf Deutsch auf, so wie es im Video "
    "gesagt, gezeigt oder als Text eingeblendet wird.\n"
    "Titel: <Name des Gerichts>\n"
    "Portionen: <nur wenn genannt>\n"
    "Zeit: <nur wenn genannt oder klar erkennbar>\n"
    "Zutaten: je Zeile '- <Menge> <Zutat>'. Mengen NUR übernehmen, wenn sie gesagt oder eingeblendet werden; "
    "sonst nur die Zutat ohne Menge. Nichts schätzen oder erfinden.\n"
    "Zubereitung: je Zeile '- <Schritt>' in Reihenfolge, mit Temperaturen und Zeiten, falls genannt.\n"
    "Tipps: falls genannt.\n"
    "Fehlende Mengen: ja/nein\n"
    "Ist im Video kein Rezept zu sehen, schreibe nur: KEIN REZEPT – <Begründung>."
)


@dataclass
class Seite:
    """Ergebnis des Abrufs, bereit für die KI."""

    art: str  # "jsonld" | "text" | "video"
    quelle: str
    url: str
    daten: str
    bild: bytes | None


# ---------- Netz ----------

def _oeffentlich(host: str) -> bool:
    try:
        for info in socket.getaddrinfo(host, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
        return True
    except OSError:
        return False


async def _pruefe_url(hass: HomeAssistant, url: str) -> bool:
    p = urllib.parse.urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    return await hass.async_add_executor_job(_oeffentlich, p.hostname)


async def _hole(hass: HomeAssistant, url: str, accept: str = "text/html,application/xhtml+xml") -> tuple[bytes, str, str]:
    """Lädt eine öffentliche Adresse; folgt Weiterleitungen nur zu öffentlichen Adressen."""
    session = async_get_clientsession(hass)
    kopf = {"User-Agent": UA, "Accept": accept, "Accept-Language": "de-DE,de;q=0.9,en;q=0.5"}
    for _ in range(6):
        if not await _pruefe_url(hass, url):
            raise HomeAssistantError("Das ist keine gültige, öffentliche Internet-Adresse.")
        async with session.get(
            url, headers=kopf, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=25)
        ) as r:
            if r.status in (301, 302, 303, 307, 308) and "Location" in r.headers:
                url = urllib.parse.urljoin(url, r.headers["Location"])
                continue
            if r.status >= 400:
                raise HomeAssistantError(f"Die Seite antwortet mit Fehler {r.status}.")
            teile: list[bytes] = []
            groesse = 0
            async for stueck in r.content.iter_chunked(65536):
                groesse += len(stueck)
                if groesse > MAX_BYTES:
                    raise HomeAssistantError("Die Seite ist zu groß.")
                teile.append(stueck)
            daten = b"".join(teile)
            return daten, r.charset or "utf-8", str(r.url)
    raise HomeAssistantError("Zu viele Weiterleitungen.")


# ---------- JSON-LD ----------

def _alle_objekte(o: Any):
    if isinstance(o, list):
        for x in o:
            yield from _alle_objekte(x)
    elif isinstance(o, dict):
        yield o
        for k in ("@graph", "mainEntity", "itemListElement"):
            if k in o:
                yield from _alle_objekte(o[k])


def _ist_rezept(o: dict) -> bool:
    t = o.get("@type")
    return "Recipe" in (t if isinstance(t, list) else [t])


def _text(x: Any) -> str:
    if x is None:
        return ""
    if isinstance(x, (int, float)):
        return str(x)
    if isinstance(x, str):
        return html.unescape(re.sub(r"<[^>]+>", " ", x)).strip()
    if isinstance(x, dict):
        return _text(x.get("name") or x.get("text") or "")
    if isinstance(x, list):
        return ", ".join(t for t in (_text(y) for y in x) if t)
    return str(x)


def _schritte(x: Any, aus: list[str] | None = None) -> list[str]:
    aus = [] if aus is None else aus
    if isinstance(x, str):
        for teil in re.split(r"\n+", html.unescape(re.sub(r"<[^>]+>", "\n", x))):
            if teil.strip():
                aus.append(teil.strip())
    elif isinstance(x, list):
        for y in x:
            _schritte(y, aus)
    elif isinstance(x, dict):
        if x.get("@type") == "HowToSection":
            if x.get("name"):
                aus.append("# " + _text(x["name"]))
            _schritte(x.get("itemListElement", []), aus)
        else:
            t = _text(x.get("text") or x.get("name"))
            if t:
                aus.append(t)
    return aus


def _dauer(iso: Any) -> str:
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:\d+S)?", str(iso or "").strip())
    if not m or not (m.group(1) or m.group(2)):
        return _text(iso)
    h, mi = int(m.group(1) or 0), int(m.group(2) or 0)
    return " ".join(p for p in (f"{h} Std." if h else "", f"{mi} Min." if mi else "") if p)


def _bild_url(x: Any) -> str | None:
    if isinstance(x, list):
        x = x[0] if x else None
    if isinstance(x, dict):
        x = x.get("url") or x.get("contentUrl")
    return x if isinstance(x, str) and x.startswith("http") else None


def _auswerten(seite: str) -> tuple[str, str, str | None]:
    """(art, daten, bild_url) aus dem HTML."""
    og = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', seite, re.I) or re.search(
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', seite, re.I
    )
    og_bild = html.unescape(og.group(1)) if og else None
    rezept = None
    for block in re.findall(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", seite, re.S | re.I):
        try:
            daten = json.loads(block.strip())
        except ValueError:
            try:
                daten = json.loads(re.sub(r"[\x00-\x1f]", " ", block.strip()))
            except ValueError:
                continue
        rezept = next((o for o in _alle_objekte(daten) if _ist_rezept(o)), None)
        if rezept:
            break
    if rezept:
        r = rezept
        autor = _text(r.get("author"))
        teile = [
            f"Titel: {_text(r.get('name'))}",
            f"Kategorie laut Seite: {_text(r.get('recipeCategory'))}",
            f"Küche: {_text(r.get('recipeCuisine'))}",
            f"Portionen laut Seite: {_text(r.get('recipeYield'))}",
            f"Vorbereitung: {_dauer(r.get('prepTime'))}",
            f"Koch-/Backzeit: {_dauer(r.get('cookTime'))}",
            f"Gesamtzeit: {_dauer(r.get('totalTime'))}",
            f"Autor: {'' if autor.startswith('http') else autor}",
            f"Beschreibung: {_text(r.get('description'))}",
            "Zutaten:",
            *("- " + _text(z) for z in (r.get("recipeIngredient") or r.get("ingredients") or [])),
            "Zubereitung:",
            *("- " + s for s in _schritte(r.get("recipeInstructions"))),
        ]
        n = r.get("nutrition")
        if isinstance(n, dict):
            teile.append("Nährwerte: " + ", ".join(f"{k}: {_text(v)}" for k, v in n.items() if not k.startswith("@")))
        return "jsonld", "\n".join(t for t in teile if not t.endswith(": "))[:MAX_TEXT], _bild_url(r.get("image")) or og_bild
    t = re.sub(r"<(script|style|noscript|svg|nav|footer|header)[^>]*>.*?</\1>", " ", seite, flags=re.S | re.I)
    t = re.sub(r"<(br|/p|/li|/h\d|/div|/tr)[^>]*>", "\n", t, flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n", t).strip()
    if len(t) < 200:
        raise HomeAssistantError("Auf der Seite war kein Rezepttext zu finden (evtl. nur mit Anmeldung lesbar).")
    return "text", t[:MAX_TEXT], og_bild


async def _bild_holen(hass: HomeAssistant, url: str | None, basis: str) -> bytes | None:
    if not url:
        return None
    try:
        daten, _, _ = await _hole(hass, urllib.parse.urljoin(basis, url), accept="image/jpeg,image/*")
    except (HomeAssistantError, aiohttp.ClientError, TimeoutError):
        return None
    if daten[:3] == b"\xff\xd8\xff" or daten[:8] == b"\x89PNG\r\n\x1a\n" or daten[8:12] == b"WEBP":
        return daten
    return None


# ---------- YouTube ----------

def youtube_id(url: str) -> str | None:
    p = urllib.parse.urlsplit(url)
    host = (p.hostname or "").lower()
    if host not in YT_HOSTS:
        return None
    if host.endswith("youtu.be"):
        kand = p.path.strip("/").split("/")[0]
    else:
        q = urllib.parse.parse_qs(p.query)
        teile = [t for t in p.path.split("/") if t]
        if q.get("v"):
            kand = q["v"][0]
        elif len(teile) >= 2 and teile[0] in ("shorts", "embed", "live", "v"):
            kand = teile[1]
        else:
            kand = ""
    return kand if re.fullmatch(r"[A-Za-z0-9_-]{11}", kand or "") else None


async def _gemini_video(hass: HomeAssistant, schluessel: str, vid: str) -> str:
    session = async_get_clientsession(hass)
    body = {"contents": [{"parts": [
        {"file_data": {"file_uri": f"https://www.youtube.com/watch?v={vid}"}},
        {"text": VIDEO_FRAGE},
    ]}]}
    letzter = ""
    for versuch in range(4):
        modell = GEMINI_MODELLE[versuch % len(GEMINI_MODELLE)]
        try:
            async with session.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{modell}:generateContent",
                json=body,
                headers={"x-goog-api-key": schluessel},
                timeout=aiohttp.ClientTimeout(total=120),
            ) as r:
                if r.status == 200:
                    antwort = await r.json()
                    teile = antwort["candidates"][0]["content"]["parts"]
                    return "".join(t.get("text", "") for t in teile).strip()
                letzter = f"HTTP {r.status}"
                if r.status in (400, 401, 403) and versuch >= 1:
                    break
        except (aiohttp.ClientError, TimeoutError, KeyError, IndexError, ValueError) as err:
            letzter = type(err).__name__
        await asyncio.sleep(2 + 3 * versuch)
    raise HomeAssistantError(f"Gemini konnte das Video gerade nicht ansehen ({letzter}) – bitte später nochmal.")


async def _youtube(hass: HomeAssistant, vid: str, url: str, schluessel: str | None) -> Seite:
    if not schluessel:
        raise HomeAssistantError(
            "Für YouTube-Videos fehlt ein Gemini-API-Schlüssel (Einstellungen → Integrationen → Rezepte → Konfigurieren)."
        )
    titel = kanal = ""
    try:
        roh, _, _ = await _hole(
            hass,
            "https://www.youtube.com/oembed?format=json&url="
            + urllib.parse.quote(f"https://www.youtube.com/watch?v={vid}"),
            accept="application/json",
        )
        o = json.loads(roh.decode("utf-8"))
        titel, kanal = o.get("title", ""), o.get("author_name", "")
    except (HomeAssistantError, aiohttp.ClientError, TimeoutError, ValueError):
        pass
    text = await _gemini_video(hass, schluessel, vid)
    if not text or text.upper().startswith("KEIN REZEPT"):
        raise HomeAssistantError((text or "In dem Video wurde kein Rezept erkannt.")[:200])
    bild = None
    for groesse in ("maxresdefault", "hqdefault"):
        kandidat = await _bild_holen(hass, f"https://i.ytimg.com/vi/{vid}/{groesse}.jpg", "https://i.ytimg.com/")
        if kandidat and len(kandidat) > 5000:  # YouTube liefert für fehlende Größen ein winziges Ersatzbild
            bild = kandidat
            break
    kopf = f"Videotitel: {titel}\nKanal: {kanal}\n\n" if titel else ""
    return Seite(
        art="video",
        quelle="YouTube" + (f" – {kanal}" if kanal else ""),
        url=f"https://www.youtube.com/shorts/{vid}" if "/shorts/" in url else f"https://www.youtube.com/watch?v={vid}",
        daten=(kopf + text)[:MAX_TEXT],
        bild=bild,
    )


# ---------- Einstieg ----------

async def hole_seite(hass: HomeAssistant, eingabe: str, gemini_schluessel: str | None) -> Seite:
    """Rezeptdaten zu einem Link (Webseite oder YouTube) holen."""
    eingabe = (eingabe or "").strip()
    m = re.search(r"https?://\S+", eingabe)
    url = m.group(0) if m else ("https://" + eingabe if re.match(r"^[\w.-]+\.[a-z]{2,}(/|$)", eingabe) else eingabe)
    if not await _pruefe_url(hass, url):
        raise HomeAssistantError("Das ist keine gültige Internet-Adresse (https://…).")
    if vid := youtube_id(url):
        return await _youtube(hass, vid, url, gemini_schluessel)
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    if any(host == h or host.endswith("." + h) for h in NICHT_UNTERSTUETZT):
        raise HomeAssistantError(
            "Videos von Instagram, TikTok und Facebook können nicht gelesen werden – nur Webseiten und YouTube."
        )
    try:
        roh, zeichensatz, end_url = await _hole(hass, url)
    except (aiohttp.ClientError, TimeoutError) as err:
        raise HomeAssistantError(f"Die Seite ließ sich nicht laden ({type(err).__name__}).") from err
    seite = roh.decode(zeichensatz, errors="replace")
    art, daten, bild_url = _auswerten(seite)
    quelle = urllib.parse.urlsplit(end_url).hostname or ""
    return Seite(
        art=art,
        quelle=quelle.removeprefix("www."),
        url=end_url[:300],
        daten=daten,
        bild=await _bild_holen(hass, bild_url, end_url),
    )
