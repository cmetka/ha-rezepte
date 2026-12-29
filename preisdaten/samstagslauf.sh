#!/bin/bash
# Samstagslauf: frisches Prospekt aus HA ziehen, auswerten, CSV veröffentlichen.
# Wird wöchentlich Samstag 09:00 (Europe/Berlin) vom Hermes-Cron aufgerufen.
set -uo pipefail

PREISE=/opt/data/Apps/ha-rezepte/Preisdaten
SYNC=/opt/data/Apps/RezepteApp-Sync
IOS=/opt/data/Apps/RezepteApp
ANDROID=/opt/data/Apps/RezepteApp-Android
LOG="$PREISE/samstagslauf.log"
AUTHOR="cmetka <126262978+cmetka@users.noreply.github.com>"
CSV_URL_RAW="https://raw.githubusercontent.com/cmetka/rezepte-ios/main/SYNC/marktpreise.csv"

log() { echo "$(date '+%F %T') $*" >> "$LOG"; }

export GIT_AUTHOR_NAME=cmetka GIT_AUTHOR_EMAIL=126262978+cmetka@users.noreply.github.com
export GIT_COMMITTER_NAME=cmetka GIT_COMMITTER_EMAIL=126262978+cmetka@users.noreply.github.com

log "== Samstagslauf Start =="

# 1) Prospekte aus HA ziehen + auswerten
cd "$PREISE" || exit 1
python3 prospekte_export.py >> "$LOG" 2>&1
RC=$?
if [ $RC -ne 0 ]; then log "FEHLER: prospekte_export.py exit=$RC"; exit $RC; fi

# 1b) Netto-Wochenprospekt via KaufDa ergaenzen (nicht fatal bei Fehler)
python3 kaufda_netto.py >> "$LOG" 2>&1 \
  && log "OK: KaufDa-Netto importiert" \
  || log "WARNUNG: KaufDa-Netto fehlgeschlagen (siehe kaufda_bericht.json)"

# 2) Sanity-Check: Angebotssektion vorhanden + Gueltigkeit im Zukunftsfenster
if ! grep -q '# SECTION offerte' "$SYNC/marktpreise.csv"; then
  log "FEHLER: CSV enthaelt keine Angebotssektion"; exit 2
fi
GUILTBIS=$(grep -m1 -o 'gueltig_bis [0-9-]*' "$SYNC/marktpreise.csv" | cut -d' ' -f2)
HEUTE=$(date +%F)
if [ "${GUILTBIS:-}" "<" "$HEUTE" ]; then
  log "WARNUNG: gueltig_bis ($GUILTBIS) liegt vor heute ($HEUTE) — alte Prospekte?"
fi

# 3) In iOS-Repo (Quelldatei fuer die App-Raw-URL) + Android-Asset spiegeln
mkdir -p "$IOS/SYNC"
cp "$SYNC/marktpreise.csv" "$IOS/SYNC/marktpreise.csv"
cp "$SYNC/marktpreise.csv" "$ANDROID/app/src/main/assets/marktpreise.csv"

for REPO in "$IOS" "$ANDROID"; do
  cd "$REPO" || continue
  PFADE=""
  [ "$REPO" = "$IOS" ] && PFADE="SYNC/marktpreise.csv"
  [ "$REPO" = "$ANDROID" ] && PFADE="app/src/main/assets/marktpreise.csv"
  if git status --porcelain -- "$PFADE" | grep -q .; then
    git add "$PFADE"
    git commit -m "Prospekt-Update $HEUTE (gueltig bis $GUILTBIS)" >/dev/null 2>&1 \
      && git push origin HEAD >/dev/null 2>&1 \
      && log "OK: $(basename "$REPO") gepusht (bis $GUILTBIS)" \
      || log "FEHLER: push $(basename "$REPO")"
  else
    log "OK: $(basename "$REPO") bereits aktuell"
  fi
done

# 4) App kann frische CSV sofort abholen; kurzer Smoke-Test der Raw-URL
sleep 5
HTTP=$(curl -s -o /dev/null -w '%{http_code}' "$CSV_URL_RAW")
log "Raw-URL Status: $HTTP"

# 5) Liste ins HA-Dashboard spiegeln (config/rezepte/preise/marktpreise.csv)
if python3 "$PREISE/ha_preise_import.py" >> "$LOG" 2>&1; then
  log "OK: HA-Dashboard-Import erfolgreich"
else
  log "FEHLER: HA-Dashboard-Import (Exit $?)"
fi

log "== Samstagslauf Ende =="
