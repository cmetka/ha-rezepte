// Rezepte-Karte – Dashboard /rezepte-kueche. Seit 2026-12-18.
// Fotos -> Push-Kamera (webhook) -> script.rezept_foto_speichern (/media/rezepte/<name>.jpg)
//       -> script.rezept_aus_fotos (Gemini) -> todo.rezepte ; Status in input_text.rezept_status
// Link (seit 2026-12-21): script.rezept_aus_url (packages/rezepte_url.yaml) -> gleiches Format + "Link: <url>"
// Konfiguration:
//   type: custom:rezepte-card
//   entity: todo.rezepte
//   webhook: rezept-foto-...            (webhook_id der Push-Kamera camera.rezept_foto)
//   einkaufsliste: todo.xyz             (optional, für "Auf Einkaufsliste")
//   kochliste: todo.xyz                 (optional, seit 2026-12-21: Rezept nach links wischen -> "wollen wir kochen",
//                                        danach Abfrage, welche Zutaten auf die Einkaufsliste sollen)

const KATEGORIE_ICON = {
  "Frühstück": "🥐", "Vorspeise": "🥟", "Suppe": "🍲", "Salat": "🥗", "Hauptgericht": "🍝",
  "Beilage": "🥔", "Dessert": "🍮", "Kuchen & Gebäck": "🎂", "Brot": "🍞", "Getränk": "🥤",
  "Snack": "🥨", "Sauce & Dip": "🥫", "Sonstiges": "🍽️",
};
const STATUS = "input_text.rezept_status";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function parseRezept(item) {
  const r = { uid: item.uid, titel: item.summary, meta: {}, zutaten: [], schritte: [], tipp: [], hinweis: [], roh: item.description || "" };
  let teil = "meta";
  for (const zeile of r.roh.split("\n")) {
    const z = zeile.trim();
    if (!z) { if (teil === "meta") teil = "frei"; continue; }
    const h = z.match(/^##\s+(.*)$/);
    if (h) {
      const n = h[1].toLowerCase();
      teil = n.startsWith("zutat") ? "zutaten" : n.startsWith("zubereit") ? "schritte" : "tipp";
      continue;
    }
    if (z.startsWith(">")) { r.hinweis.push(z.replace(/^>\s*/, "")); continue; }
    if (teil === "meta") {
      const m = z.match(/^([^:]{2,20}):\s*(.*)$/);
      if (m) { r.meta[m[1].trim().toLowerCase()] = m[2].trim(); continue; }
      teil = "frei";
    }
    if (teil === "zutaten") {
      const g = z.match(/^###\s+(.*)$/);
      if (g) r.zutaten.push({ gruppe: g[1] });
      else r.zutaten.push({ text: z.replace(/^[-*]\s*/, "") });
    } else if (teil === "schritte") {
      r.schritte.push(z.replace(/^\d+[.)]\s*/, ""));
    } else {
      r.tipp.push(z);
    }
  }
  r.kategorie = r.meta.kategorie || "Sonstiges";
  r.unbearbeitet = r.kategorie === "Unbearbeitet";
  r.portionen = parseInt(r.meta.portionen, 10) || 0;
  r.fotos = (r.meta.fotos || "").split(",").map((s) => s.trim()).filter((s) => /^[a-z0-9-]+$/.test(s));
  return r;
}

// "Portionen: N" im Kopfteil (vor der ersten Leerzeile/Überschrift) setzen, ersetzen oder bei 0 entfernen
function setzePortionen(text, n) {
  const zeilen = text.split("\n");
  let ende = zeilen.findIndex((z) => !z.trim() || /^#/.test(z.trim()));
  if (ende < 0) ende = zeilen.length;
  const i = zeilen.slice(0, ende).findIndex((z) => /^\s*portionen\s*:/i.test(z));
  if (i >= 0) {
    if (n) zeilen[i] = `Portionen: ${n}`; else zeilen.splice(i, 1);
  } else if (n) {
    const k = zeilen.slice(0, ende).findIndex((z) => /^\s*kategorie\s*:/i.test(z));
    zeilen.splice(k >= 0 ? k + 1 : 0, 0, `Portionen: ${n}`);
  }
  return zeilen.join("\n");
}

// Menge am Zeilenanfang skalieren ("1/2", "½", "1,5", "2-3", "1 1/2")
const BRUCH = { "½": 0.5, "¼": 0.25, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 0.125 };
function zahl(s) {
  s = s.trim();
  if (BRUCH[s] !== undefined) return BRUCH[s];
  let m = s.match(/^(\d+)\s*([½¼¾⅓⅔⅛])$/); if (m) return +m[1] + BRUCH[m[2]];
  m = s.match(/^(\d+)\s+(\d+)\/(\d+)$/); if (m) return +m[1] + m[2] / m[3];
  m = s.match(/^(\d+)\/(\d+)$/); if (m) return m[1] / m[2];
  return parseFloat(s.replace(",", "."));
}
function schoen(x) {
  if (x >= 10) return String(Math.round(x));
  const r = Math.round(x * 4) / 4, ganz = Math.floor(r), rest = r - ganz;
  const b = { 0.25: "¼", 0.5: "½", 0.75: "¾" }[rest];
  if (b && Math.abs(x - r) < 0.05) return (ganz ? ganz + " " : "") + b;
  return String(Math.round(x * 10) / 10).replace(".", ",");
}
function skaliere(text, f) {
  if (f === 1) return text;
  const re = /^(\d+\s+\d+\/\d+|\d+\s*[½¼¾⅓⅔⅛]|\d+\/\d+|[½¼¾⅓⅔⅛]|\d+(?:[.,]\d+)?)(\s*[-–]\s*(\d+(?:[.,]\d+)?))?/;
  const m = text.match(re);
  if (!m) return text;
  let neu = schoen(zahl(m[1]) * f);
  if (m[3]) neu += "–" + schoen(zahl(m[3]) * f);
  return neu + text.slice(m[0].length);
}

class RezepteCard extends HTMLElement {
  setConfig(config) {
    this._cfg = { entity: "todo.rezepte", ...config };
    this._rezepte = [];
    this._suche = "";
    this._kat = "";
    this._offen = null;      // uid des geöffneten Rezepts
    this._faktor = 1;
    this._portionen = 0;
    this._seiten = [];       // ausgewählte Fotos (File)
    this._link = "";         // eingetippter Rezept-Link
    this._wach = null;       // Screen-Wake-Lock, solange ein Rezept offen ist (seit 2026-12-21)
    this._wachAus = false;   // von Hand ausgeschaltet
    this._wachZuletzt = Date.now();
    this._kauf = null;       // offene Einkaufs-Abfrage {titel, zutaten:[{text, da}], wahl:Set}
    this._status = "";
    this._statusArt = "";
    this._busy = false;
    this._bilder = {};       // foto -> url
    this._bearbeiten = false;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._render();
  }

  connectedCallback() {
    this._sichtbar = () => { if (document.visibilityState === "visible") this._wachPruefen(); };
    document.addEventListener("visibilitychange", this._sichtbar);
    clearInterval(this._wachTakt);
    this._wachTakt = setInterval(() => this._wachPruefen(), 60000);
    this._wachPruefen();
  }

  disconnectedCallback() {
    document.removeEventListener("visibilitychange", this._sichtbar);
    clearInterval(this._wachTakt);
    this._wachLos();
  }

  // Bildschirm wach halten, solange ein Rezept offen ist; nach 60 Min. ohne Berührung wieder freigeben
  async _wachPruefen() {
    const soll = !!this._offen && !this._wachAus && this.isConnected &&
      document.visibilityState === "visible" && Date.now() - this._wachZuletzt < 60 * 60000;
    if (!soll) { this._wachLos(); return; }
    if (this._wach || this._wachHolt || !("wakeLock" in navigator)) return;
    this._wachHolt = true;
    try {
      const w = await navigator.wakeLock.request("screen");
      w.addEventListener("release", () => { if (this._wach === w) { this._wach = null; this._wachAnzeige(); } });
      this._wach = w;
    } catch (e) {
      this._wach = null;
    } finally {
      this._wachHolt = false;
      this._wachAnzeige();
    }
  }

  _wachLos() {
    if (this._wach) { const w = this._wach; this._wach = null; w.release().catch(() => {}); }
    this._wachAnzeige();
  }

  _wachAnzeige() {
    const el = this.shadowRoot && this.shadowRoot.getElementById("wach");
    if (!el) return;
    el.outerHTML = this._htmlWach();
    const neu = this.shadowRoot.getElementById("wach");
    if (neu && neu.tagName === "BUTTON") neu.addEventListener("click", () => this._wachUmschalten());
  }

  _wachUmschalten() {
    this._wachAus = !!this._wach;   // an -> aus, aus -> wieder an
    this._wachZuletzt = Date.now();
    this._wachPruefen();
  }

  _htmlWach() {
    if (!("wakeLock" in navigator)) return `<span id="wach" class="wach aus" title="Dieses Gerät erlaubt das nicht">💤 Bildschirm geht nach Einstellung aus</span>`;
    if (this._wach) return `<button id="wach" class="wach an" title="Tippen zum Ausschalten">🔆 Bildschirm bleibt an</button>`;
    return `<button id="wach" class="wach aus" title="Tippen zum Einschalten">💤 Bildschirm darf ausgehen</button>`;
  }

  set hass(hass) {
    const erst = !this._hass;
    this._hass = hass;
    if (!this._cfg) return;
    const st = hass.states[this._cfg.entity];
    const marke = st ? st.last_updated : "";
    if (erst || marke !== this._marke) { this._marke = marke; this._laden(); }
  }

  getCardSize() { return 8; }

  async _laden() {
    if (!this._hass) return;
    try {
      const r = await this._hass.callWS({ type: "todo/item/list", entity_id: this._cfg.entity });
      this._rezepte = (r.items || []).map(parseRezept)
        .sort((a, b) => a.titel.localeCompare(b.titel, "de"));
    } catch (e) {
      this._fehlerLaden = e.message || String(e);
    }
    this._render();
  }

  // ---------- Hochladen ----------
  _verkleinern(datei) {
    return new Promise((ok, fehler) => {
      const url = URL.createObjectURL(datei), img = new Image();
      img.onload = () => {
        const max = 2000, f = Math.min(1, max / Math.max(img.width, img.height));
        const c = document.createElement("canvas");
        c.width = Math.round(img.width * f); c.height = Math.round(img.height * f);
        c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(url);
        c.toBlob((b) => (b ? ok(b) : fehler(new Error("JPEG"))), "image/jpeg", 0.88);
      };
      img.onerror = () => fehler(new Error("Bild nicht lesbar"));
      img.src = url;
    });
  }

  _zeige(text, art) { this._status = text; this._statusArt = art || ""; this._render(); }

  _neuerStamm() {
    return new Date().toISOString().replace(/\D/g, "").slice(0, 14) + "-" + Math.random().toString(36).slice(2, 6);
  }

  // Fotos an die Push-Kamera schicken und als /media/rezepte/<stamm>-<n>.jpg sichern
  async _hochladen(stamm) {
    if (!this._cfg.webhook) throw new Error("in der Karte fehlt 'webhook'");
    const namen = [];
    for (let i = 0; i < this._seiten.length; i++) {
      this._zeige(`⏳ Foto ${i + 1} von ${this._seiten.length} wird geschickt …`);
      const jpg = await this._verkleinern(this._seiten[i]);
      const fd = new FormData(); fd.append("image", jpg, "rezept.jpg");
      const r = await fetch("/api/webhook/" + this._cfg.webhook, { method: "POST", body: fd, credentials: "omit" });
      if (!r.ok) throw new Error("Webhook HTTP " + r.status);
      const name = `${stamm}-${i + 1}`;
      await this._hass.callService("script", "rezept_foto_speichern", { datei: name });
      namen.push(name);
    }
    return namen;
  }

  // Gemini liest die Fotos; altUid = Platzhalter ("Unbearbeitet"), der bei Erfolg entfernt wird
  async _gemini(namen, auftrag, altUid) {
    this._zeige("✨ Gemini liest das Rezept … (dauert meist 10–30 Sekunden)");
    await this._hass.callService("script", "turn_on", {
      entity_id: "script.rezept_aus_fotos",
      variables: { fotos: namen.join(","), auftrag },
    });
    const ergebnis = await this._warte(auftrag, 150);
    if (!ergebnis) {
      this._zeige("⏳ Dauert länger als gedacht – das Rezept erscheint gleich von selbst in der Liste.", "");
      return false;
    }
    if (!ergebnis.ok) { this._zeige("❌ " + ergebnis.text, "err"); return false; }
    if (altUid) await this._hass.callService("todo", "remove_item", { item: altUid }, { entity_id: this._cfg.entity });
    this._zeige("✅ Gespeichert: " + ergebnis.text, "ok");
    await this._laden();
    const neu = this._rezepte.find((x) => x.titel === ergebnis.text.split(" – ")[0]);
    if (neu) this._oeffne(neu.uid);
    return true;
  }

  async _erkennen() {
    if (!this._seiten.length || this._busy) return;
    this._busy = true;
    try {
      const stamm = this._neuerStamm();
      const namen = await this._hochladen(stamm);
      if (await this._gemini(namen, stamm, null)) this._seiten = [];
    } catch (e) {
      this._zeige("❌ Hat nicht geklappt (" + (e.message || e) + "). Bitte nochmal probieren.", "err");
    } finally {
      this._busy = false;
      this._render();
    }
  }

  // Nur speichern: Platzhalter "Kategorie: Unbearbeitet" – Claude erfasst ihn später im Chat
  async _nurSpeichern() {
    if (!this._seiten.length || this._busy) return;
    this._busy = true;
    try {
      const stamm = this._neuerStamm();
      const namen = await this._hochladen(stamm);
      const jetzt = new Date();
      const zwei = (n) => String(n).padStart(2, "0");
      const datum = `${zwei(jetzt.getDate())}.${zwei(jetzt.getMonth() + 1)}.${jetzt.getFullYear()}`;
      const titel = `📷 Unbearbeitet ${datum} ${zwei(jetzt.getHours())}:${zwei(jetzt.getMinutes())}`;
      await this._hass.callService("todo", "add_item", {
        item: titel,
        description: `Kategorie: Unbearbeitet\nFotos: ${namen.join(", ")}\nErfasst: ${datum}\n\n> Noch nicht erfasst – im Claude-Chat „Rezepte erfassen“ schreiben.\n`,
      }, { entity_id: this._cfg.entity });
      this._seiten = [];
      this._zeige(`📥 Gespeichert (${namen.length} ${namen.length === 1 ? "Seite" : "Seiten"}). Claude erfasst es, sobald du im Chat „Rezepte erfassen“ schreibst.`, "ok");
      await this._laden();
    } catch (e) {
      this._zeige("❌ Hat nicht geklappt (" + (e.message || e) + "). Bitte nochmal probieren.", "err");
    } finally {
      this._busy = false;
      this._render();
    }
  }

  async _spaeterMitGemini(r) {
    if (this._busy || !r.fotos.length) return;
    this._busy = true;
    try {
      await this._gemini(r.fotos, this._neuerStamm(), r.uid);
    } catch (e) {
      this._zeige("❌ Hat nicht geklappt (" + (e.message || e) + ").", "err");
    } finally {
      this._busy = false;
      this._render();
    }
  }

  // Rezept aus Internet-Link: Seite holen, Gemini bringt es ins Rezeptformat
  async _ausLink() {
    const url = (this._link || "").trim();
    if (!url || this._busy) return;
    if (!/^(https?:\/\/)?[\w.-]+\.[a-z]{2,}/i.test(url) && !/https?:\/\//i.test(url)) {
      this._zeige("❌ Das sieht nicht nach einem Link aus (https://…).", "err"); return;
    }
    this._busy = true;
    try {
      const auftrag = this._neuerStamm();
      this._zeige("🔗 Seite wird gelesen, Gemini schreibt das Rezept ab … (meist 10–40 Sekunden)");
      await this._hass.callService("script", "turn_on", {
        entity_id: "script.rezept_aus_url",
        variables: { url, auftrag },
      });
      const ergebnis = await this._warte(auftrag, 180);
      if (!ergebnis) { this._zeige("⏳ Dauert länger als gedacht – das Rezept erscheint gleich von selbst in der Liste."); return; }
      if (!ergebnis.ok) { this._zeige("❌ " + ergebnis.text, "err"); return; }
      this._link = "";
      this._zeige("✅ Gespeichert: " + ergebnis.text, "ok");
      await this._laden();
      const neu = this._rezepte.find((x) => x.titel === ergebnis.text.split(" – ")[0]);
      if (neu) this._oeffne(neu.uid);
    } catch (e) {
      this._zeige("❌ Hat nicht geklappt (" + (e.message || e) + "). Bitte nochmal probieren.", "err");
    } finally {
      this._busy = false;
      this._render();
    }
  }

  async _warte(auftrag, sekunden) {
    for (let i = 0; i < sekunden; i++) {
      await new Promise((w) => setTimeout(w, 1000));
      const s = this._hass.states[STATUS];
      if (s && s.state.startsWith(auftrag + "|")) {
        const [, art, ...rest] = s.state.split("|");
        return { ok: art === "ok", text: rest.join("|") };
      }
    }
    return null;
  }

  // ---------- Detail ----------
  _oeffne(uid) {
    this._offen = uid; this._faktor = 1; this._bearbeiten = false;
    const r = this._rezepte.find((x) => x.uid === uid);
    this._portionen = r ? r.portionen : 0;
    this._render();
    if (r) this._bilderLaden(r);
    const top = this.shadowRoot.querySelector("ha-card");
    if (top) top.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  async _bilderLaden(r) {
    for (const f of r.fotos) {
      if (this._bilder[f]) continue;
      try {
        const res = await this._hass.callWS({
          type: "media_source/resolve_media",
          media_content_id: `media-source://media_source/local/rezepte/${f}.jpg`,
        });
        this._bilder[f] = res.url;
      } catch (e) { this._bilder[f] = ""; }
    }
    this._render();
  }

  async _einkaufsliste(r) {
    const liste = this._cfg.einkaufsliste;
    if (!liste) return;
    const gewaehlt = [...this.shadowRoot.querySelectorAll("input.zt:checked")].map((c) => c.dataset.text);
    const zutaten = gewaehlt.length ? gewaehlt : r.zutaten.filter((z) => z.text).map((z) => skaliere(z.text, this._faktor));
    if (!confirm(`${zutaten.length} Zutat(en) auf die Einkaufsliste setzen?\n\n${zutaten.join("\n")}`)) return;
    for (const z of zutaten) {
      await this._hass.callService("todo", "add_item", { item: z }, { entity_id: liste });
    }
    this._zeige(`🛒 ${zutaten.length} Zutat(en) auf der Einkaufsliste.`, "ok");
  }

  async _loeschen(r) {
    if (!confirm(`Rezept „${r.titel}“ wirklich löschen?`)) return;
    await this._hass.callService("todo", "remove_item", { item: r.uid }, { entity_id: this._cfg.entity });
    this._offen = null;
    this._zeige(`🗑️ „${r.titel}“ gelöscht.`, "");
    await this._laden();
  }

  async _speichern(r) {
    const titel = this.shadowRoot.getElementById("ed-titel").value.trim();
    let text = this.shadowRoot.getElementById("ed-text").value;
    if (!titel) return;
    // Personen-Feld: nur wenn geändert, die Zeile "Portionen: N" im Kopf setzen bzw. entfernen
    const pf = this.shadowRoot.getElementById("ed-personen");
    const personen = Math.max(0, Math.min(99, parseInt(pf && pf.value, 10) || 0));
    if (pf && personen !== (r.portionen || 0)) text = setzePortionen(text, personen);
    const daten = { item: r.uid, description: text };
    if (titel !== r.titel) daten.rename = titel;
    await this._hass.callService("todo", "update_item", daten, { entity_id: this._cfg.entity });
    this._bearbeiten = false;
    await this._laden();
  }

  // ---------- Darstellung ----------
  _render() {
    if (!this.shadowRoot || !this._cfg) return;
    const offen = this._offen && this._rezepte.find((x) => x.uid === this._offen);
    const fokus = this.shadowRoot.activeElement && this.shadowRoot.activeElement.id;
    const pos = (fokus === "suche" || fokus === "link") ? this.shadowRoot.activeElement.selectionStart : null;

    try {
      this.shadowRoot.innerHTML = `<style>${CSS}</style><ha-card>
        ${offen ? this._htmlDetail(offen) : this._htmlListe()}
        ${this._kauf ? this._htmlKauf() : ""}
      </ha-card>`;
      this._binden(offen);
      this._wachAnzeige();
    } catch (e) {
      console.error("rezepte-card", e);
      this.shadowRoot.innerHTML = `<ha-card style="padding:16px;color:var(--error-color)">Rezepte-Karte: ${esc(e && e.stack || e)}</ha-card>`;
    }

    if (!offen) this._wachAus = false;
    this._wachPruefen();
    if (fokus === "suche" || fokus === "link") {
      const s = this.shadowRoot.getElementById(fokus);
      if (s) { s.focus(); s.setSelectionRange(pos, pos); }
    }
  }

  _htmlUpload() {
    const n = this._seiten.length;
    return `<div class="upload ${this._busy ? "busy" : ""}">
      <div class="row">
        <label class="btn">📷 ${n ? "Weitere Seite" : "Rezept fotografieren"}
          <input id="kamera" type="file" accept="image/*" capture="environment"></label>
        <label class="btn zwei">🖼️ Aus Fotos
          <input id="galerie" type="file" accept="image/*" multiple></label>
      </div>
      ${n ? `<div class="seiten">
          ${this._seiten.map((f, i) => `<div class="seite"><img src="${f._vorschau}"><button class="x" data-weg="${i}" title="entfernen">✕</button><span>${i + 1}</span></div>`).join("")}
        </div>
        <div class="row">
          <button class="btn" id="los">✨ Sofort erkennen (Gemini)</button>
          <button class="btn zwei" id="nurspeichern">📥 Nur speichern – später Claude</button>
        </div>
        <div class="row"><button class="btn zwei klein" id="verwerfen">✕ Verwerfen (${n} ${n === 1 ? "Seite" : "Seiten"})</button></div>` : `<div class="tipp">Geht über mehrere Seiten: erst alle Seiten fotografieren, dann erkennen oder speichern.</div>
        <div class="row link">
          <input id="link" class="suche" type="text" inputmode="url" autocapitalize="off" spellcheck="false" autocomplete="off" placeholder="🔗 Oder Link einfügen – Rezeptseite oder YouTube …" value="${esc(this._link)}">
          <button class="btn" id="linklos" ${this._link.trim() ? "" : "disabled"}>✨ Holen</button>
        </div>`}
      ${this._status ? `<div class="status ${this._statusArt}">${esc(this._status)}</div>` : ""}
    </div>`;
  }

  _htmlListe() {
    const q = this._suche.toLowerCase();
    const warten = this._rezepte.filter((r) => r.unbearbeitet);
    const fertig = this._rezepte.filter((r) => !r.unbearbeitet);
    const kats = [...new Set(fertig.map((r) => r.kategorie))].sort((a, b) => a.localeCompare(b, "de"));
    const treffer = fertig.filter((r) =>
      (!this._kat || r.kategorie === this._kat) &&
      (!q || r.titel.toLowerCase().includes(q) || r.roh.toLowerCase().includes(q)));
    return `
      <div class="kopf"><h1>🍳 Rezepte</h1><span class="anz">${fertig.length}</span></div>
      ${this._htmlUpload()}
      ${warten.length ? `<div class="warten"><b>📥 Wartet auf Claude (${warten.length})</b>
        <div class="klein grau">Im Claude-Chat „Rezepte erfassen“ schreiben – oder eins antippen und sofort mit Gemini erfassen.</div>
        ${warten.map((r) => `<button class="eintrag" data-uid="${esc(r.uid)}"><span class="ico">📷</span>
          <span class="txt"><b>${esc(r.titel)}</b><small>${r.fotos.length} ${r.fotos.length === 1 ? "Seite" : "Seiten"}</small></span><span class="pfeil">›</span></button>`).join("")}
      </div>` : ""}
      ${fertig.length ? `
        <input id="suche" class="suche" type="search" placeholder="Suchen – Name oder Zutat …" value="${esc(this._suche)}">
        ${this._cfg.kochliste ? `<div class="klein grau wischtipp">👈 Rezept nach links wischen = wollen wir kochen</div>` : ""}
        <div class="chips">
          <button class="chip ${!this._kat ? "an" : ""}" data-kat="">Alle</button>
          ${kats.map((k) => `<button class="chip ${this._kat === k ? "an" : ""}" data-kat="${esc(k)}">${KATEGORIE_ICON[k] || "🍽️"} ${esc(k)}</button>`).join("")}
        </div>
        <div class="liste">
          ${treffer.map((r) => `<div class="wisch">${this._cfg.kochliste ? `<div class="wisch-hg">🍽️ Kochen</div>` : ""}<button class="eintrag" data-uid="${esc(r.uid)}" data-wisch="${esc(r.uid)}">
              <span class="ico">${KATEGORIE_ICON[r.kategorie] || "🍽️"}</span>
              <span class="txt"><b>${esc(r.titel)}</b>
                <small>${esc(r.kategorie)}${r.meta.zeit ? " · ⏱ " + esc(r.meta.zeit) : ""}${r.portionen ? " · 👥 " + r.portionen : ""}</small></span>
              <span class="pfeil">›</span></button></div>`).join("") || `<div class="leer">Nichts gefunden.</div>`}
        </div>` : `<div class="leer">Noch keine Rezepte – fotografier das erste! 📸</div>`}
      ${this._fehlerLaden ? `<div class="status err">Liste nicht lesbar: ${esc(this._fehlerLaden)}</div>` : ""}`;
  }

  _htmlKauf() {
    const k = this._kauf;
    const n = k.wahl.size;
    return `<div class="dlg-hg"><div class="dlg">
      <div class="dlg-titel">${k.schonDa ? "ℹ️ Steht schon auf „Mittagessen“" : "✅ Auf „Mittagessen“ gesetzt"}</div>
      <h2>${esc(k.titel)}</h2>
      <div class="dlg-frage">🛒 Was müssen wir dafür kaufen?</div>
      <div class="dlg-knoepfe"><button class="chip" id="k-alle">Alle</button><button class="chip" id="k-keine">Keine</button></div>
      <ul class="kauf">
        ${k.zutaten.map((z, i) => z.gruppe
          ? `<li class="gruppe">${esc(z.gruppe)}</li>`
          : `<li><label><input type="checkbox" data-k="${i}" ${k.wahl.has(i) ? "checked" : ""}> <span>${esc(z.text)}${z.da ? ` <em>· steht schon auf der Einkaufsliste</em>` : ""}</span></label></li>`).join("")}
      </ul>
      <div class="row">
        <button class="btn" id="k-ok" ${n ? "" : "disabled"}>🛒 Auf Einkaufsliste (${n})</button>
        <button class="btn zwei" id="k-nein">Nichts kaufen</button>
      </div>
    </div></div>`;
  }

  // Rezept auf die Kochliste ("mittagessen") und danach fragen, was gekauft werden muss
  async _zumKochen(r) {
    const liste = this._cfg.kochliste;
    if (!liste || this._busy) return;
    this._busy = true;
    try {
      const offen = await this._hass.callWS({ type: "todo/item/list", entity_id: liste });
      const schonDa = (offen.items || []).some((i) => i.status === "needs_action" && i.summary.trim().toLowerCase() === r.titel.trim().toLowerCase());
      if (!schonDa) await this._hass.callService("todo", "add_item", { item: r.titel }, { entity_id: liste });
      let vorhanden = [];
      if (this._cfg.einkaufsliste) {
        try {
          const e = await this._hass.callWS({ type: "todo/item/list", entity_id: this._cfg.einkaufsliste });
          vorhanden = (e.items || []).filter((i) => i.status === "needs_action").map((i) => i.summary.toLowerCase());
        } catch (e) { /* nur Hinweis */ }
      }
      const kern = (t) => t.toLowerCase().replace(/\(.*?\)/g, "").split(",")[0]
        .replace(/^[\d\s.,/½¼¾⅓⅔⅛–-]+/, "")
        .replace(/^(g|kg|ml|l|liter|el|tl|msp\.?|prise|pck\.?|päckchen|packung|dose|bund|stück|stk\.?|scheibe\(n\)|zehe\(n\)|becher|glas|tasse|cups?|oz)\b\.?\s*/i, "")
        .replace(/\(n\)|\(s\)|\(e\)/g, "").trim();
      const zutaten = r.zutaten.map((z) => {
        if (z.gruppe) return { gruppe: z.gruppe };
        const k = kern(z.text);
        return { text: z.text, da: k.length > 2 && vorhanden.some((v) => v.includes(k) || (v.length > 2 && k.includes(v))) };
      });
      this._kauf = { titel: r.titel, zutaten, wahl: new Set(), schonDa };
      this._status = "";
    } catch (e) {
      this._zeige("❌ Konnte nicht auf „Mittagessen“ setzen (" + (e.message || e) + ").", "err");
    } finally {
      this._busy = false;
      this._render();
    }
  }

  async _kaufen() {
    const k = this._kauf;
    if (!k) return;
    const zutaten = [...k.wahl].sort((a, b) => a - b).map((i) => k.zutaten[i].text);
    this._kauf = null;
    if (!zutaten.length || !this._cfg.einkaufsliste) { this._zeige(`🍽️ „${k.titel}“ steht auf „Mittagessen“.`, "ok"); return; }
    try {
      for (const z of zutaten) await this._hass.callService("todo", "add_item", { item: z }, { entity_id: this._cfg.einkaufsliste });
      this._zeige(`🍽️ „${k.titel}“ steht auf „Mittagessen“ · 🛒 ${zutaten.length} ${zutaten.length === 1 ? "Sache" : "Sachen"} auf der Einkaufsliste.`, "ok");
    } catch (e) {
      this._zeige("❌ Einkaufsliste: " + (e.message || e), "err");
    }
  }

  // Wischen nach links auf einem Listeneintrag
  _wischBinden(el) {
    let x0 = 0, y0 = 0, dx = 0, aktiv = false, richtung = "";
    const zurueck = () => { el.style.transition = "transform .2s ease"; el.style.transform = ""; el.parentElement.classList.remove("bereit"); };
    el.addEventListener("touchstart", (e) => {
      const t = e.touches[0]; x0 = t.clientX; y0 = t.clientY; dx = 0; aktiv = true; richtung = ""; el.style.transition = "none";
    }, { passive: true });
    el.addEventListener("touchmove", (e) => {
      if (!aktiv) return;
      const t = e.touches[0]; const ddx = t.clientX - x0, ddy = t.clientY - y0;
      if (!richtung && (Math.abs(ddx) > 8 || Math.abs(ddy) > 8)) richtung = Math.abs(ddx) > Math.abs(ddy) ? "x" : "y";
      if (richtung !== "x") return;
      e.preventDefault();
      dx = Math.min(0, ddx);
      el.style.transform = `translateX(${dx}px)`;
      el.parentElement.classList.toggle("bereit", dx < -90);
    }, { passive: false });
    el.addEventListener("touchend", () => {
      if (!aktiv) return; aktiv = false;
      if (richtung === "x") {
        el._wischte = true; setTimeout(() => { el._wischte = false; }, 400);
        if (dx < -90) {
          el.style.transition = "transform .18s ease"; el.style.transform = "translateX(-100%)";
          const r = this._rezepte.find((x) => x.uid === el.dataset.wisch);
          setTimeout(() => { if (r) this._zumKochen(r); else zurueck(); }, 180);
          return;
        }
      }
      zurueck();
    });
    el.addEventListener("touchcancel", () => { aktiv = false; zurueck(); });
  }

  _htmlDetail(r) {
    if (this._bearbeiten) {
      return `<div class="kopf"><button class="zurueck" id="abbrechen">‹ Abbrechen</button></div>
        <div class="detail">
          <label class="lbl">Titel</label><input id="ed-titel" class="suche" value="${esc(r.titel)}">
          <label class="lbl">👥 Für wie viele Personen?</label>
          <div class="portionen ed-port">
            <button id="ed-weniger" type="button">−</button>
            <input id="ed-personen" type="number" inputmode="numeric" min="0" max="99" step="1" value="${r.portionen || ""}" placeholder="?">
            <button id="ed-mehr" type="button">+</button>
            <span class="klein grau">${r.portionen ? "" : "noch nicht angegeben"}</span>
          </div>
          <label class="lbl">Rezept (Kategorie/Portionen/Zeit oben, dann ## Zutaten mit „- “, ## Zubereitung mit „1. “)</label>
          <textarea id="ed-text">${esc(r.roh)}</textarea>
          <div class="row"><button class="btn" id="speichern">💾 Speichern</button></div>
        </div>`;
    }
    if (r.unbearbeitet) {
      return `<div class="kopf"><button class="zurueck" id="zurueck">‹ Alle Rezepte</button></div>
        <div class="detail ${this._busy ? "busy" : ""}">
          <h1>${esc(r.titel)}</h1>
          <div class="hinweis">Noch nicht erfasst. Schreib im Claude-Chat „Rezepte erfassen“ – oder lass es jetzt Gemini machen.</div>
          ${r.fotos.length ? `<div class="fotos">${r.fotos.map((x) => this._bilder[x]
            ? `<a href="${esc(this._bilder[x])}" target="_blank"><img src="${esc(this._bilder[x])}"></a>` : `<div class="ph">📷</div>`).join("")}</div>` : ""}
          ${this._status ? `<div class="status ${this._statusArt}">${esc(this._status)}</div>` : ""}
          <div class="row unten">
            <button class="btn" id="gemini-jetzt">✨ Jetzt mit Gemini erfassen</button>
            <button class="btn zwei klein rot" id="loeschen">🗑️ Löschen</button>
          </div>
        </div>`;
    }
    const f = this._faktor;
    const port = r.portionen ? Math.round(r.portionen * f * 10) / 10 : 0;
    return `
      <div class="kopf"><button class="zurueck" id="zurueck">‹ Alle Rezepte</button>${this._htmlWach()}</div>
      <div class="detail">
        <h1>${esc(r.titel)}</h1>
        <div class="meta">
          <span>${KATEGORIE_ICON[r.kategorie] || "🍽️"} ${esc(r.kategorie)}</span>
          ${r.meta.zeit ? `<span>⏱ ${esc(r.meta.zeit)}</span>` : ""}
          ${r.meta.quelle ? `<span>📖 ${esc(r.meta.quelle)}</span>` : ""}
          ${/^https?:\/\//i.test(r.meta.link || "") ? `<span><a href="${esc(r.meta.link)}" target="_blank" rel="noopener noreferrer">🔗 Original-Seite</a></span>` : ""}
        </div>
        ${r.fotos.length ? `<div class="fotos">${r.fotos.map((x) => this._bilder[x]
          ? `<a href="${esc(this._bilder[x])}" target="_blank"><img src="${esc(this._bilder[x])}"></a>` : `<div class="ph">📷</div>`).join("")}</div>` : ""}
        ${r.hinweis.map((h) => `<div class="hinweis">${esc(h)}</div>`).join("")}

        <div class="abschnitt">
          <h2>Zutaten</h2>
          <div class="portionen">
            <button id="weniger">−</button>
            <span>${port ? `${String(port).replace(".", ",")} Portionen` : (f === 1 ? "Originalmenge" : `× ${String(f).replace(".", ",")}`)}</span>
            <button id="mehr">+</button>
          </div>
        </div>
        <ul class="zutaten">
          ${r.zutaten.map((z) => z.gruppe
            ? `<li class="gruppe">${esc(z.gruppe)}</li>`
            : `<li><label><input type="checkbox" class="zt" data-text="${esc(skaliere(z.text, f))}"> <span>${esc(skaliere(z.text, f))}</span></label></li>`).join("")}
        </ul>
        ${this._cfg.kochliste ? `<button class="btn klein" id="kochen">🍽️ Wollen wir kochen</button>` : ""}
        ${this._cfg.einkaufsliste ? `<button class="btn zwei klein" id="einkauf">🛒 ${"Auf Einkaufsliste (angehakte oder alle)"}</button>` : ""}

        <h2>Zubereitung</h2>
        <ol class="schritte">${r.schritte.map((s) => `<li>${esc(s)}</li>`).join("")}</ol>
        ${r.tipp.length ? `<h2>Tipp</h2><div class="tippbox">${r.tipp.map(esc).join("<br>")}</div>` : ""}

        ${this._status ? `<div class="status ${this._statusArt}">${esc(this._status)}</div>` : ""}
        <div class="row unten">
          <button class="btn zwei klein" id="bearbeiten">✏️ Bearbeiten</button>
          <button class="btn zwei klein rot" id="loeschen">🗑️ Löschen</button>
        </div>
        <div class="klein grau">Erfasst: ${esc(r.meta.erfasst || "–")}</div>
      </div>`;
  }

  _binden(offen) {
    const $ = (id) => this.shadowRoot.getElementById(id);
    if (!this._beruehrtGebunden) {
      this._beruehrtGebunden = true;
      this.shadowRoot.addEventListener("pointerdown", () => { this._wachZuletzt = Date.now(); if (!this._wach) this._wachPruefen(); }, { passive: true });
    }
    const neueFotos = (ev) => {
      const dateien = [...(ev.target.files || [])];
      ev.target.value = "";
      for (const d of dateien) { d._vorschau = URL.createObjectURL(d); this._seiten.push(d); }
      this._status = "";
      this._render();
    };
    $("kamera")?.addEventListener("change", neueFotos);
    $("galerie")?.addEventListener("change", neueFotos);
    $("los")?.addEventListener("click", () => this._erkennen());
    $("nurspeichern")?.addEventListener("click", () => this._nurSpeichern());
    $("verwerfen")?.addEventListener("click", () => { this._seiten = []; this._status = ""; this._render(); });
    this.shadowRoot.querySelectorAll("[data-weg]").forEach((b) => b.addEventListener("click", () => {
      this._seiten.splice(+b.dataset.weg, 1); this._render();
    }));
    $("suche")?.addEventListener("input", (e) => { this._suche = e.target.value; this._render(); });
    $("link")?.addEventListener("input", (e) => {
      this._link = e.target.value;
      const b = $("linklos"); if (b) b.disabled = !this._link.trim();
    });
    $("link")?.addEventListener("keydown", (e) => { if (e.key === "Enter") this._ausLink(); });
    $("linklos")?.addEventListener("click", () => this._ausLink());
    this.shadowRoot.querySelectorAll("[data-kat]").forEach((b) => b.addEventListener("click", () => {
      this._kat = b.dataset.kat; this._render();
    }));
    this.shadowRoot.querySelectorAll("[data-uid]").forEach((b) => b.addEventListener("click", () => { if (!b._wischte) this._oeffne(b.dataset.uid); }));
    if (this._cfg.kochliste) this.shadowRoot.querySelectorAll("[data-wisch]").forEach((b) => this._wischBinden(b));
    if (this._kauf) {
      const k = this._kauf;
      this.shadowRoot.querySelectorAll("input[data-k]").forEach((c) => c.addEventListener("change", () => {
        const i = +c.dataset.k; c.checked ? k.wahl.add(i) : k.wahl.delete(i);
        const b = $("k-ok"); if (b) { b.disabled = !k.wahl.size; b.textContent = `🛒 Auf Einkaufsliste (${k.wahl.size})`; }
      }));
      $("k-alle")?.addEventListener("click", () => { k.zutaten.forEach((z, i) => { if (!z.gruppe) k.wahl.add(i); }); this._render(); });
      $("k-keine")?.addEventListener("click", () => { k.wahl.clear(); this._render(); });
      $("k-ok")?.addEventListener("click", () => this._kaufen());
      $("k-nein")?.addEventListener("click", () => { this._kauf = null; this._zeige(`🍽️ „${k.titel}“ steht auf „Mittagessen“.`, "ok"); });
    }
    $("zurueck")?.addEventListener("click", () => { this._offen = null; this._status = ""; this._render(); });
    if (offen) {
      const schritt = (richtung) => {
        if (offen.portionen) {
          const p = Math.max(1, Math.round(offen.portionen * this._faktor) + richtung);
          this._faktor = p / offen.portionen;
        } else {
          const stufen = [0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4];
          const i = stufen.findIndex((x) => Math.abs(x - this._faktor) < 0.01);
          this._faktor = stufen[Math.min(stufen.length - 1, Math.max(0, (i < 0 ? 3 : i) + richtung))];
        }
        this._render();
      };
      $("weniger")?.addEventListener("click", () => schritt(-1));
      $("mehr")?.addEventListener("click", () => schritt(1));
      $("einkauf")?.addEventListener("click", () => this._einkaufsliste(offen));
      $("kochen")?.addEventListener("click", () => this._zumKochen(offen));
      $("loeschen")?.addEventListener("click", () => this._loeschen(offen));
      $("gemini-jetzt")?.addEventListener("click", () => this._spaeterMitGemini(offen));
      $("bearbeiten")?.addEventListener("click", () => { this._bearbeiten = true; this._render(); });
      $("abbrechen")?.addEventListener("click", () => { this._bearbeiten = false; this._render(); });
      const pf = $("ed-personen");
      const stelle = (d) => { if (pf) pf.value = Math.max(1, Math.min(99, (parseInt(pf.value, 10) || 0) + d)); };
      $("ed-weniger")?.addEventListener("click", () => stelle(-1));
      $("ed-mehr")?.addEventListener("click", () => stelle(1));
      $("speichern")?.addEventListener("click", () => this._speichern(offen));
    }
  }
}

const CSS = `
  :host { --a: var(--primary-color, #e65100); }
  ha-card { padding: 16px; }
  h1 { font-size: 22px; margin: 0; } h2 { font-size: 17px; margin: 18px 0 8px; }
  .kopf { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; }
  .anz { background: var(--secondary-background-color); border-radius: 12px; padding: 2px 10px; font-size: 13px; color: var(--secondary-text-color); }
  .row { display: flex; gap: 10px; flex-wrap: wrap; margin: 8px 0; }
  .row.link { flex-wrap: nowrap; align-items: center; }
  .row.link .suche { flex: 1; min-width: 0; }
  .row.link .btn { flex: 0 0 auto; padding-left: 16px; padding-right: 16px; }
  .row.link .btn[disabled] { opacity: .45; }
  .meta a { color: inherit; }
  .btn { flex: 1 1 150px; display: flex; align-items: center; justify-content: center; gap: 8px; border: 0;
    padding: 14px 12px; border-radius: 14px; font-size: 16px; font-weight: 600; cursor: pointer; font-family: inherit;
    background: var(--a); color: var(--text-primary-color, #fff); -webkit-tap-highlight-color: transparent; }
  .btn.zwei { background: var(--secondary-background-color); color: var(--primary-text-color); }
  .btn.klein { flex: 0 1 auto; padding: 10px 14px; font-size: 14px; }
  .btn.rot { color: var(--error-color, #c62828); }
  .btn:active { transform: scale(.97); }
  input[type=file] { display: none; }
  .busy .btn, .busy label.btn { opacity: .5; pointer-events: none; }
  .upload { border: 1px dashed var(--divider-color); border-radius: 16px; padding: 10px 12px; margin-bottom: 14px; }
  .tipp, .klein.grau { font-size: 13px; color: var(--secondary-text-color); }
  .status { font-size: 14px; margin-top: 8px; color: var(--secondary-text-color); }
  .status.ok { color: var(--success-color, #2e7d32); } .status.err { color: var(--error-color, #c62828); }
  .seiten { display: flex; gap: 8px; overflow-x: auto; padding: 4px 0; }
  .seite { position: relative; flex: 0 0 auto; }
  .seite img { height: 90px; border-radius: 8px; display: block; }
  .seite span { position: absolute; left: 4px; bottom: 4px; background: rgba(0,0,0,.6); color: #fff; border-radius: 8px; padding: 0 6px; font-size: 12px; }
  .seite .x { position: absolute; right: 2px; top: 2px; border: 0; border-radius: 50%; width: 24px; height: 24px; background: rgba(0,0,0,.6); color: #fff; cursor: pointer; }
  .suche, textarea { width: 100%; box-sizing: border-box; padding: 12px 14px; border-radius: 12px; font-size: 16px; font-family: inherit;
    border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-text-color); }
  textarea { min-height: 380px; font-size: 14px; line-height: 1.4; }
  .lbl { display: block; font-size: 13px; color: var(--secondary-text-color); margin: 10px 0 4px; }
  .chips { display: flex; gap: 6px; overflow-x: auto; padding: 10px 0; }
  .chip { flex: 0 0 auto; border: 1px solid var(--divider-color); background: none; color: var(--primary-text-color);
    border-radius: 18px; padding: 6px 12px; font-size: 14px; cursor: pointer; font-family: inherit; }
  .chip.an { background: var(--a); border-color: var(--a); color: var(--text-primary-color, #fff); }
  .liste { display: flex; flex-direction: column; }
  .eintrag { display: flex; align-items: center; gap: 12px; text-align: left; border: 0; border-bottom: 1px solid var(--divider-color);
    background: none; color: var(--primary-text-color); padding: 12px 4px; cursor: pointer; font-family: inherit; font-size: 16px; }
  .eintrag .ico { font-size: 26px; } .eintrag .txt { flex: 1; display: flex; flex-direction: column; gap: 2px; }
  .eintrag small { color: var(--secondary-text-color); font-size: 13px; } .pfeil { color: var(--secondary-text-color); font-size: 22px; }
  .leer { padding: 20px; text-align: center; color: var(--secondary-text-color); }
  .wisch { position: relative; overflow: hidden; border-bottom: 1px solid var(--divider-color); }
  .wisch .eintrag { position: relative; width: 100%; border-bottom: 0; background: var(--card-background-color, var(--ha-card-background)); touch-action: pan-y; }
  .wisch-hg { position: absolute; inset: 0; display: flex; align-items: center; justify-content: flex-end; padding-right: 20px;
    background: var(--secondary-background-color); color: var(--secondary-text-color); font-weight: 600; transition: background .15s, color .15s; }
  .wisch.bereit .wisch-hg { background: var(--success-color, #43a047); color: #fff; }
  .wischtipp { margin: 6px 2px 2px; }
  .ed-port { justify-content: flex-start; gap: 10px; margin: 4px 0 12px; }
  .ed-port input { width: 64px; text-align: center; font-size: 18px; padding: 8px; border-radius: 10px; border: 1px solid var(--divider-color);
    background: var(--card-background-color); color: var(--primary-text-color); font-family: inherit; }
  .wach { margin-left: auto; border: 0; border-radius: 999px; padding: 6px 12px; font: inherit; font-size: 13px; cursor: pointer; }
  .wach.an { background: color-mix(in srgb, var(--warning-color, #ffa000) 25%, transparent); color: var(--primary-text-color); }
  .wach.aus { background: var(--secondary-background-color); color: var(--secondary-text-color); }
  .dlg-hg { position: fixed; inset: 0; z-index: 10; background: rgba(0,0,0,.5); display: flex; align-items: flex-end; justify-content: center; }
  .dlg { background: var(--card-background-color, #fff); color: var(--primary-text-color); width: 100%; max-width: 560px; max-height: 85vh; overflow-y: auto;
    border-radius: 20px 20px 0 0; padding: 18px 18px calc(18px + env(safe-area-inset-bottom)); box-sizing: border-box; animation: hoch .2s ease-out; }
  @keyframes hoch { from { transform: translateY(40px); opacity: 0; } to { transform: none; opacity: 1; } }
  .dlg h2 { margin: 4px 0 10px; }
  .dlg-titel { color: var(--secondary-text-color); font-size: 14px; }
  .dlg-frage { font-weight: 600; font-size: 17px; margin: 6px 0; }
  .dlg-knoepfe { display: flex; gap: 8px; margin: 6px 0; }
  ul.kauf { list-style: none; padding: 0; margin: 6px 0 10px; }
  ul.kauf li { padding: 8px 0; border-bottom: 1px solid var(--divider-color); }
  ul.kauf li.gruppe { font-weight: 600; border-bottom: 0; padding-top: 12px; }
  ul.kauf label { display: flex; gap: 10px; align-items: center; }
  ul.kauf input { width: 22px; height: 22px; accent-color: var(--a); flex: none; }
  ul.kauf em { color: var(--secondary-text-color); font-size: 13px; }
  .dlg .btn[disabled] { opacity: .45; }
  .zurueck { border: 0; background: none; color: var(--a); font-size: 16px; cursor: pointer; padding: 4px 0; font-family: inherit; }
  .meta { display: flex; flex-wrap: wrap; gap: 6px 14px; color: var(--secondary-text-color); font-size: 14px; margin: 8px 0; }
  .fotos { display: flex; gap: 8px; overflow-x: auto; margin: 10px 0; }
  .fotos img { height: 130px; border-radius: 10px; display: block; }
  .fotos .ph { height: 130px; width: 100px; border-radius: 10px; background: var(--secondary-background-color); display: flex; align-items: center; justify-content: center; }
  .hinweis { background: rgba(255,152,0,.15); border-radius: 10px; padding: 8px 12px; font-size: 14px; margin: 8px 0; }
  .abschnitt { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
  .portionen { display: flex; align-items: center; gap: 10px; margin-top: 10px; font-size: 14px; }
  .portionen button { width: 34px; height: 34px; border-radius: 50%; border: 0; font-size: 20px; cursor: pointer;
    background: var(--secondary-background-color); color: var(--primary-text-color); }
  ul.zutaten { list-style: none; padding: 0; margin: 0 0 10px; }
  ul.zutaten li { padding: 6px 0; border-bottom: 1px solid var(--divider-color); font-size: 16px; }
  ul.zutaten li.gruppe { font-weight: 700; border: 0; padding-top: 12px; color: var(--a); }
  ul.zutaten label { display: flex; gap: 10px; align-items: center; cursor: pointer; }
  ul.zutaten input { width: 20px; height: 20px; accent-color: var(--a); }
  ul.zutaten input:checked + span { text-decoration: line-through; color: var(--secondary-text-color); }
  ol.schritte { padding-left: 22px; margin: 0; } ol.schritte li { padding: 6px 0 8px; line-height: 1.5; font-size: 16px; }
  .tippbox { background: var(--secondary-background-color); border-radius: 10px; padding: 10px 12px; line-height: 1.5; }
  .unten { margin-top: 20px; }
  .warten { background: rgba(255,152,0,.10); border-radius: 14px; padding: 10px 12px; margin-bottom: 14px; }
  .warten .eintrag:last-child { border-bottom: 0; }
  .detail.busy .btn { opacity: .5; pointer-events: none; }
`;

customElements.define("rezepte-card", RezepteCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "rezepte-card", name: "Rezepte", description: "Rezepte fotografieren, per KI erfassen und anzeigen" });
