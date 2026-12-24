"""Rezeptvorschläge aus den aktuellen Angeboten (KI über ai_task)."""

from __future__ import annotations

from typing import Any

from homeassistant.util import dt as dt_util

from .angebote import Angebot, MarktAngebote
from .angebote.modell import euro
from .bilder import FELD_BILD, bildsuche
from .const import KATEGORIEN
from .erkennen import beschreibung
from .haushalt import ABTEILUNGEN, ERNAEHRUNG, GERAETE, MERKMALE, OHNE, SCHWERPUNKTE, ZIELE, Haushalt
from .naehrwerte import naehrwerte_aus, setze_kopf
from .preise import Grundpreis, angebot_je_einheit
from .preise import zeile as preis_zeile

MAX_ANGEBOTE = 300  # so viele Artikel bekommt die KI höchstens (gleichmäßig auf die Ketten verteilt)
MAX_EIGENE = 12_000  # Zeichen für die eigenen Rezepte im Auftrag
EINHEIT = {"g": "g", "ml": "ml", "st": "Stück"}

def _zeile(x: Any) -> str:
    return str(x or "").strip().replace("\n", " ")


def _zahl(x: Any) -> float | None:
    try:
        wert = float(str(x).replace(",", ".").replace("€", "").replace("g", "").strip())
    except ValueError:
        return None
    return wert if wert > 0 else None


def nummerieren(alle: list[MarktAngebote]) -> dict[str, Angebot]:
    """Angebote bekommen kurze Nummern (A1, A2 …). Die KI nennt nur Nummern – Preise kommen immer aus der Quelle."""
    mit = [m for m in alle if m.angebote]
    je_markt = MAX_ANGEBOTE // max(1, len(mit))
    nummern: dict[str, Angebot] = {}
    for m in mit:
        for a in m.angebote[:je_markt]:
            nummern[f"A{len(nummern) + 1}"] = a
    return nummern


def _zutaten(text: str) -> list[str]:
    """Zutatenzeilen ('- …') unter '## Zutaten' aus einem gespeicherten Rezept."""
    drin, zutaten = False, []
    for zeile in text.splitlines():
        z = zeile.strip()
        if z.startswith("## "):
            drin = z[3:].lower().startswith("zutat")
        elif drin and z.startswith("- "):
            zutaten.append(z[2:].strip())
    return zutaten


def eigene_rezepte(items: list[dict]) -> tuple[str, dict[str, str]]:
    """Titel und Zutaten der gespeicherten Rezepte (gekürzt) plus Zuordnung 'titel klein' -> Titel."""
    zeilen: list[str] = []
    titel: dict[str, str] = {}
    laenge = 0
    for item in items:
        t = _zeile(item.get("summary"))
        text = str(item.get("description") or "")
        if not t or "Kategorie: Unbearbeitet" in text:
            continue
        zutaten = _zutaten(text)
        zeile = (f"- {t}: {', '.join(zutaten)}" if zutaten else f"- {t}")[:400]
        if laenge + len(zeile) > MAX_EIGENE:
            break
        zeilen.append(zeile)
        laenge += len(zeile) + 1
        titel[t.lower()] = t
    return "\n".join(zeilen), titel


