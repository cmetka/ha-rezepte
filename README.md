# 🍳 Rezepte für Home Assistant

[<img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me a Coffee" height="60">](https://buymeacoffee.com/cmetka)

Rezepte **fotografieren**, als **Link** einfügen oder aus einem **YouTube-Video** übernehmen – eine KI schreibt sie ab
und speichert sie in einer To-do-Liste. Dazu eine Karte fürs Dashboard: Suche, Kategorien, Portionen-Rechner,
Einkaufsliste, „wollen wir kochen“-Liste und Bildschirm, der beim Kochen nicht ausgeht.

> 🇬🇧 *A Home Assistant integration that captures recipes from photos, web pages and YouTube videos with AI and shows
> them in a dashboard card. The interface is German for now; the setup dialog is translated to English.*

## Was es kann

- 📷 **Fotos** von Kochbuch, Zeitschrift oder handgeschriebener Karte – auch mehrere Seiten – werden per KI abgeschrieben.
  „Nur speichern“ hebt die Fotos auf, die Erkennung geht dann später mit einem Tipp.
- 🔗 **Link** zu einer Rezeptseite (Chefkoch, Lecker, Eat Smarter, die meisten Blogs …): die eingebetteten Rezeptdaten
  werden gelesen, sonst der Seitentext. Das Rezeptbild wird mitgespeichert.
- ▶️ **YouTube** (Shorts und Videos): Gemini sieht sich das Video an. Mengen, die im Video nicht genannt werden, werden
  nicht erfunden – das Rezept bekommt dann einen Hinweis.
- 🇩🇪 Alles wird **auf Deutsch** gespeichert, fremdsprachige Rezepte werden übersetzt (cups/oz/°F zusätzlich in g/ml/°C).
- 🔥 **Nährwerte** je Rezept (kcal, Eiweiß, Kohlenhydrate, Fett, Ballaststoffe): aus dem Rezept übernommen oder von der
  KI geschätzt. Bei schon gespeicherten Rezepten mit einem Tipp nachtragen.
- 🖼️ **Fotos** zu Rezepten und geplanten Gerichten: freie Symbolfotos von Wikimedia Commons, mit Nachweis und austauschbar.
- 🔍 Karte mit Suche, Kategorien, Portionen-Rechner (Mengen werden umgerechnet) und Bearbeiten.
- 🛒 Zutaten ankreuzen → Einkaufsliste.
- 💶 **Was kostet das heute?** Jedes gespeicherte Rezept mit den heutigen Angeboten und Normalpreisen durchrechnen:
  Kosten des Gerichts und was ungefähr an der Kasse zu zahlen ist (ganze Packungen).
- 👈 Rezept **nach links wischen** → auf die Kochliste („wollen wir kochen“), danach fragt die Karte, was ihr dafür kaufen
  müsst.
- 🔆 Solange ein Rezept offen ist, bleibt der **Bildschirm an** (nach 60 Minuten ohne Berührung wieder frei).
- 🗓️ **Wochenplaner mit den Angeboten**: Supermärkte, Budget, Erwachsene und Kinder, Küchengeräte (in einer
  Küchenzeichnung antippen), Ernährung und Vorlieben festlegen – die KI plant ein Gericht pro Tag, auch mit
  deinen eigenen Rezepten. **Preise bringt die Integration nicht mit:** Sie kommen aus deinen Dateien oder von deiner KI.
  **Jede Zutat mit Preis**, Budget-Ring und Nährwerte, Gerichte tauschen, Kochmodus Schritt für Schritt,
  **Einkaufsliste nach Abteilungen** mit Preisen und Haken für alle Geräte, **Wochen im Voraus planen** und frühere
  Wochen wieder ansehen. Gerichte wiederholen sich nicht innerhalb von **14 Tagen** (Vor-, Plan- und Folgewoche).
  Siehe unten.

## 📖 Anleitungen

Schritt für Schritt, mit Tipps und Lösungen für häufige Probleme:

- **[Teil 1: Gespeicherte Rezepte](https://github.com/cmetka/ha-rezepte/blob/main/docs/anleitung-rezepte.md)** – einrichten, per Foto, Link oder YouTube erfassen,
  suchen, kochen, Kochliste und Einkaufsliste, Update auf eine neue Version.
- **[Teil 2: Planen mit den Angeboten](https://github.com/cmetka/ha-rezepte/blob/main/docs/anleitung-prospekte.md)** – Supermärkte wählen, Haushalt
  einstellen, Wochenplan, Preise und Angebote.

## Voraussetzungen

- Home Assistant **2025.8** oder neuer
- Eine **KI-Aufgabe** (`ai_task`), die Bilder versteht – z. B. die Integration *Google Gemini* (kostenloser
  API-Schlüssel unter [aistudio.google.com](https://aistudio.google.com)), *OpenAI* oder *Anthropic*. Lokale Modelle
  über *Ollama* gehen, wenn sie Bilder verstehen.
- Eine **To-do-Liste** für die Rezepte, am besten eine eigene: Einstellungen → Geräte & Dienste → Integration
  hinzufügen → **Lokale To-do-Liste** → Name „Rezepte“.
- Optional: Kochliste und Einkaufsliste (jede To-do-Liste, z. B. Bring!, Microsoft To Do, lokale Listen).
- Optional für YouTube: ein **Gemini-API-Schlüssel** (gleicher kostenloser Schlüssel wie oben).

## Installation

### Über HACS (empfohlen)

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=cmetka&repository=ha-rezepte&category=integration)

1. HACS → ⋮ → **Benutzerdefinierte Repositories** → `https://github.com/cmetka/ha-rezepte`, Typ **Integration**.
2. „Rezepte“ suchen → **Herunterladen** → Home Assistant **neu starten**.

### Von Hand

Ordner `custom_components/rezepte` nach `/config/custom_components/rezepte` kopieren und neu starten.

## Einrichtung

[![Integration hinzufügen](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=rezepte)

Einstellungen → Geräte & Dienste → **Integration hinzufügen** → „Rezepte“. Erster Schritt **Listen & KI**:

| Feld | Bedeutung |
|:--|:--|
| Rezeptliste | To-do-Liste, in der die Rezepte liegen |
| KI für die Erkennung | `ai_task`-Entität, z. B. `ai_task.google_ai_task` |
| Ausweich-KI | wird benutzt, wenn die erste gerade nicht antwortet (optional) |
| Kochliste | Ziel beim Wischen nach links (optional) |
| Einkaufsliste | Ziel für Zutaten (optional) |
| Gemini-API-Schlüssel | nur für YouTube (optional) |

Zweiter Schritt **Haushalt & Angebote** (alles optional, für „Kochen mit den Angeboten“):

| Feld | Bedeutung |
|:--|:--|
| Supermärkte | Penny, Lidl, Aldi Nord, Aldi Süd, Rewe, Kaufland |
| Preise über meine KI suchen lassen | aus = keine Suche; an = deine KI sucht im Internet nach Angeboten und Preisen |
| Postleitzahl | für Ketten mit regionalen Angeboten (optional) |
| Personen | alle zusammen; Mengen und Kosten werden dafür geplant |
| Davon Kinder | Kinder essen kleinere Portionen (etwa ⅔) – Mengen und Kosten passen sich an |
| Gerichte pro Woche | so viele schlägt der Wochenplan vor (1–7) |
| Budget pro Woche | für alle Gerichte zusammen; leer = kein Limit |
| Küchengeräte | Herd, Backofen, Heißluftfritteuse, Mikrowelle, Küchenmaschine, Schnellkochtopf, Grill |
| Ernährung | alles, flexitarisch, pescetarisch, vegetarisch, vegan |
| Schwerpunkt | Keto/Low Carb, ballaststoffreich, eiweißreich/High Protein, viel Fleisch, leicht, schnell, kinderfreundlich, Meal Prep & Vorkochen |
| Ziel | kein Ziel, abnehmen, Muskeln aufbauen/erhalten, Gewicht halten (gilt für die Erwachsenen) |
| Kalorien pro Tag | 1500–4000 kcal pro Erwachsenem; ein Gericht deckt davon etwa 35 % (Schätzwerte) |
| Kochzeit | höchstens so viele Minuten je Gericht |
| Ohne | Fisch, Meeresfrüchte, Schweinefleisch, Alkohol, Laktose, Gluten, Nüsse, Ei |

Beides lässt sich später unter **Konfigurieren** ändern; den Haushalt auch direkt in der Karte (Wochenplaner →
**Vorlieben** → „Als Standard merken“).

## Karte

Die Integration trägt die Karte selbst als Dashboard-Ressource ein. Dashboard bearbeiten → Karte hinzufügen →
**Rezepte** – oder in YAML:

```yaml
type: custom:rezepte-card
```

Am schönsten in einer Ansicht vom Typ **Panel** (eine Karte über die ganze Breite). Die Listen kommen aus der
Einrichtung; wer mehrere Rezeptlisten hat, kann sie pro Karte überschreiben:

```yaml
type: custom:rezepte-card
entity: todo.rezepte_oma
einkaufsliste: todo.einkauf
kochliste: todo.kochplan
```

## Dienste

Für eigene Automationen oder Skripte:

```yaml
action: rezepte.aus_link
data:
  url: https://www.chefkoch.de/rezepte/745721177147257/Lasagne.html
response_variable: rezept   # → {titel, hinweis}
```

`rezepte.aus_fotos` erwartet Fotos, die im Medienordner unter `rezepte/<name>.jpg` liegen (`fotos: [name1, name2]`).

## 🏷️ Kochen mit den Angeboten

Schritt für Schritt erklärt in der **[Anleitung Teil 2: Planen mit den Angeboten](https://github.com/cmetka/ha-rezepte/blob/main/docs/anleitung-prospekte.md)**.

**Die Integration ruft selbst keine Seiten der Supermärkte ab und liefert keine Preise mit.** Das bleibt so, bis die
Märkte der Nutzung zugestimmt haben. Angebote und Preise kommen auf einem dieser Wege in deinen Home Assistant:

| Weg | Was du brauchst |
|:--|:--|
| **Eigene Angebote** | CSV-Dateien im Konfigurationsordner unter `rezepte/angebote/` (siehe unten) – haben Vorrang |
| **Deine KI** | eine `ai_task`-KI, die **im Internet suchen kann**, und die Freigabe unter Konfigurieren → „Haushalt & Angebote“ |
| **Richtwerte** | nichts – ohne Angebote rechnet der Plan mit üblichen Discounter-Preisen (≈) |

**Suche über deine KI:** Sie sucht beim Planen und **sonntags um 6 Uhr** nach den Angeboten deiner Standard-Märkte. Das
Ergebnis bleibt 6 Tage gespeichert. Gezählt wird ein Angebot nur mit Preis, Zeitraum und Adresse der Seite; im Plan steht
„laut KI“ dabei. Trotzdem kann sich die KI irren – im Zweifel im Prospekt nachsehen. Viele KI-Modelle haben keinen
Zugriff aufs Internet; dann kommt eine Meldung und der Plan rechnet mit Richtwerten. Die Suche kann bei deinem
KI-Anbieter etwas kosten, und für die Bedingungen der besuchten Seiten bist du selbst verantwortlich.

**Eigene Angebote:** Spalten `markt;name;marke;menge;preis;statt;grundpreis;kategorie;gueltig_ab;gueltig_bis;hinweis`
(Semikolon, Dezimalkomma, Datum `2026-12-28` oder `28.12.2026`). Pflicht sind `markt`, `name` und `preis`. Märkte:
`penny`, `lidl`, `aldi_nord`, `aldi_sued`, `rewe`, `kaufland`.

```csv
markt;name;menge;preis;gueltig_ab;gueltig_bis
lidl;Hähnchenbrustfilet;600 g;4,79;28.12.2026;02.01.2027
```

So läuft es:

1. In der Karte **„Was kochen wir diese Woche?“** öffnet den **Wochenplaner**. Beim ersten Mal führt ein Assistent in
   fünf Schritten durch Märkte, Budget & Personen (Erwachsene und Kinder), Küche (Geräte in
   einer Küchenzeichnung antippen), Ernährung und Vorlieben. **Als Standard merken** speichert alles für alle Geräte;
   später unter **Vorlieben** ändern. Dieselben Werte gibt es unter Konfigurieren → „Haushalt & Angebote“.
2. **✨ Woche planen**: Die Integration nimmt die aktuellen Angebote, die KI plant daraus ein Gericht pro Tag –
   nur mit euren Geräten, passend zu Ernährung und Vorlieben, zusammen unter dem Budget. Passt ein **eigenes Rezept**,
   kommt es bevorzugt mit in den Plan.
3. Die **Woche** zeigt Budget (Ring), Nährwerte im Schnitt und Märkte, darunter je Tag das Gericht mit Preis pro
   Person. **➕ Weiteres Gericht** sucht noch eins, das in den Rest passt; **🔄 Woche neu planen** ersetzt alle.
4. Ein **Gericht** zeigt **alle Zutaten mit dem Preis der benutzten Menge** (🏷️ Angebot, sonst Normalpreis,
   ≈ Richtwert oder geschätzt), Portionen zum Umrechnen, Nährwerte und die Zubereitung; **Kochen starten** zeigt einen
   Schritt pro Bildschirm. **⇄ Tauschen** ersetzt das Gericht, **♡** übernimmt es in eure Rezepte.
5. **Einkauf**: alle Zutaten der Woche zusammengezählt, nach Abteilungen sortiert, mit Preisen und Summe. Abhaken gilt
   auf allen Geräten; eigene Artikel dazuschreiben, **Teilen** oder auf die To-do-Einkaufsliste übernehmen.
6. **Pläne**: die nächsten Wochen **im Voraus planen** (bis 8 Wochen) und frühere wieder ansehen (26 Wochen werden
   aufgehoben). Ohne Angebote rechnet ein Plan mit Normalpreisen – mit **Woche neu planen** kommen
   später die Angebote dazu.

Die KI nennt je Zutat nur eine Nummer – aus der Angebotsliste (A…) oder der Preisdatenbank (P…) – und die benutzte
Menge. Den Preis rechnet die Integration selbst: Angebotspreis aus der Quelle, sonst Normalpreis, jeweils anteilig für
die benutzte Menge. Nur Zutaten, die nirgends stehen, schätzt die KI (≈); auch die Nährwerte sind Schätzungen.

**Preisdatenbank:**
- Rund 150 übliche Zutaten mit einem **Richtwert** (≈), einem üblichen Discounter-Preis.
- Mit Freigabe sucht **deine KI** aktuelle Normalpreise, alle 4 Wochen und nur für Zutaten ohne eigenen Preis. Es zählen
  nur Preise mit Adresse der Seite, die ungefähr zum Richtwert passen. Sofort neu suchen: Dienst `rezepte.preise_auffrischen`.
- **Eigene Preisliste:** Liegt eine CSV im Konfigurationsordner unter `rezepte/preise/`, zählen ihre Preise vor allen
  anderen. Spalten: `zutat;markt;artikel;preis;menge;einheit;packung;normalpreis;angebot_bis` (Semikolon, Dezimalkomma,
  Einheit `g`, `ml` oder `st`). Je Zutat zählt der erste Markt eurer
  Reihenfolge, der sie hat, sonst der günstigste der übrigen gewählten Märkte, sonst die Zeile ohne Markt als Richtwert.
  Mehrere eigene Preise je Zutat und Markt sind mit der Spalte `quelle` = `Liste` möglich: Zuerst zählt ein laufendes
  Angebot, dann der Listenpreis, der dem Richtwert am nächsten kommt.
  Nach `angebot_bis` gilt der Normalpreis. Die Reihenfolge stellt ihr in der Karte bei den Supermärkten ein; sie gilt auch
  für die Angebote. Bei Netto und Edeka zählen nur Preise aus der Liste.

```yaml
action: rezepte.aus_angeboten
data:                         # alles optional – was fehlt, kommt aus „Haushalt & Angebote“
  maerkte: [penny, lidl]
  personen: 4                 # alle zusammen …
  kinder: 2                   # … davon Kinder (kleinere Portionen)
  anzahl: 5
  budget: 60                  # Euro für alle Gerichte zusammen, 0 = kein Limit
  geraete: [herd, backofen, heissluftfritteuse]
  ernaehrung: flexitarisch    # alles | flexitarisch | pescetarisch | vegetarisch | vegan
  schwerpunkte: [eiweissreich, schnell]
  ohne: [fisch, schwein]
  wunsch: keine Pilze
  ausschliessen: [Lasagne]    # schon geplante Gerichte nicht noch einmal
  eigene_rezepte: true
  speichern: false            # true = neue Gerichte gleich in die Rezeptliste
  ab: "2027-01-04"            # für eine spätere Woche planen (nur Angebote, die dann gelten)
response_variable: plan       # → {vorschlaege: [...], summe, budget, rest, hinweis, haushalt, preise, ab, mit_angeboten}
```

`rezepte.angebote_holen` liefert nur die Angebote (`maerkte`, `plz` wie oben).

Abrufe von Supermarkt-Seiten nehmen wir nicht ins Projekt auf, solange der Markt nicht zugestimmt hat. Hast du eine
Quelle mit Erlaubnis, schreib bitte ein Issue.

## Format der Rezepte

Jedes Rezept ist ein Eintrag der To-do-Liste: **Titel** = Rezeptname, **Beschreibung** = Markdown. Man kann Rezepte also
auch in jeder anderen To-do-App lesen und von Hand anlegen:

```markdown
Kategorie: Hauptgericht
Portionen: 4
Zeit: 30 Min. + 1 Std. backen
Quelle: chefkoch.de
Link: https://…
Fotos: 20261221120000-ab12-1
Erfasst: 21.12.2026

## Zutaten
### Für die Sauce
- 500 g Hackfleisch
- 1 Zwiebel

## Zubereitung
1. Anbraten.
2. Schichten und backen.

## Tipp
Vor dem Anschneiden ruhen lassen.
```

Kategorien: Frühstück, Vorspeise, Suppe, Salat, Hauptgericht, Beilage, Dessert, Kuchen & Gebäck, Brot, Getränk, Snack,
Sauce & Dip, Sonstiges.

## 🖥️ Dashboard wird automatisch angelegt

Bei der Einrichtung erstellt die Integration ein eigenes Dashboard **„Rezepte“** (Seitenleiste, Schnittsymbol) mit einer Startansicht inklusive Rezepte-Karte — hierzu ist nichts zu tun. Existiert schon ein Dashboard mit diesem Pfad (`rezepte`), wird es unberührt gelassen; eigene Bearbeitungen bleiben also erhalten. Wer es nicht mag, löscht es einfach über *Einstellungen → Dashboards*.

## 🛒 Preisdaten-Pipeline (Samstagslauf, optional)

Unter `preisdaten/` liegt ein unabhängiger Job, der die Preisliste einmal pro Woche komplett frisch generiert:

- **`prospekte_export.py`** liest die gescannten Prospekte aus HA (`.storage/rezepte.prospekte`), normalisiert Artikelnamen (Synonyme via `synonyme.json`) und schreibt `marktpreise.csv` mit `# SECTION offerte`/`# SECTION statisch` inkl. Gültigkeit je Markt.
- **`ha_preise_import.py`** spiegelt die Liste zurück in den Ordner eigener Listen (`<config>/rezepte/preise/marktpreise.csv`) — die Integration übernimmt sie ohne Neustart; abgelaufene Angebote fallen automatisch auf den Normalpreis zurück.
- **`samstagslauf.sh`** verkettet beides inkl. Plausibilitätsprüfung, Commit und Smoke-Test der App-URL.

Verbindung zum HA-Host steckt nur in Umgebungsvariablen (keine IPs im Code):
```bash
export HA_HOST=homeassistant.local HA_SSH_USER=hassio HA_SSH_KEY=~/.ssh/id_ed25519
./preisdaten/samstagslauf.sh
```
Beispiel einer generierten Liste: `dashboards/beispiel_marktpreise.csv`. Das fertige Dashboard liegt als `dashboards/rezepte_dashboard.yaml` bereit, die Frontend-Karte ebenso (`dashboards/rezepte-card.js` inkl. Assets in `dashboards/rezepte-assets/`) — identisch mit der Kopie im Integration-Paket `frontend/`.

## Datenschutz

- Fotos liegen in deinem Home Assistant (`/media/rezepte`). Zur Erkennung gehen sie an die KI, die du ausgewählt hast.
- Links werden von deinem Home Assistant abgerufen – nur öffentliche Adressen, nichts aus deinem Heimnetz.
- YouTube-Links gehen mit deinem Schlüssel an Google Gemini.
- Die Integration ruft keine Seiten der Supermärkte ab. Gibst du die Suche frei, gehen die Namen der Märkte, deine
  Postleitzahl (falls eingetragen) und die Liste der Zutaten an deine KI.
  Die Angebotsliste, die Preisdatenbank (Zutaten und Packungspreise), die Haushaltsvorgaben (Personen, Budget,
  Geräte, Ernährung – ohne Namen oder Adresse) und – falls gewählt – Titel und Zutaten deiner Rezepte gehen an die KI.
  Bei „Was kostet das heute?“ gehen Titel und Zutaten dieses Rezepts mit den Preislisten an die KI.
- Die Wochenpläne (Gerichte, Haken der Einkaufsliste, eigene Artikel) liegen in deinem Home Assistant, die letzten
  26 Wochen.
- Es gibt keinen Server des Projekts; nichts wird woanders gespeichert.

## Grenzen

- Instagram, TikTok und Facebook lassen sich nicht abrufen (bitte Bildschirmfoto machen).
- Seiten, die nur nach Anmeldung lesbar sind, gehen nicht.
- Die KI kann sich irren – vor allem bei Handschrift. Unleserliches wird mit `[?]` markiert; Bearbeiten geht jederzeit.

## Lizenz

MIT – siehe [LICENSE](LICENSE).
