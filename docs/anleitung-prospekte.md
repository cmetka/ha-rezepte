# 🏷️ Anleitung Teil 2: Planen mit den Angeboten

Du wählst, wo ihr einkauft, wie viele ihr seid (Erwachsene und Kinder), was es kosten darf und was ihr mögt – die KI
plant daraus Gerichte für jeden Tag eurer Woche aus **aktuellen Angeboten** der Supermärkte, auf Wunsch auch mit
euren eigenen Rezepten. Dazu gibt es eine **Einkaufsliste nach Abteilungen mit Preisen**, einen **Kochmodus** und
**Wochenpläne im Voraus**.
Wie Rezepte erfasst, gesucht und eingekauft werden, steht in [Teil 1: Gespeicherte Rezepte](anleitung-rezepte.md).

**Inhalt**

1. [Was du brauchst](#1-was-du-brauchst)
2. [Den Wochenplaner öffnen](#2-den-wochenplaner-öffnen)
3. [Supermärkte wählen](#3-supermärkte-wählen)
4. [Angebote und Preise bereitstellen](#4-angebote-und-preise-bereitstellen)
5. [Budget, Personen und Kinder](#5-budget-personen-und-kinder)
6. [Küche, Ernährung und Vorlieben](#6-küche-ernährung-und-vorlieben)
7. [Die Woche planen](#7-die-woche-planen)
8. [Die Woche im Überblick](#8-die-woche-im-überblick)
9. [Ein Gericht ansehen und kochen](#9-ein-gericht-ansehen-und-kochen)
10. [Die Einkaufsliste der Woche](#10-die-einkaufsliste-der-woche)
11. [Meine Wochenpläne – im Voraus planen](#11-meine-wochenpläne--im-voraus-planen)
12. [Vorab suchen – jeden Sonntag](#12-vorab-suchen--jeden-sonntag)
13. [Woher die Preise kommen](#13-woher-die-preise-kommen)
14. [Häufige Fragen und Probleme](#14-häufige-fragen-und-probleme)

---

## 1. Was du brauchst

- **Rezepte ab Version 3.0** mit eingerichteter **KI** (siehe [Teil 1, Abschnitt 2](anleitung-rezepte.md#2-einmal-einrichten)).
  Die KI plant die Gerichte. Soll sie auch nach Angeboten suchen, muss sie Zugriff aufs Internet haben.
- Die **Rezepte-Karte** im Dashboard – **nach einem Update neu geladen** (siehe
  [Teil 1, Abschnitt 12](anleitung-rezepte.md#12-auf-eine-neue-version-aktualisieren)).
- Optional: eigene Rezepte in der Rezeptliste – die KI schlägt sie vor, wenn sie zu den Angeboten passen.

> ⚠️ Steht oben in der Karte noch der schmale Knopf **„🏷️ Was kochen wir mit den Angeboten?“** statt der dunklen
> Fläche **„Was kochen wir diese Woche?“**, zeigt dein Gerät noch die alte Karte. Dann die Karte neu laden wie in
> [Teil 1, Abschnitt 12](anleitung-rezepte.md#12-auf-eine-neue-version-aktualisieren) beschrieben.

## 2. Den Wochenplaner öffnen

In der Rezepte-Karte auf die dunkle Kachel **„Was kochen wir diese Woche?“** (Knopf **Planen ›**) tippen. Mit
**‹** links oben geht es zurück zu deinen Rezepten.

- **Beim ersten Mal** (noch keine Supermärkte gespeichert) startet ein **Assistent** in fünf Schritten: Märkte →
  Budget & Personen → Küche → Ernährung → Vorlieben. Oben zeigt ein Balken, wo du bist; **‹** geht einen Schritt
  zurück, **Weiter ›** einen vor.
- **Danach** öffnet sich gleich die **Woche**. Oben im dunklen Band wechselst du zwischen **Woche**, **Einkauf**,
  **Pläne** und **Vorlieben** (= der Assistent, um etwas zu ändern).

Alles ist schon mit deinem gespeicherten Standard vorausgefüllt.

## 3. Supermärkte wählen

Im ersten Schritt **„Wo kauft ihr ein?“** die Märkte antippen, in denen ihr einkauft. Mehrere sind möglich; ein
gewählter Markt bekommt einen dunklen Rahmen und ein ✓, nochmal tippen nimmt ihn wieder heraus. **Weiter ›** geht erst,
wenn mindestens ein Markt gewählt ist.

Zur Wahl stehen Penny, Lidl, Aldi Nord, Aldi Süd, Rewe und Kaufland.

## 4. Angebote und Preise bereitstellen

Die Integration ruft **selbst keine Seiten der Supermärkte ab** und liefert keine Preise mit. Du hast drei Möglichkeiten:

1. **Deine KI suchen lassen:** Einstellungen → Geräte & Dienste → Rezepte → **Konfigurieren** → **Haushalt & Angebote** →
   **„Preise über meine KI suchen lassen“** einschalten. Deine KI muss im Internet suchen können. Das kann beim
   KI-Anbieter etwas kosten, und für die Bedingungen der besuchten Seiten bist du selbst verantwortlich.
2. **Eigene Angebote ablegen:** CSV-Dateien im Konfigurationsordner unter `rezepte/angebote/`. Sie haben Vorrang vor der
   KI. Aufbau siehe [README](../README.md#️-kochen-mit-den-angeboten).
3. **Nichts tun:** Der Plan rechnet dann mit Richtwerten (≈).

## 5. Budget, Personen und Kinder

- **Budget**: Den Regler auf das schieben, was die Einkäufe für die Woche kosten dürfen (20–300 €, in 5-€-Schritten).
  Die große Zahl zeigt den Wert. **Kein Limit** schaltet das Budget ab.
- **Erwachsene** und **Kinder** mit **−/+** einstellen (zusammen bis 12). **Kinder essen kleinere Portionen** – etwa
  zwei Drittel. Mengen und Kosten werden dafür gerechnet: 2 Erwachsene und 2 Kinder sind ungefähr 3,5
  Erwachsenen-Portionen, nicht 4.
- **Gerichte pro Woche**: so viele plant die KI (1–7), eins pro Tag.
- **Kinderfreundliche Gerichte**: mild, mit bekannten Zutaten – derselbe Schalter wie der Schwerpunkt „Kinderfreundlich“.

## 6. Küche, Ernährung und Vorlieben

**Küche:** Die Zeichnung zeigt eine Küche – **tippe an, was ihr habt**: Herd, Backofen, Heißluftfritteuse,
Mikrowelle, Küchenmaschine (Thermomix & Co.), Schnellkochtopf, Grill. Ein gewähltes Gerät leuchtet orange. Darunter
stehen dieselben Geräte noch einmal als Knöpfe (**+** = dazu, **✕** = weg); auf dem Handy sind das die
Beschriftungen. Die KI plant nur Gerichte, die ihr damit kochen könnt. Nichts gewählt = alles erlaubt.

**Ernährung:** Alles, Flexitarisch, Pescetarisch, Vegetarisch oder Vegan – eins davon. Darunter **„Was soll nie auf den
Teller?“**: Fisch, Meeresfrüchte, Schweinefleisch, Alkohol, Laktose, Gluten, Nüsse, Ei.

**Vorlieben** (mehrere möglich): Keto / Low Carb, Ballaststoffreich, Eiweißreich, Viel Fleisch, Leicht, Schnell,
Kinderfreundlich, Meal Prep & Vorkochen. „Viel Fleisch“ ist bei fleischloser Ernährung gesperrt.

- **Meal Prep & Vorkochen**: Gerichte zum Vorkochen an einem Tag, die 3–4 Tage im Kühlschrank halten und sich in
  Boxen aufwärmen oder kalt essen lassen. Gleiche Grundzutaten dürfen in mehreren Gerichten vorkommen, damit
  Packungen aufgebraucht werden. Im Tipp steht, wie lange es hält und wie man es aufwärmt.

Außerdem im letzten Schritt:

| Einstellung | Bedeutung |
|:--|:--|
| **Sonst noch was?** | Freier Wunsch an die KI, z. B. „keine Pilze, gern asiatisch, freitags Fisch“. |
| **Eigene Rezepte einbeziehen** | An (voreingestellt) = passende Rezepte aus deiner Rezeptliste kommen mit in den Plan. |
| **Als Standard merken** | An (voreingestellt) = Märkte, Budget, Personen, Kinder, Gerichte, Küche, Ernährung, „nie auf den Teller“ und Vorlieben gelten ab jetzt auf **allen Geräten** und für die nächsten Wochen. |

Nicht gemerkt werden der freie Wunsch und der Schalter „Eigene Rezepte einbeziehen“. Dieselben Einstellungen gibt es auch unter Einstellungen → Geräte & Dienste → Rezepte →
**Konfigurieren** → **Haushalt & Angebote** (dort zusätzlich Postleitzahl und Preissuche; dafür braucht man
Administratorrechte).

## 7. Die Woche planen

1. Im letzten Schritt auf **✨ Woche planen** tippen – oder in der Woche auf **✨ Woche planen** bzw.
   **🔄 Woche neu planen**. (**Nur speichern, noch nicht planen** merkt die Einstellungen, ohne zu planen.)
2. Die Karte zeigt „Eure Woche wird geplant …“ mit Platzhaltern für die Gerichte.
   - Normalerweise dauert das **20–60 Sekunden**.
   - Muss die KI erst nach Angeboten **suchen**, dauert es ein paar Minuten. Das Ergebnis bleibt 6 Tage gespeichert.
3. Danach steht der Plan: **ein Gericht pro Tag**, ab heute (für spätere Wochen ab Montag). Er ist in Home Assistant
   gespeichert und auf **allen Geräten** gleich.
4. Eine Zeile mit **ℹ️** gibt Hinweise, z. B. wenn ein Markt gerade keine Angebote liefert oder sich eure Vorgaben mit
   den Angeboten nur schwer erfüllen lassen.

**Wie genau sind die Preise?** Die KI sagt nur, welche Zutat wie viel gebraucht wird – den Preis rechnet die
Integration selbst aus:

- Angebotspreise kommen aus deinen Dateien oder von deiner KI („laut KI“).
- Alles andere kommt aus der **Preisdatenbank** (siehe [Abschnitt 13](#13-woher-die-preise-kommen)).
- Gezählt wird nur, was das Gericht verbraucht, nicht die ganze Packung. Beispiel: Eine Zwiebel (150 g) aus dem
  2-kg-Netz für 1,79 € kostet 0,13 €.
- Nur wenn eine Zutat weder im Angebot noch in der Datenbank steht, schätzt die KI ihren Preis (≈).
- Die Kosten der Gerichte und das Budget sind die Summe dieser Preise.
- Die Nährwerte schätzt die KI.

## 8. Die Woche im Überblick

Oben im dunklen Band:

- **Budget**: was die Woche kostet, „von“ deinem Budget, und ein Ring mit dem Anteil (rot, wenn es mehr ist).
- **Nährwerte**: kcal im Schnitt pro Portion und wie sich die Energie auf Eiweiß, Kohlenhydrate und Fett verteilt.
- **Märkte**: aus welchen Angeboten geplant wurde.

Darunter:

- **🛒 Einkaufsliste · N** öffnet die Einkaufsliste der Woche ([Abschnitt 10](#10-die-einkaufsliste-der-woche)).
- **🔄 Woche neu planen** ersetzt alle Gerichte (vorher fragt die Karte nach).
- **‹ 21.–27. Dez. ›** blättert zu früheren und späteren Wochen.
- Je Tag eine Zeile: Wochentag und Datum, ein gezeichneter Teller, Merkmale (z. B. **🏷️ 2 im Angebot**, Schnell,
  Vegan, Meal Prep), Titel, ein Satz zum Gericht, Zeit, Portionen, kcal und rechts der **Preis pro Person**.
  Antippen öffnet das Gericht.
- **➕ Weiteres Gericht** sucht noch eins dazu – mit Budget steht dabei, wie viel es noch kosten darf, z. B.
  „bis 11,80 €“.

## 9. Ein Gericht ansehen und kochen

Oben stehen Tag, Preis (gesamt und pro Person) und die Knöpfe:

| Knopf | Was passiert |
|:--|:--|
| **✕** | zurück zur Woche |
| **♡** | übernimmt das Gericht in **eure Rezepte** (dann **♥**). Ab dann geht alles aus Teil 1: Kochliste, Einkaufsliste, Bearbeiten. |
| **⇄ Tauschen** | ersetzt das Gericht durch ein anderes, das ins gleiche Budget passt – am selben Tag |
| **🗑** | nimmt das Gericht aus dem Plan |
| **Kochen starten ›** | Kochmodus (siehe unten) |

Links (auf dem Handy oben):

- **Portionen −/+** rechnet Mengen und Preise um, daneben Zeit und kcal pro Portion.
- **Eiweiß, Kohlenhydrate, Fett** (und Ballaststoffe) pro Portion als Balken – geschätzt.
- **Zutaten** mit Abteilung, Menge und **Preis der benutzten Menge**:
  - orange Preis mit **🏷️ Angebot Lidl** o. ä.: im Angebot,
  - ohne Zeichen: Normalpreis aus der Preisdatenbank,
  - **≈** vor dem Preis: Richtwert oder von der KI geschätzt.
- ⚠️ ein Hinweis, falls das Gericht ein Gerät braucht, das ihr laut Auswahl nicht habt.
- Ist es **eines deiner Rezepte**: **📖 Im Rezeptbuch öffnen** zeigt es mit den Zutaten wie im Plan (eure Personenzahl,
  mit Preisen); **‹ Zum Wochenplan** führt zurück.
- **🍽️ Auf „Kochliste“** setzt es auf deine Kochliste (wenn in der Karte eine eingestellt ist).

Rechts: die **Zubereitung** Schritt für Schritt und der **💡 Tipp**.

**Kochmodus:** Ein Schritt pro Bildschirm in großer Schrift, **Weiter ›** und **‹ Zurück**. Der Bildschirm bleibt
dabei an (nach 60 Minuten ohne Berührung wieder frei, wie in Teil 1).

## 10. Die Einkaufsliste der Woche

**Einkauf** im Band zeigt alles, was ihr für die Woche braucht:

- Gleiche Zutaten aus mehreren Gerichten sind **zusammengezählt** (z. B. 2 + 1 + 1 Zwiebeln = 4, 800 g + 800 g Tomaten
  = 1,6 kg) und **nach Abteilungen sortiert**: Obst & Gemüse, Fleisch & Fisch, Kühlregal, Brot & Backwaren, Vorrat,
  Tiefkühl, Gewürze, Öl & Saucen, Sonstiges.
- Hinter jedem Artikel stehen Menge und Preis, oben die geschätzte **Summe**, der Anteil am Budget und
  „**n von N im Wagen**“.
- **Abhaken** beim Einkaufen: Der Haken ist gespeichert und gilt auf allen Geräten – so kann einer im Laden abhaken,
  während der andere zu Hause schaut. **Haken entfernen** setzt alle zurück.
- **Eigenen Artikel hinzufügen**, z. B. Küchenrolle oder Milch – erscheint unter „✍️ Eigene Artikel“.
- **📤 Teilen** schickt die Liste als Text (z. B. per Messenger); wo Teilen nicht geht, wird sie kopiert.
- **🛒 Auf „Einkaufsliste“** setzt alles, was noch nicht abgehakt ist, auf deine To-do-Einkaufsliste in Home Assistant
  (wenn in der Karte eine eingestellt ist) – ohne Doppelte.

## 11. Meine Wochenpläne – im Voraus planen

**Pläne** im Band zeigt:

- **Kommend**: die nächste Woche und die in 2 Wochen. Noch nicht geplant → **Planen** tippen, die KI plant sie sofort.
- **Bisher**: diese Woche und frühere Wochen mit Zeitraum, Kosten, Märkten und kleinen Tellern der Gerichte.
  Antippen öffnet die Woche.

Gut zu wissen:

- Planen geht **bis 8 Wochen im Voraus** (auch mit **›** in der Woche).
- Die Angebote gibt es meist erst **sonntags** vor der Woche. Planst du früher, rechnet der Plan mit **Normalpreisen**
  aus der Preisdatenbank – die ℹ️-Zeile sagt das. Sind sie da, mit **🔄 Woche neu planen** die Angebote
  dazuholen.
- **Frühere Wochen** lassen sich nur ansehen (und kochen), nicht mehr ändern.
- Aufgehoben werden die letzten **26 Wochen**, gespeichert in deinem Home Assistant.

## 12. Vorab suchen – jeden Sonntag

Mit eingeschalteter Suche sucht deine KI **sonntags um 6 Uhr** nach den Angeboten eurer Standard-Märkte und speichert
sie. Nach einem Neustart holt sie Fehlendes nach. Dafür die Märkte mit **Als Standard merken** speichern.

## 13. Woher die Preise kommen

- **Angebote:** aus `rezepte/angebote/*.csv`, sonst von deiner KI. Gezählt wird ein KI-Angebot nur mit Preis, Zeitraum und
  Adresse der Seite.
- **Normalpreise:** aus deiner Preisliste `rezepte/preise/*.csv`, sonst von deiner KI (alle 4 Wochen), sonst als
  **Richtwert** (≈).
- Eine KI kann sich irren. Bei auffällig billigen Artikeln lieber im Prospekt nachsehen.
- Mehr unter [Datenschutz](../README.md#datenschutz).

## 14. Häufige Fragen und Probleme

**„Keine Angebote – die Suche über deine KI ist aus“**
Suche einschalten oder eigene Angebote ablegen, siehe [Abschnitt 4](#4-angebote-und-preise-bereitstellen). Ohne beides
rechnet der Plan mit Richtwerten.

**„Deine KI hat keine belegten Angebote gefunden“**
Die meisten Modelle können nicht im Internet suchen. Wähle eine KI mit Websuche oder schalte sie beim Anbieter ein. Nach
6 Stunden wird neu gesucht.

**Warum gibt es keine eingebauten Prospekte mehr?**
Bis Version 2.9 hat die Integration Angebotsseiten selbst abgerufen. Das kommt erst zurück, wenn die Märkte zustimmen.

**Die Karte sieht noch alt aus.**
Karte neu laden, siehe [Teil 1, Abschnitt 12](anleitung-rezepte.md#12-auf-eine-neue-version-aktualisieren).

**Etwas anderes klappt nicht?** Schreib ein [Issue auf GitHub](https://github.com/cmetka/ha-rezepte/issues).
