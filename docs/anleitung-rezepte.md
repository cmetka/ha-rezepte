# 📖 Anleitung Teil 1: Gespeicherte Rezepte

Diese Anleitung zeigt Schritt für Schritt, wie du Rezepte erfasst, findest, kochst und einkaufst.
Teil 2 erklärt das Planen mit den Angeboten: [Planen mit den Angeboten](anleitung-prospekte.md).

**Inhalt**

1. [So funktioniert es](#1-so-funktioniert-es)
2. [Einmal einrichten](#2-einmal-einrichten)
3. [Rezept fotografieren](#3-rezept-fotografieren)
4. [Fotos erst speichern, später erfassen](#4-fotos-erst-speichern-später-erfassen)
5. [Rezept aus einem Link](#5-rezept-aus-einem-link)
6. [Rezept aus einem YouTube-Video](#6-rezept-aus-einem-youtube-video)
7. [Rezepte finden](#7-rezepte-finden)
8. [Ein Rezept ansehen und kochen](#8-ein-rezept-ansehen-und-kochen)
9. [Kochliste: „Wollen wir kochen“](#9-kochliste-wollen-wir-kochen)
10. [Einkaufsliste](#10-einkaufsliste)
11. [Bearbeiten und löschen](#11-bearbeiten-und-löschen)
12. [Auf eine neue Version aktualisieren](#12-auf-eine-neue-version-aktualisieren)
13. [Häufige Fragen und Probleme](#13-häufige-fragen-und-probleme)

---

## 1. So funktioniert es

- Deine Rezepte stehen in einer **To-do-Liste** in Home Assistant, zum Beispiel einer lokalen Liste „Rezepte“. Jedes
  Rezept ist ein Eintrag: der Titel ist der Rezeptname, die Beschreibung enthält Zutaten und Zubereitung.
- Die **Rezepte-Karte** im Dashboard zeigt diese Liste übersichtlich an und hilft beim Erfassen, Kochen und Einkaufen.
- Die Karte startet mit zwei Kacheln: **📖 Meine Rezepte** (diese Anleitung) und **🍳 Was kochen wir diese Woche?**
  ([Teil 2](anleitung-prospekte.md)). Mit **‹** oben links geht es zurück zur Startseite.
- Eine **KI** (z. B. Google Gemini) liest Fotos, Rezeptseiten und Videos und schreibt das Rezept ordentlich auf Deutsch ab.
- Weil alles in einer normalen To-do-Liste liegt, kannst du die Rezepte auch in jeder anderen To-do-App lesen.

## 2. Einmal einrichten

Das Wichtigste in Kürze (Details im [README](../README.md#voraussetzungen)):

1. **KI einrichten**: Einstellungen → Geräte & Dienste → Integration hinzufügen → z. B. **Google Gemini**. Einen
   kostenlosen API-Schlüssel gibt es unter [aistudio.google.com](https://aistudio.google.com).
2. **Rezeptliste anlegen**: Integration hinzufügen → **Lokale To-do-Liste** → Name „Rezepte“.
3. **Rezepte installieren**: über HACS (oder den Marketplace) „Rezepte“ herunterladen und Home Assistant **neu starten**.
4. **Rezepte einrichten**: Integration hinzufügen → „Rezepte“. Im ersten Schritt wählst du:
   - die **Rezeptliste** (Pflicht),
   - die **KI** und optional eine **Ausweich-KI**, falls die erste gerade überlastet ist,
   - optional eine **Kochliste** („wollen wir kochen“) und eine **Einkaufsliste** – jede To-do-Liste geht, z. B. Bring!
     oder Microsoft To Do,
   - optional einen **Gemini-API-Schlüssel** – nur nötig für YouTube-Videos.

   Der zweite Schritt „Haushalt & Angebote“ gehört zu [Teil 2](anleitung-prospekte.md) und kann leer bleiben.
5. **Karte ins Dashboard**: Dashboard bearbeiten → Karte hinzufügen → **Rezepte**. Am schönsten ist eine eigene Ansicht
   vom Typ **Panel**, dann nutzt die Karte die ganze Breite.

> 💡 Alles lässt sich später ändern: Einstellungen → Geräte & Dienste → Rezepte → **Konfigurieren** (dafür braucht man
> Administratorrechte).

## 3. Rezept fotografieren

Geht mit Kochbuch, Zeitschrift, Zettel oder handgeschriebener Karte – auch über mehrere Seiten.

1. In der Karte die Kachel **📖 Meine Rezepte** öffnen und auf **📷 Rezept fotografieren** tippen. Am Handy öffnet sich die Kamera.
2. Die Seite fotografieren. Geht das Rezept weiter, auf **📷 Weitere Seite** tippen und die nächste Seite fotografieren.
   Die Seiten erscheinen als kleine Vorschau mit Nummer; mit **✕** nimmst du eine Seite wieder heraus.
3. Fotos, die schon auf dem Gerät sind, holst du mit **🖼️ Aus Fotos** – dort kannst du mehrere auf einmal auswählen.
4. Wenn alle Seiten da sind:
   - **✨ Sofort erkennen (KI)**: Die Fotos werden geschickt, die KI liest das Rezept – die Karte zeigt dabei an, was
     gerade passiert. Danach steht das Rezept in der Liste.
   - **📥 Nur speichern – später**: Die Fotos werden aufgehoben, erkannt wird später (siehe [Abschnitt 4](#4-fotos-erst-speichern-später-erfassen)).
   - **✕ Verwerfen**: alles wieder weg.

**Tipps für gute Fotos**

- Hell, scharf und möglichst gerade von oben, die ganze Seite im Bild.
- Eine Seite pro Foto, Seiten in der richtigen Reihenfolge.
- Bei Handschrift kann sich die KI eher irren. Was sie nicht lesen kann, markiert sie mit **[?]** – das lässt sich
  danach unter **✏️ Bearbeiten** korrigieren.

Die Fotos bleiben beim Rezept gespeichert (im Medienordner unter `rezepte/`) und werden in der Rezeptansicht angezeigt.

## 4. Fotos erst speichern, später erfassen

Praktisch, wenn es schnell gehen muss oder die KI gerade nicht erreichbar ist.

1. Fotos aufnehmen wie oben und **📥 Nur speichern – später** tippen.
2. In der Karte erscheint der Bereich **📥 Noch nicht erfasst** mit allen wartenden Rezepten.
3. Später einen Eintrag antippen → **✨ Jetzt mit der KI erfassen**. Oder mit **🗑️ Löschen** wegwerfen.

## 5. Rezept aus einem Link

Geht mit den meisten Rezeptseiten (Chefkoch, Lecker, Eat Smarter, viele Blogs).

1. Den Link der Rezeptseite kopieren, z. B. im Browser über „Teilen“ → „Kopieren“.
2. In der Karte in das Feld **🔗 Oder Link zu einer Rezeptseite einfügen …** tippen und den Link einfügen.
3. **✨ Holen** tippen. Nach einigen Sekunden steht das Rezept in der Liste – mit Bild der Seite, wenn es eins gibt.

In der Rezeptansicht führt **🔗 Original-Seite** zurück zur Quelle. Seiten, die man nur nach Anmeldung lesen kann,
funktionieren nicht.

## 6. Rezept aus einem YouTube-Video

Dafür muss unter **Konfigurieren** ein Gemini-API-Schlüssel eingetragen sein. Dann heißt das Linkfeld
**„🔗 Oder Link einfügen – Rezeptseite oder YouTube …“**.

1. Bei YouTube auf **Teilen** → **Link kopieren** (geht bei Videos und Shorts).
2. Den Link in das Linkfeld einfügen und **✨ Holen** tippen.
3. Gemini sieht sich das Video an und schreibt das Rezept ab. Das dauert etwas länger als bei einer Rezeptseite.

Nennt das Video keine Mengen, erfindet die KI keine – das Rezept bekommt dann einen Hinweis, und du kannst die Mengen
selbst ergänzen.

## 7. Rezepte finden

- **Suchen**: Ins Feld **„Suchen – Name oder Zutat …“** tippen. Gesucht wird im Namen und im ganzen Rezepttext,
  „Zucchini“ findet also auch alle Rezepte mit Zucchini.
- **Kategorien**: Die Knöpfe unter der Suche filtern nach Kategorie (Hauptgericht, Suppe, Kuchen & Gebäck …).
  **Alle** zeigt wieder alles.
- In der Liste siehst du je Rezept Kategorie, Zeit und Portionen. Oben neben „🍳 Rezepte“ steht, wie viele es sind.

**Nährwerte und Fotos:** Jedes Rezept zeigt kcal, Eiweiß, Kohlenhydrate und Fett, dazu ein Foto.

- Bei älteren Rezepten in der Liste auf **✨ Nährwerte und Fotos ergänzen** tippen und die Seite offen lassen. Je fünf
  Rezepte ist das eine Anfrage an deine KI. Was fertig ist, ist sofort gespeichert.
- Die Nährwerte sind meist **Schätzungen** aus Zutaten und Mengen, nicht für medizinische Zwecke. **🔄 Neu berechnen** im
  Rezept nimmt geänderte Zutaten mit.
- Die Fotos sind **Symbolfotos** von Wikimedia Commons, nicht dein Gericht. Passt eins nicht: **🖼️ Anderes Foto**. Gesucht
  wird mit dem Namen des Gerichts; die Bilder lädt dein Gerät direkt von Wikimedia.

## 8. Ein Rezept ansehen und kochen

In der **Zubereitung** steht hinter jeder Zutat ihre Menge, z. B. „Fleisch (500 g) in Öl (1 EL) anbraten“, umgerechnet auf die
eingestellten Portionen. Ist nicht eindeutig, wie viel in einen Schritt kommt, bleibt der Text, wie er ist.

Ein Rezept antippen, dann siehst du:

- Kategorie, Zeit, Quelle und – falls vorhanden – den Link zur Original-Seite und die Fotos (antippen = groß).
- **Hinweise** der KI, z. B. wenn Mengen im Original fehlten.
- **Zutaten** mit **Portionen-Rechner**: Mit **−** und **+** rechnest du alle Mengen um, z. B. von 4 auf 6 Portionen.
  Steht keine Portionenzahl im Rezept, wird mit einem Faktor (× 1,5 usw.) gerechnet.
- **Zubereitung** Schritt für Schritt und, falls vorhanden, einen **Tipp**.

**Bildschirm bleibt an**: Solange ein Rezept offen ist, geht der Bildschirm nicht aus (🔆 oben rechts). Tippen schaltet
das aus und wieder ein. Nach 60 Minuten ohne Berührung darf der Bildschirm wieder ausgehen. Manche Geräte erlauben das
nicht – dann steht dort „💤 Bildschirm geht nach Einstellung aus“.

**Was kostet das heute?** Unter den Zutaten auf **💶 Was kostet das heute?** tippen. Die KI ordnet jede Zutat einem
Angebot eurer Märkte oder einem Normalpreis zu, gerechnet wird in der Integration. Danach steht hinter jeder Zutat ihr
Preis, darunter zwei Beträge:

- **Kosten des Gerichts**: nur die Mengen, die ihr verbraucht (15 ml Öl, nicht die ganze Flasche).
- **An der Kasse**: ganze Packungen, wenn ihr nichts davon zu Hause habt. Hakt ihr oben an, was ihr noch kaufen müsst,
  zählt nur das. Beim Ändern der Portionen rechnen beide Beträge mit, die Haken müsst ihr danach neu setzen.

Gut zu wissen:

- Es sind **ungefähre** Preise. Angebote gelten heute und kommen aus allen gewählten Märkten; Normalpreise stammen aus
  der [Preisdatenbank](anleitung-prospekte.md#13-woher-die-preise-kommen) und können bis zu 4 Wochen alt sein.
  **≈** heißt Richtwert oder geschätzt.
- Jede Berechnung ist eine Anfrage an deine KI. Das Ergebnis bleibt für heute stehen, solange das Dashboard offen ist;
  **🔄 Neu berechnen** holt es frisch. Am Rezept wird nichts geändert.
- Muss die KI erst nach Angeboten suchen, dauert es ein paar Minuten.

Mit **‹ Alle Rezepte** geht es zurück zur Liste.

## 9. Kochliste: „Wollen wir kochen“

Nur wenn eine Kochliste eingerichtet ist. Die Kochliste ist eure Merkliste für die nächsten Tage.

1. In der Rezeptliste ein Rezept **nach links wischen** – oder im Rezept auf **🍽️ Wollen wir kochen** tippen.
2. Das Rezept kommt auf die Kochliste. Stand es schon drauf, sagt die Karte das.
3. Gleich danach fragt die Karte **„🛒 Was müssen wir dafür kaufen?“** und zeigt alle Zutaten:
   - Zutaten ankreuzen, die fehlen – oder **Alle** / **Keine**.
   - Was schon auf der Einkaufsliste steht, ist markiert („steht schon auf der Einkaufsliste“).
   - **🛒 Auf Einkaufsliste** übernimmt die angekreuzten Zutaten, **Nichts kaufen** schließt das Fenster.

## 10. Einkaufsliste

Nur wenn eine Einkaufsliste eingerichtet ist.

1. Im Rezept die Portionen einstellen (die Mengen werden mit umgerechnet).
2. Die Zutaten ankreuzen, die ihr braucht.
3. **🛒 Auf Einkaufsliste** tippen. Sind keine Zutaten angekreuzt, kommen **alle** auf die Liste.

## 11. Bearbeiten und löschen

- **✏️ Bearbeiten** (unten im Rezept): Titel, Personenzahl und den ganzen Rezepttext ändern. Der Text hat einen festen
  Aufbau: oben Kategorie, Portionen und Zeit, dann `## Zutaten` mit Zeilen, die mit „- “ beginnen, und
  `## Zubereitung` mit „1. “, „2. “ … Mit **💾 Speichern** übernehmen, mit **‹ Abbrechen** verwerfen.
- **🗑️ Löschen** entfernt das Rezept aus der Liste.
- Rezepte lassen sich auch in jeder To-do-App von Hand anlegen – das Format steht im
  [README](../README.md#format-der-rezepte).

## 12. Auf eine neue Version aktualisieren

1. Wenn es eine neue Version gibt, erscheint sie unter **Einstellungen → Updates** (bzw. in HACS) als „Rezepte“.
2. **Installieren** und Home Assistant **neu starten**.
3. **Wichtig: Die Karte auf jedem Gerät neu laden.** Browser und App halten die alte Karte oft noch im Speicher – dann
   fehlen neue Knöpfe, oder es erscheinen alte Hinweise.
   - **PC/Laptop im Browser**: auf der Dashboard-Seite **Strg + F5** drücken (oder **Strg + Umschalt + R**; am Mac
     **Cmd + Umschalt + R**).
   - **Home-Assistant-App (iPhone, iPad, Android)**: in der App unter Einstellungen → **Companion App** →
     **Fehlerbehebung** auf **„Frontend-Cache zurücksetzen“** tippen (je nach App-Version auch „Debugging“ bzw.
     „Reset frontend cache“). Danach die App ganz schließen und neu öffnen.
   - **Wandtablet / Kiosk-Browser**: im Kiosk-Browser den Cache leeren oder das Gerät einmal neu starten.

Welche Version installiert ist, siehst du unter Einstellungen → Geräte & Dienste → Rezepte.

## 13. Häufige Fragen und Probleme

**„Die KI hat nicht geantwortet – bitte in ein paar Minuten nochmal.“**
Die KI ist gerade überlastet (bei Gemini kommt das vor). Kurz warten und nochmal versuchen. Tipp: Unter
**Konfigurieren** eine **Ausweich-KI** eintragen, die dann einspringt. Fotos kannst du solange mit **📥 Nur speichern**
aufheben.

**„Auf dem Foto wurde kein Rezept erkannt.“**
Foto zu dunkel, unscharf oder schräg? Nochmal hell und gerade fotografieren, eine Seite pro Foto.

**„Auf der Seite wurde kein Rezept erkannt.“ / „… evtl. nur mit Anmeldung lesbar“**
Die Seite zeigt das Rezept nur angemeldeten Nutzern oder enthält keinen Rezepttext. Dann einen Screenshot machen und
ihn über **🖼️ Aus Fotos** erfassen.

**Mengen fehlen oder sind falsch.**
Unter **✏️ Bearbeiten** korrigieren. Bei Videos ohne Mengenangaben steht ein Hinweis im Rezept.

**Das Linkfeld erwähnt kein YouTube.**
Unter **Konfigurieren** ist kein Gemini-API-Schlüssel eingetragen.

**„Wollen wir kochen“ oder die Einkaufsliste fehlen.**
Unter **Konfigurieren** ist keine Kochliste bzw. Einkaufsliste gewählt.

**„Liste nicht lesbar: …“**
Die Rezeptliste gibt es nicht mehr oder sie ist gerade nicht erreichbar. Unter **Konfigurieren** prüfen, ob die
richtige To-do-Liste gewählt ist.

**Nach einem Update sieht die Karte aus wie vorher.**
Die alte Karte steckt noch im Speicher von Browser oder App – siehe [Abschnitt 12](#12-auf-eine-neue-version-aktualisieren).

**Wo liegen meine Daten?**
Alles bleibt in deinem Home Assistant. Fotos, Seiten und Videos gehen zum Erkennen an die KI, die du gewählt hast.
Mehr dazu unter [Datenschutz](../README.md#datenschutz).

---

Weiter mit **[Teil 2: Planen mit den Angeboten](anleitung-prospekte.md)** – die KI plant eure Woche aus aktuellen
Angeboten.