def regeln(h: Haushalt) -> list[str]:
    """Vorgaben des Haushalts als Sätze für die KI."""
    teile: list[str] = []
    if h.geraete:
        teile.append(
            f"Vorhandene Küchengeräte: {', '.join(GERAETE[g][0] for g in h.geraete)}. Nur Gerichte, die sich allein "
            "damit zubereiten lassen – kein anderes Gerät voraussetzen."
        )
    if regel := ERNAEHRUNG[h.ernaehrung][2]:
        teile.append(regel)
    teile += [SCHWERPUNKTE[s][2] for s in h.schwerpunkte]
    if regel := ZIELE[h.ziel][2]:
        teile.append(regel)
    if h.kcal_tag:
        teile.append(
            f"Kalorienziel: {h.kcal_tag} kcal pro Tag und Erwachsenem. Jedes Gericht ist eine Hauptmahlzeit davon: etwa "
            f"{h.kcal_gericht} kcal pro Erwachsenen-Portion, höchstens 10 % mehr oder weniger. Mengen passend wählen und "
            "die Nährwerte aus genau diesen Mengen berechnen."
        )
    if h.kochzeit:
        teile.append(f"Kochzeit: höchstens {h.kochzeit} Minuten Gesamtzeit je Gericht, einschließlich Vorbereiten.")
    if h.kinder and (h.kcal_tag or h.ziel == "abnehmen"):
        teile.append("Kalorienziel und Abnehmen gelten nur für die Erwachsenen; Kinder bekommen normale, ausgewogene Portionen.")
    if h.ohne:
        teile.append(
            "Strikt ohne: " + "; ".join(OHNE[o][2] for o in h.ohne) + " – auch nicht versteckt (Sauce, Brühe, "
            "Fertigprodukt)."
        )
    if h.kinder:
        portionen = f"{h.esser:g}".replace(".", ",")
        teile.append(
            f"Davon {'1 Kind' if h.kinder == 1 else f'{h.kinder} Kinder'}: Kinderportionen sind kleiner – Mengen und "
            f"Kosten für etwa {portionen} Erwachsenen-Portionen rechnen, nicht für {h.personen}."
        )
    if h.budget:
        teile.append(
            f"Budget: höchstens {euro(h.budget)} für alle {h.anzahl} Gerichte zusammen (im Schnitt ca. "
            f"{euro(h.budget / h.anzahl)} pro Gericht für {h.personen} Personen). Die Summe der Zutatenpreise aller "
            "Gerichte (Angebots- bzw. Normalpreis × benutzte Menge) muss darunter bleiben."
        )
    return teile


def anweisung(
    nummern: dict[str, Angebot],
    namen: dict[str, str],
    h: Haushalt,
    *,
    wunsch: str = "",
    eigene: str = "",
    ausschliessen: list[str] | None = None,
    grund: dict[str, Grundpreis] | None = None,
    rang: str = "",
) -> str:
    """Auftrag an die KI: Gerichte aus den nummerierten Angeboten, passend zum Haushalt.

    `grund`: nummerierte Normalpreise (P1 …) für alle Zutaten, die nicht im Angebot sind.
    Ohne Angebote plant die KI nur mit den Normalpreisen.
    """
    maerkte = ", ".join(dict.fromkeys(namen.get(a.markt, a.markt) for a in nummern.values()))
    abwechslung = "Abwechslung: nicht zweimal dieselbe Hauptzutat oder Zubereitungsart hintereinander."
    teile = [
        f"Plane {h.anzahl} verschiedene Gerichte für {h.fuer()} aus den aktuellen Supermarkt-Angeboten "
        f"unten ({maerkte}). Ziel: günstig kochen – möglichst viele Angebote nutzen, vor allem für die teuren Zutaten "
        "(Fleisch, Fisch, Käse, Gemüse, Obst). Weitere Zutaten dürfen dazukommen, sollen aber günstig und überall "
        f"erhältlich sein. {abwechslung}"
        if nummern
        else f"Plane {h.anzahl} verschiedene Gerichte für {h.fuer()}. Für diese Woche gibt es keine Angebote: "
        "plane günstig mit den Normalpreisen unten – saisonal und mit preiswerten Grundzutaten. " + abwechslung,
        "Non-Food-Angebote (Kleidung, Werkzeug, Deko, Drogerie, Tierfutter …) ignorieren. Alles auf Deutsch.",
        *regeln(h),
    ]
    if rang and nummern:
        teile.append(f"Reihenfolge der Märkte: {rang}. Der erste Markt ist am wichtigsten: Die Gerichte vor allem aus "
                     "seinen Angeboten planen. Den nächsten Markt erst nehmen, wenn beim vorigen nichts passt.")
    if wunsch:
        teile.append(f"Wünsche des Haushalts: {wunsch}")
    if ausschliessen:
        teile.append(
            "Diese Gerichte gab es in den letzten bzw. kommenden 14 Tagen schon im Plan – "
            "nicht noch einmal vorschlagen: " + "; ".join(ausschliessen)
        )
    if eigene:
        teile.append(
            "Unten stehen auch die eigenen Rezepte des Haushalts. Passt eines davon gut zu den Angeboten UND zu allen "
            "Vorgaben oben, schlage es bevorzugt vor: eigenes_rezept = Titel exakt wie in der Liste, schritte dann "
            f"leer lassen – zutaten aber trotzdem vollständig angeben (aus dem eigenen Rezept, für {h.fuer()} "
            "umgerechnet, mit nr und menge wie unten)."
        )
    teile.append(
        "Felder je Gericht:\n"
        "- titel: deutscher Name des Gerichts.\n"
        f"- kategorie: genau eine aus: {', '.join(KATEGORIEN)}.\n"
        f"- portionen: {h.personen}.\n"
        "- zeit: Zubereitungszeit kurz, z. B. '30 Min.'.\n"
        "- beschreibung: ein appetitlicher Satz, was das Gericht ausmacht (höchstens 110 Zeichen).\n"
        f"- zutaten: ALLE Zutaten für {h.fuer()} – auch Salz, Öl und Gewürze –, je als Objekt "
        '{"text": "400 g Schweinefilet", "nr": "A12", "menge": 400, "abteilung": "fleisch_fisch"}. text: Menge '
        "zuerst, wie im Rezept. nr: Nummer "
        "des passenden Angebots (A…), sonst des passenden Normalpreises (P…), sonst ''. menge: benutzte Menge als "
        "Zahl in der Einheit, die bei dieser Nummer steht (z. B. 150 für eine Zwiebel bei 'Menge in g', 2 bei "
        "'Menge in Stück'). Nur wenn nr leer ist: preis = geschätzter Preis der benutzten Menge in Euro. "
        f"abteilung: wo es im Supermarkt liegt, einer aus: {', '.join(ABTEILUNGEN)}.\n"
        "- schritte: Zubereitungsschritte in Reihenfolge, je Schritt ein Absatz, ohne Nummer. In jedem Schritt bei "
        "jeder Zutat die Menge nennen, die dort dazukommt, genau wie in zutaten ('500 g Putenfleisch in 1 EL Öl "
        "anbraten'). Aufgeteilte Zutaten mit Teilmengen, die zusammen die Gesamtmenge ergeben. Nur Salz, Pfeffer und "
        "Gewürze nach Geschmack ohne Menge.\n"
        "- tipp: kurzer Tipp oder Variante, sonst ''.\n"
        f"- geraete: benutzte Küchengeräte als Schlüssel aus: {', '.join(GERAETE)}.\n"
        f"- naehrwerte: geschätzt pro {'Erwachsenen-' if h.kinder else ''}Portion als Zahlen: kcal, kohlenhydrate, eiweiss, fett, ballaststoffe (in g).\n"
        f"- merkmale: was davon zutrifft (0–3), aus: {', '.join(MERKMALE)}.\n"
        f"{FELD_BILD}\n"
        "- eigenes_rezept: Titel des eigenen Rezepts, wenn es eines ist, sonst ''.\n"
        "Auf oberster Ebene außerdem hinweis: kurzer Satz, wenn sich die Vorgaben mit diesen Angeboten kaum erfüllen "
        "lassen, sonst ''.\n"
        'Antworte NUR mit JSON ohne Erklärung: {"rezepte": [{"titel": "", "kategorie": "", "portionen": 2, '
        '"zeit": "", "beschreibung": "", "zutaten": [{"text": "", "nr": "", "menge": null, "preis": null, '
        '"abteilung": ""}], "schritte": [], "tipp": "", "geraete": [], "merkmale": [], '
        '"naehrwerte": {"kcal": null, "kohlenhydrate": null, "eiweiss": null, "fett": null, "ballaststoffe": null}, '
        '"bild_suche": [], "eigenes_rezept": ""}], "hinweis": ""}'
    )
    liste = [angebot_zeile(n, a, namen) for n, a in nummern.items()]
    if liste:
        teile.append(
            "----- ANGEBOTE (Nummer | Markt | Artikel und Preis | Warengruppe | Einheit für menge) -----\n"
            + "\n".join(liste)
        )
    if grund:
        teile.append(
            "----- NORMALPREISE für alles, was nicht im Angebot ist (Nummer | Zutat | Packung | Preis | Einheit für "
            "menge) -----\n" + "\n".join(f"{n} | {preis_zeile(g)}" for n, g in grund.items())
        )
    if eigene:
        teile.append("----- EIGENE REZEPTE (Titel: Zutaten) -----\n" + eigene)
    return "\n\n".join(teile)


def _einheit(a: Angebot) -> str:
    """In welcher Einheit die KI die benutzte Menge eines Angebots angibt."""
    je = angebot_je_einheit(a)
    return EINHEIT[je[1]] if je else "Packungen"


def angebot_zeile(n: str, a: Angebot, namen: dict[str, str]) -> str:
    """Ein Angebot für die KI: 'A1 | Lidl | Hackfleisch (500 g) 3,99 € | Fleisch | Menge in g'."""
    return f"{n} | {namen.get(a.markt, a.markt)} | {a.zeile()} | {a.kategorie or '–'} | Menge in {_einheit(a)}"


def posten(
    z: Any, nummern: dict[str, Angebot], grund: dict[str, Grundpreis], namen: dict[str, str]
) -> dict | None:
    """Eine Zutat mit Preis der benutzten Menge: aus dem Angebot, sonst Normalpreis, sonst Schätzung der KI."""
    if isinstance(z, str):
        z = {"text": z}
    if not isinstance(z, dict) or not (text := _zeile(z.get("text") or z.get("name"))[:200]):
        return None
    nr, menge = _zeile(z.get("nr")).upper(), _zahl(z.get("menge"))
    abteilung = _zeile(z.get("abteilung")).lower()
    p: dict[str, Any] = {
        "text": text,
        "preis": None,
        "quelle": "",
        "packung": "",
        "abteilung": abteilung if abteilung in ABTEILUNGEN else "",
    }
    preis: float | None
    if (a := nummern.get(nr)) is not None:
        je = angebot_je_einheit(a)
        packung_preis = a.preis
        preis = je[0] * menge if je and menge else a.preis * (menge if menge and menge <= 20 else 1)
        p.update(quelle="angebot", markt=a.markt, markt_name=namen.get(a.markt, a.markt),
                 packung=" ".join(x for x in (a.name, f"({a.menge})" if a.menge else "", euro(a.preis)) if x))
    elif (g := grund.get(nr)) is not None:
        packung_preis = g.preis
        preis = g.je_einheit * menge if menge else g.preis
        p.update(quelle="normal", herkunft=g.quelle, packung=f"{g.packung or g.artikel} {euro(g.preis)}")
    else:
        packung_preis = 0.0
        if preis := _zahl(z.get("preis")):
            p["quelle"] = "geschaetzt"
    if preis and packung_preis and preis > max(20.0, 4 * packung_preis):
        preis = packung_preis  # Menge offensichtlich in der falschen Einheit
    if preis:
        p["preis"] = max(0.01, round(preis, 2))
    return p


def auswerten(
    a: dict,
    nummern: dict[str, Angebot],
    namen: dict[str, str],
    eigene_titel: dict[str, str],
    h: Haushalt,
    grund: dict[str, Grundpreis] | None = None,
) -> tuple[list[dict], str]:
    """KI-Antwort -> Vorschläge mit Preis je Zutat (Angebots- bzw. Normalpreis) und fertigem Rezepttext."""
    vorschlaege: list[dict] = []
    stand = dt_util.now().strftime("%d.%m.%Y")
    for r in a.get("rezepte") or []:
        if not isinstance(r, dict):
            continue
        eigen = eigene_titel.get(_zeile(r.get("eigenes_rezept")).lower(), "")
        titel = eigen or _zeile(r.get("titel"))[:120]
        if not titel:
            continue
        liste = [p for p in (posten(x, nummern, grund or {}, namen) for x in r.get("zutaten") or []) if p]
        zutaten = [p["text"] for p in liste]
        schritte = [s for s in (_zeile(x) for x in r.get("schritte") or []) if s]
        if not eigen and not (zutaten and schritte):
            continue  # weder eigenes Rezept noch vollständiges neues (z. B. erfundener Titel als „eigenes Rezept“)
        nrn = [_zeile(z.get("nr")).upper() for z in r.get("zutaten") or [] if isinstance(z, dict)]
        nrn += [_zeile(x).upper() for x in r.get("angebote") or []]
        genutzt = [nummern[n] for n in dict.fromkeys(nrn) if n in nummern]
        mit_preis = [p["preis"] for p in liste if p["preis"]]
        angebote_summe = sum(p["preis"] for p in liste if p["preis"] and p["quelle"] == "angebot")
        kosten_ = round(sum(mit_preis), 2) if mit_preis else _zahl(r.get("kosten"))
        geraete = [g for g in dict.fromkeys(_zeile(x).lower() for x in r.get("geraete") or []) if g in GERAETE]
        naehrwerte = naehrwerte_aus(r.get("naehrwerte"))
        kat = _zeile(r.get("kategorie"))
        portionen = _zahl(r.get("portionen"))
        v: dict[str, Any] = {
            "titel": titel,
            "eigenes_rezept": bool(eigen),
            "kategorie": kat if kat in KATEGORIEN else "Sonstiges",
            "portionen": int(portionen) if portionen else None,
            "zeit": _zeile(r.get("zeit")),
            "beschreibung": _zeile(r.get("beschreibung"))[:200],
            "merkmale": [m for m in dict.fromkeys(_zeile(x).lower() for x in r.get("merkmale") or []) if m in MERKMALE],
            "tipp": str(r.get("tipp") or "").strip()[:600],
            "zutaten": zutaten,
            "schritte": schritte,
            "angebote": [{**x.als_dict(), "markt_name": namen.get(x.markt, x.markt)} for x in genutzt],
            "angebote_summe": round(angebote_summe if mit_preis else sum(x.preis for x in genutzt), 2),
            "kosten": kosten_,
            "posten": liste,
            "geraete": geraete,
            "geraete_fehlen": [g for g in geraete if h.geraete and g not in h.geraete],
            "naehrwerte": naehrwerte,
            "bild": None,
            "bild_suche": "" if eigen else bildsuche(r.get("bild_suche"), titel),
            "text": "",
        }
        if not eigen:
            tipp = str(r.get("tipp") or "").strip()
            extra: list[str] = []
            if kosten_:
                extra.append(f"Kosten für {h.personen} Personen (anteilig, Stand {stand}): ca. {euro(kosten_)}")
            if geraete:
                extra.append("Geräte: " + ", ".join(GERAETE[g][0] for g in geraete))
            if genutzt:
                extra.append(f"🏷️ Im Angebot (Stand {stand}):")
                extra += [
                    f"{namen.get(x.markt, x.markt)}: {x.zeile()}"
                    + (f" – bis {x.gueltig_bis.strftime('%d.%m.')}" if x.gueltig_bis else "")
                    for x in genutzt
                ]
            if extra:
                tipp = (tipp + "\n\n" if tipp else "") + "\n".join(extra)
            ketten = ", ".join(dict.fromkeys(namen.get(x.markt, x.markt) for x in genutzt))
            kopf = ["Quelle: Vorschlag aus den Angeboten" + (f" ({ketten})" if ketten else "")]
            _, _, v["text"] = beschreibung(
                {**r, "titel": titel, "zutaten": zutaten, "tipp": tipp, "hinweis": ""}, kopf
            )
            v["text"] = setze_kopf(v["text"], {"Bildsuche": v["bild_suche"]})
        vorschlaege.append(v)
    return vorschlaege, _zeile(a.get("hinweis"))[:200]


def kosten(v: dict) -> float:
    """Kosten eines Vorschlags: Summe der Zutatenpreise; bei alten Vorschlägen Schätzung bzw. Angebote."""
    return v.get("kosten") or v.get("angebote_summe") or 0.0
