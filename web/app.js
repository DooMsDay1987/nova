(() => {
  const $ = (id) => document.getElementById(id);
  const MARK = (w) => `<svg class="mark" width="${w}" height="${w}" viewBox="0 0 26 26" aria-hidden="true"><circle cx="13" cy="13" r="11" fill="none" stroke="currentColor" stroke-width="1.6"/><circle class="ring" cx="13" cy="13" r="6" fill="none" stroke="currentColor" stroke-width="1.6" stroke-dasharray="3 2.5"/><circle class="core" cx="13" cy="13" r="2.6" fill="currentColor"/></svg>`;
  const MODULE = { llm: "Sprachmodell", stt: "Spracherkennung", tts: "Stimme", wake: "Wake Word", mic: "Mikrofon", code: "Coding", haus: "Smart Home" };
  const ZUSTAND = { ok: "bereit", fehler: "Fehler", aus: "aus", "lädt": "lädt …" };
  const ICONS = {
    pc: '<path d="M4 4h16v12H4zM8 20h8M12 16v4"/>',
    haus: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
    code: '<path d="M8 7l-5 5 5 5M16 7l5 5-5 5"/>',
    wetter: '<path d="M17 18a4 4 0 0 0 0-8 6 6 0 0 0-11.6 1.6A3.5 3.5 0 0 0 6 18z"/>',
    notiz: '<path d="M6 3h9l3 3v15H6z"/><path d="M9 10h6M9 14h6"/>',
    stimme: '<path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M16.5 9a4 4 0 0 1 0 6M19 6.5a7.5 7.5 0 0 1 0 11"/>',
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    licht: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
    steckdose: '<rect x="4" y="4" width="16" height="16" rx="4"/><path d="M10 9v3M14 9v3M9 15h6"/>',
    schalter: '<rect x="7" y="3" width="10" height="18" rx="3"/><path d="M12 7v5"/>',
    pv: '<circle cx="12" cy="12" r="4"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/>',
    messgeraet: '<path d="M4 16a8 8 0 1 1 16 0"/><path d="M12 16l4-5"/>',
    skill: '<path d="M4 6h16M4 12h10M4 18h7"/><path d="M17 15l2 2 3-4"/>',
    bild: '<rect x="3.5" y="3.5" width="17" height="17" rx="3"/><circle cx="9" cy="9" r="1.6"/><path d="M20.5 15.5l-5-5-9 9"/>',
    suche: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9S9.5 5.6 12 3z"/>',
  };

  let linkChat = new URLSearchParams(location.search).get("chat");
  let linkArtefakt = new URLSearchParams(location.search).get("artefakt");   // Link aus „Link kopieren“ der Artefakt-Ansicht
  let ws, state = "idle", anrede = "Sir", codeCount = 0, chatId = null;
  let lib = { chats: [], entwuerfe: [], notizen: [] }, libTab = "neu", plug = null, plugTab = "alle", view = "chat";
  const artZustand = { typ: "", zeit: "", sort: "geoeffnet", ansicht: "raster" };
  const ART_ZEITEN = [["", "Alle"], ["1", "Heute"], ["7", "Letzte 7 Tage"], ["30", "Letzte 30 Tage"]];   // Bibliothek › Artefakte: Zeitfilter
  const ART_TYPEN = { dokument: "Dokumente", folien: "Folien", tabelle: "Tabellen", design: "Designs", daten: "Daten", whiteboard: "Whiteboards", app: "Apps", fivem: "FiveM-Scripts" };
  const ART_EINZELN = { dokument: "Dokument", folien: "Folien", tabelle: "Tabelle", design: "Design", daten: "Daten", whiteboard: "Whiteboard", app: "App" };
  const ART_FARBE = { dokument: "#8DB9F5", folien: "#F7A56C", tabelle: "#86DB8E", design: "#C7B6FF", daten: "#F5A0A0", whiteboard: "#F6A6D2", app: "#B8B4AA", fivem: "#F2C46D" };
  // Typ-Name einer Karte – FiveM-Scripts stehen bewusst nicht in ART_EINZELN (das speist die Erstellen-Menüs)
  const artTypName = (d) => (d.art !== "web" ? "FiveM-Script" : ART_EINZELN[d.typ] || "App");
  let modalCode = null, voiceOn = true, home = null, homeTimer = null;
  let flowGroup = "raum", flowMode = "fluss", editId = null;
  let homeTab = "uebersicht", histZeit = "tag", histOffset = 0, histTick = 0;
  const kwh = (v) => v >= 100 ? Math.round(v).toLocaleString("de-DE") : v.toLocaleString("de-DE", { minimumFractionDigits: v < 10 ? 2 : 1, maximumFractionDigits: v < 10 ? 2 : 1 });
  const euro = (v) => v.toLocaleString("de-DE", { style: "currency", currency: "EUR" });
  const FV = "#5B7FE0", FE = "#E0A800";

  function histChart(box, d) {
    const W = Math.max(300, box.clientWidth), H = 240, l = 44, r = 8, t = 10, b = 26;
    const pw = W - l - r, ph = H - t - b;
    const maxV = Math.max(0, ...d.balken.map((x) => x.verbrauch)), maxE = Math.max(0, ...d.balken.map((x) => x.erzeugung));
    box.innerHTML = "";
    if (maxV + maxE <= 0) { box.appendChild(el("p", "fl-empty", "Für diesen Zeitraum gibt es noch keine Messwerte.")); return; }
    const svg = sv("svg", { class: "flow", viewBox: `0 0 ${W} ${H}`, height: H, role: "img", "aria-label": `Verbrauch ${kwh(d.verbrauch)} kWh, Erzeugung ${kwh(d.erzeugung)} kWh` });
    const spanV = maxV * 1.1, spanE = maxE * 1.1, span = spanV + spanE;
    const y0 = t + ph * (spanV / span), sc = ph / span;
    // Hilfslinien
    const schritt = (m) => { const p = Math.pow(10, Math.floor(Math.log10(m || 1))); const f = m / p; return (f > 5 ? 2 : f > 2 ? 1 : 0.5) * p; };
    const st = schritt(Math.max(spanV, spanE) / 2);
    for (let v = st; v <= spanV; v += st) {
      const y = y0 - v * sc; svg.appendChild(sv("line", { class: "gl", x1: l, x2: W - r, y1: y, y2: y }));
      svg.appendChild(sv("text", { class: "ax", x: l - 6, y: y + 4, "text-anchor": "end" }, kwh(v)));
    }
    for (let v = st; v <= spanE; v += st) {
      const y = y0 + v * sc; svg.appendChild(sv("line", { class: "gl", x1: l, x2: W - r, y1: y, y2: y }));
      svg.appendChild(sv("text", { class: "ax", x: l - 6, y: y + 4, "text-anchor": "end" }, kwh(v)));
    }
    const n = d.balken.length, slot = pw / n, bw = Math.max(3, Math.min(28, slot * 0.62));
    const jede = n > 24 ? 5 : n > 12 ? 3 : 1;
    d.balken.forEach((x, i) => {
      const cx = l + slot * i + slot / 2;
      const g = sv("g", {});
      g.appendChild(sv("title", {}, `${x.label}: Verbrauch ${kwh(x.verbrauch)} kWh, Erzeugung ${kwh(x.erzeugung)} kWh`));
      g.appendChild(sv("rect", { x: l + slot * i, y: t, width: slot, height: ph, fill: "transparent" }));
      if (x.verbrauch > 0) g.appendChild(sv("rect", { x: cx - bw / 2, y: y0 - x.verbrauch * sc, width: bw, height: Math.max(1, x.verbrauch * sc), rx: Math.min(4, bw / 3), fill: FV }));
      if (x.erzeugung > 0) g.appendChild(sv("rect", { x: cx - bw / 2, y: y0, width: bw, height: Math.max(1, x.erzeugung * sc), rx: Math.min(4, bw / 3), fill: FE }));
      svg.appendChild(g);
      if (i % jede === 0) svg.appendChild(sv("text", { class: "ax", x: cx, y: H - 8, "text-anchor": "middle" }, x.label));
    });
    svg.appendChild(sv("line", { class: "gl0", x1: l, x2: W - r, y1: y0, y2: y0 }));
    box.appendChild(svg);
  }

  function kpi(farbe, titel, wert, einheit, extra) {
    const k = el("div", "kpi");
    const s = el("span"); if (farbe) { const i = el("i"); i.style.background = farbe; s.appendChild(i); } s.append(titel);
    const b = el("b", "", wert); if (einheit) b.appendChild(el("small", "", einheit));
    k.append(s, b); if (extra) k.appendChild(el("em", "", extra));
    return k;
  }

  let histDaten = null;
  function renderHist(d) {
    histDaten = d;
    $("histTitel").textContent = d.titel;
    $("histNext").disabled = d.offset <= 0;
    const k = $("kpis"); k.innerHTML = "";
    k.appendChild(kpi(FV, "Verbrauch", kwh(d.verbrauch), "kWh", d.kosten != null ? `${euro(d.kosten)} Netzstrom` : ""));
    if (d.erzeugung > 0 || d.balken.some((x) => x.erzeugung > 0)) {
      k.appendChild(kpi(FE, "Erzeugung", kwh(d.erzeugung), "kWh", d.verguetung != null ? `${euro(d.verguetung)} Einspeisevergütung` : `${kwh(d.einspeisung)} kWh eingespeist`));
      const anteil = d.verbrauch > 0 ? Math.round(d.eigen / d.verbrauch * 100) : 0;
      k.appendChild(kpi("", "Solar-Anteil", String(anteil), "%", d.ersparnis != null ? `${euro(d.ersparnis)} gespart` : `${kwh(d.eigen)} kWh selbst genutzt`));
    }
    k.appendChild(kpi("", "Aus dem Netz", kwh(d.netz), "kWh", "berechnet aus deinen Messgeräten"));
    histChart($("histChart"), d);
    const gl = $("histGeraete"); gl.innerHTML = "";
    const max = Math.max(0.001, ...d.geraete.map((g) => g.verbrauch + g.erzeugung));
    d.geraete.forEach((g) => {
      const erz = g.erzeugung > g.verbrauch, wert = erz ? g.erzeugung : g.verbrauch;
      const r = el("div", "brow");
      const bar = el("i"); const f = el("em"); f.style.width = (wert / max * 100).toFixed(1) + "%"; f.style.background = erz ? FE : FV; bar.appendChild(f);
      r.append(el("span", "", `${g.name} · ${g.raum}`), bar, el("b", "", `${kwh(wert)} kWh${erz ? " erzeugt" : ""}`));
      gl.appendChild(r);
    });
    if (!d.geraete.length) gl.appendChild(el("p", "fl-empty", "Noch keine Werte in diesem Zeitraum."));
    let note = d.seit ? `Nova schreibt seit ${new Date(d.seit).toLocaleDateString("de-DE")} mit.` : "Nova schreibt ab jetzt jede Minute mit – die ersten Werte erscheinen nach ein paar Minuten.";
    note += " Shellys mit eingebautem Zähler werden auch nachgetragen, wenn der PC aus war.";
    if (d.kosten == null) note += " Kosten siehst du, wenn du unter Übersicht › Tarifkosten deinen Strompreis einträgst.";
    $("histNote").textContent = note;
  }

  function ladeHist() { send({ type: "energie", zeitraum: histZeit, offset: histOffset }); }

  // Energiebericht (PDF): Monat wählen, Automatik, fertige Berichte (bericht.py)
  const berichtLaden = (monat, neu) => send({ type: "datei_speichern", export: "energiebericht", monat, neu: !!neu });
  function berichtAuf(auf) {
    $("berSec").hidden = !auf; $("berBtn").setAttribute("aria-expanded", String(auf));
    if (auf) send({ type: "berichte" });
  }
  function renderBerichte(m) {
    const s = $("berMonat"), alt = s.value;
    s.innerHTML = "";
    m.monate.forEach((x) => { const o = el("option", "", x.name + (x.laufend ? " (bis heute)" : "")); o.value = x.monat; s.appendChild(o); });
    if (m.monate.some((x) => x.monat === alt)) s.value = alt;
    $("berWahl").hidden = !m.monate.length; $("berLeer").hidden = !!m.monate.length;
    $("berAuto").replaceChildren(eSchalter("energie.bericht_auto", m.auto, "Energiebericht jeden Monat automatisch anfertigen"));
    const fertig = m.monate.filter((x) => x.fertig), ul = $("berListe");
    $("berFertig").hidden = !fertig.length; ul.innerHTML = "";
    fertig.forEach((x) => {
      const li = el("li"), t = el("span", "", x.name);
      t.appendChild(el("small", "", `${kwh(x.kwh)} kWh · erstellt am ${new Date(x.erstellt).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" })}`));
      li.appendChild(t);
      [["Öffnen", "", () => send({ type: "bericht_oeffnen", monat: x.monat })], ["Herunterladen", "", () => berichtLaden(x.monat)],
        ["Neu erstellen", "Mit den aktuellen Messwerten und deinem jetzigen Tarif neu anfertigen", () => berichtLaden(x.monat, true)]].forEach(([text, tipp, fn]) => {
        const b = el("button", "tool e-klein", text); b.type = "button"; b.setAttribute("aria-label", `${text}: Energiebericht ${x.name}`); if (tipp) b.title = tipp;
        b.addEventListener("click", fn); li.appendChild(b);
      });
      ul.appendChild(li);
    });
  }
  const ARTEN = [["licht", "Licht"], ["steckdose", "Steckdose"], ["schalter", "Schalter"], ["messgeraet", "Messgerät"], ["pv", "Solar (PV)"]];

  function editForm(e) {
    const f = el("form", "dedit");
    const mk = (lbl, input) => { const l = el("label"); l.append(el("span", "", lbl), input); return l; };
    const n = el("input"); n.value = e.name; n.required = true; n.maxLength = 60;
    const r = el("input"); r.value = e.raum === "Ohne Raum" ? "" : e.raum; r.setAttribute("list", "raumListe"); r.maxLength = 40; r.placeholder = "z. B. Wohnzimmer";
    const a = el("select");
    ARTEN.forEach(([v, t]) => { const o = el("option", "", t); o.value = v; if ((e.art === v) || (v === "messgeraet" && e.messgeraet && e.art !== "pv")) o.selected = true; a.appendChild(o); });
    const ok = el("button", "send2", "Speichern"); ok.type = "submit";
    const ab = el("button", "tool", "Abbrechen"); ab.type = "button";
    const row = el("div", "drow"); row.append(ab, ok);
    f.append(mk("Name", n), mk("Raum", r), mk("Art", a), row);
    f.addEventListener("submit", (ev) => {
      ev.preventDefault();
      send({ type: "home_edit", id: e.id, name: n.value, raum: r.value, art: a.value });
      editId = null;
    });
    ab.addEventListener("click", () => { editId = null; renderHome(); });
    setTimeout(() => n.focus(), 0);
    return f;
  }
  const FARBEN = ["#8B5CF6", "#E07B39", "#2F9E8F", "#3B82C4", "#D4537E", "#B59A2B", "#6B8E3A", "#8A8578"];
  const NS = "http://www.w3.org/2000/svg";
  const sv = (tag, attrs, text) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; };
  const watt = (w) => w >= 1000 ? (w / 1000).toLocaleString("de-DE", { maximumFractionDigits: 2 }) + " kW" : w.toLocaleString("de-DE", { maximumFractionDigits: 1 }) + " W";
  const kurz = (t, n) => (t.length > n ? t.slice(0, n - 1) + "…" : t);

  const istPV = (e) => e.art === "pv" || e.art === "erzeugung" || /^(pv|solar|bkw|balkonkraftwerk)\b/i.test(e.name || "")
    || (e.leistung != null && e.leistung < -0.5);

  // Jedes Gerät/jeder Raum behält seine Farbe – auch wenn sich die Reihenfolge ändert
  const flowFarben = (() => { try { return new Map(JSON.parse(localStorage.getItem("jarvis.flowFarben") || "[]")); } catch (e) { return new Map(); } })();
  function farbeFuer(name) {
    if (!flowFarben.has(name)) {
      const benutzt = new Set(flowFarben.values());
      const frei = FARBEN.find((f) => !benutzt.has(f)) || FARBEN[flowFarben.size % FARBEN.length];
      flowFarben.set(name, frei);
      try { localStorage.setItem("jarvis.flowFarben", JSON.stringify([...flowFarben])); } catch (e) {}
    }
    return flowFarben.get(name);
  }

  let anker = null;   // Solarbank-Zustand (anker.py)
  function flowDaten() {
    const g = ((home && home.geraete) || []).filter((e) => e.erreichbar && e.leistung != null);
    const pv = g.filter(istPV).reduce((s, e) => s + Math.abs(e.leistung), 0);
    const map = new Map();
    g.filter((e) => !istPV(e) && e.leistung >= 0.5).forEach((e) => {
      const k = flowGroup === "raum" ? e.raum : e.name; map.set(k, (map.get(k) || 0) + e.leistung);
    });
    let items = [...map.entries()].map(([name, w]) => ({ name, w })).sort((a, b) => b.w - a.w);
    if (items.length > 6) {
      const rest = items.slice(5).reduce((s, x) => s + x.w, 0);
      items = items.slice(0, 5).concat([{ name: "Sonstige", w: rest }]);
    }
    items.forEach((x) => { x.farbe = x.name === "Sonstige" ? "#8A8F98" : farbeFuer(x.name); });
    const verbrauch = items.reduce((s, x) => s + x.w, 0);
    // Solarbank: Ihr Ausgang steckt schon in der gemessenen Solarleistung (Shelly am Balkonkraftwerk).
    // Entlädt der Akku, wird dieser Teil als „Akku“ statt „Solar“ gezeigt. Ohne PV-Messgerät zählt ihr Ausgang.
    let solar = pv, akku = 0;
    const sb = anker && anker.verbunden && anker.daten;
    if (sb) {
      if (pv < 0.5 && sb.ausgang_w > 0) solar = sb.ausgang_w;
      if (sb.akku_w < 0) { akku = Math.min(-sb.akku_w, solar); solar -= akku; }
    }
    const erzeugt = solar + akku;
    const netz = Math.max(0, verbrauch - erzeugt), ein = Math.max(0, erzeugt - verbrauch);
    if (ein >= 0.5) items.push({ name: "Einspeisung", w: ein, farbe: "#C9A227", ein: true });
    const quellen = [
      ...(solar >= 0.5 ? [{ name: "Solar", w: solar, farbe: "#E0A800", sonne: true }] : []),
      ...(akku >= 0.5 ? [{ name: "Akku", w: akku, farbe: "#3FA46A" }] : []),
      ...(erzeugt >= 0.5 && netz >= 0.5 ? [{ name: "Netz", w: netz, farbe: "#6F7D8C" }] : []),
    ];
    return { items, quellen, verbrauch, pv: erzeugt, netz, ein };
  }

  function knoten(g, x, y, w, h, it, small) {
    g.appendChild(sv("rect", { x, y, width: w, height: h, rx: 14, style: "fill: var(--card)" }));   // deckend, damit springende Kästen sich sauber überdecken
    g.appendChild(sv("rect", { x, y, width: w, height: h, rx: 14, fill: it.farbe, "fill-opacity": 0.2, stroke: it.farbe, "stroke-width": 1.5 }));
    const eng = w < 115, tx2 = eng ? x + 10 : x + 14;
    g.appendChild(sv("text", { x: tx2, y: y + (small ? 21 : 23), class: "fl-t", "font-size": eng ? 12 : small ? 13 : 14 }, kurz(it.name, eng ? 11 : small ? 13 : 19)));
    g.appendChild(sv("text", { x: tx2, y: y + (small ? 41 : 45), class: "fl-t", "font-size": eng ? 14 : small ? 16 : 19, "font-weight": 600 }, watt(it.w)));
    if (it.sonne && !small) {
      const cx = x + w - 22, cy = y + h / 2;
      g.appendChild(sv("circle", { cx, cy, r: 6, fill: it.farbe }));
      for (let k = 0; k < 8; k++) {
        const a = k * Math.PI / 4;
        g.appendChild(sv("line", { x1: cx + Math.cos(a) * 9, y1: cy + Math.sin(a) * 9, x2: cx + Math.cos(a) * 12.5, y2: cy + Math.sin(a) * 12.5, stroke: it.farbe, "stroke-width": 1.8, "stroke-linecap": "round" }));
      }
    }
  }

  // Geometrie berechnen: Kästen nach Leistung sortiert (stärkster oben). Am Zuhause-Kasten werden die Bänder
  // umgekehrt gestapelt – dadurch kreuzen sie sich wie in der Energie-App. Der stärkste Fluss liegt obenauf.
  const HUB_FARBE = "#2E6F73";
  // Reihenfolge mit Bremse: Nachbarn tauschen erst, wenn der untere deutlich stärker ist (≥ 10 W bzw. 4 %).
  // So flackert nichts hin und her, wenn zwei Geräte fast gleich viel ziehen.
  const flowOrdnung = { q: [], i: [] };
  function ordnen(liste, seite) {
    const alt = flowOrdnung[seite];
    const r = liste.filter((x) => alt.includes(x.name)).sort((a, b) => alt.indexOf(a.name) - alt.indexOf(b.name));
    liste.filter((x) => !alt.includes(x.name)).sort((a, b) => b.w - a.w).forEach((n) => {
      const i = r.findIndex((x) => x.w < n.w); r.splice(i < 0 ? r.length : i, 0, n);
    });
    for (let runde = 0, getauscht = true; getauscht && runde < 30; runde++) {
      getauscht = false;
      for (let i = 0; i < r.length - 1; i++) {
        if (r[i + 1].w > r[i].w + Math.max(10, r[i].w * 0.04)) { [r[i], r[i + 1]] = [r[i + 1], r[i]]; getauscht = true; }
      }
    }
    flowOrdnung[seite] = r.map((x) => x.name);
    return r;
  }
  function flowLayout(box, d) {
    const { items, quellen, verbrauch } = d;
    const W = Math.max(300, box.clientWidth);
    const small = W < 560;
    const pad = 6, nodeH = small ? 52 : 58, gap = 12;
    const rows = Math.max(items.length, quellen.length);
    const H = Math.max(150, rows * (nodeH + gap) - gap + pad * 2);
    const mitQ = quellen.length > 0;
    const eng = small && mitQ;
    const hw = eng ? 86 : small ? 104 : 160, rw = eng ? 112 : small ? 122 : 190, qw = eng ? 92 : 150;
    const qx = pad, rx = W - pad - rw;
    // Zuhause-Feld nie über die Quellen-Kästen schieben (bei mittleren Breiten, z.B. schmale Kachel im Raster)
    const hx = !mitQ ? pad : eng ? qx + qw + Math.max(10, (rx - qx - qw - hw) / 2)
      : Math.max(qx + qw + 28, Math.min(Math.round(W * 0.34) - hw / 2, rx - hw - 28));
    const lh = Math.min(H - pad * 2, Math.max(110, rows * 34));
    const ly = (H - lh) / 2;
    const nodes = [], bands = [];

    const seite = (liste, links) => {
      const sortiert = ordnen(liste, links ? "q" : "i");                  // Kästen: stärkster oben (mit Bremse)
      const summe = sortiert.reduce((s, x) => s + x.w, 0) || 1;
      const top = (H - (sortiert.length * (nodeH + gap) - gap)) / 2;
      const pos = new Map(sortiert.map((it, i) => [it.name, top + i * (nodeH + gap)]));
      // Am Zuhause-Kasten umgekehrt stapeln (schwächster oben) -> Bänder kreuzen sich
      let cum = 0;
      const amHub = new Map();
      [...sortiert].reverse().forEach((it) => {
        const share = it.w / summe;
        amHub.set(it.name, [ly + cum * lh, ly + cum * lh + Math.max(2, share * lh)]);
        cum += share;
      });
      sortiert.forEach((it) => {
        const ny = pos.get(it.name), nc = ny + nodeH / 2;
        const th = Math.min(nodeH - 10, Math.max(4, (it.w / summe) * lh));
        const [h0, h1] = amHub.get(it.name);
        const key = (links ? "q:" : "i:") + it.name;
        nodes.push({ key, x: links ? qx : rx, y: ny, w: links ? qw : rw, h: nodeH, it: { ...it } });
        bands.push(links
          ? { key, xa: qx + qw, a0: nc - th / 2, a1: nc + th / 2, xb: hx, b0: h0, b1: h1, farbe: it.farbe, von: it.farbe, nach: HUB_FARBE, wert: it.w }
          : { key, xa: hx + hw, a0: h0, a1: h1, xb: rx, b0: nc - th / 2, b1: nc + th / 2, farbe: it.farbe, von: HUB_FARBE, nach: it.farbe, wert: it.w });
      });
    };
    if (mitQ) seite(quellen, true);
    seite(items, false);
    bands.sort((a, b) => a.wert - b.wert);   // schwächster zuerst gezeichnet, stärkster liegt oben
    return { W, H, small, eng, mitQ, hub: { x: hx, y: ly, w: hw, h: lh, verbrauch, pv: d.pv || 0, akku: d.quellen.some((q) => q.name === "Akku") }, nodes, bands,
             label: `Leistungsfluss: Verbrauch ${watt(verbrauch)}` + (d.pv ? `, Solar ${watt(d.pv)}` : "") };
  }

  let flowId = 0;
  const DASH_MS = 1100;
  const HUB_RUND = 16;   // Eckenradius des Zuhause-Felds
  const HUB_RAHMEN = "#6FC2BF";
  function mischFarbe(a, b, t) {
    const p = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
    const [x, y] = [p(a), p(b)];
    return "#" + x.map((v, i) => Math.round(v + (y[i] - v) * t).toString(16).padStart(2, "0")).join("");
  }   // muss zur Dauer von @keyframes flowdash in style.css passen
  function flowRender(box, L) {
    const { W, H, small, eng, mitQ, hub } = L;
    const svg = sv("svg", { class: "flow", viewBox: `0 0 ${W} ${H}`, height: H, role: "img", "aria-label": L.label });
    const defs = sv("defs", {});
    const pre = "fl" + (++flowId % 1000) + "-";
    // Zuhause-Feld: einfarbig – genau die Farbe, in der die Bänder ankommen, damit es nahtlos in sie übergeht
    svg.appendChild(defs);
    const gb = sv("g", {}), gn = sv("g", {});

    // Strichlinien laufen nach einer gemeinsamen Uhr: ein neu gezeichneter Strich macht genau dort weiter,
    // wo der alte war – sonst würde die Animation bei jedem Neuzeichnen von vorn beginnen (Stocken).
    const phase = `animation-delay:-${Math.round(performance.now() % DASH_MS)}ms`;
    L.bands.forEach((b, i) => {
      const id = pre + "b" + i;
      // Zum Zuhause-Feld hin wird das Band deckend und nimmt dessen Farbe an; es läuft ein Stück unter das Feld,
      // so füllt es auch die runden Ecken – das Feld wächst sichtbar aus den Flusslinien heraus statt eckig abzubrechen.
      // Bei sehr kurzen Bändern (schmales Fenster, Kästen direkt am Feld) bleibt das Feld rund wie bisher
      const zumHub = b.nach === HUB_FARBE, R = Math.abs(b.xb - b.xa) >= 36 ? HUB_RUND + 2 : 0;
      const xa = zumHub ? b.xa : b.xa - R, xb = zumHub ? b.xb + R : b.xb;
      const gr = sv("linearGradient", { id, gradientUnits: "userSpaceOnUse", x1: xa, y1: 0, x2: xb, y2: 0 });
      // Deckend genau ab der Kante des Felds (nicht erst darunter), sonst bleibt eine feine Linie sichtbar
      const kante = R ? Math.max(0.05, Math.min(0.95, zumHub ? (b.xb - xa) / (xb - xa) : (b.xa - xa) / (xb - xa))) : (zumHub ? 0.999 : 0.001);
      if (zumHub) gr.append(sv("stop", { offset: "0", "stop-color": b.von, "stop-opacity": 0.55 }),
        sv("stop", { offset: (kante * 0.62).toFixed(3), "stop-color": mischFarbe(b.von, HUB_FARBE, 0.35), "stop-opacity": 0.6 }),
        sv("stop", { offset: kante.toFixed(3), "stop-color": HUB_FARBE, "stop-opacity": 1 }),
        sv("stop", { offset: "1", "stop-color": HUB_FARBE, "stop-opacity": 1 }));
      else gr.append(sv("stop", { offset: "0", "stop-color": HUB_FARBE, "stop-opacity": 1 }),
        sv("stop", { offset: kante.toFixed(3), "stop-color": HUB_FARBE, "stop-opacity": 1 }),
        sv("stop", { offset: (kante + (1 - kante) * 0.38).toFixed(3), "stop-color": mischFarbe(HUB_FARBE, b.nach, 0.65), "stop-opacity": 0.6 }),
        sv("stop", { offset: "1", "stop-color": b.nach, "stop-opacity": 0.55 }));
      defs.appendChild(gr);
      const xm = (b.xa + b.xb) / 2;
      const g = sv("g", { opacity: b.op ?? 1 });
      const d = zumHub
        ? `M${b.xa},${b.a0} C${xm},${b.a0} ${xm},${b.b0} ${b.xb},${b.b0} H${xb} V${b.b1} H${b.xb} C${xm},${b.b1} ${xm},${b.a1} ${b.xa},${b.a1} Z`
        : `M${xa},${b.a0} H${b.xa} C${xm},${b.a0} ${xm},${b.b0} ${b.xb},${b.b0} L${b.xb},${b.b1} C${xm},${b.b1} ${xm},${b.a1} ${b.xa},${b.a1} H${xa} Z`;
      g.appendChild(sv("path", { d, fill: `url(#${id})` }));
      const ac = (b.a0 + b.a1) / 2, bc = (b.b0 + b.b1) / 2;
      g.appendChild(sv("path", { class: "fl-dash", d: `M${b.xa},${ac} C${xm},${ac} ${xm},${bc} ${b.xb},${bc}`, style: phase }));
      gb.appendChild(g);   // Band + Strichlinie zusammen, damit der stärkste Fluss komplett obenauf liegt
    });

    // schwächste zuerst, stärkste zuletzt -> der stärkste Kasten liegt beim Springen obenauf
    [...L.nodes].sort((a, b) => (a.op ?? 1) - (b.op ?? 1) || a.it.w - b.it.w)
      .forEach((n) => { const g = sv("g", { opacity: n.op ?? 1 }); knoten(g, n.x, n.y, n.w, n.h, n.it, small); gn.appendChild(g); });

    gn.appendChild(sv("rect", { x: hub.x, y: hub.y, width: hub.w, height: hub.h, rx: HUB_RUND, fill: HUB_FARBE }));
    // Rahmen wie bei den anderen Kästen (1,5 px in einer helleren Variante der Feldfarbe)
    gn.appendChild(sv("rect", { x: hub.x + 0.75, y: hub.y + 0.75, width: hub.w - 1.5, height: hub.h - 1.5, rx: HUB_RUND - 0.75,
      fill: "none", stroke: HUB_RAHMEN, "stroke-width": 1.5 }));
    gn.appendChild(sv("text", { x: hub.x + 14, y: hub.y + 26, fill: "#DDF0F0", "font-size": 13, "font-family": "var(--sans)" }, mitQ ? "Zuhause" : "Gesamt"));
    gn.appendChild(sv("text", { x: hub.x + 12, y: hub.y + 56, fill: "#FFFFFF", "font-size": eng ? 16 : small ? 19 : 24, "font-weight": 600, "font-family": "var(--sans)" }, watt(hub.verbrauch)));
    if (mitQ && hub.pv && hub.h >= 100) {
      const anteil = Math.min(100, Math.round(Math.min(hub.pv, hub.verbrauch) / (hub.verbrauch || 1) * 100));
      gn.appendChild(sv("text", { x: hub.x + 14, y: hub.y + 78, fill: "#F3D27A", "font-size": 12, "font-family": "var(--sans)" }, `${anteil} % ${hub.akku ? "eigen" : "Solar"}`));
    }
    if (hub.h >= 110 && !eng) {
      const ux = hub.x + hub.w - 38, uy = hub.y + hub.h - 38;
      gn.appendChild(sv("path", { d: `M${ux} ${uy + 12} L${ux + 12} ${uy + 2} L${ux + 24} ${uy + 12} V${uy + 26} H${ux} Z`, fill: "#FFFFFF", "fill-opacity": 0.9 }));
    }
    svg.append(gb, gn);
    box.innerHTML = ""; box.appendChild(svg);
  }

  // Übergang zwischen alter und neuer Geometrie – Kästen springen an ihren neuen Platz, Bänder ziehen mit
  function flowMix(a, b, e) {
    const l = (x, y) => x + (y - x) * e;
    const am = new Map(a.nodes.map((n) => [n.key, n])), bm = new Map(b.nodes.map((n) => [n.key, n]));
    const nodes = b.nodes.map((n) => {
      const o = am.get(n.key);
      // Zahlen sofort auf den neuen Wert, nur die Position gleitet
      return o ? { ...n, x: l(o.x, n.x), y: l(o.y, n.y), w: l(o.w, n.w), h: l(o.h, n.h), op: 1 } : { ...n, op: e };
    }).concat(a.nodes.filter((o) => !bm.has(o.key)).map((o) => ({ ...o, op: 1 - e })));
    const ab = new Map(a.bands.map((x) => [x.key, x])), bb = new Map(b.bands.map((x) => [x.key, x]));
    const bands = a.bands.filter((o) => !bb.has(o.key)).map((o) => ({ ...o, op: 1 - e })).concat(b.bands.map((x) => {
      const o = ab.get(x.key);
      return o ? { ...x, xa: l(o.xa, x.xa), a0: l(o.a0, x.a0), a1: l(o.a1, x.a1), xb: l(o.xb, x.xb), b0: l(o.b0, x.b0), b1: l(o.b1, x.b1), op: 1 } : { ...x, op: e };
    }));
    const h = b.hub, oh = a.hub;
    return { ...b, H: l(a.H, b.H), nodes, bands,
             hub: { ...h, x: l(oh.x, h.x), y: l(oh.y, h.y), w: l(oh.w, h.w), h: l(oh.h, h.h) } };
  }

  const flowSig = (L) => JSON.stringify([L.W, L.hub.verbrauch, L.hub.pv, L.nodes.map((n) => [n.key, n.y, n.it.w, n.it.farbe])]);
  function drawFlow(box, d) {
    const L = flowLayout(box, d);
    const sig = flowSig(L);
    if (sig === box._sig && box.querySelector("svg.flow")) return;   // nichts geändert -> Linien einfach weiterlaufen lassen
    box._sig = sig;
    cancelAnimationFrame(box._raf);
    const alt = box._gezeigt;
    const ruhig = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!alt || alt.W !== L.W || alt.mitQ !== L.mitQ || ruhig) { box._gezeigt = L; flowRender(box, L); return; }
    const t0 = performance.now(), dauer = 750;
    const schritt = (jetzt) => {
      const p = Math.min(1, (jetzt - t0) / dauer);
      const e = p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2;
      const m = p < 1 ? flowMix(alt, L, e) : L;
      box._gezeigt = m;
      flowRender(box, m);
      if (p < 1) box._raf = requestAnimationFrame(schritt);
    };
    box._raf = requestAnimationFrame(schritt);
  }

  function drawBars(box, d) {
    const wrap = el("div", "bars");
    const zeile = (name, w, farbe, max, text) => {
      const r = el("div", "brow");
      const bar = el("i"); const f = el("em"); f.style.width = (w / max * 100).toFixed(1) + "%"; f.style.background = farbe; bar.appendChild(f);
      r.append(el("span", "", name), bar, el("b", "", text));
      wrap.appendChild(r);
    };
    const max = Math.max(...d.items.map((x) => x.w), ...d.quellen.map((x) => x.w), 1);
    d.quellen.forEach((q) => zeile(q.name, q.w, q.farbe, max, watt(q.w)));
    if (d.quellen.length) wrap.appendChild(el("hr", "bsep"));
    const verb = d.verbrauch || 1;
    d.items.forEach((it) => zeile(it.name, it.w, it.farbe, max,
      it.ein ? watt(it.w) : `${watt(it.w)} · ${it.w / verb < 0.01 ? "<1" : Math.round(it.w / verb * 100)} %`));
    box.innerHTML = ""; box.appendChild(wrap);
  }

  function renderFlow() {
    const card = $("flowCard"), box = $("flowBody");
    const g = (home && home.geraete) || [];
    card.hidden = !home || home.aus || g.length === 0;
    if (card.hidden) return;
    const d = flowDaten();
    if (!d.items.length && !d.quellen.length) {
      cancelAnimationFrame(box._raf); box._gezeigt = null; box._sig = null;
      box.innerHTML = ""; box.appendChild(el("p", "fl-empty", "Gerade kein messbarer Verbrauch – Watt liefern nur Geräte mit Strommessung (z. B. Shelly Plus Plug, PM Mini)."));
      return;
    }
    if (flowMode === "balken") { cancelAnimationFrame(box._raf); box._gezeigt = null; box._sig = null; drawBars(box, d); } else drawFlow(box, d);
  }
  let flowW = 0;
  const flowObs = new ResizeObserver(() => {
    const w = $("flowCard").clientWidth;
    if (w === flowW) return;
    flowW = w;
    if (view === "home" && flowMode === "fluss") renderFlow();
  });

  // ------------------------------------------------------------ Smart Home
  function devStatus(e) {
    if (!e.erreichbar) return e.fehler || "Nicht erreichbar";
    const w = e.leistung != null ? ` · ${Math.round(e.leistung)} W` : "";
    if (istPV(e)) return e.leistung != null ? `Erzeugung · ${Math.round(Math.abs(e.leistung))} W` : "Solar";
    if (e.messgeraet) return "Messgerät" + w;
    if (e.an == null) return "Status unbekannt";
    return (e.an ? "An" : "Aus") + (e.an && e.dimmbar && e.helligkeit ? ` · ${e.helligkeit} %` : "") + w;
  }

  function devCard(e) {
    const pv = istPV(e);
    const art = pv ? "pv" : e.messgeraet ? "messgeraet" : e.art;
    const sonne = pv && e.erreichbar && Math.abs(e.leistung || 0) >= 1;
    const card = el("div", "dev" + ((e.an && e.erreichbar) || sonne ? " on" : "") + (art === "licht" || pv ? "" : " plug") + (e.erreichbar ? "" : " off-net"));
    const top = el("div", "dtop");
    const ic = el("span", "dic"); ic.innerHTML = svgIcon(ICONS[art] ? art : "steckdose", 22);
    top.appendChild(ic);
    if (!e.messgeraet && e.erreichbar) {
      const sw = el("button", "sw"); sw.type = "button"; sw.setAttribute("role", "switch");
      sw.setAttribute("aria-checked", String(!!e.an)); sw.setAttribute("aria-label", `${e.name} ${e.an ? "ausschalten" : "einschalten"}`);
      sw.addEventListener("click", () => {
        e.an = !e.an; renderHome();
        send({ type: "home_set", id: e.id, an: e.an });
      });
      top.appendChild(sw);
    }
    if (editId === e.id) { card.classList.remove("on"); card.append(editForm(e)); return card; }
    const nm = el("div", "dname"); nm.appendChild(el("b", "", e.name));
    const pen = el("button", "pen"); pen.type = "button"; pen.setAttribute("aria-label", `${e.name} bearbeiten`); pen.title = "Name, Raum und Art bearbeiten";
    pen.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20h4L19 9l-4-4L4 16z"/></svg>';
    pen.addEventListener("click", () => { editId = e.id; renderHome(); });
    nm.appendChild(pen);
    card.append(top, nm);
    if (e.messgeraet && e.leistung != null) card.appendChild(el("span", "meter", `${Math.round(pv ? Math.abs(e.leistung) : e.leistung)} W`));
    card.appendChild(el("small", "", devStatus(e)));
    if (e.dimmbar && e.erreichbar && !e.messgeraet) {
      const r = el("input", "dim"); r.type = "range"; r.min = 1; r.max = 100; r.value = e.helligkeit || 100;
      r.setAttribute("aria-label", `Helligkeit ${e.name}`);
      r.addEventListener("change", () => { e.helligkeit = +r.value; e.an = true; renderHome(); send({ type: "home_set", id: e.id, helligkeit: +r.value }); });
      card.appendChild(r);
    }
    return card;
  }

  function renderSum() {
    renderJetzt();
    const g = (home && home.geraete) || [];
    const schaltbar = g.filter((e) => !e.messgeraet && e.erreichbar);
    const an = schaltbar.filter((e) => e.an).length;
    const fd = flowDaten();
    const weg = g.filter((e) => !e.erreichbar).length;
    const sum = $("homeSum"); sum.innerHTML = "";
    if (g.length) {
      sum.append(el("b", "", `${an} von ${schaltbar.length}`), ` Geräten an`);
      if (fd.verbrauch) sum.append(" · ", el("b", "", watt(fd.verbrauch)), " Verbrauch");
      if (fd.pv >= 0.5) sum.append(" · ", el("b", "", watt(fd.pv)), " Solar");
      if (weg) sum.append(` · ${weg} nicht erreichbar`);
    } else sum.textContent = "";
  }

  // Live-Werte (alle 2 s, nur Messgeräte) in die Geräteliste übernehmen
  // Live-Daten bauen Listen neu auf. Damit die Seite dabei nicht kurz schrumpft und nach oben springt,
  // werden Höhe der neu gebauten Bereiche und Scrollposition festgehalten und danach wiederhergestellt.
  function scrollHalten(fn) {
    const seite = $("homeRooms") && $("homeRooms").closest(".page");
    if (!seite || seite.hidden || seite.offsetParent === null) { fn(); return; }
    const oben = seite.scrollTop;
    const bereiche = ["homeRooms", "klimaGrid", "tarifGrid", "kpis", "flow", "homeSum"].map((id) => $(id)).filter(Boolean);
    bereiche.forEach((b) => { b.style.minHeight = b.offsetHeight + "px"; });
    try { fn(); } finally {
      bereiche.forEach((b) => { b.style.minHeight = ""; });
      if (seite.scrollTop !== oben) seite.scrollTop = oben;
    }
  }

  // ------------------------------------------------------------ Kästen frei anordnen (Übersicht + Geräte)
  let layout = (() => { try { return JSON.parse(localStorage.getItem("jarvis.layout") || "{}"); } catch (e) { return {}; } })();
  let anordnen = false;
  const LAYOUT_HINWEIS = "Kachel an beliebiger Stelle ziehen zum Verschieben, an der Ecke unten rechts ziehen für die Größe. Mit Tab eine Kachel wählen: Pfeiltasten verschieben, Umschalt + Pfeiltasten ändern die Größe. Klick auf „Fertig“, wenn alles passt.";
  const LAYOUT_HINWEIS_GERAETE = " Räume und Klima richten ihre Höhe nach den Geräten, bis du die Höhe selbst ziehst – „Höhe automatisch“ stellt das wieder her.";
  function layoutHinweisSetzen() { $("layoutHinweis").textContent = LAYOUT_HINWEIS + (homeTab === "geraete" ? LAYOUT_HINWEIS_GERAETE : ""); }
  function layoutAnwenden(bereich) { (bereich === "geraete" ? rG : rU).zeichnen(); }
  function anordnenSetzen(an) {
    anordnen = an;
    document.body.classList.toggle("layout-modus", an);
    $("layoutBtn").setAttribute("aria-pressed", String(an));
    $("layoutBtn").classList.toggle("pri", an);
    $("layoutBtnTxt").textContent = an ? "Fertig" : "Anordnen";
    $("layoutReset").hidden = !an; $("layoutHinweis").hidden = !an;
    if (!an && home && homeTab === "geraete") renderHome();   // Live-Werte nachholen, die beim Anordnen pausiert waren
    layoutHinweisSetzen();
    rU.zeichnen(); rG.zeichnen();
  }
  $("layoutBtn").addEventListener("click", () => anordnenSetzen(!anordnen));
  $("layoutReset").addEventListener("click", () => (homeTab === "geraete" ? rG : rU).reset());
  // ------------------------------------------------------------ Freies Raster (Übersicht + Geräte)
  // Verschieben und Größe ändern nur im Modus „Anordnen“: Kachel an beliebiger Stelle ziehen, Größe an der Ecke unten rechts.
  // Die gezogene Kachel steht fest, die anderen weichen nach unten aus und rücken nach oben nach.
  // Feines Raster: 24 Spalten, Zeilen à 30 px (+10 px Abstand). Unter 720 px Breite stehen die Kacheln untereinander.
  const R_SP = 24, R_ZEILE = 30, R_ABST = 10, R_MIN_BREITE = 720;
  const R_IC_GRIFF = '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><circle cx="8" cy="6" r="1.8"/><circle cx="16" cy="6" r="1.8"/><circle cx="8" cy="12" r="1.8"/><circle cx="16" cy="12" r="1.8"/><circle cx="8" cy="18" r="1.8"/><circle cx="16" cy="18" r="1.8"/></svg>';
  const rTrifft = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
  const rNeu = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };

  // cfg: grid, schluessel (Name in ui_layout.json), tab, std() → Standard-Kacheln, migration() → ältere Anordnung,
  //      autoH (Höhe folgt dem Inhalt, bis man sie selbst zieht), maxH, nachZeichnen(), nachZiehen(k)
  function rasterBauen(cfg) {
    const grid = cfg.grid, maxH = cfg.maxH || 40;
    const zellen = grid.querySelector(":scope > .raster-zellen") || grid.appendChild(rNeu("div", "raster-zellen"));
    const platz = grid.querySelector(":scope > .raster-platz") || grid.appendChild(rNeu("div", "raster-platz"));
    zellen.setAttribute("aria-hidden", "true"); platz.setAttribute("aria-hidden", "true");
    const ausLeiste = rNeu("div", "raster-aus"); ausLeiste.hidden = true; grid.before(ausLeiste);
    let liste = [], zieht = null, breiteAlt = 0;

    const elVon = (id) => [...grid.querySelectorAll(":scope > [data-modul]")].find((m) => m.dataset.modul === id) || null;
    const sichtbar = () => liste.filter((k) => !k.aus && elVon(k.id) && !elVon(k.id).hidden);
    const aktiv = () => grid.clientWidth >= R_MIN_BREITE;
    const spalte = () => (grid.clientWidth - R_ABST * (R_SP - 1)) / R_SP;
    const px = (k) => { const s = spalte(); return { left: k.x * (s + R_ABST), top: k.y * (R_ZEILE + R_ABST), width: k.w * s + (k.w - 1) * R_ABST, height: k.h * R_ZEILE + (k.h - 1) * R_ABST }; };
    const pxStil = (k) => Object.fromEntries(Object.entries(px(k)).map(([a, v]) => [a, v + "px"]));

    function gespeichert(id) {
      const g = Array.isArray(layout[cfg.schluessel]) ? layout[cfg.schluessel] : (cfg.migration && cfg.migration()) || [];
      return g.find((x) => x && x.id === id && Number.isFinite(x.x)) || null;
    }
    // Liste mit den Kacheln abgleichen, die es gerade gibt (Räume kommen und gehen mit den Geräten)
    function abgleich() {
      let neu = false;
      cfg.std().forEach((s, i) => {
        if (liste.some((k) => k.id === s.id)) return;
        const g = gespeichert(s.id);
        const k = g ? { ...s, x: g.x, y: g.y, w: Math.max(s.minW, Math.min(R_SP, g.w)), h: Math.max(s.minH, Math.min(maxH, g.h)), aus: !!g.aus }
                    : { ...s, y: Number.isFinite(s.y) ? s.y : 1000 + i, aus: false };
        k.auto = !!cfg.autoH && (g ? g.auto !== false : true);
        liste.push(k); neu = true;
      });
      if (neu) ordnen();
    }
    function ordnen(fest, ausgang) {
      const quelle = ausgang || liste.map((k) => ({ ...k }));
      const q = (k) => quelle.find((x) => x.id === k.id) || k;
      const andere = sichtbar().filter((k) => k !== fest).sort((a, b) => q(a).y - q(b).y || q(a).x - q(b).x);
      const platziert = fest ? [fest] : [];
      andere.forEach((k) => {
        k.w = Math.min(k.w, R_SP); k.x = Math.max(0, Math.min(q(k).x, R_SP - k.w)); k.y = q(k).y;
        while (platziert.some((p) => rTrifft(k, p))) k.y++;
        while (k.y > 0 && !platziert.some((p) => rTrifft({ ...k, y: k.y - 1 }, p))) k.y--;
        platziert.push(k);
      });
      if (fest) while (fest.y > 0 && !platziert.some((p) => p !== fest && rTrifft({ ...fest, y: fest.y - 1 }, p))) fest.y--;
    }
    function speichern() {
      layout[cfg.schluessel] = liste.slice(0, 60).map(({ id, x, y, w, h, aus, auto }) => ({ id, x, y, w, h, aus: !!aus, ...(cfg.autoH ? { auto: !!auto } : {}) }));
      if (cfg.nachSpeichern) cfg.nachSpeichern();
      try { localStorage.setItem("jarvis.layout", JSON.stringify(layout)); } catch (e) { /* egal */ }
      send({ type: "layout_set", layout });
    }
    function laden() { liste = []; abgleich(); }
    function reset() { delete layout[cfg.schluessel]; if (cfg.beimReset) cfg.beimReset(); laden(); zeichnen(); speichern(); }

    // Höhe aus dem Inhalt (.rk-inhalt) – die Breite muss dafür schon stimmen
    function autoHoehen() {
      let anders = false;
      sichtbar().forEach((k) => {
        if (!k.auto) return;
        const m = elVon(k.id), inh = m && m.querySelector(":scope > .rk-inhalt"); if (!inh) return;
        const cs = getComputedStyle(m);
        const rand = ["paddingTop", "paddingBottom", "borderTopWidth", "borderBottomWidth"].reduce((s, a) => s + (parseFloat(cs[a]) || 0), 0);
        const h = Math.max(k.minH, Math.min(maxH, Math.ceil((inh.offsetHeight + rand + R_ABST) / (R_ZEILE + R_ABST))));
        if (h !== k.h) { k.h = h; anders = true; }
      });
      if (anders) ordnen(zieht && zieht.kk, zieht && zieht.ausgang);
    }

    function zellenZeichnen() {
      const s = spalte();
      const zeilen = Math.max(4, ...sichtbar().map((k) => k.y + k.h)) + 2;
      let html = "";
      for (let r = 0; r < zeilen; r++) for (let c = 0; c < R_SP; c++)
        html += `<i style="left:${c * (s + R_ABST)}px;top:${r * (R_ZEILE + R_ABST)}px;width:${s}px;height:${R_ZEILE}px"></i>`;
      zellen.innerHTML = html;
    }

    function bedienung(m) {
      if (m.querySelector(":scope > .rk-griff")) return;
      const titel = m.dataset.titel || "Kachel";
      const griff = rNeu("span", "rk-griff"); griff.innerHTML = R_IC_GRIFF; griff.title = "Ziehen zum Verschieben"; griff.setAttribute("aria-hidden", "true");
      const gr = rNeu("button", "rk-groesse"); gr.type = "button"; gr.setAttribute("aria-label", `${titel}: Größe ändern`);
      gr.innerHTML = '<svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M10 4v6H4M10 10 5 5"/></svg>';
      const weg = rNeu("button", "tool rk-weg", "Ausblenden"); weg.type = "button"; weg.setAttribute("aria-label", `${titel} ausblenden`);
      weg.addEventListener("click", (e) => { e.stopPropagation(); const kk = liste.find((x) => x.id === m.dataset.modul); kk.aus = true; ordnen(); zeichnen(); speichern(); });
      const masse = rNeu("span", "rk-masse");
      m.append(griff, gr, weg, masse);
      if (cfg.autoH) {
        const auto = rNeu("button", "tool rk-auto", "Höhe automatisch"); auto.type = "button";
        auto.title = "Höhe wieder nach dem Inhalt richten"; auto.setAttribute("aria-label", `${titel}: Höhe automatisch`);
        auto.addEventListener("click", (e) => { e.stopPropagation(); const kk = liste.find((x) => x.id === m.dataset.modul); kk.auto = true; zeichnen(); speichern(); });
        m.append(auto);
      }
      const start = (e, art) => {
        if (!anordnen || !aktiv() || e.button > 0) return;
        const kk = liste.find((x) => x.id === m.dataset.modul); if (!kk) return;
        if (art === "schieben" && e.target.closest(".rk-groesse, .rk-weg, .rk-auto")) return;
        e.preventDefault();
        const ausgang = liste.map((x) => ({ ...x }));
        const r0 = px(kk), x0 = e.clientX, y0 = e.clientY, s = spalte(), h0 = kk.h, auto0 = kk.auto;
        zieht = { kk, ausgang };
        document.body.classList.add("raster-zieht"); m.classList.add("rk-zieht"); zellenZeichnen();
        try { m.setPointerCapture(e.pointerId); } catch (x) { /* egal */ }
        platz.style.display = "block";
        const platzZeigen = () => Object.assign(platz.style, pxStil(kk));
        platzZeigen();
        const bewegen = (ev) => {
          const dx = ev.clientX - x0, dy = ev.clientY - y0;
          if (art === "schieben") {
            m.style.left = r0.left + dx + "px"; m.style.top = r0.top + dy + "px";
            const nx = Math.max(0, Math.min(R_SP - kk.w, Math.round((r0.left + dx) / (s + R_ABST))));
            const ny = Math.max(0, Math.round((r0.top + dy) / (R_ZEILE + R_ABST)));
            if (nx === kk.x && ny === kk.y) return;
            kk.x = nx; kk.y = ny;
          } else {
            // Wer die Höhe merklich zieht, legt sie fest; nur in die Breite gezogen bleibt „automatisch“
            if (auto0 && Math.abs(dy) > R_ZEILE / 2) kk.auto = false;
            m.style.width = Math.max(80, r0.width + dx) + "px";
            if (!kk.auto) m.style.height = Math.max(80, r0.height + dy) + "px";
            const nw = Math.max(kk.minW, Math.min(R_SP - kk.x, Math.round((r0.width + dx + R_ABST) / (s + R_ABST))));
            const nh = kk.auto ? kk.h : Math.max(kk.minH, Math.min(maxH, Math.round((r0.height + dy + R_ABST) / (R_ZEILE + R_ABST))));
            if (nw === kk.w && nh === kk.h && kk.auto === auto0) return;
            kk.w = nw; kk.h = nh;
          }
          ordnen(kk, ausgang); zeichnen(); platzZeigen();
        };
        const ende = () => {
          m.removeEventListener("pointermove", bewegen); m.removeEventListener("pointerup", ende); m.removeEventListener("pointercancel", ende);
          zieht = null;
          m.classList.remove("rk-zieht"); platz.style.display = "none"; document.body.classList.remove("raster-zieht");
          if (kk.auto && h0 !== kk.h) kk.h = h0;
          ordnen(kk); zeichnen(); speichern();
          if (cfg.nachZiehen) cfg.nachZiehen(kk);
        };
        m.addEventListener("pointermove", bewegen); m.addEventListener("pointerup", ende); m.addEventListener("pointercancel", ende);
      };
      m.addEventListener("pointerdown", (e) => start(e, "schieben"));
      gr.addEventListener("pointerdown", (e) => { e.stopPropagation(); start(e, "groesse"); });
      m.addEventListener("keydown", (e) => {
        if (!anordnen || e.target !== m || !aktiv()) return;
        const sch = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key]; if (!sch) return;
        e.preventDefault();
        const kk = liste.find((x) => x.id === m.dataset.modul), ausgang = liste.map((x) => ({ ...x }));
        if (e.shiftKey) {
          kk.w = Math.max(kk.minW, Math.min(R_SP - kk.x, kk.w + sch[0]));
          if (sch[1]) { kk.auto = false; kk.h = Math.max(kk.minH, Math.min(maxH, kk.h + sch[1])); }
        } else { kk.x = Math.max(0, Math.min(R_SP - kk.w, kk.x + sch[0])); kk.y = Math.max(0, kk.y + sch[1]); }
        ordnen(kk, ausgang); zeichnen(); speichern();
        hinweis(`${titel}: Spalte ${kk.x + 1}, Zeile ${kk.y + 1}, Größe ${kk.w} × ${kk.auto ? "automatisch" : kk.h}`);
        if (cfg.nachZiehen) cfg.nachZiehen(kk);
      });
    }

    function zeichnen() {
      abgleich();
      if (!liste.length) return;
      const an = aktiv(), zeigtZellen = anordnen || document.body.classList.contains("raster-zieht");
      grid.classList.toggle("raster", an);
      liste.forEach((k) => {
        const m = elVon(k.id); if (!m) return;
        bedienung(m);
        m.classList.toggle("modul-aus", !!k.aus);
        m.classList.add("rk");
        m.classList.toggle("rk-autoh", !!k.auto);
        m.tabIndex = anordnen && an ? 0 : -1;
        if (!an) { m.style.cssText = m.style.cssText.replace(/(left|top|width|height|order):[^;]+;?/g, ""); m.style.order = String(k.y * R_SP + k.x); m.classList.remove("rk-klein", "rk-flach"); return; }
        m.style.order = "";
        // erst Breite und Spalte, damit die Höhe nach dem Inhalt richtig gemessen wird
        if (!m.classList.contains("rk-zieht")) { const p = px(k); m.style.left = p.left + "px"; m.style.width = p.width + "px"; }
      });
      if (an && cfg.autoH) autoHoehen();
      if (an) liste.forEach((k) => {
        const m = elVon(k.id); if (!m) return;
        if (!m.classList.contains("rk-zieht")) Object.assign(m.style, pxStil(k));
        else if (k.auto) m.style.height = px(k).height + "px";
        m.querySelector(":scope > .rk-masse").textContent = `${k.w} × ${k.auto ? "auto" : k.h}`;
        // „klein“/„flach“ nach echter Größe in Pixeln – eine Rasterspalte ist je nach Bildschirm 40 oder 100 px breit
        const p = px(k);
        m.classList.toggle("rk-klein", p.width < 300 || p.height < 200); m.classList.toggle("rk-flach", p.height < 290);
      });
      if (an) {
        const zeilen = Math.max(1, ...sichtbar().map((k) => k.y + k.h)) + (zeigtZellen ? 2 : 0);
        grid.style.height = zeilen * (R_ZEILE + R_ABST) - R_ABST + "px";
        if (zeigtZellen) zellenZeichnen();
      } else grid.style.height = "";
      // ausgeblendete Kacheln im Anordnen-Modus wieder holbar
      const weg = liste.filter((k) => k.aus && elVon(k.id));
      ausLeiste.innerHTML = ""; ausLeiste.hidden = !(anordnen && homeTab === cfg.tab && weg.length);
      if (!ausLeiste.hidden) {
        ausLeiste.append("Ausgeblendet:");
        weg.forEach((k) => {
          const b = rNeu("button", "tool", `+ ${elVon(k.id).dataset.titel || k.id}`); b.type = "button";
          b.addEventListener("click", () => { k.aus = false; k.y = 999; ordnen(); zeichnen(); speichern(); });
          ausLeiste.appendChild(b);
        });
      }
      const b = grid.clientWidth;
      if (cfg.breiteGeaendert && Math.abs(b - breiteAlt) > 4) { breiteAlt = b; cfg.breiteGeaendert(); }
      if (cfg.nachZeichnen) cfg.nachZeichnen();
    }

    new ResizeObserver(() => zeichnen()).observe(grid);
    // Kacheln, die sich ein- oder ausblenden oder deren Inhalt wächst, sofort neu einordnen
    let geplant = false;
    const bald = () => { if (geplant) return; geplant = true; requestAnimationFrame(() => { geplant = false; if (!zieht) { ordnen(); zeichnen(); } }); };
    const beobachtet = new WeakSet();
    const inhaltRO = new ResizeObserver(bald);
    const beobachten = () => grid.querySelectorAll(":scope > [data-modul]").forEach((m) => {
      if (beobachtet.has(m)) return; beobachtet.add(m);
      new MutationObserver(bald).observe(m, { attributes: true, attributeFilter: ["hidden"] });
      const inh = m.querySelector(":scope > .rk-inhalt"); if (inh && cfg.autoH) inhaltRO.observe(inh);
    });
    beobachten();
    new MutationObserver(() => { beobachten(); bald(); }).observe(grid, { childList: true });
    return { laden, zeichnen, ordnen, speichern, reset, ausLeiste, px: (id) => { const k = liste.find((x) => x.id === id); return k ? px(k) : null; } };
  }

  // Übersicht
  const R_STD = [
    { id: "wetter", x: 0, y: 0, w: 10, h: 8, minW: 4, minH: 4 },
    { id: "jetzt", x: 10, y: 0, w: 14, h: 4, minW: 6, minH: 3 },
    { id: "fluss", x: 10, y: 4, w: 14, h: 10, minW: 8, minH: 6 },
    { id: "solarbank", x: 0, y: 8, w: 10, h: 8, minW: 6, minH: 4 },
    { id: "klimakurz", x: 0, y: 16, w: 10, h: 6, minW: 5, minH: 3 },
    { id: "tarif", x: 10, y: 14, w: 14, h: 8, minW: 6, minH: 4 },
    { id: "hinweise", x: 10, y: 22, w: 14, h: 6, minW: 6, minH: 3 },
  ];
  const rGrid = $("homeUebersicht");
  rGrid.before($("homeEmpty"));
  const rU = rasterBauen({
    grid: rGrid, schluessel: "raster2", tab: "uebersicht", std: () => R_STD,
    // „raster2“ = feines Raster. Eine Anordnung aus dem groben 12er-Raster wird einmalig umgerechnet (×2).
    migration: () => Array.isArray(layout.raster) ? layout.raster.map((k) => ({ ...k, x: k.x * 2, y: k.y * 2, w: k.w * 2, h: k.h * 2 })) : null,
    nachSpeichern: () => { delete layout.raster; },
    beimReset: () => { delete layout.raster; },
    nachZiehen: (k) => { if (k.id === "fluss") renderFlow(); },
    breiteGeaendert: () => { if (typeof renderFlow === "function" && home) requestAnimationFrame(() => renderFlow()); },
    nachZeichnen: () => wetterGroesse(),
  });
  function rasterZeichnen() { rU.zeichnen(); }

  // Geräte: Klima und je Raum eine Kachel. Höhe richtet sich nach den Geräten, bis man sie selbst zieht.
  const gGrid = $("homeRooms");
  (() => {   // Klima-Inhalt einpacken, damit die Höhe messbar ist
    const k = $("klimaSec"), inh = rNeu("div", "rk-inhalt");
    while (k.firstChild) inh.appendChild(k.firstChild);
    k.appendChild(inh);
  })();
  const rG = rasterBauen({
    grid: gGrid, schluessel: "raster_geraete", tab: "geraete", autoH: true, maxH: 60,
    std: () => {
      let n = 0;
      return [...gGrid.querySelectorAll(":scope > [data-modul]")].map((m) => m.dataset.modul === "klima"
        ? { id: "klima", x: 0, w: 24, h: 8, minW: 8, minH: 4 }
        : { id: m.dataset.modul, x: (n++ % 2) * 12, w: 12, h: 6, minW: 4, minH: 3 });
    },
    // ältere Anordnung (Reihenfolge, halbe/ganze Breite) übernehmen
    migration: () => {
      if (!Array.isArray(layout.geraete)) return null;
      let x = 0;
      return layout.geraete.map((e, i) => {
        const w = e.breite === "halb" ? 12 : 24; if (x + w > R_SP) x = 0;
        const r = { id: e.id, x, y: 1000 + i, w, h: 6, aus: !!e.aus, auto: true }; x = (x + w) % R_SP; return r;
      });
    },
    nachSpeichern: () => { delete layout.geraete; },
    beimReset: () => { delete layout.geraete; },
  });

  // ------------------------------------------------------------ Kachel „Leistung jetzt“
  function renderJetzt() {
    const g = (home && home.geraete) || [], fd = flowDaten(), box = $("jetztGrid");
    const schaltbar = g.filter((e) => !e.messgeraet && e.erreichbar);
    const netz = Math.max(0, (fd.verbrauch || 0) - (fd.pv || 0));
    const werte = [["Verbrauch", fd.verbrauch ? watt(fd.verbrauch) : "–"], ["Solar", fd.pv >= 0.5 ? watt(fd.pv) : "0 W"],
      ["Aus dem Netz", fd.verbrauch ? watt(netz) : "–"], ["Geräte an", `${schaltbar.filter((e) => e.an).length} / ${schaltbar.length}`]];
    box.innerHTML = "";
    werte.forEach(([l, v]) => { const d = el("div", "jz"); d.append(el("small", "", l), el("b", "", v)); box.appendChild(d); });
    const weg = g.filter((e) => !e.erreichbar).length;
    if (weg) box.appendChild(el("p", "jz-weg", `${weg} Gerät${weg > 1 ? "e" : ""} nicht erreichbar`));
  }

  // ------------------------------------------------------------ Kachel „Klima“ (Kurzfassung)
  function renderKlimaKurz(m) {
    const box = $("klimaKurz"); box.innerHTML = "";
    if (!m || !m.verbunden) { box.appendChild(el("p", "tk-leer", m && m.eingerichtet === false ? "Klimaanlage noch nicht verbunden – unter Geräte einrichten." : "Nicht verbunden.")); return; }
    (m.geraete || []).forEach((g) => {
      const z = el("div", "kk-zeile");
      const l = el("span", "kk-l"); l.append(el("b", "", g.name), el("small", "", g.online === false ? "offline" : g.an ? g.modus_name || "an" : "aus"));
      const r = el("span", "kk-r", g.an && g.soll != null ? `${zahlDe(g.soll)} °C` : "–");
      if (g.raum_temp != null) r.appendChild(el("small", "", `Raum ${zahlDe(g.raum_temp)} °C`));
      z.append(l, r); box.appendChild(z);
    });
    if (!(m.geraete || []).length) box.appendChild(el("p", "tk-leer", "Noch keine Daten."));
  }
  $("klimaKurzMehr").addEventListener("click", () => { const t = document.querySelector('#homeTabs [data-tab="geraete"]'); if (t) t.click(); });

  // ------------------------------------------------------------ Kachel „Hinweise“
  let hinweisListe = [];
  function renderHinweise() {
    const box = $("hinweiseListe"); box.innerHTML = "";
    if (!hinweisListe.length) { box.appendChild(el("p", "tk-leer", "Keine Hinweise – alles in Ordnung.")); return; }
    hinweisListe.slice(0, 8).forEach((h) => {
      const z = el("div", "kk-zeile");
      let zeit = ""; try { const d = new Date(h.zeit); zeit = (d.toDateString() === new Date().toDateString() ? "" : d.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" }) + " ") + d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" }); } catch (e) { /* egal */ }
      z.append(el("span", "kk-l hw-t", h.text), el("span", "kk-r kk-zeit", zeit));
      box.appendChild(z);
    });
  }

  // ------------------------------------------------------------ Kachel „Wetter“ (animiert)
  const WSZENE = (code, tag) => {
    const s = [95, 96, 99].includes(code) ? "gewitter" : [71, 73, 75, 77, 85, 86].includes(code) ? "schnee"
      : [45, 48].includes(code) ? "nebel" : (code >= 51 && code <= 67) || (code >= 80 && code <= 82) ? "regen"
      : code === 3 ? "wolken" : code === 2 ? "teils" : "sonne";
    return !tag && (s === "sonne" || s === "teils") ? "nacht" : s;
  };
  const WHIMMEL = { sonne: ["#3E8FD9", "#8CC4EE"], teils: ["#4A8CC8", "#9CC3E2"], wolken: ["#6D7F92", "#A8B5C2"], regen: ["#44505E", "#6E7C8B"],
    gewitter: ["#262C3A", "#4A5266"], schnee: ["#8B9BB0", "#CFD8E3"], nebel: ["#8E949A", "#C4C8CC"], nacht: ["#0B1430", "#28365E"] };
  const WHIMMEL_NACHT = { wolken: ["#1E2636", "#3A4458"], regen: ["#1A212D", "#343E4E"], gewitter: ["#141824", "#2C3344"], schnee: ["#2C3648", "#56637A"], nebel: ["#3A3F46", "#5C6168"] };
  const WMINI = {
    sonne: '<circle cx="12" cy="12" r="4.5" fill="#FFD45C"/><g stroke="#FFD45C" stroke-width="1.8" stroke-linecap="round"><path d="M12 2.5v2.5M12 19v2.5M2.5 12H5M19 12h2.5M5.3 5.3l1.8 1.8M16.9 16.9l1.8 1.8M5.3 18.7l1.8-1.8M16.9 7.1l1.8-1.8"/></g>',
    teils: '<circle cx="9" cy="9" r="4" fill="#FFD45C"/><path d="M8 19h10a3.6 3.6 0 0 0 .4-7.2 5 5 0 0 0-9.6 1.2A3 3 0 0 0 8 19z" fill="#fff"/>',
    wolken: '<path d="M7 18h10a4 4 0 0 0 .4-8 5.5 5.5 0 0 0-10.6 1.4A3.3 3.3 0 0 0 7 18z" fill="#fff" fill-opacity=".95"/>',
    regen: '<path d="M7 15h10a4 4 0 0 0 .4-8 5.5 5.5 0 0 0-10.6 1.4A3.3 3.3 0 0 0 7 15z" fill="#fff" fill-opacity=".95"/><path d="M9 18l-1 3M13 18l-1 3M17 18l-1 3" stroke="#9FD0FF" stroke-width="1.8" stroke-linecap="round"/>',
    gewitter: '<path d="M7 14h10a4 4 0 0 0 .4-8 5.5 5.5 0 0 0-10.6 1.4A3.3 3.3 0 0 0 7 14z" fill="#E6E9EF"/><path d="M12.5 14l-2.5 4h3l-2 4" stroke="#FFD45C" stroke-width="1.8" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
    schnee: '<path d="M7 15h10a4 4 0 0 0 .4-8 5.5 5.5 0 0 0-10.6 1.4A3.3 3.3 0 0 0 7 15z" fill="#fff" fill-opacity=".95"/><g fill="#fff"><circle cx="9" cy="19" r="1.2"/><circle cx="13" cy="21" r="1.2"/><circle cx="16.5" cy="18.5" r="1.2"/></g>',
    nebel: '<g stroke="#fff" stroke-width="1.8" stroke-linecap="round"><path d="M4 9h16M6 13h12M4 17h16"/></g>',
    nacht: '<path d="M15.5 4.5a7.5 7.5 0 1 0 4 13.6A6.5 6.5 0 0 1 15.5 4.5z" fill="#F4F1E4"/>',
  };
  let wetterDaten = null, wSzene = "sonne", wNachtHimmel = false;
  function renderWetter(m) {
    wetterDaten = m;
    const t = $("wetterText"), sec = $("wetterSec");
    t.innerHTML = "";
    const ort = el("div", "wk-ort");
    ort.innerHTML = '<svg width="13" height="13" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/></svg>';
    const h = el("h2", "", m.fehler ? "Wetter" : m.ort); ort.appendChild(h);
    t.appendChild(ort);
    if (m.fehler) { t.appendChild(el("p", "wk-lade", m.fehler)); wSzene = "wolken"; szeneNeu(); return; }
    wSzene = WSZENE(m.code, m.tag); wNachtHimmel = !m.tag;
    t.append(el("div", "wk-temp", `${m.temp}°`), el("div", "wk-zust", m.text), el("div", "wk-mm", `H: ${m.max}°  T: ${m.min}°` + (m.regen ? ` · Regen ${m.regen} %` : "")));
    const ex = el("div", "wk-extra"); ex.append(el("span", "", `Wind ${m.wind} km/h`), el("span", "", `Luftf. ${m.feuchte} %`), el("span", "", `Sonne ${m.aufgang} – ${m.untergang}`));
    t.appendChild(ex);
    const tage = el("div", "wk-tage");
    (m.tage || []).forEach((d) => {
      const x = el("div", "wk-tag"); x.appendChild(el("b", "", d.tag));
      x.insertAdjacentHTML("beforeend", `<svg viewBox="0 0 24 24" aria-hidden="true">${WMINI[WSZENE(d.code, true)]}</svg>`);
      x.append(el("span", "", `${d.max}°`), el("small", "", `${d.min}°`)); tage.appendChild(x);
    });
    t.appendChild(tage);
    sec.setAttribute("aria-label", `Wetter in ${m.ort}: ${m.text}, ${m.temp} Grad, heute ${m.min} bis ${m.max} Grad`);
    szeneNeu();
  }
  const wcv = $("wetterCanvas"), wctx = wcv.getContext("2d");
  const wReduziert = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let WW = 0, WH = 0, wdpr = 1, wTeile = [], wWolken = [], wSterne = [], wBlitz = 0, wNaechster = 3, wZuletzt = performance.now();
  function wetterGroesse() {
    const r = wcv.getBoundingClientRect(); if (!r.width || !r.height) return;
    wdpr = Math.min(2, devicePixelRatio || 1);
    if (Math.round(r.width * wdpr) === wcv.width && Math.round(r.height * wdpr) === wcv.height) return;
    WW = r.width; WH = r.height; wcv.width = Math.round(WW * wdpr); wcv.height = Math.round(WH * wdpr); szeneNeu();
  }
  // Größe des Himmels immer nachführen (auch während die Kachel animiert wächst) – sonst wird er verzerrt
  new ResizeObserver(() => wetterGroesse()).observe(wcv);
  const wz = (a, b) => a + Math.random() * (b - a);
  function szeneNeu() {
    if (!WW) return;
    const id = wSzene, basis = Math.max(44, Math.min(WW, WH) * 0.3);
    const anz = { sonne: 2, teils: 4, wolken: 6, regen: 6, gewitter: 6, schnee: 5, nebel: 0, nacht: 1 }[id];
    const farbe = { regen: [150, 160, 172], gewitter: [92, 100, 118], schnee: [222, 228, 236], nacht: [70, 82, 112], wolken: [236, 240, 245] }[id] || [255, 255, 255];
    wWolken = Array.from({ length: anz }, () => ({ x: wz(-0.1, 1.1) * WW, y: wz(-0.02, id === "sonne" ? 0.16 : 0.26) * WH, s: wz(0.55, 1) * basis, v: wz(5, 13), a: id === "sonne" ? 0.9 : wz(0.7, 0.9),
      f: wNachtHimmel && id !== "nacht" ? farbe.map((c) => Math.round(c * 0.55)) : farbe }));
    const n = { regen: 120, gewitter: 160, schnee: 90 }[id] || 0;
    wTeile = Array.from({ length: Math.round(n * Math.max(0.4, (WW * WH) / 180000)) }, () => ({ x: wz(0, WW), y: wz(0, WH), v: wz(0.7, 1.3), r: wz(1, 2.8), p: wz(0, 6.3) }));
    wSterne = id === "nacht" ? Array.from({ length: Math.round(WW * WH / 2200) }, () => ({ x: wz(0, WW), y: wz(0, WH * 0.8), r: wz(0.4, 1.4), p: wz(0, 6.3) })) : [];
  }
  function wWolke(x, y, s, farbe, a) {
    wctx.globalAlpha = a; wctx.fillStyle = farbe; wctx.beginPath();
    [[0, 0, 0.42], [0.36, -0.18, 0.36], [0.72, 0.02, 0.32], [0.2, 0.12, 0.34], [0.52, 0.14, 0.3]].forEach(([dx, dy, r]) => { wctx.moveTo(x + dx * s + r * s, y + dy * s); wctx.arc(x + dx * s, y + dy * s, r * s, 0, Math.PI * 2); });
    wctx.fill(); wctx.globalAlpha = 1;
  }
  function wetterBild(t) {
    const sichtbar = view === "home" && homeTab === "uebersicht" && !document.hidden && !$("wetterSec").hidden && !$("wetterSec").classList.contains("modul-aus");
    if (!sichtbar || !WW) { wZuletzt = t; setTimeout(() => requestAnimationFrame(wetterBild), 800); return; }
    const dt = Math.min(0.05, (t - wZuletzt) / 1000); wZuletzt = t; const sek = t / 1000, c = wctx, W = WW, H = WH, id = wSzene;
    c.setTransform(wdpr, 0, 0, wdpr, 0, 0);
    const him = (wNachtHimmel && WHIMMEL_NACHT[id]) || WHIMMEL[id] || WHIMMEL.sonne;
    const g = c.createLinearGradient(0, 0, 0, H); g.addColorStop(0, him[0]); g.addColorStop(1, him[1]); c.fillStyle = g; c.fillRect(0, 0, W, H);
    if (id === "sonne" || id === "teils") {
      const cx = W * 0.78, cy = H * 0.24, r = Math.min(W, H) * (id === "sonne" ? 0.12 : 0.09);
      const gl = c.createRadialGradient(cx, cy, r * 0.5, cx, cy, r * 3.2); gl.addColorStop(0, "rgba(255,230,140,.55)"); gl.addColorStop(1, "rgba(255,230,140,0)"); c.fillStyle = gl; c.fillRect(0, 0, W, H);
      c.save(); c.translate(cx, cy); c.rotate(wReduziert ? 0 : sek * 0.15); c.strokeStyle = "rgba(255,214,92,.9)"; c.lineWidth = Math.max(2, r * 0.12); c.lineCap = "round";
      for (let i = 0; i < 12; i++) { const a = i * Math.PI / 6, p = 1 + 0.08 * Math.sin(sek * 2 + i); c.beginPath(); c.moveTo(Math.cos(a) * r * 1.35, Math.sin(a) * r * 1.35); c.lineTo(Math.cos(a) * r * 1.75 * p, Math.sin(a) * r * 1.75 * p); c.stroke(); }
      c.restore(); c.fillStyle = "#FFD45C"; c.beginPath(); c.arc(cx, cy, r, 0, Math.PI * 2); c.fill();
    }
    if (id === "nacht") {
      wSterne.forEach((s) => { c.globalAlpha = 0.45 + 0.55 * Math.abs(Math.sin(wReduziert ? s.p : sek * 1.3 + s.p)); c.fillStyle = "#fff"; c.beginPath(); c.arc(s.x, s.y, s.r, 0, Math.PI * 2); c.fill(); });
      c.globalAlpha = 1;
      const cx = W * 0.78, cy = H * 0.24, r = Math.min(W, H) * 0.1;
      const gl = c.createRadialGradient(cx, cy, r, cx, cy, r * 3); gl.addColorStop(0, "rgba(220,230,255,.25)"); gl.addColorStop(1, "rgba(220,230,255,0)"); c.fillStyle = gl; c.fillRect(0, 0, W, H);
      c.save(); c.beginPath(); c.arc(cx, cy, r, 0, Math.PI * 2); c.clip();
      c.fillStyle = "#F4F1E4"; c.beginPath(); c.arc(cx, cy, r, 0, Math.PI * 2); c.arc(cx + r * 0.5, cy - r * 0.28, r * 0.88, 0, Math.PI * 2); c.fill("evenodd"); c.restore();
    }
    if (id === "gewitter" && !wReduziert) {
      wNaechster -= dt; if (wNaechster <= 0) { wBlitz = 1; wNaechster = wz(2.5, 6); }
      if (wBlitz > 0) {
        c.fillStyle = `rgba(255,255,255,${0.55 * wBlitz})`; c.fillRect(0, 0, W, H);
        if (wBlitz > 0.6) { c.strokeStyle = "#FFF6C8"; c.lineWidth = 2.5; c.beginPath(); let x = W * 0.62, y = H * 0.32; c.moveTo(x, y); for (let i = 0; i < 5; i++) { x += wz(-14, 14); y += H * 0.1; c.lineTo(x, y); } c.stroke(); }
        wBlitz -= dt * 3.2;
      }
    }
    wWolken.forEach((w) => {
      if (!wReduziert) { w.x += w.v * dt; if (w.x - w.s > W) w.x = -w.s * 1.6; }
      const frei = Math.max(0.3, Math.min(1, (w.x - W * 0.2) / (W * 0.35)));
      wWolke(w.x, w.y, w.s, `rgb(${w.f.join(",")})`, w.a * frei);
    });
    if (id === "regen" || id === "gewitter") {
      c.strokeStyle = "rgba(200,225,255,.55)"; c.lineWidth = 1.2; c.beginPath();
      wTeile.forEach((p) => { if (!wReduziert) { p.y += 520 * p.v * dt; p.x -= 60 * dt; if (p.y > H) { p.y = -10; p.x = wz(0, W + 40); } } c.moveTo(p.x, p.y); c.lineTo(p.x - 3, p.y + 12 * p.v); });
      c.stroke();
    }
    if (id === "schnee") {
      c.fillStyle = "rgba(255,255,255,.9)";
      wTeile.forEach((p) => { if (!wReduziert) { p.y += 34 * p.v * dt; p.x += Math.sin(sek + p.p) * 14 * dt; if (p.y > H) { p.y = -4; p.x = wz(0, W); } } c.beginPath(); c.arc(p.x, p.y, p.r, 0, Math.PI * 2); c.fill(); });
    }
    if (id === "nebel") {
      for (let i = 0; i < 5; i++) {
        const y = H * (0.2 + i * 0.17), off = wReduziert ? 0 : Math.sin(sek * 0.25 + i) * W * 0.08;
        const gn = c.createLinearGradient(0, y - 30, 0, y + 30); gn.addColorStop(0, "rgba(255,255,255,0)"); gn.addColorStop(0.5, "rgba(255,255,255,.35)"); gn.addColorStop(1, "rgba(255,255,255,0)");
        c.fillStyle = gn; c.fillRect(off - W * 0.1, y - 30, W * 1.2, 60);
      }
    }
    const li = c.createLinearGradient(0, 0, W * 0.6, 0); li.addColorStop(0, "rgba(0,0,0,.2)"); li.addColorStop(1, "rgba(0,0,0,0)"); c.fillStyle = li; c.fillRect(0, 0, W, H);
    const un = c.createLinearGradient(0, H * 0.45, 0, H); un.addColorStop(0, "rgba(0,0,0,0)"); un.addColorStop(1, "rgba(0,0,0,.3)"); c.fillStyle = un; c.fillRect(0, 0, W, H);
    if (wReduziert) { setTimeout(() => requestAnimationFrame(wetterBild), 1000); return; }
    requestAnimationFrame(wetterBild);
  }
  requestAnimationFrame(wetterBild);

  // erst nach dem Laden des ganzen Skripts (Hilfsfunktionen wie el() stehen weiter unten)
  setTimeout(() => { rU.laden(); rG.laden(); rU.zeichnen(); rG.zeichnen(); }, 0);

  function liveUpdate(m) {
    if (!home || !home.geraete) return;
    const byId = new Map(home.geraete.map((e) => [e.id, e]));
    (m.geraete || []).forEach((n) => { const e = byId.get(n.id); if (e) Object.assign(e, n); });
    const bedient = document.activeElement && (document.activeElement.type === "range" || document.activeElement.closest?.(".dedit"));
    if (homeTab === "geraete" && editId === null && !bedient && !anordnen) renderHome();
    else { renderSum(); renderFlow(); }
  }

  function renderHome() {
    if (!home) return;
    const box = $("homeRooms");
    // Raum-Kacheln bleiben stehen und bekommen nur neuen Inhalt – so behalten sie ihren Platz im Raster
    const vorhanden = new Map([...box.querySelectorAll(":scope > section.room")].map((s) => [s.dataset.titel, s]));
    const g = home.geraete || [];
    $("homeEmpty").hidden = !(home.aus || g.length === 0);
    $("geraeteLeer").hidden = !(home.aus || g.length === 0);
    $("homeEmpty").textContent = home.aus ? "Das Smart-Home-Plugin ist ausgeschaltet. Du kannst es unter Plugins wieder einschalten."
      : "Noch keine Geräte eingerichtet. Starte geraete_einrichten.bat im Programmordner.";
    $("geraeteLeer").textContent = $("homeEmpty").textContent;
    renderSum();
    renderFlow();
    const raeume = [...new Set(g.map((e) => e.raum))];
    let dl = $("raumListe");
    if (!dl) { dl = el("datalist"); dl.id = "raumListe"; document.body.appendChild(dl); }
    dl.innerHTML = ""; raeume.filter((r) => r !== "Ohne Raum").forEach((r) => { const o = el("option"); o.value = r; dl.appendChild(o); });
    raeume.forEach((r) => {
      const ds = g.filter((e) => e.raum === r);
      let sec = vorhanden.get(r); vorhanden.delete(r);
      if (!sec) {
        sec = el("section", "room"); sec.dataset.modul = "raum:" + r; sec.dataset.titel = r; sec.setAttribute("aria-label", r);
        sec.appendChild(el("div", "rk-inhalt")); box.appendChild(sec);
      }
      const h = el("h2", "", r); h.appendChild(el("span", "", `${ds.filter((e) => e.an && !e.messgeraet).length} an`));
      const grid = el("div", "devs");
      ds.forEach((e) => grid.appendChild(devCard(e)));
      sec.querySelector(":scope > .rk-inhalt").replaceChildren(h, grid);
    });
    vorhanden.forEach((s) => s.remove());
    layoutAnwenden("geraete");
  }

  function setVoice(on) {
    voiceOn = on;
    $("voiceBtn").setAttribute("aria-pressed", String(on));
    $("voiceText").textContent = on ? "Stimme an" : "Nur Chat";
    $("voiceBtn").title = on ? "Nova liest Antworten vor – klicken zum Abschalten" : "Nova antwortet nur im Chat – klicken zum Einschalten";
  }

  // ------------------------------------------------------------ Hilfen
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const send = (obj) => {
    if (!ws || ws.readyState !== 1) return false;
    if (obj && obj.type === "datei_speichern" && (obj.export || obj.zip)) dlStart(obj);   // erscheint unter „Aufgaben“
    ws.send(JSON.stringify(obj));
    return true;
  };
  const scrollDown = () => { const t = $("thread"); t.scrollTop = t.scrollHeight; };
  // Pfeil über dem Eingabefeld: erscheint, sobald man im Chat nach oben gescrollt hat
  (() => {
    const t = $("thread"), k = $("nachUnten");
    if (!t || !k) return;
    const pruefen = () => { k.hidden = t.scrollHeight - t.scrollTop - t.clientHeight < 160 || t.offsetParent === null; };
    t.addEventListener("scroll", pruefen, { passive: true });
    new ResizeObserver(pruefen).observe(t);
    new MutationObserver(pruefen).observe(t, { childList: true, subtree: true });
    k.addEventListener("click", () => { t.scrollTo({ top: t.scrollHeight, behavior: "smooth" }); });
  })();
  const svgIcon = (k, w = 20) => `<svg width="${w}" height="${w}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[k] || ICONS.skill}</svg>`;

  function wann(iso) {
    if (!iso) return "";
    const d = new Date(iso), s = (Date.now() - d.getTime()) / 1000;
    if (s < 60) return "gerade eben";
    if (s < 3600) return `vor ${Math.floor(s / 60)} Min.`;
    if (s < 86400) return `vor ${Math.floor(s / 3600)} Std.`;
    if (s < 172800) return "gestern";
    return d.toLocaleDateString("de-DE", { day: "numeric", month: "short" });
  }

  function greeting() {
    const h = new Date().getHours();
    const g = h < 11 ? "Guten Morgen" : h < 18 ? "Guten Tag" : "Guten Abend";
    $("greet").textContent = `${g}, ${anrede}`;
  }

  function setEmpty() {
    const empty = $("msgs").children.length === 0;
    $("main").classList.toggle("empty", empty);
    if (empty) { $("title").textContent = "Neuer Chat"; greeting(); }
  }

  // ------------------------------------------------------------ Ansichten
  const IPLUG_GESPERRT = true;   // Interaktive Plugins vorerst gesperrt (Plus-Kachel zeigt ein Schloss)
  function showView(v) {
    if (typeof palZu === "function" && $("pal")) palZu(false);
    if (v === "iplugins" && IPLUG_GESPERRT) return;
    if (v !== "artefakt" && view === "artefakt" && $("avFrame")) { $("avFrame").src = "about:blank"; avName = null; document.title = $("brandName").textContent || "Nova"; }
    view = v;
    document.querySelectorAll(".view").forEach((s) => { s.hidden = s.dataset.v !== v; });
    document.querySelectorAll(".nav [data-view]").forEach((b) => {
      const on = b.dataset.view === v;
      b.classList.toggle("active", on);
      if (on) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
    });
    if (v === "library") send({ type: "library" });
    if (v === "plugins") send({ type: "plugins" });
    if (v === "iplugins") renderIPlug();
    clearInterval(homeTimer);
    livePausiert = false;
    send({ type: "live", an: v === "home" });
    if (v === "home") {
      send({ type: "home" }); send({ type: "tarif" }); send({ type: "klima" }); send({ type: "anker" }); send({ type: "layout" }); if (homeTab === "historie") ladeHist();
      if (homeTab === "szenen") send({ type: "szenen" });
      send({ type: "wetter_kachel" }); send({ type: "hinweise" });
      requestAnimationFrame(() => rasterZeichnen());
      homeTimer = setInterval(() => {
        if (!homeAktiv()) return;          // Fenster verdeckt/minimiert oder lange nicht benutzt → Geräte schonen
        send({ type: "home" });
        ++histTick;
        if (homeTab === "historie" && histTick % 6 === 0) ladeHist();
        if (homeTab === "uebersicht" && histTick % 2 === 0) send({ type: "tarif" });
        if (homeTab === "uebersicht" && histTick % 20 === 0) send({ type: "wetter_kachel" });   // alle 10 Minuten
      }, 30000);
    }
    if (v === "chat") $("cmd").focus();
    verlaufMerken();
  }

  // ------------------------------------------------------------ Verlauf (Maus-Seitentasten vor/zurück)
  var verlauf = [], verlaufPos = -1, verlaufStill = false;
  const verlaufStand = () => ({ view, chat: chatId, tab: libTab, art: view === "artefakt" ? avName : null });
  const gleicherStand = (a, b) => a && b && a.view === b.view && a.chat === b.chat && a.art === b.art && (a.view !== "library" || a.tab === b.tab);
  function verlaufMerken() {
    if (verlaufStill || !verlauf) return;
    const st = verlaufStand();
    if (gleicherStand(st, verlauf[verlaufPos])) { verlauf[verlaufPos] = st; return; }
    verlauf.splice(verlaufPos + 1);
    verlauf.push(st);
    if (verlauf.length > 100) verlauf.shift();
    verlaufPos = verlauf.length - 1;
  }
  function verlaufGehen(schritt) {
    const ziel = verlauf[verlaufPos + schritt];
    if (!ziel) return;
    verlaufPos += schritt;
    verlaufStill = true;
    try {
      if (ziel.chat !== chatId) {
        if (ziel.chat && lib.chats.some((c) => c.id === ziel.chat)) send({ type: "open_chat", id: ziel.chat });
        else if (ziel.chat) { verlauf.splice(verlaufPos, 1); verlaufPos = Math.max(0, verlaufPos - (schritt > 0 ? 1 : 0)); }
      }
      if (ziel.view === "artefakt" && ziel.art) {
        if (lib.entwuerfe.some((d) => d.name === ziel.art)) artefaktOeffnen(ziel.art); else showView("library");
      } else {
        if (view === "artefakt") { $("avFrame").src = "about:blank"; avName = null; document.title = "Nova"; }
        if (ziel.view === "library" && ziel.tab && ziel.tab !== libTab) {
          libTab = ziel.tab === "entwuerfe" ? "artefakte" : ziel.tab;   // den Reiter „FiveM-Entwürfe“ gibt es nicht mehr
          document.querySelectorAll("#libTabs [data-tab]").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === libTab)));
          renderLib();
        }
        showView(ziel.view);
      }
    } finally { verlaufStill = false; }
  }
  // Maustaste 4 = zurück, 5 = vor (auch über der Artefakt-Vorschau); dazu Alt+←/→
  function seitenTasten(ziel) {
    ziel.addEventListener("mousedown", (e) => { if (e.button === 3 || e.button === 4) e.preventDefault(); }, true);
    ziel.addEventListener("mouseup", (e) => {
      if (e.button !== 3 && e.button !== 4) return;
      e.preventDefault(); e.stopPropagation();
      verlaufGehen(e.button === 3 ? -1 : 1);
    }, true);
    ziel.addEventListener("keydown", (e) => {
      if (!e.altKey || e.ctrlKey || e.shiftKey || (e.key !== "ArrowLeft" && e.key !== "ArrowRight")) return;
      e.preventDefault(); verlaufGehen(e.key === "ArrowLeft" ? -1 : 1);
    }, true);
  }
  seitenTasten(window);

  // ------------------------------------------------------------ Nachrichten
  const domain = (u) => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch (e) { return u; } };
  function linkOeffnen(url) {
    if (window.pywebview) send({ type: "url_oeffnen", url });
    else window.open(url, "_blank", "noopener");
  }
  // Quellen als kleine, halb übereinander liegende Kreise; beim Darüberfahren fächern sie sich auf und zeigen die Seite
  const Q_FARBEN = ["#5B8DEF", "#E0A458", "#6BBF8A", "#C77DBA", "#E07A5F", "#4FB3BF", "#9B8CE0"];
  function quellenKreise(qs) {
    const einzeln = [], gesehen = new Set();
    (qs || []).forEach((q) => { const d = domain(q.url); if (!gesehen.has(d)) { gesehen.add(d); einzeln.push({ ...q, d }); } });
    if (!einzeln.length) return [];
    const box = el("span", "q-kreise"); box.setAttribute("role", "group"); box.setAttribute("aria-label", `${einzeln.length} Quellen`);
    einzeln.slice(0, 7).forEach((q, i) => {
      const a = el("a", "q-kreis", (q.d.replace(/^(m|de|en)\./, "")[0] || "?").toUpperCase());
      a.href = q.url; a.rel = "noopener"; a.style.background = Q_FARBEN[(q.d.charCodeAt(0) + q.d.length) % Q_FARBEN.length]; a.style.zIndex = String(10 - i);
      a.dataset.tip = q.d; a.setAttribute("aria-label", `Quelle: ${q.titel || q.d} (${q.d})`);
      a.addEventListener("click", (e) => { e.preventDefault(); linkOeffnen(q.url); });
      box.appendChild(a);
    });
    if (einzeln.length > 7) { const r = el("span", "q-kreis q-mehr", `+${einzeln.length - 7}`); box.appendChild(r); }
    return [box];
  }
  function quellenLeiste(qs) {
    const box = el("div", "quellen"); box.setAttribute("aria-label", "Quellen");
    qs.forEach((q, i) => {
      const a = el("a", "quelle"); a.href = q.url; a.title = `${q.titel}\n${q.url}`; a.rel = "noopener";
      a.append(el("b", "", String(i + 1)), el("span", "", domain(q.url)));
      a.addEventListener("click", (e) => { e.preventDefault(); linkOeffnen(q.url); });
      box.appendChild(a);
    });
    return box;
  }

  // ------------------------------------------------------------ Gemalte Bilder
  let bildOrdner = "";
  function bildOeffnen(b) {
    if (b.web) { vsOeffnen({ name: (b.prompt || "Foto").slice(0, 40), pfad: b.datei || (/\.\w{2,4}$/.test(b.prompt || "") ? b.prompt : "bild.png"), quelle: b.url }); return; }
    vsOeffnen({ name: b.datei, pfad: b.datei, quelle: "/api/bild/" + encodeURIComponent(b.datei), folder: bildOrdner || null, gemalt: true });
  }
  // Großansicht für Bilder im Chat: Klick aufs Bild = 100 % / Einpassen, Mausrad zoomt, Esc oder Hintergrund schließt
  function bildGross(url, name, inVorschau) {
    const alt = document.querySelector(".lb"); if (alt) alt.remove();
    const lb = el("div", "lb"); lb.setAttribute("role", "dialog"); lb.setAttribute("aria-modal", "true"); lb.setAttribute("aria-label", name || "Bild");
    const kopf = el("div", "lb-kopf");
    kopf.appendChild(el("span", "lb-name", name || ""));
    const knopf = (label, svg, fn) => { const b = el("button", "lb-k"); b.type = "button"; b.title = label; b.setAttribute("aria-label", label); b.innerHTML = svg; b.addEventListener("click", (e) => { e.stopPropagation(); fn(); }); kopf.appendChild(b); return b; };
    const img = el("img", "lb-img"); img.src = url; img.alt = name || ""; img.draggable = false;
    let zoom = 0;   // 0 = einpassen
    const setz = () => { img.classList.toggle("voll", zoom > 0); img.style.width = zoom > 0 ? Math.round(img.naturalWidth * zoom) + "px" : ""; info.textContent = img.naturalWidth ? `${img.naturalWidth} × ${img.naturalHeight}` + (zoom > 0 ? ` · ${Math.round(zoom * 100)} %` : "") : ""; };
    const info = el("span", "lb-info"); kopf.insertBefore(info, kopf.children[1] || null);
    if (inVorschau) knopf("In der Vorschau öffnen", '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="M14.5 4.5v15"/></svg>', () => { zu(); inVorschau(); });
    knopf("Herunterladen", '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11M7.5 10.5 12 15l4.5-4.5M5 19h14"/></svg>', () => { const a = el("a"); a.href = url; a.download = name || "bild.png"; document.body.appendChild(a); a.click(); a.remove(); });
    knopf("Schließen (Esc)", '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>', () => zu());
    const buehne = el("div", "lb-buehne"); buehne.appendChild(img);
    lb.append(kopf, buehne);
    const zu = () => { lb.remove(); removeEventListener("keydown", taste, true); };
    const taste = (e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); zu(); } };
    addEventListener("keydown", taste, true);
    buehne.addEventListener("click", (e) => { if (e.target === buehne) zu(); });
    img.addEventListener("click", (e) => { e.stopPropagation(); zoom = zoom > 0 ? 0 : 1; setz(); });
    buehne.addEventListener("wheel", (e) => {
      if (!img.naturalWidth) return;
      e.preventDefault();
      const basis = zoom > 0 ? zoom : img.clientWidth / img.naturalWidth;
      zoom = Math.max(0.05, Math.min(8, basis * Math.exp(-e.deltaY * 0.0015))); setz();
    }, { passive: false });
    img.addEventListener("load", setz);
    document.body.appendChild(lb); lb.tabIndex = -1; lb.focus();
  }
  // Rückfrage mit Knöpfen (z. B. „Soll Claude übernehmen?“) – Klick geht an den wartenden Designer
  function frageKnoepfe(f) {
    const box = el("div", "frage-k"); box.dataset.frage = f.id;
    (f.knoepfe || []).forEach((t, i) => {
      const b = el("button", "tool" + (i === 0 ? " pri" : ""), t); b.type = "button";
      if (f.gewaehlt) { b.disabled = true; if (f.gewaehlt === t) b.classList.add("gewaehlt"); }
      b.addEventListener("click", () => {
        send({ type: "frage_antwort", id: f.id, wahl: t });
        box.querySelectorAll("button").forEach((x) => { x.disabled = true; x.classList.toggle("gewaehlt", x === b); });
      });
      box.appendChild(b);
    });
    if (f.gewaehlt && !(f.knoepfe || []).includes(f.gewaehlt)) box.appendChild(el("span", "frage-info", "Keine Antwort – so gelassen."));
    return box;
  }
  function bilderLeiste(bs) {
    const box = el("div", "bilder" + (bs.length > 1 ? " mehr" : ""));
    bs.forEach((b) => {
      const k = el("button", "bild-k"); k.type = "button"; k.title = b.prompt || b.datei;
      k.setAttribute("aria-label", "Bild in der Vorschau öffnen");
      const img = el("img"); img.src = b.url || "/api/bild/" + encodeURIComponent(b.datei); img.alt = b.prompt || (b.web ? "Foto aus dem Internet" : "Gemaltes Bild"); img.loading = "lazy";
      if (b.web && b.quelle) { k.title = `${b.prompt || "Foto"} – ${domain(b.quelle)}`; k.classList.add("web"); }
      img.onerror = () => { k.classList.add("weg"); k.textContent = "Bild nicht mehr vorhanden"; };
      k.appendChild(img);
      k.addEventListener("click", () => bildGross(b.url || "/api/bild/" + encodeURIComponent(b.datei), b.prompt || b.datei, () => bildOeffnen(b)));
      box.appendChild(k);
    });
    return box;
  }
  function bildPlatzhalter(job) {
    let p = $("bildLaeuft");
    if (!job || job.phase !== "malen") { if (p) p.remove(); return; }
    if (!p) {
      p = el("div", "msg bot bild-platz"); p.id = "bildLaeuft";
      const body = el("div", "body"), k = el("div", "bild-k laeuft");
      k.append(el("span", "bp-t", ""), el("span", "bp-bar"));
      k.lastChild.appendChild(el("i"));
      body.appendChild(k); p.appendChild(body); $("msgs").appendChild(p); scrollDown();
    }
    p.querySelector(".bp-t").textContent = job.prozent ? `Malt … ${job.prozent} %` : "Bereitet die Grafikkarte vor …";
    p.querySelector(".bp-bar i").style.width = (job.prozent || 0) + "%";
  }

  const KOPIER_IC = '<svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><rect x="8.5" y="8.5" width="12" height="12" rx="2.5"/><path d="M15.5 8.5V6a2.5 2.5 0 0 0-2.5-2.5H6A2.5 2.5 0 0 0 3.5 6v7A2.5 2.5 0 0 0 6 15.5h2.5"/></svg>';
  const HAKEN_IC = '<svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
  async function textKopieren(text) {
    try { await navigator.clipboard.writeText(text); return true; }
    catch (e) {
      const a = el("textarea"); a.value = text; a.style.position = "fixed"; a.style.opacity = "0";
      document.body.appendChild(a); a.select(); const ok = document.execCommand("copy"); a.remove(); return ok;
    }
  }
  const IC = {
    kopie: KOPIER_IC, haken: HAKEN_IC,
    vorlesen: '<svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9.5h3.5L12 6v12l-4.5-3.5H4z"/><path d="M15.5 9.5a3.5 3.5 0 0 1 0 5M18 7a7 7 0 0 1 0 10"/></svg>',
    stopp: '<svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><rect x="7" y="7" width="10" height="10" rx="1.5"/></svg>',
    gut: '<svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><path d="M7.5 10.5v9H4.5v-9zM7.5 10.5l3.6-6.3a1.6 1.6 0 0 1 2.9 1.2l-.9 3.6h5.2a2 2 0 0 1 2 2.4l-1.3 6.2a2 2 0 0 1-2 1.6H7.5"/></svg>',
    schlecht: '<svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><path d="M7.5 13.5v-9H4.5v9zM7.5 13.5l3.6 6.3a1.6 1.6 0 0 0 2.9-1.2l-.9-3.6h5.2a2 2 0 0 0 2-2.4l-1.3-6.2a2 2 0 0 0-2-1.6H7.5"/></svg>',
    neu: '<svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3M19.5 4.5v4.2h-4.2"/></svg>',
    stift: '<svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><path d="M14.5 5.5l4 4M4.5 19.5l1-4.5L16 4.5a1.4 1.4 0 0 1 2 0l1.5 1.5a1.4 1.4 0 0 1 0 2L9 18.5z"/></svg>',
    fork: '<svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><circle cx="6" cy="6" r="2"/><circle cx="6" cy="18" r="2"/><circle cx="18" cy="9" r="2"/><path d="M6 8v8M18 11c0 3-4 3.5-10.5 5.5"/></svg>',
    pin: '<svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 4h6l-1 5 3 3v2H7v-2l3-3zM12 14v6"/></svg>',
    antworten: '<svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><path d="M10 7L5 12l5 5M5.5 12H14a5 5 0 0 1 5 5v1"/></svg>',
  };
  const aktKnopf = (ic, label, klasse = "") => {
    const b = el("button", "ma " + klasse); b.type = "button"; b.innerHTML = IC[ic];
    b.title = label; b.setAttribute("aria-label", label); return b;
  };
  let vorleseKnopf = null;   // der Knopf, dessen Text gerade vorgelesen wird
  function vorlesenStart(text, knopf) {
    if (vorleseKnopf && vorleseKnopf === knopf && state === "speaking") { send({ type: "stop" }); return; }
    vorleseKnopf = knopf || null;
    send({ type: "vorlesen", text });
  }
  function vorleseAnzeige() {
    document.querySelectorAll(".ma.vorl").forEach((b) => {
      const an = b === vorleseKnopf && state === "speaking";
      b.innerHTML = an ? IC.stopp : IC.vorlesen; b.classList.toggle("an", an);
      b.title = an ? "Vorlesen stoppen" : "Vorlesen"; b.setAttribute("aria-label", b.title);
    });
    if (state !== "speaking") vorleseKnopf = null;
  }
  // ---- Zeit unter eigenen Nachrichten ("vor 5 Minuten"), jede Minute aktualisiert
  function zeitText(ts) {
    const d = (Date.now() - ts) / 1000;
    if (d < 60) return "gerade eben";
    if (d < 3600) { const n = Math.floor(d / 60); return `vor ${n} ${n === 1 ? "Minute" : "Minuten"}`; }
    if (d < 86400) { const n = Math.floor(d / 3600); return `vor ${n} ${n === 1 ? "Stunde" : "Stunden"}`; }
    const tage = Math.floor(d / 86400);
    if (tage === 1) return "gestern";
    if (tage < 7) return `vor ${tage} Tagen`;
    return new Date(ts).toLocaleDateString("de-DE", { day: "numeric", month: "short", year: "numeric" });
  }
  function zeitAnzeige(m) {
    const z = el("span", "msg-zeit");
    if (m.ts) {
      z.dataset.ts = m.ts; z.textContent = zeitText(m.ts);
      z.title = new Date(m.ts).toLocaleString("de-DE", { weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
    } else if (m.t) { z.textContent = m.t; }
    return z;
  }
  setInterval(() => document.querySelectorAll(".msg-zeit[data-ts]").forEach((z) => { z.textContent = zeitText(+z.dataset.ts); }), 30000);

  const jarvisFrei = () => state === "idle" || state === "speaking";
  function nachrichtBearbeiten(node, m) {
    if (node.querySelector(".msg-edit")) return;
    const blase = node.querySelector("p"), leiste = node.querySelector(".msg-akt");
    const f = el("form", "msg-edit"); f.setAttribute("aria-label", "Nachricht bearbeiten");
    const ta = el("textarea"); ta.value = m.text || ""; ta.rows = 1;
    const knoepfe = el("div", "msg-edit-k");
    const ab = el("button", "tool", "Abbrechen"); ab.type = "button";
    const ok = el("button", "tool pri", "Senden"); ok.type = "submit";
    knoepfe.append(ab, ok); f.append(ta, knoepfe);
    const hoehe = () => { ta.style.height = "auto"; ta.style.height = Math.min(ta.scrollHeight, 320) + "px"; };
    const zu = () => { f.remove(); blase.hidden = false; leiste.hidden = false; };
    ta.addEventListener("input", () => { hoehe(); ok.disabled = !ta.value.trim(); });
    ta.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { e.preventDefault(); zu(); }
      else if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); f.requestSubmit(); }
    });
    ab.addEventListener("click", zu);
    f.addEventListener("submit", (e) => {
      e.preventDefault();
      const t = ta.value.trim(); if (!t) return;
      if (!jarvisFrei()) { hinweis("Nova antwortet gerade – gleich noch einmal versuchen"); return; }
      if (t === (m.text || "").trim()) { zu(); send({ type: "nachricht_wiederholen", id: m.id }); return; }
      ok.disabled = true; ok.textContent = "Sendet …";
      send({ type: "nachricht_bearbeiten", id: m.id, text: t });
    });
    blase.hidden = true; leiste.hidden = true;
    blase.after(f); hoehe(); ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length);
  }

  function aktionsLeiste(m, user) {
    const leiste = el("div", "msg-akt"); leiste.setAttribute("role", "toolbar"); leiste.setAttribute("aria-label", "Aktionen");
    const kopie = aktKnopf("kopie", "Kopieren");
    kopie.addEventListener("click", async () => {
      if (!(await textKopieren(m.text || ""))) { hinweis("Kopieren hat nicht geklappt"); return; }
      kopie.innerHTML = IC.haken; kopie.classList.add("ok"); kopie.title = "Kopiert";
      clearTimeout(kopie._t); kopie._t = setTimeout(() => { kopie.innerHTML = IC.kopie; kopie.classList.remove("ok"); kopie.title = "Kopieren"; }, 1600);
    });
    if (user) {
      leiste.appendChild(zeitAnzeige(m));
      if (m.id) {
        const nochmal = aktKnopf("neu", "Wiederholen", "wdh"), stift = aktKnopf("stift", "Bearbeiten", "bearb");
        nochmal.addEventListener("click", () => {
          if (!jarvisFrei()) { hinweis("Nova antwortet gerade – gleich noch einmal versuchen"); return; }
          send({ type: "nachricht_wiederholen", id: m.id });
        });
        stift.addEventListener("click", () => nachrichtBearbeiten(leiste.closest(".msg"), m));
        leiste.append(nochmal, stift);
      }
      leiste.appendChild(kopie);
      if (m.id) leiste.append(forkKnopf(m), pinKnopf(m));
      return leiste;
    }
    leiste.appendChild(kopie);
    if (m.id) leiste.append(forkKnopf(m), pinKnopf(m));
    const vorl = aktKnopf("vorlesen", "Vorlesen", "vorl");
    vorl.addEventListener("click", () => vorlesenStart(m.text || "", vorl));
    leiste.appendChild(vorl);
    if (!m.id) { leiste.append(zeitAnzeige(m), ...quellenKreise(m.quellen)); return leiste; }
    const gut = aktKnopf("gut", "Gute Antwort", "bw gut"), schlecht = aktKnopf("schlecht", "Schlechte Antwort", "bw schlecht");
    const setzen = (w) => {
      m.bewertung = w || undefined;
      gut.classList.toggle("an", w === "gut"); gut.setAttribute("aria-pressed", String(w === "gut"));
      schlecht.classList.toggle("an", w === "schlecht"); schlecht.setAttribute("aria-pressed", String(w === "schlecht"));
    };
    setzen(m.bewertung);
    gut.addEventListener("click", () => { const w = m.bewertung === "gut" ? null : "gut"; setzen(w); send({ type: "bewertung", id: m.id, wert: w }); if (w) hinweis("Danke für dein Feedback"); });
    schlecht.addEventListener("click", () => {
      if (m.bewertung === "schlecht") { setzen(null); send({ type: "bewertung", id: m.id, wert: null }); return; }
      setzen("schlecht"); feedbackFormular(leiste, m, setzen);
    });
    const neu = aktKnopf("neu", "Neu generieren", "neu");
    neu.addEventListener("click", () => { if (state !== "idle" && state !== "speaking") return; send({ type: "neu_generieren", id: m.id }); });
    leiste.append(gut, schlecht, neu, zeitAnzeige(m), ...quellenKreise(m.quellen));   // Zeit wie bei Claude hinter den Knöpfen, dann die Quellen
    return leiste;
  }
  // Von hier forken: neuer Chat ab dieser Nachricht, der aktuelle bleibt unverändert
  function forkKnopf(m) {
    const b = aktKnopf("fork", "Von hier forken – startet ab diesem Punkt einen neuen Chat, dieser bleibt unverändert", "fork");
    b.addEventListener("click", () => {
      if (!jarvisFrei()) { hinweis("Nova antwortet gerade – gleich noch einmal versuchen"); return; }
      send({ type: "fork", id: m.id }); hinweis("Neuer Chat ab hier – der alte bleibt unverändert");
    });
    return b;
  }
  // Als Kapitel anpinnen: Sprungmarke oben in der Kopfzeile
  function pinKnopf(m) {
    const b = aktKnopf("pin", "Als Kapitel anpinnen", "pin");
    const zeige = () => { b.classList.toggle("an", !!m.kapitel); b.setAttribute("aria-pressed", String(!!m.kapitel)); b.title = m.kapitel ? "Kapitel lösen" : "Als Kapitel anpinnen"; };
    zeige();
    b.addEventListener("click", () => { m.kapitel = !m.kapitel; zeige(); send({ type: "kapitel", id: m.id, wert: m.kapitel }); });
    return b;
  }
  let kapListe = [];
  function kapitelRender(liste) {
    kapListe = liste || [];
    $("kapBtn").hidden = !kapListe.length; $("kapAnz").textContent = kapListe.length;
    if (!kapListe.length) kapitelZu();
    else if (!$("kapPop").hidden) kapitelAuf(true);
  }
  function kapitelZu() { $("kapPop").hidden = true; $("kapBtn").setAttribute("aria-expanded", "false"); }
  function kapitelAuf(offen) {
    const pop = $("kapPop"); pop.replaceChildren();
    pop.appendChild(el("div", "kap-kopf", "Kapitel in diesem Chat"));
    kapListe.forEach((k, i) => {
      const z = el("button", "kap-zeile"); z.type = "button"; z.setAttribute("role", "menuitem");
      z.append(el("b", "", String(i + 1)), el("span", "kap-t", k.titel), el("small", "", k.t || ""));
      z.addEventListener("click", () => {
        kapitelZu();
        const n = document.querySelector(`.msg[data-id="${k.id}"]`); if (!n) return;
        n.scrollIntoView({ behavior: "smooth", block: "center" });
        n.classList.add("kap-blitz"); setTimeout(() => n.classList.remove("kap-blitz"), 1800);
      });
      pop.appendChild(z);
    });
    pop.hidden = false; $("kapBtn").setAttribute("aria-expanded", "true");
  }
  $("kapBtn").addEventListener("click", (e) => { e.stopPropagation(); if ($("kapPop").hidden) kapitelAuf(); else kapitelZu(); });
  document.addEventListener("click", (e) => { if (!$("kapPop").hidden && !e.target.closest(".kap-wrap")) kapitelZu(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("kapPop").hidden) kapitelZu(); });
  let fbZaehler = 0;
  function feedbackFormular(leiste, m, setzen) {
    const alt = leiste.parentElement.querySelector(".fb-form"); if (alt) alt.remove();
    const f = el("form", "fb-form"); f.setAttribute("aria-label", "Feedback zur Antwort");
    f.appendChild(el("b", "", "Was war nicht gut?"));
    const chips = el("div", "fb-chips"); let grund = "";
    ["Falsche Fakten", "Hat nicht nachgeschaut", "Zu lang", "Falsch verstanden", "Befehl falsch ausgeführt"].forEach((t) => {
      const c = el("button", "fb-chip", t); c.type = "button"; c.setAttribute("aria-pressed", "false");
      c.addEventListener("click", () => { const an = c.getAttribute("aria-pressed") !== "true"; c.setAttribute("aria-pressed", String(an)); });
      chips.appendChild(c);
    });
    const ta = el("textarea"); ta.rows = 2; ta.placeholder = "Optional: Was hättest du erwartet?";
    ta.setAttribute("aria-label", "Was hättest du erwartet?");
    const kid = "fbK" + (++fbZaehler);
    const kl = el("label", "fb-klabel", "Richtige Antwort – Nova merkt sich das für ähnliche Fragen"); kl.htmlFor = kid;
    const kt = el("textarea", "fb-korr"); kt.id = kid; kt.rows = 2; kt.placeholder = "z. B. „Vor Canberra war Melbourne der Regierungssitz.“";
    const knoepfe = el("div", "fb-knoepfe");
    const ab = el("button", "tool", "Abbrechen"); ab.type = "button";
    const ok = el("button", "tool pri", "Senden"); ok.type = "submit";
    knoepfe.append(ab, ok);
    f.append(chips, ta, kl, kt, knoepfe);
    ab.addEventListener("click", () => { f.remove(); send({ type: "bewertung", id: m.id, wert: "schlecht" }); });
    f.addEventListener("submit", (e) => {
      e.preventDefault();
      grund = [...chips.querySelectorAll('[aria-pressed="true"]')].map((c) => c.textContent).concat(ta.value.trim() ? [ta.value.trim()] : []).join(" · ");
      const korrektur = kt.value.trim();
      send({ type: "bewertung", id: m.id, wert: "schlecht", grund, korrektur }); f.remove();
      if (!korrektur) hinweis("Danke – das hilft, Nova zu verbessern");
    });
    leiste.after(f); ta.focus();
  }

  // ---- Markierten Text: Antworten / Vorlesen (wie bei Claude)
  let zitat = "";
  const blase = el("div", "sel-blase"); blase.hidden = true; blase.setAttribute("role", "toolbar"); blase.setAttribute("aria-label", "Markierung");
  const bAntw = el("button", "", ""); bAntw.type = "button"; bAntw.innerHTML = `<span>Antworten</span>${IC.antworten}`;
  const bVorl = el("button", "", ""); bVorl.type = "button"; bVorl.innerHTML = `<span>Vorlesen</span>${IC.vorlesen}`;
  blase.append(bAntw, el("i", "sel-trenn"), bVorl);
  document.body.appendChild(blase);
  const markierung = () => {
    const s = getSelection(); if (!s || s.isCollapsed || !s.rangeCount) return null;
    const t = s.toString().trim(); if (!t) return null;
    const r = s.getRangeAt(0); const box = r.commonAncestorContainer.nodeType === 1 ? r.commonAncestorContainer : r.commonAncestorContainer.parentElement;
    if (!box || !box.closest("#msgs .msg") || box.closest(".msg-akt, .fb-form")) return null;
    return { text: t, rect: r.getBoundingClientRect() };
  };
  function blaseZeigen() {
    const m = markierung(); if (!m) { blase.hidden = true; return; }
    blase.hidden = false; blase._text = m.text;
    const w = blase.offsetWidth, h = blase.offsetHeight;
    const x = Math.max(8, Math.min(innerWidth - w - 8, m.rect.left + m.rect.width / 2 - w / 2));
    const y = m.rect.top - h - 8 < 8 ? m.rect.bottom + 8 : m.rect.top - h - 8;
    blase.style.left = x + "px"; blase.style.top = y + "px";
  }
  document.addEventListener("mouseup", () => setTimeout(blaseZeigen, 0));
  document.addEventListener("keyup", (e) => { if (e.shiftKey || e.key === "Shift") blaseZeigen(); });
  document.addEventListener("selectionchange", () => { if (!markierung()) blase.hidden = true; });
  $("msgs").addEventListener("scroll", () => { blase.hidden = true; }, { passive: true });
  blase.addEventListener("mousedown", (e) => e.preventDefault());   // Markierung beim Klick nicht verlieren
  bVorl.addEventListener("click", () => { vorlesenStart(blase._text || ""); blase.hidden = true; getSelection().removeAllRanges(); });
  bAntw.addEventListener("click", () => {
    zitat = (blase._text || "").slice(0, 1500); blase.hidden = true; getSelection().removeAllRanges();
    zitatZeigen(); showView("chat"); $("cmd").focus();
  });
  function zitatZeigen() {
    let z = $("zitatBox");
    if (!zitat) { if (z) z.remove(); return; }
    if (!z) {
      z = el("div", "zitat-box"); z.id = "zitatBox";
      const t = el("span", "zt"), x = el("button", "zx"); x.type = "button"; x.setAttribute("aria-label", "Zitat entfernen");
      x.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
      x.addEventListener("click", () => { zitat = ""; zitatZeigen(); $("cmd").focus(); });
      z.innerHTML = IC.antworten; z.append(t, x);
      $("composer").prepend(z);
    }
    z.querySelector(".zt").textContent = zitat;
  }

  // ------------------------------------------------------------ Markdown (Tabellen, Listen, Fett, Quellen-Chips)
  const FOLD_IC = '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>';
  const escA = (t) => String(t ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  function mdInline(t, quellen) {
    let h = escA(t);
    h = h.replace(/`([^`\n]+)`/g, "<code>$1</code>");
    h = h.replace(/\*\*([^*\n]+?)\*\*/g, "<strong>$1</strong>").replace(/__([^_\n]+?)__/g, "<strong>$1</strong>");
    h = h.replace(/(^|[^*\w])\*([^*\n]+?)\*(?!\w)/g, "$1<em>$2</em>");
    h = h.replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, txt, url) => `<a class="md-link" href="${url}" data-url="${url}">${txt}</a>`);
    h = h.replace(/\s?\[(\d{1,2})\](?!\()/g, "");     // Quellen stehen als Kreise unter der Antwort, nicht im Text
    return h;
  }
  function mdBlock(text, quellen) {
    // eine angehängte Zeile „Quelle(n): [1] [2] …“ ist überflüssig – die Quellen stehen schon im Text
    const zeilen = String(text || "").replace(/\r/g, "").replace(/\n\s*(\*\*)?Quellen?:?(\*\*)?:?\s*(\[\d{1,2}\][\s,]*)+\s*$/i, "").split("\n");
    let out = "", i = 0, absatz = [];
    const absatzEnde = () => { if (absatz.length) { out += `<p>${absatz.map((z) => mdInline(z, quellen)).join("<br>")}</p>`; absatz = []; } };
    const zellen = (z) => z.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
    while (i < zeilen.length) {
      const z = zeilen[i], t = z.trim();
      if (t.startsWith("```")) {   // Codeblock mit Sprache und Kopieren-Knopf
        absatzEnde();
        const sprache = t.slice(3).trim().split(/\s+/)[0] || "Code";
        const code = []; i++;
        while (i < zeilen.length && !zeilen[i].trim().startsWith("```")) { code.push(zeilen[i]); i++; }
        i++;
        out += `<div class="md-code"><div class="md-code-kopf"><span class="md-l"><button type="button" class="md-fold fold" aria-label="Code ein- oder ausklappen" title="Ein-/ausklappen">${FOLD_IC}</button>${escA(sprache)}</span>` +
               `<button type="button" class="md-kopieren">Kopieren</button></div><pre><code>${escA(code.join("\n"))}</code></pre></div>`;
        continue;
      }
      if (t.startsWith("|") && i + 1 < zeilen.length && /^\s*\|?\s*:?-{2,}/.test(zeilen[i + 1])) {
        absatzEnde();
        const kopf = zellen(t); i += 2;
        let rows = "";
        while (i < zeilen.length && zeilen[i].trim().startsWith("|")) {
          const c = zellen(zeilen[i]);
          rows += "<tr>" + kopf.map((_, k) => `<${k === 0 ? "th scope=\"row\"" : "td"}>${mdInline(c[k] || "", quellen)}</${k === 0 ? "th" : "td"}>`).join("") + "</tr>";
          i++;
        }
        out += `<div class="md-tab"><table><thead><tr>${kopf.map((k) => `<th scope="col">${mdInline(k, quellen)}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>`;
        continue;
      }
      const hd = /^(#{1,6})\s+(.*)$/.exec(t);
      if (hd) { absatzEnde(); out += `<h4 class="md-h">${mdInline(hd[2].replace(/:$/, ""), quellen)}</h4>`; i++; continue; }
      if (/^([-*•])\s+/.test(t) || /^\d+[.)]\s+/.test(t)) {
        absatzEnde();
        const ol = /^\d/.test(t); let items = "";
        while (i < zeilen.length && (ol ? /^\s*\d+[.)]\s+/ : /^\s*[-*•]\s+/).test(zeilen[i])) {
          items += `<li>${mdInline(zeilen[i].trim().replace(/^([-*•]|\d+[.)])\s+/, ""), quellen)}</li>`; i++;
        }
        out += ol ? `<ol>${items}</ol>` : `<ul>${items}</ul>`;
        continue;
      }
      if (!t) { absatzEnde(); i++; continue; }
      absatz.push(t); i++;
    }
    absatzEnde();
    return out;
  }
  const istMarkdown = (t) => /(^|\n)\s*(\||#{1,6}\s|[-*•]\s|\d+[.)]\s|```)|\*\*[^*]+\*\*|(^|[^*\w])\*[^*\s][^*\n]*\*(?!\w)|\[\d{1,2}\]|`[^`\n]+`/.test(t || "");
  function textKnoten(m) {
    if (!istMarkdown(m.text)) return el("p", "", m.text);
    const d = el("div", "md"); d.innerHTML = mdBlock(m.text, m.quellen || []);
    d.querySelectorAll(".md-fold").forEach((f) => f.addEventListener("click", () => f.closest(".md-code").classList.toggle("zu")));
    d.querySelectorAll(".md-kopieren").forEach((k) => k.addEventListener("click", async () => {
      const code = k.closest(".md-code").querySelector("code").textContent;
      try { await navigator.clipboard.writeText(code); }
      catch (e) {
        const ta = document.createElement("textarea"); ta.value = code; document.body.appendChild(ta);
        ta.select(); document.execCommand("copy"); ta.remove();
      }
      k.textContent = "Kopiert"; setTimeout(() => { k.textContent = "Kopieren"; }, 1500);
    }));
    d.querySelectorAll("a[data-url]").forEach((a) => {
      a.rel = "noopener";
      a.addEventListener("click", (e) => { e.preventDefault(); linkOeffnen(a.dataset.url); });
    });
    return d;
  }

  function addChat(m, quiet) {
    if (m.role !== "user") bildPlatzhalter(null);
    let node;
    if (m.akt && !document.querySelector(`.akt[data-id="${m.akt.id}"]`)) $("msgs").appendChild(aktZeile(m.akt));
    if (m.role === "user") {
      node = el("div", "msg user");
      if (m.anhaenge && m.anhaenge.length) node.appendChild(anhangKarten(m.anhaenge));
      const zt = /^> ([\s\S]*?)\n\n([\s\S]*)$/.exec(m.text || "");
      if (zt) {
        const p = el("p"); p.append(el("span", "zitat", zt[1].replace(/\n> /g, "\n")), document.createTextNode(zt[2]));
        node.appendChild(p);
      } else node.appendChild(el("p", "", m.text));
      node.appendChild(aktionsLeiste(m, true));
      if ($("title").textContent === "Neuer Chat") $("title").textContent = m.text.length > 60 ? m.text.slice(0, 57) + " …" : m.text;
    } else {
      node = el("div", "msg bot");
      const body = el("div", "body");
      const tk = textKnoten(m);
      body.appendChild(tk);
      if (m.bilder && m.bilder.length) body.appendChild(bilderLeiste(m.bilder));
      if (m.frage) body.appendChild(frageKnoepfe(m.frage));
      if (m.ki) { const c = el("div", "ki-chip ki-" + m.ki.toLowerCase()); c.append(el("i"), document.createTextNode(`Antwort von ${m.ki}`)); c.title = `Diese Antwort kam von ${m.ki} (Cloud), nicht vom lokalen Nova-Modell.`; body.appendChild(c); }
      body.appendChild(aktionsLeiste(m, false));
      node.appendChild(body);
    }
    if (m.id) node.dataset.id = m.id;
    if (m.role !== "user") { document.querySelectorAll(".msg.bot.letzte").forEach((x) => x.classList.remove("letzte")); node.classList.add("letzte"); }
    $("msgs").appendChild(node);
    if (m.akt && m.bilder && m.bilder.length) aktThumbs(m.akt.id, m.bilder);
    if (!quiet) { setEmpty(); scrollDown(); send({ type: "library" }); }   // auch bei der ersten Frage: Chat sofort links in der Liste
  }
  function aktThumbs(id, bilder) {
    const kopf = document.querySelector(`.akt[data-id="${id}"] .akt-kopf`); if (!kopf || kopf.querySelector(".akt-thumbs")) return;
    const box = el("span", "akt-thumbs");
    bilder.slice(0, 3).forEach((b) => { const i = el("img"); i.src = b.url || "/api/bild/" + encodeURIComponent(b.datei); i.alt = ""; i.loading = "lazy"; i.onerror = () => i.remove(); box.appendChild(i); });
    kopf.classList.add("mit-thumbs");
    kopf.insertBefore(box, kopf.querySelector(".akt-pf"));
  }

  // ------------------------------------------------------------ Anhänge (Dateien im Chat)
  const ANH_ART = (name) => {
    const e = (name.split(".").pop() || "").toLowerCase();
    if (e === "pdf") return "PDF";
    if (["doc", "docx"].includes(e)) return "Word";
    if (["xls", "xlsx", "xlsm", "csv", "tsv"].includes(e)) return e === "csv" || e === "tsv" ? "CSV" : "Excel";
    if (["ppt", "pptx"].includes(e)) return "PowerPoint";
    if (["png", "jpg", "jpeg", "webp", "gif", "bmp"].includes(e)) return "Bild";
    return e ? e.toUpperCase() : "Datei";
  };
  const groesseText = (b) => b == null ? "" : b > 1048576 ? `${(b / 1048576).toFixed(1).replace(".", ",")} MB` : `${Math.max(1, Math.round(b / 1024))} KB`;
  const ANH_IC = '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/></svg>';
  function anhangKarten(liste) {
    const box = el("div", "anh-karten");
    liste.forEach((a) => {
      if (a.bild) {
        const b = el("button", "anh-bild"); b.type = "button"; b.setAttribute("aria-label", `Bild ${a.name} groß anzeigen`);
        const img = el("img"); img.src = `/api/anhang/${a.id}`; img.alt = a.name; img.loading = "lazy";
        b.appendChild(img);
        b.addEventListener("click", () => bildGross(`/api/anhang/${a.id}`, a.name, () => bildOeffnen({ url: `/api/anhang/${a.id}`, prompt: a.name, datei: a.name, web: true })));
        box.appendChild(b);
      } else {
        const k = el("div", "anh-karte");
        const ic = el("span", "anh-ic"); ic.innerHTML = ANH_IC;
        const t = el("span", "anh-t"); t.append(el("b", "", a.name), el("small", "", `${ANH_ART(a.name)} · ${groesseText(a.groesse)}`));
        k.append(ic, t); box.appendChild(k);
      }
    });
    return box;
  }

  // ------------------------------------------------------------ Code
  const KW = /\b(local|function|end|if|then|else|elseif|for|while|do|return|in|and|or|not|nil|true|false|break|repeat|until|const|let|var)\b/g;
  const esc = (t) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  function highlight(code, path) {
    if (!/\.(lua|js)$/.test(path)) return esc(code);
    const re = /(--\[\[[\s\S]*?\]\]|--[^\n]*|\/\/[^\n]*|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`[^`]*`)/g;
    const plain = (t) => esc(t).replace(KW, '<span class="kw">$1</span>').replace(/\b(\d+\.?\d*)\b/g, '<span class="num">$1</span>');
    let out = "", last = 0, mm;
    while ((mm = re.exec(code))) {
      out += plain(code.slice(last, mm.index));
      const tok = mm[0];
      out += `<span class="${tok.startsWith("--") || tok.startsWith("//") ? "com" : "str"}">${esc(tok)}</span>`;
      last = mm.index + tok.length;
    }
    return out + plain(code.slice(last));
  }

  function codeCard(m) {
    const card = el("figure", "code-card zu");
    card.style.margin = "0";
    const head = el("div", "code-head");
    const fold = el("button", "fold"); fold.type = "button"; fold.setAttribute("aria-label", "Codefenster ein- oder ausklappen"); fold.title = "Ein-/ausklappen"; fold.innerHTML = FOLD_IC;
    fold.addEventListener("click", () => card.classList.toggle("zu"));
    const tabs = el("div", "tabs"); tabs.setAttribute("role", "tablist"); tabs.setAttribute("aria-label", "Dateien");
    const acts = el("div", "acts");
    const copy = el("button", "", "Kopieren"); copy.type = "button";
    const open = el("button", "", "Ordner öffnen"); open.type = "button";
    const vor = el("button", "", "Vorschau"); vor.type = "button"; vor.title = "Datei im Vorschaufenster öffnen";
    acts.append(vor, copy, open);
    head.append(fold, tabs, acts);
    card.appendChild(head);
    if (m.summary || (m.warnings && m.warnings.length)) {
      const info = el("div", "code-info");
      const t = el("div"); t.appendChild(el("b", "", m.title)); if (m.summary) t.append(" – " + m.summary);
      info.appendChild(t);
      if (m.warnings && m.warnings.length) {
        const ul = el("ul");
        m.warnings.forEach((w) => ul.appendChild(el("li", "", w)));
        info.appendChild(ul);
      }
      card.appendChild(info);
    }
    const pre = el("pre"); const codeEl = el("code"); pre.appendChild(codeEl); card.appendChild(pre);
    let cur = 0;
    const show = (i) => {
      cur = i;
      codeEl.innerHTML = highlight(m.files[i].code, m.files[i].path);
      [...tabs.children].forEach((b, j) => b.setAttribute("aria-selected", j === i ? "true" : "false"));
    };
    m.files.forEach((f, i) => {
      const b = el("button", "", f.path); b.type = "button"; b.setAttribute("role", "tab");
      b.addEventListener("click", () => show(i));
      tabs.appendChild(b);
    });
    copy.addEventListener("click", async () => {
      const txt = m.files[cur].code;
      try { await navigator.clipboard.writeText(txt); }
      catch { const ta = document.createElement("textarea"); ta.value = txt; document.body.appendChild(ta); ta.select(); document.execCommand("copy"); ta.remove(); }
      copy.textContent = "Kopiert ✓"; setTimeout(() => { copy.textContent = "Kopieren"; }, 1500);
    });
    open.addEventListener("click", () => send({ type: "open_folder", path: m.folder }));
    open.hidden = !m.folder;
    vor.addEventListener("click", () => {
      const f = m.files[cur]; if (!f) return;
      const ordner = (m.folder || "").replace(/[\\/]+$/, "");
      const ent = ordner && m.title && ordner.split(/[\\/]/).pop() === m.title ? m.title : null;
      vsOeffnen({ name: f.path.split("/").pop(), pfad: f.path, entwurf: ent, folder: m.folder || null, inhalt: f.code, alle: m.files.map((x) => x.path) });
    });
    if (m.files.length) show(0);
    return card;
  }

  const DL_IC = '<svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><path d="M3.5 7a2 2 0 0 1 2-2h4l2 2.5h7a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/></svg>';
  function dateiKarte(m) {
    const k = el("div", "dl-karte");
    const ic = el("span", "dl-ic"); ic.innerHTML = ANH_IC;
    const t = el("span", "dl-t"); t.append(el("b", "", m.title || "Dateien"), el("small", "", `${m.files.length} ${m.files.length === 1 ? "Datei" : "Dateien"} · liegt lokal auf deinem PC`));
    const b = el("button", "dl-alle"); b.type = "button"; b.innerHTML = DL_IC + "<span>Ordner öffnen</span>";
    b.addEventListener("click", () => send({ type: "open_folder", path: m.folder }));
    k.append(ic, t, b);
    return k;
  }
  function codeMsg(m) {
    const wrap = el("div", "msg code");
    wrap.id = "code" + (++codeCount);
    if (m.folder && m.files && m.files.length) wrap.appendChild(dateiKarte(m));
    wrap.appendChild(codeCard(m));
    if (["Gemini", "Groq", "Claude"].includes(m.ki)) {
      const c = el("div", "ki-chip ki-erstellt ki-" + m.ki.toLowerCase()); c.append(el("i"), document.createTextNode(`Erstellt mit ${m.ki}`));
      c.title = `Diesen Entwurf hat ${m.ki} (Cloud) geschrieben, nicht das lokale Nova-Modell.`;
      wrap.appendChild(c);
    }
    $("navCode").hidden = false;
    $("navCode").onclick = () => { showView("chat"); wrap.scrollIntoView({ behavior: "smooth", block: "start" }); };
    return wrap;
  }

  function addCode(m) {
    $("msgs").appendChild(codeMsg(m));
    setEmpty();
    scrollDown();
  }

  function renderChat(chat, codes) {
    $("msgs").innerHTML = ""; codeCount = 0; $("navCode").hidden = true; $("title").textContent = "Neuer Chat";
    const cs = (codes || []).slice().sort((a, b) => (a.pos || 0) - (b.pos || 0));
    let ci = 0;
    chat.forEach((m, i) => {
      if (m.akt) $("msgs").appendChild(aktZeile(m.akt));
      while (ci < cs.length && (cs[ci].pos || 0) <= i) $("msgs").appendChild(codeMsg(cs[ci++]));
      addChat(m, true);
    });
    while (ci < cs.length) $("msgs").appendChild(codeMsg(cs[ci++]));
    setEmpty();
    scrollDown();
  }

  // ------------------------------------------------------------ Stimmen
  let stimmen = null, stimmeFilter = "w", probeLaeuft = null;
  const PLAY = '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 5l12 7-12 7z" fill="currentColor"/></svg>';
  function stimmeInfo(text, fehler) {
    const p = $("stimmeInfo"); p.textContent = text || ""; p.hidden = !text; p.classList.toggle("fehler", !!fehler);
    clearTimeout(p._t); if (text && !fehler) p._t = setTimeout(() => { p.hidden = true; }, 6000);
    if (fehler || /gespeichert|bereit/.test(text || "")) probeLaeuft = null;
  }
  function stimmeKarte(v, engine) {
    const w = stimmen.wahl, aktiv = w.engine === engine && w[engine] === v.id;
    const c = el("div", "st" + (aktiv ? " aktiv" : ""));
    const nm = el("div", "st-name"); nm.append(el("b", "", v.name), el("span", "st-g", v.g === "w" ? "weiblich" : "männlich"));
    const info = engine === "piper" ? `${v.info} · ${v.installiert ? "installiert" : `Download ca. ${v.mb} MB`}` : v.region;
    c.append(nm, el("small", "", info));
    const pct = stimmen.laden && stimmen.laden[v.id];
    if (pct != null) { const bar = el("div", "st-bar"); const i = el("i"); i.style.setProperty("--p", pct + "%"); bar.appendChild(i); c.appendChild(bar); }
    const k = el("div", "st-knoepfe");
    const nichtBereit = engine === "edge" && !stimmen.edge_ok;
    const probe = el("button"); probe.type = "button"; probe.innerHTML = PLAY + (probeLaeuft === v.id ? "Spielt …" : "Probehören");
    probe.disabled = nichtBereit || pct != null; probe.setAttribute("aria-label", `${v.name} probehören`);
    probe.addEventListener("click", () => { probeLaeuft = v.id; renderStimmen(stimmen); send({ type: "stimme_probe", engine, id: v.id }); setTimeout(() => { if (probeLaeuft === v.id) { probeLaeuft = null; renderStimmen(stimmen); } }, 9000); });
    const wahl = el("button", aktiv ? "ist" : "waehl", aktiv ? "Aktiv" : "Auswählen"); wahl.type = "button";
    wahl.disabled = aktiv || nichtBereit || pct != null;
    wahl.addEventListener("click", () => { send({ type: "stimme_setzen", engine, id: v.id }); });
    k.append(probe, wahl); c.appendChild(k);
    if (engine === "piper" && w.engine === "edge") {
      const istErsatz = w.piper === v.id;
      if (istErsatz) nm.appendChild(el("span", "st-g ersatz", "Ersatz offline"));
      else {
        const ers = el("button", "st-ersatz", "Als Ersatz ohne Internet nutzen"); ers.type = "button"; ers.disabled = pct != null;
        ers.addEventListener("click", () => send({ type: "stimme_ersatz", engine: "piper", id: v.id }));
        c.appendChild(ers);
      }
    }
    return c;
  }
  function renderStimmen(m) {
    stimmen = m;
    const w = m.wahl, filt = (v) => stimmeFilter === "alle" || v.g === stimmeFilter;
    const akt = w.engine === "edge" ? (m.edge.find((v) => v.id === w.edge) || { name: w.edge }) : (m.piper.find((v) => v.id === w.piper) || { name: w.piper });
    const ers = m.piper.find((v) => v.id === w.piper);
    $("stimmeAktiv").textContent = `${akt.name} (${w.engine === "edge" ? "Microsoft" : "lokal"})` + (w.engine === "edge" && ers ? ` · ohne Internet: ${ers.name}` : "");
    if (document.activeElement !== $("stimmeTempo")) { $("stimmeTempo").value = w.tempo || 1; }
    $("stimmeTempoV").textContent = Number($("stimmeTempo").value).toLocaleString("de-DE", { minimumFractionDigits: 2 }) + "×";
    $("stimmeInstall").hidden = m.edge_ok;
    $("stimmeInstallBtn").disabled = !!m.installiert_gerade;
    $("stimmeInstallBtn").textContent = m.installiert_gerade ? "Installiere …" : "Jetzt installieren";
    const e = $("stimmeEdge"); e.innerHTML = ""; m.edge.filter(filt).forEach((v) => e.appendChild(stimmeKarte(v, "edge")));
    const p = $("stimmePiper"); p.innerHTML = ""; m.piper.filter(filt).forEach((v) => p.appendChild(stimmeKarte(v, "piper")));
  }
  tabs("stimmeFilter", (t) => { stimmeFilter = t; if (stimmen) renderStimmen(stimmen); });
  $("stimmeTempo").addEventListener("input", () => { $("stimmeTempoV").textContent = Number($("stimmeTempo").value).toLocaleString("de-DE", { minimumFractionDigits: 2 }) + "×"; });
  $("stimmeTempo").addEventListener("change", () => send({ type: "stimme_tempo", tempo: +$("stimmeTempo").value }));
  $("stimmeInstallBtn").addEventListener("click", () => send({ type: "stimme_installieren" }));

  // ------------------------------------------------------------ Bilder-Tab (Einrichten + Galerie)
  const PHASE = { pakete: "Schritt 1 von 2 · Programme", modell: "Schritt 2 von 2 · Bildmodell", malen: "Malt gerade" };
  function renderBilder(m) {
    bildOrdner = m.ordner || bildOrdner;
    bildPlatzhalter(m.job);
    const job = m.job, setup = job && job.phase !== "malen";
    const kopf = $("bildKopf"); kopf.innerHTML = "";
    const txt = el("div", "bk-t");
    if (m.stufe === "bereit") {
      txt.append(el("b", "", "Bereit"), el("small", "", "Sag einfach „Mal mir …“ oder „Erstell ein Bild von …“. Nova malt lokal auf deiner Grafikkarte, ohne Internet."));
    } else if (setup) {
      txt.append(el("b", "", PHASE[job.phase] || "Wird eingerichtet"), el("small", "", job.text || ""));
    } else {
      txt.append(el("b", "", "Noch nicht eingerichtet"),
        el("small", "", `Einmalig werden PyTorch (ca. 3 GB) und das Bildmodell Z-Image-Turbo (ca. ${m.groesse_gb} GB) heruntergeladen. Danach malt Nova komplett offline. Das dauert je nach Leitung 10 bis 40 Minuten – Nova kannst du währenddessen normal benutzen.`));
    }
    kopf.appendChild(txt);
    if (m.stufe !== "bereit") {
      const b = el("button", "tool pri", setup ? "Läuft …" : m.fehler ? "Erneut versuchen" : "Einrichten"); b.type = "button"; b.disabled = !!setup;
      b.addEventListener("click", () => { b.disabled = true; b.textContent = "Startet …"; send({ type: "bild_einrichten" }); });
      kopf.appendChild(b);
    } else if (m.galerie.length) {
      const b = el("button", "tool", "Ordner öffnen"); b.type = "button";
      b.addEventListener("click", () => send({ type: "bild_ordner" }));
      kopf.appendChild(b);
    }
    if (job && job.prozent != null) {
      const bar = el("div", "st-bar bk-bar"), i = el("i"); i.style.setProperty("--p", job.prozent + "%"); bar.appendChild(i); kopf.appendChild(bar);
    }
    $("bildFehler").textContent = m.fehler || ""; $("bildFehler").hidden = !m.fehler;
    const g = $("bildGalerie"); g.innerHTML = "";
    $("bildGalTitel").hidden = !m.galerie.length;
    m.galerie.forEach((b) => {
      const k = el("button", "gal-k"); k.type = "button"; k.title = b.wunsch || b.prompt;
      const img = el("img"); img.src = b.url; img.alt = b.prompt || "Gemaltes Bild"; img.loading = "lazy";
      k.append(img, el("span", "", b.wunsch || b.prompt));
      k.addEventListener("click", () => bildOeffnen(b));
      g.appendChild(k);
    });
  }

  // ------------------------------------------------------------ Klima (Daikin über Onecta-Cloud)
  let klima = null;
  const klWarte = new Map();   // id -> Timer: Temperatur erst nach 1,5 s Ruhe senden (spart Daikin-Anfragen)
  const KL_MODI = [["heating", "Heizen"], ["cooling", "Kühlen"], ["auto", "Auto"], ["dry", "Trocknen"], ["fanOnly", "Lüften"]];
  const grad = (v, st = 1) => v == null ? "–" : Number(v).toLocaleString("de-DE", { minimumFractionDigits: st, maximumFractionDigits: st });
  function klimaInfo(text, fehler) {
    const p = $("klimaInfo"); p.textContent = text || ""; p.hidden = !text; p.classList.toggle("fehler", !!fehler);
    clearTimeout(p._t); if (text && !fehler) p._t = setTimeout(() => { p.hidden = true; }, 8000);
  }
  function klimaSenden(g, werte) { send({ type: "klima_set", id: g.id, ...werte }); }
  function klimaKarte(g) {
    const c = el("div", `kl ${g.modus || ""}` + (g.an ? " an" : "") + (g.online ? "" : " offline"));
    const kopf = el("div", "kl-kopf"), nm = el("div", "kl-name");
    const b = el("b", "", g.name); b.title = "Klicken zum Umbenennen";
    b.addEventListener("click", () => {
      if (b.isContentEditable) return;
      b.contentEditable = "true"; b.focus(); document.getSelection().selectAllChildren(b);
      const fertig = (speichern) => {
        b.contentEditable = "false"; const n = b.textContent.trim();
        if (speichern && n && n !== g.name) { g.name = n; send({ type: "klima_raum", ip: g.ip, name: n }); } else b.textContent = g.name;
      };
      b.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); fertig(true); } if (e.key === "Escape") fertig(false); };
      b.onblur = () => fertig(true);
    });
    nm.append(b, el("small", "", g.online ? (g.an ? g.modus_name : "Aus") : "Offline"));
    const sw = el("button", "sw"); sw.type = "button"; sw.setAttribute("role", "switch"); sw.setAttribute("aria-checked", String(g.an));
    sw.setAttribute("aria-label", `${g.name} ${g.an ? "ausschalten" : "einschalten"}`); sw.disabled = !g.online;
    sw.addEventListener("click", () => { g.an = !g.an; renderKlima(klima); klimaSenden(g, { an: g.an }); });
    kopf.append(nm, sw);
    const ist = el("div", "kl-ist"); ist.append(el("b", "", `${grad(g.raum_temp)} °C`), el("span", "", "im Raum"));
    const soll = el("div", "kl-soll");
    soll.appendChild(el("span", "lab", "Soll"));
    const minus = el("button", "", "−"), plus = el("button", "", "+"), out = el("output", "", g.soll_einstellbar ? `${grad(g.soll)} °C` : "–");
    minus.type = plus.type = "button"; minus.setAttribute("aria-label", `${g.name} kühler`); plus.setAttribute("aria-label", `${g.name} wärmer`);
    out.setAttribute("aria-live", "polite");
    const st = g.soll_schritt || 0.5;
    const stellen = (d) => {
      g.soll = Math.min(g.soll_max ?? 32, Math.max(g.soll_min ?? 10, Math.round(((g.soll ?? 21) + d) / st) * st));
      out.textContent = `${grad(g.soll)} °C`; out.classList.add("wartet");
      clearTimeout(klWarte.get(g.id));
      klWarte.set(g.id, setTimeout(() => { klWarte.delete(g.id); out.classList.remove("wartet"); klimaSenden(g, { temperatur: g.soll }); }, 1500));
    };
    minus.disabled = plus.disabled = !g.soll_einstellbar || !g.online;
    minus.addEventListener("click", () => stellen(-st)); plus.addEventListener("click", () => stellen(st));
    soll.append(minus, out, plus);
    const modi = el("div", "kl-modi"); modi.setAttribute("role", "group"); modi.setAttribute("aria-label", "Modus");
    KL_MODI.filter(([k]) => !g.modi?.length || g.modi.includes(k)).forEach(([k, lab]) => {
      const m = el("button", "", lab); m.type = "button"; m.setAttribute("aria-pressed", String(g.an && g.modus === k)); m.disabled = !g.online;
      m.addEventListener("click", () => { g.modus = k; g.modus_name = lab; g.an = true; renderKlima(klima); klimaSenden(g, { modus: k, an: true }); });
      modi.appendChild(m);
    });
    const unten = el("div", "kl-unten");
    const sel = el("select"); sel.setAttribute("aria-label", `Lüfter ${g.name}`); sel.disabled = !g.online;
    [["auto", "Auto"], ["leise", "Leise"], ...Array.from({ length: g.luefter_stufen || 5 }, (_, i) => [`Stufe ${i + 1}`, `Stufe ${i + 1}`])].forEach(([v, l]) => {
      const o = el("option", "", l); o.value = v; if (String(g.luefter).toLowerCase() === v.toLowerCase()) o.selected = true; sel.appendChild(o);
    });
    sel.addEventListener("change", () => { g.luefter = sel.value; klimaSenden(g, { luefter: sel.value }); });
    unten.append(el("span", "", "Lüfter"), sel);
    if (g.aussen_temp != null) unten.append(el("span", "", `· außen ${grad(g.aussen_temp)} °C`));
    c.append(kopf, ist, soll, modi, unten);
    return c;
  }
  // ------------------------------------------------------------ Anker Solarbank
  function sbWert(label, wert, unter, klasse = "") {
    const c = el("div", "sb-w " + klasse);
    c.append(el("span", "sb-l", label));
    const b = el("b", "", wert); c.append(b);
    if (unter) c.append(el("small", "", unter));
    return c;
  }
  function renderSolarbank(m) {
    anker = m;
    const body = $("sbBody"); body.innerHTML = "";
    $("sbEditTxt").textContent = m.eingerichtet ? "Konto" : "Verbinden";
    $("sbEdit").classList.toggle("pri", !m.eingerichtet);
    $("sbAbmelden").hidden = !m.eingerichtet;
    $("sbStand").textContent = m.job || (m.stand ? `Stand ${m.stand}` : "");
    $("sbFehler").textContent = m.fehler || ""; $("sbFehler").hidden = !m.fehler;
    $("sbOk").disabled = !!m.job; $("sbOk").textContent = m.job ? "Verbinde …" : "Verbinden";
    if (m.email && !$("sbMail").value) $("sbMail").value = m.email;
    if (m.land) $("sbLand").value = m.land;
    $("sbPass").placeholder = m.passwort_gespeichert ? "gespeichert – leer lassen" : "";
    if (!m.eingerichtet) {
      body.appendChild(el("p", "sb-leer", m.job ? m.job : "Verbinde deine Anker Solarbank, um Akkustand, Solarleistung und Laden/Entladen hier und im Leistungsfluss zu sehen."));
      return;
    }
    if (!m.verbunden) { body.appendChild(el("p", "sb-leer", m.job || (m.fehler ? "Keine Daten." : "Lade Daten aus der Anker-Cloud …"))); return; }
    if (!m.fehler && !m.job) { $("sbForm").hidden = true; $("sbEdit").setAttribute("aria-expanded", "false"); }
    const d = m.daten, soc = d.soc;
    const akku = el("div", "sb-akku");
    const ring = el("div", "sb-ring"); ring.style.setProperty("--p", (soc ?? 0) + "%");
    ring.setAttribute("role", "img"); ring.setAttribute("aria-label", `Akku ${soc ?? "unbekannt"} Prozent`);
    ring.appendChild(el("b", "", soc != null ? `${soc} %` : "–"));
    const info = el("div", "sb-ainfo");
    info.append(el("span", "sb-l", d.name || "Solarbank"));
    const zustand = d.akku_w > 4 ? `Lädt mit ${watt(d.akku_w)}` : d.akku_w < -4 ? `Entlädt mit ${watt(-d.akku_w)}` : "Ruht";
    info.append(el("b", "sb-zst " + (d.akku_w > 4 ? "laed" : d.akku_w < -4 ? "entl" : ""), zustand));
    if (d.kapazitaet_wh && soc != null) info.append(el("small", "", `ca. ${(d.kapazitaet_wh * soc / 100 / 1000).toLocaleString("de-DE", { maximumFractionDigits: 1 })} von ${(d.kapazitaet_wh / 1000).toLocaleString("de-DE", { maximumFractionDigits: 1 })} kWh`));
    akku.append(ring, info);
    const werte = el("div", "sb-werte");
    werte.append(
      sbWert("Solar", d.solar_w != null ? watt(d.solar_w) : "–", "von den Modulen", "sol"),
      sbWert("Ins Haus", d.ausgang_w != null ? watt(d.ausgang_w) : "–", "Ausgang zum Wechselrichter"),
    );
    body.append(akku, werte);
    renderFlow();
  }
  $("sbEdit").addEventListener("click", () => {
    const f = $("sbForm"); f.hidden = !f.hidden; $("sbEdit").setAttribute("aria-expanded", String(!f.hidden));
    if (!f.hidden) $("sbMail").focus();
  });
  $("sbAbbr").addEventListener("click", () => { $("sbForm").hidden = true; $("sbEdit").setAttribute("aria-expanded", "false"); });
  $("sbForm").addEventListener("submit", (e) => {
    e.preventDefault();
    send({ type: "anker_zugang", email: $("sbMail").value.trim(), passwort: $("sbPass").value, land: $("sbLand").value });
    $("sbPass").value = "";
    $("sbOk").disabled = true; $("sbOk").textContent = "Verbinde …";
  });
  $("sbAbmelden").addEventListener("click", () => { send({ type: "anker_abmelden" }); $("sbForm").hidden = true; });

  function renderKlima(m) {
    klima = m;
    const grid = $("klimaGrid"); grid.innerHTML = "";
    $("klimaSetup").hidden = m.verbunden;
    $("klimaRefresh").hidden = !m.verbunden;
    $("klimaStand").textContent = m.verbunden && m.stand ? `Stand ${m.stand}` : "";
    if (!m.verbunden) {
      if (m.client_id && !$("klimaId").value) $("klimaId").value = m.client_id;
      $("klimaSecret").placeholder = m.secret_gespeichert ? "gespeichert – leer lassen" : "";
      if (m.redirect && document.activeElement !== $("klimaRedirect")) $("klimaRedirect").value = m.redirect;
      $("klimaFuss").hidden = true;
      return;
    }
    (m.geraete || []).forEach((g) => grid.appendChild(klimaKarte(g)));
    if (!m.geraete.length) grid.appendChild(el("p", "tk-leer", m.fehler || "Noch keine Daten – Abfrage läuft …"));
    const f = $("klimaFuss"); f.hidden = false; f.innerHTML = "";
    f.append(`Daikin-Anfragen heute: ${m.benutzt} von ${m.limit}` + (m.intervall_min ? ` · Abfrage alle ${m.intervall_min} min` : " · Budget fast aufgebraucht – nur noch Befehle") + " · ");
    const ab = el("button", "", "Verbindung trennen"); ab.type = "button";
    ab.addEventListener("click", () => { if (ab.dataset.sicher) { send({ type: "klima_abmelden" }); } else { ab.dataset.sicher = "1"; ab.textContent = "Wirklich trennen?"; } });
    f.appendChild(ab);
    if (m.fehler) klimaInfo(m.fehler, true);
  }
  $("klimaPortal").addEventListener("click", () => linkOeffnen("https://developer.cloud.daikineurope.com"));
  $("klimaKopie").addEventListener("click", async () => {
    const t = $("klimaRedirect").value.trim();
    try { await navigator.clipboard.writeText(t); } catch (e) { const a = el("textarea"); a.value = t; document.body.appendChild(a); a.select(); document.execCommand("copy"); a.remove(); }
    hinweis("Redirect URI kopiert");
  });
  $("klimaLogin").addEventListener("click", () => {
    const id = $("klimaId").value.trim(), sec = $("klimaSecret").value.trim();
    const gespeichert = klima && klima.secret_gespeichert && id === klima.client_id;
    if (!id || (!sec && !gespeichert)) { klimaInfo("Bitte Client ID und Client Secret eintragen.", true); return; }
    send({ type: "klima_zugang", client_id: id, client_secret: sec, redirect: $("klimaRedirect").value.trim() });
  });
  $("klimaVerbinden").addEventListener("click", () => {
    const v = $("klimaCode").value.trim();
    if (!v) { klimaInfo("Bitte die Adresse aus der Adresszeile einfügen.", true); return; }
    klimaInfo("Verbinde mit Daikin …"); send({ type: "klima_code", eingabe: v }); $("klimaCode").value = "";
  });
  $("klimaRefresh").addEventListener("click", () => { klimaInfo("Frage Daikin ab …"); send({ type: "klima_aktualisieren" }); });

  // ------------------------------------------------------------ Tarifkosten
  let tarif = null;
  const zahlDe = (n, st = 2) => Number(n).toLocaleString("de-DE", { minimumFractionDigits: st, maximumFractionDigits: st });
  const TK_IC = {
    abrechnung: '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M12.5 10.5v7M14.5 12h-3a1.2 1.2 0 0 0 0 2.5h2a1.2 1.2 0 0 1 0 2.5h-3"/></svg>',
    kalender: '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/></svg>',
  };
  function renderTarif(m) {
    tarif = m;
    const grid = $("tarifGrid"); grid.innerHTML = "";
    const e = m.einstellungen || {};
    const mitPreis = !!e.arbeitspreis;
    $("tarifEditTxt").textContent = mitPreis ? "Tarif" : "Strompreis eintragen";
    $("tarifEdit").classList.toggle("pri", !mitPreis);
    if (!m.seit) { grid.appendChild(el("p", "tk-leer", "Noch keine Verbrauchsdaten – Nova zeichnet ab jetzt jede Minute auf.")); return; }
    m.karten.forEach((k) => {
      const c = el("div", "tk");
      const w = el("div", "tk-wert");
      if (mitPreis && k.kosten != null) {
        w.append(el("b", "", zahlDe(k.kosten)), el("span", "eur", "€"), el("span", "kwh", `/ ${zahlDe(k.kwh)} kWh`));
      } else {
        w.append(el("b", "", zahlDe(k.kwh)), el("span", "eur", "kWh"));
      }
      const f = el("div", "tk-fuss");
      f.insertAdjacentHTML("beforeend", k.id === "abrechnung" ? TK_IC.abrechnung : TK_IC.kalender);
      const lab = el("span", "lab", k.label); if (k.teilweise) lab.appendChild(el("span", "teil", " · Teilweise"));
      lab.title = `${k.label} seit ${k.seit}` + (k.teilweise ? " – noch nicht vollständig aufgezeichnet" : "");
      f.appendChild(lab);
      if (k.prozent != null) {
        const p = k.prozent;
        const b = el("span", "tk-badge " + (p >= 2 ? "mehr" : p <= -2 ? "weniger" : "gleich"), (p > 0 ? "+" : p < 0 ? "−" : "±") + Math.abs(p) + " %");
        b.title = `Vergleich: ${zahlDe(k.vergleich_kwh)} kWh im gleichen Zeitraum davor`;
        f.appendChild(b);
      }
      c.setAttribute("aria-label", `${k.label}: ${mitPreis && k.kosten != null ? zahlDe(k.kosten) + " Euro, " : ""}${zahlDe(k.kwh)} kWh` + (k.prozent != null ? `, ${k.prozent > 0 ? "plus" : "minus"} ${Math.abs(k.prozent)} Prozent` : ""));
      c.append(w, f);
      grid.appendChild(c);
    });
  }
  const ct = (eur) => eur == null ? "" : zahlDe(eur * 100, eur * 100 % 1 ? 2 : 0).replace(/,00$/, "");
  function tarifFormAuf(auf) {
    $("tarifForm").hidden = !auf; $("tarifEdit").setAttribute("aria-expanded", String(auf));
    if (!auf) return;
    const e = (tarif && tarif.einstellungen) || {};
    $("tfPreis").value = ct(e.arbeitspreis); $("tfEinsp").value = ct(e.einspeiseverguetung);
    $("tfGrund").value = e.grundpreis_monat == null ? "" : zahlDe(e.grundpreis_monat).replace(/,00$/, "");
    $("tfStart").value = e.abrechnung_start || "";
    $("tfPreis").focus();
  }
  $("tarifEdit").addEventListener("click", () => tarifFormAuf($("tarifForm").hidden));
  $("tfAbbr").addEventListener("click", () => tarifFormAuf(false));
  $("tarifInfo").addEventListener("click", () => { const p = $("tarifErkl"); p.hidden = !p.hidden; $("tarifInfo").setAttribute("aria-expanded", String(!p.hidden)); });
  $("tarifForm").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const zuEur = (v) => { v = v.trim().replace(",", "."); return v === "" ? "" : isNaN(+v) ? "x" : String(+v / 100); };
    send({ type: "tarif_set", werte: {
      arbeitspreis: zuEur($("tfPreis").value), einspeiseverguetung: zuEur($("tfEinsp").value),
      grundpreis_monat: $("tfGrund").value.trim().replace(",", "."), abrechnung_start: $("tfStart").value } });
    tarifFormAuf(false);
    hinweis("Tarif gespeichert");
  });

  // ------------------------------------------------------------ Seitenleiste einklappen (Strg+B)
  function seiteZu(zu, merken = true) {
    const side = $("side"); if (!side) return;
    side.classList.toggle("zu", zu);
    const b = $("sideTog");
    b.setAttribute("aria-expanded", String(!zu));
    b.title = zu ? "Seitenleiste öffnen (Strg+B)" : "Seitenleiste schließen (Strg+B)"; b.setAttribute("aria-label", b.title.replace(/ \(.*\)$/, ""));
    side.querySelectorAll(".nav button, #newChat").forEach((k) => { const n = k.querySelector(".nl"); if (n) k.title = zu ? n.textContent : ""; });
    if (merken) { try { localStorage.setItem("jarvis.seiteZu", zu ? "1" : "0"); } catch (e) { /* egal */ } }
  }
  $("sideTog").addEventListener("click", () => seiteZu(!$("side").classList.contains("zu")));
  addEventListener("keydown", (e) => {
    if (e.key === "F5" || ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "r")) { e.preventDefault(); location.reload(); return; }
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "b") { e.preventDefault(); seiteZu(!$("side").classList.contains("zu")); }
  });
  try { if (localStorage.getItem("jarvis.seiteZu") === "1") seiteZu(true, false); } catch (e) { /* egal */ }

  // ------------------------------------------------------------ Aktivität („was macht Nova gerade“)
  const AKT_IC = '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><g><circle class="d1" cx="3.5" cy="3.5" r="1.6"/><circle class="d2" cx="10.5" cy="3.5" r="1.6"/><circle class="d4" cx="3.5" cy="10.5" r="1.6"/><circle class="d3" cx="10.5" cy="10.5" r="1.6"/></g></svg>';
  const CHEV = '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>';
  const dauer = (sek) => {
    if (sek < 0.95) return "< 1 Sek.";
    sek = Math.round(sek);
    if (sek < 60) return `${sek} Sek.`;
    const m = Math.floor(sek / 60), r = sek % 60;
    if (m < 60) return r ? `${m} Min. ${r} Sek.` : `${m} Min.`;
    return `${Math.floor(m / 60)} Std. ${m % 60} Min.`;
  };

  function aktZeile(a) {
    const box = el("div", "akt"); box.dataset.id = a.id;
    const kopf = el("button", "akt-kopf"); kopf.type = "button"; kopf.setAttribute("aria-expanded", "false");
    kopf.innerHTML = `<span class="akt-ic">${AKT_IC}</span><span class="akt-t"></span><span class="akt-z"></span><span class="akt-pf">${CHEV}</span>`;
    const liste = el("ol", "akt-liste"); liste.hidden = true;
    kopf.addEventListener("click", () => {
      const auf = liste.hidden; liste.hidden = !auf; box._hand = true;
      box.classList.toggle("offen", auf); kopf.setAttribute("aria-expanded", String(auf));
    });
    box.append(kopf, liste);
    aktFuellen(box, a);
    return box;
  }

  function aktFuellen(box, a) {
    box.classList.toggle("laeuft", !!a.laeuft);
    box._basis = Date.now() - (a.laufzeit || 0) * 1000;
    box._laeuft = !!a.laeuft;
    box.querySelector(".akt-t").textContent = a.titel;
    box.querySelector(".akt-z").textContent = dauer(a.laufzeit || 0);
    box.querySelector(".akt-kopf").setAttribute("aria-label", `${a.titel}, ${dauer(a.laufzeit || 0)}${a.laeuft ? ", läuft" : ""} – Schritte anzeigen`);
    const liste = box.querySelector(".akt-liste"); liste.innerHTML = "";
    if ((a.schritte || []).length && a.titel !== "Denkt nach" && !(a.schritte || []).some((s) => s.text === a.titel)) liste.appendChild(el("li", "akt-kt", a.titel));
    // solange Nova arbeitet, ist die Liste offen (wie bei Claude), danach klappt sie von selbst zu – außer der Nutzer hat sie angefasst
    if (a.laeuft && !box._hand) { liste.hidden = false; box.classList.add("offen"); box._auto = true; box.querySelector(".akt-kopf").setAttribute("aria-expanded", "true"); }
    else if (!a.laeuft && box._auto && !box._hand) { liste.hidden = true; box.classList.remove("offen"); box._auto = false; box.querySelector(".akt-kopf").setAttribute("aria-expanded", "false"); }
    box._offen = box._offen || {};
    (a.schritte || []).forEach((st, idx) => {
      const li = el("li", st.laeuft ? "laeuft" : st.ok === false ? "err" : "ok");
      if (st.art === "denken") li.classList.add("denk");
      const zeile = el("div", "akt-z1");
      zeile.append(el("i", "akt-st"), el("span", "akt-tx", st.text), el("small", "", st.laeuft ? "läuft …" : dauer(st.dauer)));
      li.appendChild(zeile);
      const extra = el("div", "akt-extra");
      if (st.detail) extra.appendChild(el("code", "", st.detail));
      if (st.unter && st.unter.length) {
        const ul = el("ul", "akt-unter");
        st.unter.forEach((u) => { const x = el("li", u.laeuft ? "laeuft" : "ok"); x.append(el("i", "akt-st"), el("span", "", u.text), el("small", "", u.laeuft ? "läuft …" : dauer(u.dauer))); ul.appendChild(x); });
        extra.appendChild(ul);
      }
      if (st.ergebnis && !st.laeuft) extra.appendChild(el("p", "akt-erg", st.ergebnis));
      if (extra.children.length) {      // das Graue (Aufruf, Unterschritte, Ergebnis) liegt hinter einem Pfeil
        extra.hidden = !box._offen[idx];
        const pf = el("button", "akt-pfeil"); pf.type = "button"; pf.innerHTML = FOLD_IC;
        pf.setAttribute("aria-expanded", String(!extra.hidden)); pf.setAttribute("aria-label", "Details zu diesem Schritt ein- oder ausklappen");
        pf.addEventListener("click", (e) => { e.stopPropagation(); extra.hidden = !extra.hidden; box._offen[idx] = !extra.hidden; pf.setAttribute("aria-expanded", String(!extra.hidden)); });
        zeile.insertBefore(pf, zeile.querySelector("small"));
        li.appendChild(extra);
      }
      liste.appendChild(li);
    });
  }

  function aktUpdate(a) {
    let box = document.querySelector(`.akt[data-id="${a.id}"]`);
    if (a.verwerfen) { if (box) box.remove(); setState(state); return; }
    if (!box) { box = aktZeile(a); $("msgs").appendChild(box); setEmpty(); }
    else aktFuellen(box, a);
    setState(state);
    scrollDown();
  }

  setInterval(() => {
    document.querySelectorAll(".akt.laeuft").forEach((b) => { b.querySelector(".akt-z").textContent = dauer((Date.now() - b._basis) / 1000); });
  }, 1000);


  // ------------------------------------------------------------ Diktat: Mikro-Knopf schreibt live ins Eingabefeld
  let diktatLauf = false, diktatBasis = "", diktatSenden = false;
  const WELLE_N = 80, welle = $("diktatWelle");
  for (let i = 0; i < WELLE_N; i++) welle.appendChild(el("i"));
  function welleStoss(v) {
    if (!diktatLauf) return;
    const k = welle.children;
    for (let i = 0; i < WELLE_N - 1; i++) k[i].style.setProperty("--h", k[i + 1].style.getPropertyValue("--h") || "2px");
    k[WELLE_N - 1].style.setProperty("--h", Math.max(2, Math.round(Math.min(1, (v || 0) * 1.8) * 22)) + "px");
  }
  function diktatNachricht(m) {
    const kombi = (t) => (diktatBasis ? diktatBasis + (t ? " " : "") : "") + (t || "");
    if (m.lauf && !diktatLauf) {
      diktatLauf = true; diktatBasis = cmd.value.trim();
      $("composer").classList.add("diktat"); $("diktatStop").hidden = false; welle.hidden = false;
      [...welle.children].forEach((i) => i.style.removeProperty("--h"));
      $("micBtn").setAttribute("aria-pressed", "true");
    }
    if (m.lauf) { cmd.value = kombi(m.text); grow(); return; }
    // Ende der Aufnahme
    if (!diktatLauf) return;
    diktatLauf = false;
    $("composer").classList.remove("diktat"); $("diktatStop").hidden = true; welle.hidden = true;
    $("micBtn").removeAttribute("aria-pressed");
    cmd.value = kombi(m.text); grow(); cmd.focus();
    if (diktatSenden) { diktatSenden = false; if (cmd.value.trim()) $("composer").requestSubmit(); }
  }
  const diktatUmschalten = () => send({ type: diktatLauf ? "mic_stop" : "mic" });

  // ------------------------------------------------------------ Token-Verbrauch (Nova lokal, Gemini, Groq, Claude)
  let tokenStand = null;
  const KI_FARBE = { Nova: "#6EA8FF", Gemini: "#A78BFA", Groq: "#2BB59A", Claude: "#D97757" };
  const KI_NAME = { gemini: "Gemini", groq: "Groq", claude: "Claude" };
  const KI_INFO = { Nova: "läuft lokal – kostet nichts", Gemini: "Gratis-Tarif von Google", Groq: "Gratis-Tarif von Groq (sehr schnell)", Claude: "kostet Guthaben bei Anthropic" };
  const tokDE = (n) => Math.round(n || 0).toLocaleString("de-DE");
  const tokKurz = (n) => n >= 1e6 ? (n / 1e6).toFixed(1).replace(".", ",") + " Mio." : n >= 1e4 ? Math.round(n / 1e3) + "k" : n >= 1e3 ? (n / 1e3).toFixed(1).replace(".", ",") + "k" : String(Math.round(n || 0));
  const tokSumme = (z) => (z ? (z.ein || 0) + (z.aus || 0) : 0);
  function tokenZahl() {
    if (!tokenStand) return;
    const heute = Object.values(tokenStand.heute || {}).reduce((a, z) => a + tokSumme(z), 0);
    $("tokZahl").textContent = heute ? tokKurz(heute) : "";
    $("tokBtn").title = `Token-Verbrauch heute: ${tokDE(heute)}`;
  }
  function tokenPopup() {
    let p = $("tokPop");
    if (!p) { p = el("div", "tok-pop"); p.id = "tokPop"; p.setAttribute("role", "dialog"); p.setAttribute("aria-label", "Token-Verbrauch"); $("tokBtn").closest(".hintzeile").appendChild(p); }
    return p;
  }
  function tokenRender() {
    tokenZahl();
    const p = $("tokPop"); if (!p || p.hidden || !tokenStand) return;
    const heute = tokenStand.heute || {}, ges = tokenStand.gesamt || {}, lim = tokenStand.limits || {};
    const total = Object.values(heute).reduce((a, z) => a + tokSumme(z), 0);
    p.innerHTML = "";
    p.appendChild(el("h3", "", "Token-Verbrauch"));
    const kopf = el("div", "tok-kopf"); kopf.append(el("span", "", "Heute, alle KIs"), el("b", "", tokDE(total)));
    p.appendChild(kopf);
    const bal = el("div", "tok-balken");
    Object.keys(KI_FARBE).forEach((k) => { const t = tokSumme(heute[k]); if (!t) return; const i = el("i"); i.style.background = KI_FARBE[k]; i.style.flex = String(t); i.title = `${k}: ${tokDE(t)}`; bal.appendChild(i); });
    if (!bal.children.length) { const i = el("i"); i.style.flex = "1"; i.style.background = "var(--line)"; bal.appendChild(i); }
    p.appendChild(bal);
    Object.keys(KI_FARBE).forEach((k) => {
      const t = tokSumme(heute[k]), z = el("div", "tok-zeile");
      const sw = el("i"); sw.style.background = KI_FARBE[k];
      const nm = el("span", "", k); nm.title = KI_INFO[k];
      z.append(sw, nm, el("span", "z", tokDE(t)), el("em", "", total ? Math.round(100 * t / total) + " %" : "–"));
      p.appendChild(z);
      const limit = +lim[k] || 0;
      if (limit) {
        const l = el("div", "tok-limit"), b = el("div"), f = el("i");
        const anteil = Math.min(100, 100 * t / limit); f.style.width = anteil + "%"; f.style.background = anteil >= 90 ? "var(--err)" : KI_FARBE[k];
        b.appendChild(f);
        l.append(b, el("small", "", t >= limit ? `Tageslimit von ${tokDE(limit)} erreicht` : `noch ${tokDE(limit - t)} von ${tokDE(limit)} Token heute`));
        p.appendChild(l);
      }
    });
    p.appendChild(el("div", "tok-trenn"));
    const g = el("div", "tok-kopf"); g.append(el("span", "", "Seit der ersten Nutzung"), el("b", "", tokDE(Object.values(ges).reduce((a, z) => a + tokSumme(z), 0))));
    p.appendChild(g);
    Object.keys(KI_FARBE).forEach((k) => {
      const z = ges[k] || {}; if (!tokSumme(z)) return;
      const r = el("div", "tok-kopf"); r.append(el("span", "", `${k} · ${z.n} Anfragen`), el("span", "", `${tokKurz(z.ein)} ein / ${tokKurz(z.aus)} aus`));
      p.appendChild(r);
    });
    const wo = tokenStand.woche || [], maxi = Math.max(1, ...wo.map((d) => Object.keys(KI_FARBE).reduce((a, k) => a + (d[k] || 0), 0)));
    const sp = el("div", "tok-woche"), tg = el("div", "tok-tage");
    wo.forEach((d) => {
      const s = el("div"); s.title = new Date(d.tag).toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "numeric" });
      Object.keys(KI_FARBE).forEach((k) => { if (!d[k]) return; const i = el("i"); i.style.background = KI_FARBE[k]; i.style.height = Math.max(2, 100 * d[k] / maxi * 0.52) + "px"; s.appendChild(i); });
      sp.appendChild(s);
      tg.appendChild(el("span", "", new Date(d.tag).toLocaleDateString("de-DE", { weekday: "short" }).replace(".", "")));
    });
    p.append(sp, tg);
    p.appendChild(el("p", "tok-fuss", "Nova rechnet lokal – hier wird nur gezählt. Wie viel bei Gemini, Groq und Claude noch geht, hängt vom Konto ab; ein Tageslimit stellst du in den Einstellungen ein."));
    const l = el("button", "tok-link", "Tageslimits in den Einstellungen …"); l.type = "button";
    l.addEventListener("click", () => { tokenZu(); einstAuf("ki"); });
    p.appendChild(l);
  }
  function tokenZu() { const p = $("tokPop"); if (p) p.hidden = true; $("tokBtn").setAttribute("aria-expanded", "false"); }
  $("tokBtn").addEventListener("click", () => {
    const p = tokenPopup();
    if (!p.hidden && $("tokBtn").getAttribute("aria-expanded") === "true") { tokenZu(); return; }
    p.hidden = false; $("tokBtn").setAttribute("aria-expanded", "true"); tokenRender(); send({ type: "tokens" });
  });
  addEventListener("pointerdown", (e) => { const p = $("tokPop"); if (p && !p.hidden && !p.contains(e.target) && !$("tokBtn").contains(e.target)) tokenZu(); }, true);
  addEventListener("keydown", (e) => { if (e.key === "Escape") tokenZu(); }, true);

  // ------------------------------------------------------------ Status
  function setState(s) {
    state = s;
    document.body.dataset.state = s;
    $("typing").hidden = s !== "thinking" || !!document.querySelector(".akt.laeuft");
    $("stopBtn").hidden = s !== "speaking";
    vorleseAnzeige();
    $("micText").textContent = s === "listening" ? "Hört zu …" : "Sprechen";
    $("cmd").placeholder = s === "listening" ? "Hört zu … sprich einfach" : "Wie kann ich helfen?";
    if (s === "idle" || s === "thinking") document.body.style.setProperty("--lvl", 0);
    if (s === "thinking") scrollDown();
  }

  function setStatus(st) {
    const list = $("mods"); list.innerHTML = "";
    let fehler = 0, laed = 0;
    Object.keys(MODULE).forEach((k) => {
      if (!(k in st)) return;
      const v = st[k];
      if (v === "fehler") fehler++;
      if (v === "lädt") laed++;
      const li = el("li");
      const d = el("span", "dot" + (v === "ok" ? " ok" : v === "fehler" ? " err" : ""));
      if (v === "aus") d.style.background = "var(--line2)";
      li.append(d, el("span", "", MODULE[k]), el("span", "", ZUSTAND[v] || v));
      list.appendChild(li);
    });
    $("statusDot").className = "dot" + (fehler ? " err" : laed ? "" : " ok");
    $("statusText").textContent = fehler ? `${fehler} ${fehler === 1 ? "Problem" : "Probleme"}` : laed ? "Startet …" : "Alle Module bereit";
  }

  function setBar(key, pct, label) {
    $(key + "V").textContent = label;
    const b = $(key + "B");
    b.style.width = Math.max(0, Math.min(100, pct)) + "%";
    b.classList.toggle("hot", pct >= 85);
  }
  function setStats(d) {
    if (d.cpu == null) return;
    setBar("cpu", d.cpu, Math.round(d.cpu) + " %");
    setBar("ram", d.ram, Math.round(d.ram) + " %");
    setBar("disk", d.disk, Math.round(d.disk) + " %");
    const hatGpu = d.gpu != null;
    $("gpuRow").hidden = !hatGpu;
    if (hatGpu) {
      setBar("gpu", d.gpu, Math.round(d.gpu) + " %");
      const gb = (b) => (b / 2 ** 30).toLocaleString("de-DE", { maximumFractionDigits: 1, minimumFractionDigits: 1 });
      $("gpuM").textContent = d.vram_total ? `VRAM ${gb(d.vram_used)} / ${Math.round(d.vram_total / 2 ** 30)} GB` : (d.vram_used ? `VRAM ${gb(d.vram_used)} GB` : "");
      $("gpuRow").title = d.gpu_name || "";
    }
  }

  // ---------------------------------------------------------- Seitenleiste: Breite
  const SIDE_MIN = 200, SIDE_MAX = 480, SIDE_STD = 260;
  const side = document.querySelector(".side"), grip = $("sideGrip");
  const setSide = (w) => { w = Math.round(Math.min(SIDE_MAX, Math.max(SIDE_MIN, w))); side.style.setProperty("--sidew", w + "px"); grip.setAttribute("aria-valuenow", w); return w; };
  const saveSide = (w) => { try { localStorage.setItem("jarvis.sidew", w); } catch (e) {} send({ type: "ui_set", seitenbreite: w }); };
  try { const w = +localStorage.getItem("jarvis.sidew"); if (w) setSide(w); } catch (e) {}
  grip.setAttribute("aria-valuemin", SIDE_MIN); grip.setAttribute("aria-valuemax", SIDE_MAX);
  grip.addEventListener("pointerdown", (ev) => {
    ev.preventDefault(); grip.setPointerCapture(ev.pointerId);
    const x0 = ev.clientX, w0 = side.getBoundingClientRect().width;
    document.body.classList.add("resizing");
    let w = w0;
    const move = (e) => { w = setSide(w0 + e.clientX - x0); window.dispatchEvent(new Event("resize")); };
    const up = () => {
      document.body.classList.remove("resizing");
      grip.removeEventListener("pointermove", move); grip.removeEventListener("pointerup", up); grip.removeEventListener("pointercancel", up);
      saveSide(w);
    };
    grip.addEventListener("pointermove", move); grip.addEventListener("pointerup", up); grip.addEventListener("pointercancel", up);
  });
  grip.addEventListener("dblclick", () => { saveSide(setSide(SIDE_STD)); window.dispatchEvent(new Event("resize")); });
  grip.addEventListener("keydown", (e) => {
    const cur = side.getBoundingClientRect().width;
    const step = e.shiftKey ? 40 : 10;
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault(); saveSide(setSide(cur + (e.key === "ArrowRight" ? step : -step))); window.dispatchEvent(new Event("resize"));
    }
  });
  function setWeather(w) { if (w) $("wx").textContent = `${w.ort}: ${w.temp} °C, ${w.desc}`; }
  function addLog(l) {
    const row = el("div"); const p = el("p", "", l.msg); p.style.margin = "0";
    row.append(el("span", "", l.t), p);
    $("log").prepend(row);
    while ($("log").children.length > 60) $("log").lastChild.remove();
  }

  // ------------------------------------------------------------ Bibliothek
  // ---------------------------------------------------------- Chat-Liste (Seitenleiste)
  const offen = (id) => { send({ type: "open_chat", id }); showView("chat"); const c = lib.chats.find((x) => x.id === id); if (c) c.ungelesen = false; renderRecent(); };
  let umbenennenId = null;

  function chatZeile(c) {
    const r = el("div", "ritem" + (c.id === chatId ? " on" : "") + (c.ungelesen ? " neu" : ""));
    if (umbenennenId === c.id) {
      const inp = el("input", "rinp"); inp.value = c.titel; inp.setAttribute("aria-label", "Neuer Name für den Chat");
      let fertig = false;
      const ende = (speichern) => {
        if (fertig) return; fertig = true; umbenennenId = null;
        const t = inp.value.trim();
        if (speichern && t && t !== c.titel) { c.titel = t; chatAktion(c.id, "titel", t); if (c.id === chatId) $("title").textContent = t; }
        renderRecent();
      };
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); ende(true); } if (e.key === "Escape") ende(false); });
      inp.addEventListener("blur", () => ende(true));
      r.appendChild(inp);
      setTimeout(() => { inp.focus(); inp.select(); }, 0);
      return r;
    }
    const b = el("button", "rt"); b.type = "button"; b.title = c.titel;
    if (c.ungelesen) b.appendChild(el("i", "udot"));
    b.appendChild(el("span", "", c.titel));
    b.addEventListener("click", () => offen(c.id));
    const m = el("button", "more"); m.type = "button"; m.innerHTML = DOTS;
    m.setAttribute("aria-label", "Weitere Aktionen: " + c.titel); m.setAttribute("aria-haspopup", "menu"); m.setAttribute("aria-expanded", "false");
    m.addEventListener("click", (e) => { e.stopPropagation(); menuAuf(c, m); });
    r.addEventListener("contextmenu", (e) => { e.preventDefault(); menuAuf(c, m); });
    r.append(b, m);
    return r;
  }

  function renderRecent() {
    const box = $("recent"); box.innerHTML = "";
    const aktiv = lib.chats.filter((c) => !c.archiviert);
    // Forks stehen leicht eingerückt direkt unter ihrem Hauptchat
    const ids = new Set(aktiv.map((c) => c.id));
    const forkVon = (id) => aktiv.filter((c) => c.eltern === id);
    const istFork = (c) => c.eltern && ids.has(c.eltern);
    const gruppe = (titel, liste) => {
      liste = liste.filter((c) => !istFork(c));
      if (!liste.length) return;
      box.appendChild(el("h2", "", titel));
      liste.forEach((c) => {
        box.appendChild(chatZeile(c));
        forkVon(c.id).forEach((f) => { const z = chatZeile(f); z.classList.add("fork"); box.appendChild(z); });
      });
    };
    const artPins = artSeitenleiste(box);
    const pins = aktiv.filter((c) => c.angepinnt);
    gruppe("Angepinnt", pins);
    abschnitte().forEach((a) => gruppe(a, aktiv.filter((c) => !c.angepinnt && c.abschnitt === a)));
    gruppe("Zuletzt", aktiv.filter((c) => !c.angepinnt && !c.abschnitt && !istFork(c)).slice(0, 12));
    $("recentBox").hidden = aktiv.length === 0 && !artPins;
  }

  const sortiert = (feld) => [...new Set(lib.chats.map((c) => c[feld]).filter(Boolean))].sort((x, y) => x.localeCompare(y, "de"));
  const abschnitte = () => sortiert("abschnitt");
  const projekte = () => sortiert("projekt");

  // ---------------------------------------------------------- ⋯-Menü
  const DOTS = '<svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="12" r="1.7" fill="currentColor"/><circle cx="12" cy="12" r="1.7" fill="currentColor"/><circle cx="19" cy="12" r="1.7" fill="currentColor"/></svg>';
  const PFEIL = '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>';
  const HAKEN = '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg>';
  const chatAktion = (id, aktion, wert) => send({ type: "chat_aktion", id, aktion, wert });
  let menu = null, sub = null, menuKnopf = null;

  function menuZu(fokus = true) {
    if (sub) { sub.remove(); sub = null; }
    if (!menu) return;
    menu.remove(); menu = null;
    document.querySelectorAll(".more.auf").forEach((x) => { x.classList.remove("auf"); x.setAttribute("aria-expanded", "false"); });
    if (menuKnopf && menuKnopf.dataset.dd) menuKnopf.setAttribute("aria-expanded", "false");
    if (fokus && menuKnopf && document.contains(menuKnopf)) menuKnopf.focus();
    menuKnopf = null;
  }

  function platziere(m, x, y, links) {
    document.body.appendChild(m);
    const r = m.getBoundingClientRect();
    if (x + r.width > innerWidth - 8) x = links != null ? links - r.width : innerWidth - r.width - 8;
    if (y + r.height > innerHeight - 8) y = Math.max(8, innerHeight - r.height - 8);
    m.style.left = Math.max(8, x) + "px"; m.style.top = y + "px";
  }

  function eintrag(m, label, kbd, fn, opt = {}) {
    const b = el("button", "mi" + (opt.cls ? " " + opt.cls : "")); b.type = "button"; b.setAttribute("role", "menuitem");
    if (opt.haken !== undefined) { const h = el("span", "hk"); if (opt.haken) h.innerHTML = HAKEN; b.appendChild(h); }
    b.appendChild(el("span", "ml", label));
    if (kbd) b.appendChild(el("kbd", "", kbd));
    if (opt.sub) { const p = el("span", "pf"); p.innerHTML = PFEIL; b.appendChild(p); b.setAttribute("aria-haspopup", "menu"); }
    b.addEventListener("click", (e) => { e.stopPropagation(); fn(b); });
    if (opt.sub) b.addEventListener("mouseenter", () => fn(b));
    else b.addEventListener("mouseenter", () => { if (m === menu && sub && sub.dataset.von !== label) { sub.remove(); sub = null; } });
    m.appendChild(b);
    return b;
  }
  const trenner = (m) => m.appendChild(el("div", "msep"));

  function untermenu(c, feld, knopf) {
    if (sub && sub.dataset.von === knopf.dataset.label) return;
    if (sub) sub.remove();
    sub = el("div", "cmenu"); sub.setAttribute("role", "menu"); sub.dataset.von = knopf.dataset.label;
    const liste = feld === "projekt" ? projekte() : abschnitte();
    liste.forEach((n) => eintrag(sub, n, "", () => { chatAktion(c.id, feld, n); c[feld] = n; menuZu(); renderRecent(); }, { haken: c[feld] === n }));
    if (liste.length) trenner(sub);
    const zeile = el("div", "mnew");
    const inp = el("input"); inp.placeholder = feld === "projekt" ? "Neues Projekt …" : "Neuer Abschnitt …";
    inp.setAttribute("aria-label", inp.placeholder); inp.maxLength = 60;
    inp.addEventListener("keydown", (e) => {
      e.stopPropagation();
      if (e.key === "Enter" && inp.value.trim()) { const n = inp.value.trim(); chatAktion(c.id, feld, n); c[feld] = n; menuZu(); renderRecent(); }
      if (e.key === "Escape") menuZu();
    });
    inp.addEventListener("click", (e) => e.stopPropagation());
    zeile.appendChild(inp); sub.appendChild(zeile);
    if (c[feld]) {
      trenner(sub);
      eintrag(sub, feld === "projekt" ? "Aus Projekt entfernen" : "Aus Abschnitt entfernen", "", () => { chatAktion(c.id, feld, ""); c[feld] = ""; menuZu(); renderRecent(); });
    }
    const r = knopf.getBoundingClientRect();
    platziere(sub, r.right + 4, r.top - 5, r.left - 4);
    if (!liste.length) inp.focus();
  }

  function umbenennenPopup(c, r) {
    const box = el("div", "cmenu rbox"); box.setAttribute("role", "dialog"); box.setAttribute("aria-label", "Chat umbenennen");
    const inp = el("input"); inp.value = c.titel; inp.maxLength = 60; inp.setAttribute("aria-label", "Neuer Name für den Chat");
    const zeile = el("div", "rbtn");
    const ab = el("button", "", "Abbrechen"), ok = el("button", "pri", "Speichern"); ab.type = ok.type = "button";
    const zu = () => { box.remove(); document.removeEventListener("mousedown", aussen, true); };
    const speichern = () => { const t = inp.value.trim(); if (t && t !== c.titel) { c.titel = t; chatAktion(c.id, "titel", t); if (c.id === chatId) $("title").textContent = t; renderRecent(); if (view === "library") renderLib(); } zu(); };
    const aussen = (e) => { if (!box.contains(e.target)) zu(); };
    ab.addEventListener("click", zu); ok.addEventListener("click", speichern);
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") speichern(); if (e.key === "Escape") zu(); });
    zeile.append(ab, ok); box.append(el("b", "", "Chat umbenennen"), inp, zeile);
    platziere(box, r.right - 300, r.bottom + 6);
    document.addEventListener("mousedown", aussen, true);
    inp.focus(); inp.select();
  }

  async function linkKopieren(c) {
    const url = `${location.origin}/?chat=${encodeURIComponent(c.id)}`;
    try { await navigator.clipboard.writeText(url); }
    catch (e) { const t = el("textarea"); t.value = url; document.body.appendChild(t); t.select(); try { document.execCommand("copy"); } catch (x) {} t.remove(); }
    hinweis("Link kopiert");
  }

  function hinweis(text, aktion, onAktion) {
    let t = $("toast");
    if (!t) { t = el("div", "toast"); t.id = "toast"; t.setAttribute("role", "status"); document.body.appendChild(t); }
    t.textContent = text; t.classList.add("an");
    if (aktion) { const b = el("button", "tbtn", aktion); b.type = "button"; b.addEventListener("click", () => { onAktion(); t.classList.remove("an"); }); t.appendChild(b); }
    clearTimeout(t._z); t._z = setTimeout(() => t.classList.remove("an"), aktion ? 6000 : Math.min(8000, Math.max(1800, text.length * 45)));
  }

  // Hinweise, die Nova von selbst meldet (Festplatte voll, ungewöhnlicher Verbrauch, Gerät offline)
  const HW_IC = { bericht: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 17v-3M12 17v-6M15 17v-4"/>', festplatte: '<rect x="3" y="6" width="18" height="12" rx="2.5"/><path d="M7 14h.01M11 14h6"/>',
    verbrauch: '<path d="M13 3 5 14h6l-1 7 8-11h-6z"/>', offline: '<path d="M2 9a15 15 0 0 1 20 0M5.5 12.5a10 10 0 0 1 13 0M9 16a5 5 0 0 1 6 0"/><path d="M3 3l18 18"/>' };
  function hinweisKarte(h) {
    let box = $("hinweise");
    if (!box) { box = el("div", "hinweise"); box.id = "hinweise"; box.setAttribute("role", "region"); box.setAttribute("aria-label", "Hinweise von Nova"); document.body.appendChild(box); }
    const k = el("div", "hw-karte"); k.setAttribute("role", "alert");
    const ic = el("span", "hw-ic"); ic.innerHTML = `<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">${HW_IC[h.art] || HW_IC.verbrauch}</svg>`;
    const txt = el("div", "hw-txt"); txt.append(el("b", "", h.art === "bericht" ? "Energiebericht" : "Hinweis"), el("p", "", h.text));
    if (h.art === "bericht" && h.monat) {
      const b = el("button", "tool e-klein hw-kn", "Öffnen"); b.type = "button";
      b.addEventListener("click", () => { send({ type: "bericht_oeffnen", monat: h.monat }); k.remove(); }); txt.appendChild(b);
    }
    const zu = el("button", "hw-zu"); zu.type = "button"; zu.setAttribute("aria-label", "Hinweis schließen"); zu.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';
    zu.addEventListener("click", () => k.remove());
    k.append(ic, txt, zu); box.prepend(k);
    while (box.children.length > 3) box.lastChild.remove();
  }

  function menuAuf(c, knopf) {
    const warOffen = menu && menuKnopf === knopf;
    menuZu(false);
    if (warOffen) return;
    menuKnopf = knopf; knopf.classList.add("auf"); knopf.setAttribute("aria-expanded", "true");
    menu = el("div", "cmenu"); menu.setAttribute("role", "menu"); menu.setAttribute("aria-label", "Aktionen für " + c.titel);
    const tun = (fn) => () => { fn(); menuZu(); };
    eintrag(menu, "In neuem Fenster öffnen", "", tun(() => send({ type: "chat_fenster", id: c.id })));
    eintrag(menu, c.ungelesen ? "Als gelesen markieren" : "Als ungelesen markieren", "U", tun(() => { c.ungelesen = !c.ungelesen; chatAktion(c.id, "ungelesen", c.ungelesen); renderRecent(); }));
    trenner(menu);
    eintrag(menu, c.angepinnt ? "Lösen" : "Anpinnen", "P", tun(() => { c.angepinnt = !c.angepinnt; chatAktion(c.id, "angepinnt", c.angepinnt); renderRecent(); }));
    eintrag(menu, "Umbenennen", "R", () => {
      const rect = knopf.getBoundingClientRect(), inLeiste = knopf.closest(".ritem");
      menuZu(false);
      if (inLeiste) { umbenennenId = c.id; renderRecent(); return; }
      umbenennenPopup(c, rect);
    });
    eintrag(menu, "Duplizieren", "", tun(() => chatAktion(c.id, "duplizieren")));
    eintrag(menu, "Link kopieren", "C", tun(() => linkKopieren(c)));
    eintrag(menu, "Zum Projekt hinzufügen", "", (b) => untermenu(c, "projekt", b), { sub: true }).dataset.label = "projekt";
    eintrag(menu, "In Abschnitt verschieben", "", (b) => untermenu(c, "abschnitt", b), { sub: true }).dataset.label = "abschnitt";
    trenner(menu);
    eintrag(menu, c.archiviert ? "Aus dem Archiv holen" : "Archivieren", "A", tun(() => { c.archiviert = !c.archiviert; if (c.archiviert) c.angepinnt = false; chatAktion(c.id, "archiviert", c.archiviert); renderRecent(); if (view === "library") renderLib(); hinweis(c.archiviert ? "Chat archiviert – zu finden in Bibliothek › Archiv" : "Chat wiederhergestellt"); }));
    const del = eintrag(menu, "Löschen", "Rücktaste", (b) => {
      if (!b.classList.contains("sure")) { b.classList.add("sure"); b.querySelector(".ml").textContent = "Wirklich löschen?"; return; }
      send({ type: "delete_chat", id: c.id }); lib.chats = lib.chats.filter((x) => x.id !== c.id); menuZu(false); renderRecent(); if (view === "library") renderLib();
    }, { cls: "rot" });
    menu.dataset.chat = c.id;
    menu._tasten = { u: 1, p: 2, r: 3, c: 5, a: 8 };
    menu._del = del;
    const r = knopf.getBoundingClientRect();
    platziere(menu, r.right + 6, r.top - 4, r.left - 6);
    menu.querySelector(".mi").focus();
  }

  document.addEventListener("click", (e) => { if (menu && !menu.contains(e.target) && !(sub && sub.contains(e.target))) menuZu(false); });
  document.addEventListener("scroll", () => menuZu(false), true);
  window.addEventListener("resize", () => menuZu(false));
  document.addEventListener("keydown", (e) => {
    if (!menu) return;
    const imSub = sub && sub.contains(document.activeElement);
    const box = imSub ? sub : menu;
    const items = [...box.querySelectorAll(".mi")];
    const i = items.indexOf(document.activeElement);
    if (e.key === "Escape") { e.preventDefault(); if (imSub) { const v = menu.querySelector(`[data-label="${sub.dataset.von}"]`); sub.remove(); sub = null; v && v.focus(); } else menuZu(); return; }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); const n = items.length; items[(i + (e.key === "ArrowDown" ? 1 : -1) + n) % n].focus(); return; }
    if (e.key === "ArrowRight" && document.activeElement.dataset.label) { e.preventDefault(); document.activeElement.click(); const f = sub && sub.querySelector(".mi, input"); f && f.focus(); return; }
    if (e.key === "ArrowLeft" && imSub) { e.preventDefault(); const v = menu.querySelector(`[data-label="${sub.dataset.von}"]`); sub.remove(); sub = null; v && v.focus(); return; }
    if (imSub || e.target.tagName === "INPUT") return;
    if ((e.key === "Backspace" || e.key === "Delete") && menu._del) { e.preventDefault(); menu._del.click(); return; }
    const k = menu._tasten && menu._tasten[e.key.toLowerCase()];
    if (k != null && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); menu.querySelectorAll(".mi")[k].click(); }
  });

  // ===================================================== Vorschau (wie bei Claude)
  const VS_BILD = /\.(png|jpe?g|gif|webp|svg|bmp|ico)$/i;
  const VS_IC = {
    bild: '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><rect x="3.5" y="3.5" width="17" height="17" rx="3"/><circle cx="9" cy="9" r="1.6"/><path d="M20.5 15.5l-5-5-9 9"/></svg>',
    code: '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M10.5 12.5L8.5 14.5l2 2M13.5 12.5l2 2-2 2"/></svg>',
    text: '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 13h7M9 17h5"/></svg>',
    ordner: '<svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><path d="M3.5 6.5h6l2 2h9v10h-17z"/></svg>',
  };
  const vs = { tabs: [], aktiv: null, gross: false };
  const vsArt = (pfad) => VS_BILD.test(pfad) ? "bild" : /\.html?$/i.test(pfad) ? "html" : /\.(lua|js|css|sql|json|cfg|xml|ya?ml)$/i.test(pfad) ? "code" : "text";
  const vsExt = (pfad) => { const m = /\.([a-z0-9]+)$/i.exec(pfad || ""); return m ? m[1].toUpperCase() : "TXT"; };
  const vsUrl = (t) => (t.quelle || `/api/roh/${encodeURIComponent(t.entwurf)}/${t.pfad.split("/").map(encodeURIComponent).join("/")}`) + (t.v ? `?v=${t.v}` : "");
  const vsTab = () => vs.tabs.find((t) => t.key === vs.aktiv) || null;
  const VS_STD = () => Math.round(Math.min(720, Math.max(420, (innerWidth - (document.querySelector(".side")?.getBoundingClientRect().width || 260)) * 0.5)));

  function vsOeffnen(d, aktivieren = true) {
    const key = d.quelle ? "quelle|" + d.quelle : (d.entwurf ? d.entwurf + "/" : (d.folder || "chat") + "|") + d.pfad;
    let t = vs.tabs.find((x) => x.key === key);
    if (!t) {
      t = { key, name: d.name || (d.entwurf && /index\.html$/i.test(d.pfad) ? d.entwurf : d.pfad.split("/").pop()), pfad: d.pfad, entwurf: d.entwurf || null, folder: d.folder || null,
            inhalt: d.inhalt ?? null, art: vsArt(d.pfad), zoom: null, modus: "vorschau", alle: d.alle || null,
            quelle: d.quelle || null, v: d.v || 0, gemalt: !!d.gemalt };
      const i = vs.tabs.findIndex((x) => x.key === vs.aktiv);
      vs.tabs.splice(i < 0 ? vs.tabs.length : i + 1, 0, t);
    } else if (d.inhalt != null) t.inhalt = d.inhalt;
    if (aktivieren) vs.aktiv = key;
    vsZeigen(true);
    return t;
  }

  async function vsEntwurf(name) {
    try {
      const r = await fetch(`/api/entwurf/${encodeURIComponent(name)}`); if (!r.ok) throw new Error();
      const d = await r.json();
      const dateien = d.dateien.filter((f) => f.pfad !== "KI_ENTWURF.txt");
      if (!dateien.length) { hinweis("Der Entwurf enthält keine Dateien"); return; }
      const haupt = dateien.find((f) => f.pfad === "server.lua") || dateien.find((f) => /\.lua$/.test(f.pfad) && f.pfad !== "fxmanifest.lua") || dateien[0];
      dateien.forEach((f) => vsOeffnen({ pfad: f.pfad, entwurf: d.name, folder: d.folder }, false));
      vsOeffnen({ pfad: haupt.pfad, entwurf: d.name, folder: d.folder });
    } catch (e) { hinweis("Entwurf konnte nicht geladen werden"); }
  }

  // Nach „UI entwerfen/ändern“: Vorschau öffnen und alle Tabs dieses Entwurfs frisch laden
  function vsNeuLaden(d) {
    const v = Date.now();
    vs.tabs.filter((t) => t.entwurf === d.entwurf).forEach((t) => { t.inhalt = null; t.v = v; });
    const t = vsOeffnen({ pfad: d.pfad, entwurf: d.entwurf, folder: d.folder, v });
    t.v = v; t.modus = "vorschau";
    vsRender();
  }

  function vsSchliessen(key) {
    const i = vs.tabs.findIndex((t) => t.key === key); if (i < 0) return;
    vs.tabs.splice(i, 1);
    if (vs.aktiv === key) vs.aktiv = vs.tabs.length ? vs.tabs[Math.min(i, vs.tabs.length - 1)].key : null;
    if (!vs.tabs.length) { vsGross(false); vsZeigen(false); return; }
    vsRender();
  }

  function vsZeigen(an) {
    $("vs").hidden = !an;
    $("vsToggle").setAttribute("aria-pressed", String(an));
    $("vsToggle").setAttribute("aria-label", an ? "Vorschau ausblenden" : "Vorschau einblenden");
    if (an) vsRender(); else vsAnzahl();
  }

  function vsAnzahl() {
    const n = vs.tabs.length, a = $("vsAnz");
    a.hidden = !n || !$("vs").hidden; a.textContent = n > 9 ? "9+" : n;
  }

  function vsGross(an) {
    vs.gross = an;
    document.querySelector(".app").classList.toggle("vs-gross", an);
    $("vsMax").setAttribute("aria-pressed", String(an));
    $("vsMax").setAttribute("aria-label", an ? "Vorschau verkleinern" : "Vorschau vergrößern");
    $("vsMax").title = an ? "Verkleinern" : "Vergrößern";
    requestAnimationFrame(() => { const t = vsTab(); if (t && t.art === "bild" && t.zoom == null) vsInhalt(); });
    const v = document.querySelector(".dz-voll");
    if (v) { v.innerHTML = an ? DZ_IC.vollbildAus : DZ_IC.vollbild; v.title = an ? "Vollbild beenden" : "Vollbild"; v.setAttribute("aria-label", v.title); }
  }

  function vsRender() {
    vsAnzahl();
    const box = $("vsTabs"); box.innerHTML = "";
    $("vs").classList.toggle("vs-ohne", !vs.tabs.length);
    $("vsLeer").hidden = vs.tabs.length > 0;
    vs.tabs.forEach((t) => {
      const on = t.key === vs.aktiv;
      const tab = el("div", "vs-tab" + (on ? " on" : "")); tab.setAttribute("role", "tab"); tab.tabIndex = on ? 0 : -1;
      tab.setAttribute("aria-selected", String(on)); tab.title = t.entwurf ? `${t.entwurf}/${t.pfad}` : t.pfad;
      const ic = el("span", "vs-ti"); ic.innerHTML = VS_IC[t.art === "bild" ? "bild" : t.art === "text" ? "text" : "code"];
      const n = el("span", "vs-tn", t.name);
      const x = el("button", "vs-tx"); x.type = "button"; x.tabIndex = -1; x.setAttribute("aria-label", t.name + " schließen");
      x.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
      x.addEventListener("click", (e) => { e.stopPropagation(); vsSchliessen(t.key); });
      tab.addEventListener("click", () => { if (vs.aktiv !== t.key) { vs.aktiv = t.key; vsRender(); } });
      tab.addEventListener("mousedown", (e) => { if (e.button === 1) { e.preventDefault(); vsSchliessen(t.key); } });
      tab.addEventListener("keydown", (e) => {
        const i = vs.tabs.indexOf(t);
        if (e.key === "ArrowRight" || e.key === "ArrowLeft") { e.preventDefault(); const z = vs.tabs[(i + (e.key === "ArrowRight" ? 1 : -1) + vs.tabs.length) % vs.tabs.length]; vs.aktiv = z.key; vsRender(); box.querySelector(".vs-tab.on").focus(); }
        if (e.key === "Delete") { e.preventDefault(); vsSchliessen(t.key); }
      });
      tab.append(ic, n, x);
      box.appendChild(tab);
      if (on) requestAnimationFrame(() => {
        const l = tab.offsetLeft - box.offsetLeft, r = l + tab.offsetWidth;
        if (l < box.scrollLeft) box.scrollLeft = l - 4;
        else if (r > box.scrollLeft + box.clientWidth) box.scrollLeft = r - box.clientWidth + 4;
      });
    });
    requestAnimationFrame(() => box.querySelectorAll(".vs-tn").forEach((n) => n.classList.toggle("lang", n.scrollWidth > n.clientWidth + 1)));
    vsInhalt();
  }

  async function vsLaden(t) {
    if (t.inhalt != null || t.art === "bild") return true;
    if (!t.entwurf && !t.quelle) return false;
    try { const r = await fetch(vsUrl(t)); if (!r.ok) throw new Error(); t.inhalt = await r.text(); return true; }
    catch (e) { return false; }
  }

  function vsLeiste(t) {
    $("vsBar").hidden = t.art === "html" && t.modus === "vorschau";   // die Design-Ansicht hat eine eigene Leiste
    $("vsTyp").textContent = vsExt(t.pfad);
    $("vsModus").hidden = t.art !== "html";
    $("vsModus").querySelectorAll("button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.modus === t.modus)));
    $("vsDl").textContent = `Als ${vsExt(t.pfad)} herunterladen`;
    $("vsZoomV").textContent = Math.round(vsZoomWert(t) * 100) + " %";
  }

  function vsZoomWert(t) {
    if (t.zoom != null) return t.zoom;
    if (t.art === "bild") return t._fit || 1;
    return 1;
  }

  // ================================================================ Design-Ansicht (wie Claude Design)
  // HTML-Vorschau als "Bildschirm" in Spielauflösung auf einer Fläche: Ausfüllen/Einpassen, Zoomen, Verschieben,
  // Markierungen (Text, Notiz, Stift, Rechteck/Ellipse/Pfeil) und "Nova fragen" mit den markierten Stellen.
  const DZ_NS = "http://www.w3.org/2000/svg";
  const DZ_SVG = (p, w = 18) => `<svg width="${w}" height="${w}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
  const DZ_IC = {
    zurueck: DZ_SVG('<path d="M19 12H5M11 6l-6 6 6 6"/>'),
    runter: DZ_SVG('<path d="M7 10l5 5 5-5"/>', 16),
    vollbild: DZ_SVG('<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>'),
    vollbildAus: DZ_SVG('<path d="M9 4v5H4M20 9h-5V4M15 20v-5h5M4 15h5v5"/>'),
    regler: DZ_SVG('<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>'),
    kommentar: DZ_SVG('<path d="M20 12a8 8 0 0 1-11.6 7.1L4 20l1-4.2A8 8 0 1 1 20 12z"/>'),
    teilen: DZ_SVG('<path d="M12 15V4M7.5 8.5 12 4l4.5 4.5M5 14v4a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-4"/>'),
    auswahl: DZ_SVG('<path d="M5 3.5l13 6.2-5.6 1.9-1.9 5.6z" /><path d="M12.6 12.6 18 18"/>'),
    hand: DZ_SVG('<path d="M8 12.5V6a1.5 1.5 0 0 1 3 0v5.5M11 11V4.5a1.5 1.5 0 0 1 3 0V11M14 11V6a1.5 1.5 0 0 1 3 0v7.5a6.5 6.5 0 0 1-6.5 6.5h-.6a6 6 0 0 1-4.6-2.2L3.6 15.4a1.6 1.6 0 0 1 2.3-2.2L8 15"/>'),
    text: DZ_SVG('<path d="M5 6V4.5h14V6M12 4.5v15M9 19.5h6"/>'),
    raster: DZ_SVG('<path d="M9 4v16M15 4v16M4 9h16M4 15h16"/>'),
    notiz: DZ_SVG('<path d="M5 4h14v10l-6 6H5z"/><path d="M13 20v-6h6"/>'),
    stift: DZ_SVG('<path d="M14.5 5.5l4 4M4.5 19.5l1-4.5L16 4.5a1.4 1.4 0 0 1 2 0l1.5 1.5a1.4 1.4 0 0 1 0 2L9 18.5z"/>'),
    rechteck: DZ_SVG('<rect x="4" y="5" width="16" height="14" rx="1.5"/>'),
    ellipse: DZ_SVG('<ellipse cx="12" cy="12" rx="8.5" ry="6.5"/>'),
    pfeil: DZ_SVG('<path d="M5 19L19 5M10 5h9v9"/>'),
    bedienen: DZ_SVG('<path d="M9 11V5.5a1.5 1.5 0 0 1 3 0V11l4.2.9a2 2 0 0 1 1.6 2.2l-.6 4.4a2 2 0 0 1-2 1.7H11a2 2 0 0 1-1.6-.8L6 14.8a1.5 1.5 0 0 1 2.3-1.9L9 13.8"/><path d="M5 4.5 3.5 3M15 4.5 16.5 3M4 8H2"/>'),
    fragen: DZ_SVG('<path d="M20 11.5a7.5 7.5 0 0 1-10.9 6.7L5 19.5l1.2-3.8A7.5 7.5 0 1 1 20 11.5z"/><path d="M12.5 8.5l.7 1.6 1.6.7-1.6.7-.7 1.6-.7-1.6-1.6-.7 1.6-.7z"/>'),
  };
  const DZ_AUFL = [[1280, 720], [1920, 1080], [2560, 1440], [3440, 1440]];
  const DZ_FORMEN = { rechteck: "Rechteck", ellipse: "Ellipse", pfeil: "Pfeil" };
  const dzStandard = (() => { try { return JSON.parse(localStorage.getItem("jarvis.dz") || "{}"); } catch (e) { return {}; } })();
  const dzMerken = () => { try { localStorage.setItem("jarvis.dz", JSON.stringify(dzStandard)); } catch (e) { /* egal */ } };
  let dz = null;   // die gerade sichtbare Design-Ansicht

  function dzZustand(t) {
    if (!t.dz) t.dz = { modus: "einpassen", zoom: 1, x: 0, y: 0, aufl: dzStandard.aufl || [1920, 1080], hg: dzStandard.hg || "dunkel",
                        werkzeug: "auswahl", form: "rechteck", raster: false, marken: [], sichtbar: true, gewaehlt: -1 };
    return t.dz;
  }
  const dzKnopf = (ic, label, kl = "dz-ib") => {
    const b = el("button", kl); b.type = "button"; b.innerHTML = DZ_IC[ic] || ic; b.title = label; b.setAttribute("aria-label", label); return b;
  };
  const dzEditierbar = (e) => e && (e.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(e.tagName));

  // Artefakte (Folien, Dokument, App …) zeigt Claude als lebendige Seite, die das Fenster füllt und sich direkt
  // bedienen lässt. Die Design-Leinwand (Bildschirm in Spielauflösung, Markierungen) gibt es per „Bearbeiten“.
  const vsArtefakt = (t) => t.entwurf && lib.entwuerfe.find((x) => x.name === t.entwurf && x.typ);
  function artefaktAnsicht(t, body, d) {
    body.classList.add("dz", "va");
    const bar = el("div", "dz-bar va-bar");
    const zurueck = dzKnopf("zurueck", "Zum Code");
    zurueck.addEventListener("click", () => { t.modus = "code"; vsInhalt(); });
    const titel = el("div", "va-titel", d.titel || artTitel(d.name)); titel.title = `${t.entwurf}/${t.pfad}`;
    const neu = dzKnopf('<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2.3 5.7M20 5v6h-6"/></svg>', "Neu laden");
    const bearb = dzKnopf("stift", "Bearbeiten – Design-Ansicht mit Markierungen");
    bearb.addEventListener("click", () => { t.design = true; vsInhalt(); });
    const voll = dzKnopf(vs.gross ? "vollbildAus" : "vollbild", vs.gross ? "Vollbild beenden" : "Vollbild"); voll.classList.add("dz-voll");
    voll.addEventListener("click", () => vsGross(!vs.gross));
    const teilen = el("button", "dz-teilen"); teilen.type = "button"; teilen.innerHTML = DZ_IC.teilen + "<span>Teilen</span>";
    teilen.setAttribute("aria-haspopup", "menu");
    teilen.addEventListener("click", (e) => {
      e.stopPropagation();
      vsDropdown(teilen, (m) => {
        eintrag(m, "Im Browser öffnen", "", () => { menuZu(false); window.open(vsUrl(t), "_blank"); });
        avExportEintraege(m, t.entwurf);
        if (t.folder) eintrag(m, "Ordner öffnen", "", () => { menuZu(false); send({ type: "open_folder", path: t.folder }); });
        avSymbole(m);
      });
    });
    bar.append(zurueck, titel, el("span", "vs-fill"), neu, bearb, voll, teilen);
    const fr = el("iframe", "va-frame");
    fr.setAttribute("sandbox", "allow-scripts allow-forms allow-modals allow-downloads");
    fr.title = d.titel || artTitel(d.name);
    fr.src = vsUrl(t);
    neu.addEventListener("click", () => { fr.src = vsUrl(t) + (vsUrl(t).includes("?") ? "&" : "?") + "t=" + Date.now(); });
    fr.addEventListener("load", () => { try { fr.focus(); } catch (e) { /* egal */ } });   // Pfeiltasten gehen gleich an die Folien
    body.append(bar, fr);
  }

  function designAnsicht(t, body) {
    const art = !t.design && vsArtefakt(t);
    if (art) { artefaktAnsicht(t, body, art); return; }
    const z = dzZustand(t);
    const [W, H] = z.aufl;
    body.classList.add("dz");
    body.dataset.wz = z.werkzeug;

    // ---------- Kopfleiste
    const bar = el("div", "dz-bar");
    const zurueck = dzKnopf("zurueck", "Zum Code");
    zurueck.addEventListener("click", () => { t.modus = "code"; vsInhalt(); });
    const titel = el("button", "dz-titel"); titel.type = "button"; titel.setAttribute("aria-haspopup", "menu");
    titel.append(el("span", "", t.entwurf || t.name)); titel.insertAdjacentHTML("beforeend", DZ_IC.runter);
    titel.title = t.entwurf ? `${t.entwurf}/${t.pfad}` : t.name;
    titel.addEventListener("click", async (e) => {
      e.stopPropagation();
      let liste = [];
      if (t.entwurf) { try { const r = await fetch(`/api/entwurf/${encodeURIComponent(t.entwurf)}`); liste = r.ok ? (await r.json()).dateien : []; } catch (x) { /* egal */ } }
      vsDropdown(titel, (m) => {
        if (!t.entwurf) { const b = eintrag(m, t.name, "", () => menuZu(false), { haken: true }); b.disabled = true; return; }
        m.appendChild(el("div", "mh", t.entwurf));
        liste.forEach((f) => {
          const b = eintrag(m, f.pfad, "", () => { menuZu(false); vsOeffnen({ pfad: f.pfad, entwurf: t.entwurf, folder: t.folder }); }, { haken: f.pfad === t.pfad });
          mitIcon(b, VS_IC[f.art === "bild" ? "bild" : /\.(md|txt)$/i.test(f.pfad) ? "text" : "code"].replace(/18/g, "16"));
        });
        if (t.folder) { trenner(m); eintrag(m, "Im Ordner anzeigen", "", () => { menuZu(false); send({ type: "open_folder", path: t.folder }); }); }
      });
    });
    const voll = dzKnopf(vs.gross ? "vollbildAus" : "vollbild", vs.gross ? "Vollbild beenden" : "Vollbild"); voll.classList.add("dz-voll");
    voll.addEventListener("click", () => vsGross(!vs.gross));
    const seg = el("div", "dz-seg"); seg.setAttribute("role", "group"); seg.setAttribute("aria-label", "Größe");
    [["ausfuellen", "Ausfüllen"], ["einpassen", "Einpassen"]].forEach(([k, l]) => {
      const b = el("button", "", l); b.type = "button"; b.dataset.k = k;
      b.addEventListener("click", () => { z.modus = k; anpassen(); });
      seg.appendChild(b);
    });
    const regler = dzKnopf("regler", "Bildschirm & Hintergrund");
    regler.addEventListener("click", (e) => {
      e.stopPropagation();
      vsDropdown(regler, (m) => {
        m.appendChild(el("div", "mh", "Bildschirm (Spielauflösung)"));
        DZ_AUFL.forEach(([w, h]) => eintrag(m, `${w} × ${h}`, "", () => {
          menuZu(false); z.aufl = [w, h]; dzStandard.aufl = [w, h]; dzMerken(); vsInhalt();
        }, { haken: w === W && h === H }));
        trenner(m);
        m.appendChild(el("div", "mh", "Hintergrund"));
        [["dunkel", "Dunkel (wie im Spiel)"], ["hell", "Hell"], ["kariert", "Kariert (Transparenz)"]].forEach(([k, l]) => eintrag(m, l, "", () => {
          menuZu(false); z.hg = k; dzStandard.hg = k; dzMerken(); buehne.className = "dz-buehne hg-" + k;
        }, { haken: z.hg === k }));
        trenner(m);
        eintrag(m, "Tatsächliche Größe (100 %)", "", () => { menuZu(false); zoomAuf(1); });
        eintrag(m, "Vorschau neu laden", "", () => { menuZu(false); t.v = Date.now(); vsInhalt(); });
      });
    });
    const kommentar = dzKnopf("kommentar", "Markierungen ein-/ausblenden");
    kommentar.setAttribute("aria-pressed", String(z.sichtbar));
    kommentar.addEventListener("click", () => { z.sichtbar = !z.sichtbar; kommentar.setAttribute("aria-pressed", String(z.sichtbar)); zeichnen(); });
    const kommentarMehr = dzKnopf("runter", "Markierungen", "dz-ib dz-klein");
    kommentarMehr.addEventListener("click", (e) => {
      e.stopPropagation();
      vsDropdown(kommentarMehr, (m) => {
        eintrag(m, "Markierungen anzeigen", "", () => { menuZu(false); kommentar.click(); }, { haken: z.sichtbar });
        const weg = eintrag(m, `Alle Markierungen löschen (${z.marken.length})`, "", () => { menuZu(false); z.marken = []; z.gewaehlt = -1; zeichnen(); });
        weg.disabled = !z.marken.length;
      });
    });
    const kommentarGruppe = el("div", "dz-gruppe"); kommentarGruppe.append(kommentar, kommentarMehr);
    const teilen = el("button", "dz-teilen"); teilen.type = "button"; teilen.innerHTML = DZ_IC.teilen + "<span>Teilen</span>";
    teilen.setAttribute("aria-haspopup", "menu");
    teilen.addEventListener("click", (e) => { e.stopPropagation(); vsExportMenu(teilen, t); });
    bar.append(zurueck, titel, el("span", "vs-fill"), voll, seg, regler, el("i", "dz-trenn"), kommentarGruppe, teilen);

    // ---------- Fläche mit Bildschirm
    const flaeche = el("div", "dz-flaeche");
    const buehne = el("div", "dz-buehne hg-" + z.hg);
    buehne.style.width = W + "px"; buehne.style.height = H + "px";
    const fr = el("iframe"); fr.setAttribute("sandbox", "allow-scripts"); fr.title = "Vorschau " + (t.entwurf || t.name);
    if (t.entwurf) { const u = vsUrl(t); fr.src = u + (u.includes("?") ? "&" : "?") + "vorschau=1"; }
    else if (t.quelle) fr.src = vsUrl(t); else fr.srcdoc = t.inhalt || "";
    const raster = el("div", "dz-raster"); raster.hidden = !z.raster;
    const svg = document.createElementNS(DZ_NS, "svg"); svg.setAttribute("class", "dz-svg");
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("width", W); svg.setAttribute("height", H);
    const notizen = el("div", "dz-notizen");
    const fang = el("div", "dz-fang");
    buehne.append(fr, raster, svg, notizen, fang);
    const groesse = el("div", "dz-groesse");
    flaeche.append(buehne, groesse);

    // ---------- Werkzeugleiste unten
    const wz = el("div", "dz-werkzeuge"); wz.setAttribute("role", "toolbar"); wz.setAttribute("aria-label", "Werkzeuge");
    const wzKnopf = (k, ic, label) => {
      const b = dzKnopf(ic, label, "dz-wz"); b.dataset.wz = k;
      b.addEventListener("click", () => werkzeug(k));
      return b;
    };
    const rasterKnopf = dzKnopf("raster", "Raster (G)", "dz-wz");
    rasterKnopf.addEventListener("click", () => { z.raster = !z.raster; raster.hidden = !z.raster; rasterKnopf.setAttribute("aria-pressed", String(z.raster)); });
    rasterKnopf.setAttribute("aria-pressed", String(z.raster));
    const formKnopf = wzKnopf("form", z.form, DZ_FORMEN[z.form] + " (R)");
    const formMehr = dzKnopf("runter", "Form wählen", "dz-wz dz-klein");
    formMehr.addEventListener("click", (e) => {
      e.stopPropagation();
      vsDropdown(formMehr, (m) => Object.entries(DZ_FORMEN).forEach(([k, l]) => {
        const b = eintrag(m, l, "", () => { menuZu(false); z.form = k; formKnopf.innerHTML = DZ_IC[k]; formKnopf.title = l + " (R)"; werkzeug("form"); }, { haken: z.form === k });
        mitIcon(b, DZ_IC[k].replace(/18/g, "16"));
      }));
    });
    const formGruppe = el("div", "dz-gruppe"); formGruppe.append(formKnopf, formMehr);
    const fragen = el("button", "dz-fragen"); fragen.type = "button"; fragen.innerHTML = DZ_IC.fragen + "<span>Nova fragen</span>";
    fragen.addEventListener("click", (e) => { e.stopPropagation(); frageFenster(); });
    wz.append(wzKnopf("auswahl", "auswahl", "Auswählen & Elemente verschieben (V)"), wzKnopf("bedienen", "bedienen", "UI bedienen – Knöpfe klicken (B)"),
              wzKnopf("hand", "hand", "Ansicht verschieben (H oder Leertaste)"), el("i", "dz-trenn"),
              wzKnopf("text", "text", "Text (T)"), rasterKnopf, wzKnopf("notiz", "notiz", "Notiz (N)"), wzKnopf("stift", "stift", "Stift (P)"),
              formGruppe, el("i", "dz-trenn"), fragen);
    body.append(bar, flaeche, wz);

    let ed = null;   // Element-Bearbeitung (wird unten eingerichtet)
    // ---------- Zoom & Lage
    function lage() {
      buehne.style.transform = `translate(${z.x}px, ${z.y}px) scale(${z.zoom})`;
      seg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.k === z.modus)));
      groesse.textContent = `${W} × ${H} · ${Math.round(z.zoom * 100)} %`;
      zeichnen(); if (typeof elZeichnen === "function" && ed) elZeichnen();
    }
    function anpassen() {
      const fw = flaeche.clientWidth, fh = flaeche.clientHeight; if (!fw || !fh) return;
      const rand = 28;
      if (z.modus === "einpassen") {
        const pb = ed && ed.panel ? 320 : 0;
        z.zoom = Math.max(0.05, Math.min((fw - pb - 2 * rand) / W, (fh - 2 * rand - 56) / H));
        z.x = (fw - pb - W * z.zoom) / 2; z.y = Math.max(rand, (fh - 56 - H * z.zoom) / 2);
      } else if (z.modus === "ausfuellen") {
        z.zoom = fw / W; z.x = 0; z.y = Math.max(0, (fh - H * z.zoom) / 2);
      }
      lage();
    }
    function zoomAuf(neu, px, py) {
      const fw = flaeche.clientWidth, fh = flaeche.clientHeight;
      if (px == null) { px = fw / 2; py = fh / 2; }
      neu = Math.max(0.05, Math.min(4, neu));
      z.x = px - (px - z.x) * (neu / z.zoom); z.y = py - (py - z.y) * (neu / z.zoom);
      z.zoom = neu; z.modus = "frei"; lage();
    }
    flaeche.addEventListener("wheel", (e) => {
      e.preventDefault();
      const r = flaeche.getBoundingClientRect();
      if (e.ctrlKey || e.metaKey) zoomAuf(z.zoom * Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top);
      else { z.x -= e.shiftKey ? e.deltaY : e.deltaX; z.y -= e.shiftKey ? 0 : e.deltaY; lage(); }
    }, { passive: false });
    const ro = new ResizeObserver(() => { if (z.modus !== "frei") anpassen(); });
    ro.observe(flaeche);

    // Bildschirm-Koordinaten (in Spielpixeln) aus einem Mausereignis
    const punkt = (e) => { const r = buehne.getBoundingClientRect(); return [Math.round((e.clientX - r.left) / z.zoom), Math.round((e.clientY - r.top) / z.zoom)]; };

    // ---------- Werkzeuge
    function werkzeug(k) {
      const vorher = z.werkzeug;
      z.werkzeug = k; body.dataset.wz = k;
      if (ed && (k === "bedienen") !== (vorher === "bedienen")) {   // Bedienen: Klicks gehen wieder an die UI
        anIframe({ __jarvis: "design", an: k !== "bedienen", regeln: ed.regeln, gesperrt: ed.gesperrt });
        if (k === "bedienen") { ed.info = null; elZeichnen(); panel.hidden = true; }
      }
      if (ed && k !== "auswahl") hoverRahmen.hidden = true;
      wz.querySelectorAll("[data-wz]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.wz === k)));
    }
    let ziehen = null, leertaste = false;
    const pan = (e) => ({ art: "pan", sx: e.clientX, sy: e.clientY, ox: z.x, oy: z.y });
    flaeche.addEventListener("pointerdown", (e) => {   // mittlere Maustaste oder Leertaste: verschieben (auch neben dem Bildschirm)
      if (e.target !== flaeche && !(e.button === 1 || leertaste)) return;
      if (e.target === flaeche && z.werkzeug === "auswahl" && e.button === 0 && !leertaste) { z.gewaehlt = -1; zeichnen(); }
      if (e.button === 1 || leertaste || z.werkzeug === "hand") { e.preventDefault(); ziehen = pan(e); flaeche.setPointerCapture(e.pointerId); flaeche.classList.add("zieht"); }
    });
    fang.addEventListener("pointerdown", (e) => {
      if (e.button === 2) return;
      e.preventDefault(); e.stopPropagation();
      fang.setPointerCapture(e.pointerId);
      if (e.button === 1 || leertaste || z.werkzeug === "hand") { ziehen = pan(e); flaeche.classList.add("zieht"); return; }
      const [x, y] = punkt(e);
      if (z.werkzeug === "text" || z.werkzeug === "notiz") {
        z.marken.push({ art: z.werkzeug, x, y, text: "" }); z.gewaehlt = z.marken.length - 1;
        werkzeug("auswahl"); zeichnen();
        const n = notizen.querySelector(`[data-i="${z.gewaehlt}"] [contenteditable]`); if (n) n.focus();
        return;
      }
      if (z.werkzeug === "stift") { const m = { art: "stift", punkte: [[x, y]] }; z.marken.push(m); ziehen = { art: "neu", m }; }
      else if (z.werkzeug === "form") { const m = { art: z.form, x1: x, y1: y, x2: x, y2: y }; z.marken.push(m); ziehen = { art: "neu", m }; }
      z.gewaehlt = -1; zeichnen();
    });
    const bewegen = (e) => {
      if (!ziehen) return;
      if (ziehen.art === "pan") { z.x = ziehen.ox + e.clientX - ziehen.sx; z.y = ziehen.oy + e.clientY - ziehen.sy; lage(); return; }
      const [x, y] = punkt(e);
      if (ziehen.art === "neu") {
        if (ziehen.m.art === "stift") ziehen.m.punkte.push([x, y]); else { ziehen.m.x2 = x; ziehen.m.y2 = y; }
        zeichnen();
      } else if (ziehen.art === "notiz") {
        if (Math.abs(e.clientX - ziehen.sx) + Math.abs(e.clientY - ziehen.sy) > 3) ziehen.bewegt = true;
        if (ziehen.bewegt) { ziehen.m.x = ziehen.mx + Math.round((e.clientX - ziehen.sx) / z.zoom); ziehen.m.y = ziehen.my + Math.round((e.clientY - ziehen.sy) / z.zoom); zeichnen(); }
      }
    };
    const loslassen = () => {
      if (!ziehen) return;
      const zg = ziehen; ziehen = null; flaeche.classList.remove("zieht");
      if (zg.art === "neu") {   // winzige Formen (versehentliche Klicks) verwerfen
        const m = zg.m, klein = m.art === "stift" ? m.punkte.length < 3 : Math.abs(m.x2 - m.x1) + Math.abs(m.y2 - m.y1) < 8;
        if (klein) z.marken.splice(z.marken.indexOf(m), 1);
        zeichnen();
      } else if (zg.art === "notiz" && !zg.bewegt) {
        const n = notizen.querySelector(`[data-i="${zg.i}"] [contenteditable]`);
        if (n) { n.focus(); const s = getSelection(); s.selectAllChildren(n); s.collapseToEnd(); }
      }
    };
    [fang, flaeche].forEach((x) => { x.addEventListener("pointermove", bewegen); x.addEventListener("pointerup", loslassen); x.addEventListener("pointercancel", loslassen); });

    // ---------- Markierungen zeichnen (Striche bleiben bei jedem Zoom gleich dick, Notizen gleich groß)
    function zeichnen() {
      svg.replaceChildren(); notizen.replaceChildren();
      if (!z.sichtbar) return;
      const s = (tag, attr) => { const n = document.createElementNS(DZ_NS, tag); Object.entries(attr).forEach(([k, v]) => n.setAttribute(k, v)); return n; };
      z.marken.forEach((m, i) => {
        if (m.art === "text" || m.art === "notiz") {
          const n = el("div", "dz-" + m.art + (i === z.gewaehlt ? " gewaehlt" : "")); n.dataset.i = i;
          n.style.left = m.x + "px"; n.style.top = m.y + "px"; n.style.transform = `scale(${1 / z.zoom})`;
          const tx = el("div", "dz-nt"); tx.contentEditable = "true"; tx.spellcheck = false; tx.textContent = m.text;
          tx.dataset.ph = m.art === "notiz" ? "Notiz …" : "Text …";
          tx.addEventListener("input", () => { m.text = tx.innerText.trim(); });
          tx.addEventListener("blur", () => { if (!m.text && z.marken.includes(m)) { z.marken.splice(z.marken.indexOf(m), 1); z.gewaehlt = -1; zeichnen(); } });
          tx.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.preventDefault(); tx.blur(); } e.stopPropagation(); });
          n.addEventListener("pointerdown", (e) => {
            if (document.activeElement === tx) return;   // beim Schreiben normal markieren
            e.preventDefault(); e.stopPropagation();
            z.gewaehlt = i; notizen.querySelectorAll(".gewaehlt").forEach((x) => x.classList.remove("gewaehlt")); n.classList.add("gewaehlt");
            ziehen = { art: "notiz", i, m, sx: e.clientX, sy: e.clientY, mx: m.x, my: m.y, bewegt: false };
            flaeche.setPointerCapture(e.pointerId);
          });
          if (m.art === "notiz") {
            const x = el("button", "dz-nx"); x.type = "button"; x.title = "Notiz löschen"; x.innerHTML = "×";
            x.addEventListener("pointerdown", (e) => e.stopPropagation());
            x.addEventListener("click", () => { z.marken.splice(i, 1); z.gewaehlt = -1; zeichnen(); });
            n.appendChild(x);
          }
          n.appendChild(tx); notizen.appendChild(n);
          return;
        }
        const g = s("g", { class: "dz-m" + (i === z.gewaehlt ? " gewaehlt" : ""), "data-i": i });
        let form;
        if (m.art === "stift") form = s("polyline", { points: m.punkte.map((p) => p.join(",")).join(" ") });
        else if (m.art === "rechteck") form = s("rect", { x: Math.min(m.x1, m.x2), y: Math.min(m.y1, m.y2), width: Math.abs(m.x2 - m.x1), height: Math.abs(m.y2 - m.y1), rx: 4 / z.zoom });
        else if (m.art === "ellipse") form = s("ellipse", { cx: (m.x1 + m.x2) / 2, cy: (m.y1 + m.y2) / 2, rx: Math.abs(m.x2 - m.x1) / 2, ry: Math.abs(m.y2 - m.y1) / 2 });
        else {
          const w = Math.atan2(m.y2 - m.y1, m.x2 - m.x1), l = 16 / z.zoom;
          const a = [m.x2 - l * Math.cos(w - 0.45), m.y2 - l * Math.sin(w - 0.45)], b = [m.x2 - l * Math.cos(w + 0.45), m.y2 - l * Math.sin(w + 0.45)];
          form = s("path", { d: `M${m.x1},${m.y1}L${m.x2},${m.y2}M${a.join(",")}L${m.x2},${m.y2}L${b.join(",")}` });
        }
        const treffer = form.cloneNode(); treffer.setAttribute("class", "hit");
        form.setAttribute("class", "sicht");
        g.append(treffer, form);
        treffer.addEventListener("pointerdown", (e) => {
          if (z.werkzeug !== "auswahl") return;
          e.stopPropagation(); z.gewaehlt = i; zeichnen();
        });
        svg.appendChild(g);
      });
    }

    // ---------- "Nova fragen": Wunsch + Markierungen als Änderungsauftrag in den Chat
    let pop = null;
    function frageFenster() {
      if (pop) { pop.remove(); pop = null; return; }
      pop = el("form", "dz-pop"); pop.setAttribute("aria-label", "Nova fragen");
      const ta = el("textarea"); ta.rows = 3;
      ta.placeholder = t.entwurf ? `Was soll Nova an ${t.entwurf} ändern?` : "Was soll Nova ändern?";
      const n = z.marken.filter((m) => !(m.art === "text" || m.art === "notiz") || m.text).length;
      const info = el("small", "", n ? `${n === 1 ? "1 Markierung wird" : n + " Markierungen werden"} mitgeschickt – Nova sieht, auf welche Elemente ${n === 1 ? "sie zeigt" : "sie zeigen"}.` : "Tipp: Mit Notiz, Stift oder Rechteck kannst du Stellen markieren.");
      const kn = el("div", "dz-pop-k");
      const ab = el("button", "tool", "Abbrechen"); ab.type = "button";
      const ok = el("button", "tool pri", "Senden"); ok.type = "submit";
      kn.append(ab, ok); pop.append(ta, info, kn);
      ab.addEventListener("click", () => { pop.remove(); pop = null; });
      ta.addEventListener("keydown", (e) => {
        e.stopPropagation();
        if (e.key === "Escape") { pop.remove(); pop = null; }
        else if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); pop.requestSubmit(); }
      });
      pop.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!t.entwurf) { hinweis("Nova kann nur FiveM-Entwürfe ändern"); return; }
        if (!ta.value.trim() && !n) { ta.focus(); return; }
        if (state !== "idle" && state !== "speaking") { hinweis("Nova antwortet gerade – gleich noch einmal versuchen"); return; }
        ok.disabled = true; ok.textContent = "Sendet …";
        const text = await auftrag(ta.value.trim());
        send({ type: "text", text });
        pop.remove(); pop = null; hinweis("An Nova geschickt");
      });
      body.appendChild(pop); ta.focus();
    }
    // fragt den Vorschau-Helfer im iframe, welches Element an einem Punkt liegt
    function elementeAn(punkte) {
      return new Promise((fertig) => {
        const id = Math.random().toString(36).slice(2);
        const an = (e) => { if (e.source === fr.contentWindow && e.data && e.data.__jarvis === "elemente_antwort" && e.data.id === id) { removeEventListener("message", an); fertig(e.data.elemente || []); } };
        addEventListener("message", an);
        setTimeout(() => { removeEventListener("message", an); fertig([]); }, 800);
        try { fr.contentWindow.postMessage({ __jarvis: "elemente", id, punkte }, "*"); } catch (x) { fertig([]); }
      });
    }
    async function auftrag(wunsch) {
      const marken = z.marken.filter((m) => !(m.art === "text" || m.art === "notiz") || m.text);
      const box = (m) => m.art === "stift"
        ? [Math.min(...m.punkte.map((p) => p[0])), Math.min(...m.punkte.map((p) => p[1])), Math.max(...m.punkte.map((p) => p[0])), Math.max(...m.punkte.map((p) => p[1]))]
        : [Math.min(m.x1, m.x2), Math.min(m.y1, m.y2), Math.max(m.x1, m.x2), Math.max(m.y1, m.y2)];
      const punkte = marken.map((m) => m.art === "text" || m.art === "notiz" ? [m.x, m.y] : m.art === "pfeil" ? [m.x2, m.y2] : (([a, b, c, d]) => [(a + c) / 2, (b + d) / 2])(box(m)));
      const elemente = marken.length ? await elementeAn(punkte) : [];
      const auf = (i) => elemente[i] ? ` – zeigt auf ${elemente[i]}` : "";
      const zeilen = marken.map((m, i) => {
        if (m.art === "notiz" || m.art === "text") return `${i + 1}. ${m.art === "notiz" ? "Notiz" : "Text"} bei x=${m.x}, y=${m.y}: „${m.text}“${auf(i)}`;
        const [a, b, c, d] = box(m);
        if (m.art === "pfeil") return `${i + 1}. Pfeil von (${m.x1}, ${m.y1}) nach (${m.x2}, ${m.y2})${auf(i)}`;
        return `${i + 1}. ${m.art === "stift" ? "Freihand-Markierung" : DZ_FORMEN[m.art]} um x=${a}–${c}, y=${b}–${d}${auf(i)}`;
      });
      let text = `Ändere die UI von ${t.entwurf}: ${wunsch || "Bitte die markierten Stellen wie in den Notizen beschrieben anpassen."}`;
      if (zeilen.length) text += `\n\nMarkierungen in der Vorschau (Bildschirm ${W}×${H}):\n` + zeilen.join("\n");
      return text;
    }

    // ---------- Elemente bearbeiten: auswählen, verschieben, Größe, Leiste oben, Eigenschaften
    // Die Vorschau (nui_vorschau.js im iframe) wählt aus und verschiebt; hier entstehen Rahmen, Leiste und Panel.
    // Gespeichert wird in html/nova_design.css des Entwurfs (Novas Dateien bleiben unangetastet).
    ed = { info: null, regeln: {}, gesperrt: [], verlauf: [], zukunft: [], bereit: false, panel: !!dzStandard.panel,
                 tab: "eig", pop: null, letzterSchritt: 0, speicherT: 0, ziehStart: null };
    const hoverRahmen = el("div", "dz-hover"); hoverRahmen.hidden = true;
    const selRahmen = el("div", "dz-sel"); selRahmen.hidden = true;
    const selName = el("span", "dz-sel-name");
    selRahmen.appendChild(selName);
    ["nw", "ne", "sw", "se"].forEach((k) => { const g = el("i", "dz-griff " + k); g.dataset.k = k; selRahmen.appendChild(g); });
    raster.after(hoverRahmen, selRahmen);
    const elLeiste = el("div", "dz-elleiste"); elLeiste.hidden = true; elLeiste.setAttribute("role", "toolbar"); elLeiste.setAttribute("aria-label", "Element");
    flaeche.appendChild(elLeiste);
    const panel = el("aside", "dz-eig"); panel.hidden = true; panel.setAttribute("aria-label", "Eigenschaften");
    body.appendChild(panel);
    const ED_IC = {
      fuellung: DZ_SVG('<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M6 18L18 6"/>'),
      rahmen: DZ_SVG('<path d="M4 7h16M4 12h16M4 17h16"/>'),
      radius: DZ_SVG('<path d="M5 19V11a6 6 0 0 1 6-6h8"/>'),
      abstand: DZ_SVG('<rect x="3.5" y="3.5" width="17" height="17" rx="2"/><rect x="8" y="8" width="8" height="8" rx="1"/>'),
      schloss: DZ_SVG('<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/>'),
      offen: DZ_SVG('<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V8a4 4 0 0 1 7.6-1.7"/>'),
      kommentar: DZ_IC.kommentar, eig: DZ_IC.regler,
      zu: DZ_SVG('<path d="M6 6l12 12M18 6L6 18"/>', 16),
    };
    const sel = () => ed.info && ed.info.sel;
    const meine = (s = sel()) => (s && ed.regeln[s]) || {};
    const gesperrt = (s = sel()) => !!s && ed.gesperrt.includes(s);
    const anIframe = (d) => { try { fr.contentWindow.postMessage(d, "*"); } catch (x) { /* egal */ } };
    const px = (v) => { const n = parseFloat(v); return Number.isFinite(n) ? Math.round(n * 10) / 10 : 0; };
    const hexVon = (c) => {
      const m = /rgba?\(\s*(\d+)[, ]+(\d+)[, ]+(\d+)(?:[,/ ]+([\d.]+))?/.exec(c || "");
      if (!m) return { hex: "#000000", leer: true };
      const a = m[4] == null ? 1 : +m[4];
      return { hex: "#" + [m[1], m[2], m[3]].map((x) => (+x).toString(16).padStart(2, "0")).join(""), leer: a === 0 };
    };
    const verschiebung = (s = sel()) => { const m = /(-?[\d.]+)px\s+(-?[\d.]+)px/.exec(meine(s).translate || ""); return m ? [+m[1], +m[2]] : [0, 0]; };

    // Änderungen: immer den ganzen Stand an die Vorschau schicken (macht Rückgängig einfach)
    function schritt() {
      const jetzt = Date.now();
      if (jetzt - ed.letzterSchritt > 700) { ed.verlauf.push(JSON.stringify({ r: ed.regeln, g: ed.gesperrt })); if (ed.verlauf.length > 100) ed.verlauf.shift(); }
      ed.letzterSchritt = jetzt; ed.zukunft = [];
    }
    function senden() { anIframe({ __jarvis: "regeln", regeln: ed.regeln, gesperrt: ed.gesperrt }); speichernBald(); }
    function setzen(props, opt = {}) {
      const s = sel(); if (!s) return;
      if (gesperrt(s) && !opt.trotzSperre) { hinweis("Element ist gesperrt – erst entsperren"); return; }
      if (!opt.ohneSchritt) schritt();
      const r = Object.assign({}, ed.regeln[s] || {});
      Object.entries(props).forEach(([k, v]) => { if (v === "" || v == null) delete r[k]; else r[k] = String(v); });
      if (Object.keys(r).length) ed.regeln[s] = r; else delete ed.regeln[s];
      senden();
    }
    function zurueckSpringen(von, nach) {
      if (!von.length) return false;
      nach.push(JSON.stringify({ r: ed.regeln, g: ed.gesperrt }));
      const d = JSON.parse(von.pop()); ed.regeln = d.r; ed.gesperrt = d.g; ed.letzterSchritt = 0;
      senden(); return true;
    }
    let speichernLaeuft = null;
    function speichernBald() {
      if (!t.entwurf) return;
      clearTimeout(ed.speicherT);
      ed.speicherT = setTimeout(async () => {
        const daten = JSON.stringify({ regeln: ed.regeln, gesperrt: ed.gesperrt });
        try {
          await speichernLaeuft;
          speichernLaeuft = fetch(`/api/entwurf/${encodeURIComponent(t.entwurf)}/design`, { method: "POST", headers: { "Content-Type": "application/json" }, body: daten });
          const r = await speichernLaeuft;
          if (!r.ok) throw new Error();
          panel.dataset.status = "gespeichert";
        } catch (x) { hinweis("Design-Änderung konnte nicht gespeichert werden"); }
      }, 450);
    }

    // ---------- Rahmen und Leiste zeichnen
    function elZeichnen() {
      buehne.style.setProperty("--dzinv", String(1 / z.zoom));
      const i = ed.info;
      selRahmen.hidden = !i;
      if (i) {
        const [x, y, w, h] = i.rect;
        Object.assign(selRahmen.style, { left: x + "px", top: y + "px", width: w + "px", height: h + "px" });
        selRahmen.classList.toggle("gesperrt", gesperrt());
        selName.textContent = (gesperrt() ? "🔒 " : "") + i.name + `  ${Math.round(w)} × ${Math.round(h)}`;
      }
      if (!i) { elLeiste.hidden = true; popZu(); return; }
      elLeiste.hidden = false;
      const fw = flaeche.clientWidth, [x, y, w, h] = i.rect;
      const lw = elLeiste.offsetWidth || 300, lh = elLeiste.offsetHeight || 40;
      let l = z.x + (x + w / 2) * z.zoom - lw / 2, o = z.y + y * z.zoom - lh - 12;
      if (o < 6) o = z.y + (y + h) * z.zoom + 12;
      const rechts = panel.hidden ? 0 : panel.offsetWidth + 16;
      l = Math.max(6, Math.min(fw - lw - 6 - rechts, l)); o = Math.max(6, Math.min(flaeche.clientHeight - lh - 70, o));
      elLeiste.style.left = l + "px"; elLeiste.style.top = o + "px";
      if (ed.pop) { ed.pop.style.left = l + "px"; ed.pop.style.top = (o + lh + 6) + "px"; }
    }
    const leisteKnopf = (ic, label, fn) => {
      const b = el("button", "dz-ek"); b.type = "button"; b.innerHTML = ED_IC[ic]; b.title = label; b.setAttribute("aria-label", label); b.dataset.ic = ic;
      b.addEventListener("click", (e) => { e.stopPropagation(); fn(b); });
      return b;
    };
    function leisteBauen() {
      elLeiste.replaceChildren(
        leisteKnopf("fuellung", "Füllfarbe", (b) => popAuf(b, popFuellung)),
        leisteKnopf("rahmen", "Rahmen", (b) => popAuf(b, popRahmen)),
        el("i", "dz-trenn"),
        leisteKnopf("radius", "Eckradius", (b) => popAuf(b, popRadius)),
        leisteKnopf("abstand", "Abstände", (b) => popAuf(b, popAbstand)),
        leisteKnopf(gesperrt() ? "schloss" : "offen", gesperrt() ? "Entsperren" : "Sperren (nicht verschieben/ändern)", () => {
          const s = sel(); if (!s) return;
          schritt();
          ed.gesperrt = gesperrt(s) ? ed.gesperrt.filter((x) => x !== s) : [...ed.gesperrt, s];
          senden(); leisteBauen(); elZeichnen(); if (ed.panel) panelBauen();
        }),
        el("i", "dz-trenn"),
        leisteKnopf("kommentar", "Dieses Element kommentieren", () => {
          const [x, y, w] = ed.info.rect;
          z.marken.push({ art: "notiz", x: Math.round(Math.min(W - 210, x + w + 10)), y: Math.round(Math.max(0, y)), text: "" });
          z.gewaehlt = z.marken.length - 1; zeichnen();
          const n = notizen.querySelector(`[data-i="${z.gewaehlt}"] [contenteditable]`); if (n) n.focus();
        }),
        leisteKnopf("eig", "Eigenschaften", () => panelUmschalten()),
      );
      const ek = elLeiste.querySelector('[data-ic="eig"]'); if (ek) ek.setAttribute("aria-pressed", String(ed.panel));
      const sk = elLeiste.querySelector('[data-ic="schloss"],[data-ic="offen"]'); if (sk) sk.setAttribute("aria-pressed", String(gesperrt()));
    }

    // ---------- kleine Felder für Leisten-Popups und Panel
    function zahl(label, wert, fn, opt = {}) {
      const w = el("label", "dz-f" + (opt.kurz ? " kurz" : ""));
      if (label) w.appendChild(el("span", "dz-fl", label));
      const i = el("input"); i.type = "number"; i.value = wert; i.step = opt.step || 1; if (opt.min != null) i.min = opt.min; if (opt.max != null) i.max = opt.max;
      i.addEventListener("change", () => { if (i.value !== "") fn(+i.value); });
      i.addEventListener("keydown", (e) => { e.stopPropagation(); if (e.key === "Enter") i.blur(); });
      w.appendChild(i);
      if (opt.einheit) w.appendChild(el("span", "dz-fe", opt.einheit));
      return w;
    }
    function farbe(label, css, fn, opt = {}) {
      const w = el("div", "dz-f dz-farbe");
      if (label) w.appendChild(el("span", "dz-fl", label));
      const { hex, leer } = hexVon(css);
      const i = el("input"); i.type = "color"; i.value = hex; i.setAttribute("aria-label", label || "Farbe");
      const tx = el("input", "dz-hex"); tx.value = leer ? "Keine" : hex.toUpperCase(); tx.spellcheck = false; tx.setAttribute("aria-label", (label || "Farbe") + " als Hex");
      i.addEventListener("input", () => { tx.value = i.value.toUpperCase(); fn(i.value, true); });
      i.addEventListener("change", () => fn(i.value));
      tx.addEventListener("keydown", (e) => { e.stopPropagation(); if (e.key === "Enter") tx.blur(); });
      tx.addEventListener("change", () => { const v = tx.value.trim(); if (/^keine$/i.test(v)) fn(opt.keine || "transparent"); else if (/^#?[0-9a-f]{3,8}$/i.test(v)) fn(v[0] === "#" ? v : "#" + v); });
      w.append(i, tx);
      if (opt.keineKnopf) { const k = el("button", "dz-mini", "Keine"); k.type = "button"; k.addEventListener("click", () => fn(opt.keine || "transparent")); w.appendChild(k); }
      return w;
    }
    function segFeld(label, optionen, aktiv, fn) {
      const w = el("div", "dz-f");
      if (label) w.appendChild(el("span", "dz-fl", label));
      const g = el("div", "dz-eseg"); g.setAttribute("role", "group"); if (label) g.setAttribute("aria-label", label);
      optionen.forEach(([wert, text, titel]) => {
        const b = el("button", "", ""); b.type = "button"; b.innerHTML = text; b.title = titel || ""; b.setAttribute("aria-pressed", String(wert === aktiv));
        b.addEventListener("click", () => fn(wert));
        g.appendChild(b);
      });
      w.appendChild(g); return w;
    }
    function auswahlFeld(label, optionen, aktiv, fn) {
      const w = el("label", "dz-f"); w.appendChild(el("span", "dz-fl", label));
      const s = el("select"); optionen.forEach(([v, l]) => { const o = el("option", "", l); o.value = v; o.selected = v === aktiv; s.appendChild(o); });
      s.addEventListener("change", () => fn(s.value)); s.addEventListener("keydown", (e) => e.stopPropagation());
      w.appendChild(s); return w;
    }
    const st = () => ed.info.stil;
    const RAHMEN_ART = [["none", "∅", "Kein Rahmen"], ["solid", "──", "Linie"], ["dashed", "- -", "Gestrichelt"], ["dotted", "···", "Gepunktet"]];

    // ---------- Popups der Leiste
    function popZu() { if (ed.pop) { ed.pop.remove(); ed.pop = null; elLeiste.querySelectorAll("[aria-expanded]").forEach((b) => b.removeAttribute("aria-expanded")); } }
    function popAuf(knopf, bauen) {
      const offen = knopf.getAttribute("aria-expanded") === "true";
      popZu(); if (offen || !ed.info) return;
      ed.pop = el("div", "dz-elpop"); ed.pop.addEventListener("pointerdown", (e) => e.stopPropagation());
      ed.pop.appendChild(el("div", "dz-pt", knopf.title));
      bauen(ed.pop); flaeche.appendChild(ed.pop); knopf.setAttribute("aria-expanded", "true"); elZeichnen();
    }
    const popFuellung = (p) => {
      const leer = hexVon(st().backgroundColor).leer && st().backgroundImage === "none";
      p.appendChild(farbe("Füllung", leer ? "rgba(0,0,0,0)" : st().backgroundColor, (v, live) => setzen({ "background-color": v, "background-image": "none" }, { ohneSchritt: live }), { keineKnopf: true }));
      if (st().backgroundImage !== "none") p.appendChild(el("small", "dz-hw", "Hat einen Farbverlauf – eine Farbe ersetzt ihn."));
      p.appendChild(zahl("Deckkraft", Math.round(+st().opacity * 100), (v) => setzen({ opacity: Math.max(0, Math.min(100, v)) / 100 }), { einheit: "%", min: 0, max: 100 }));
    };
    const popRahmen = (p) => {
      p.appendChild(segFeld("Art", RAHMEN_ART, st().borderTopStyle, (v) => { setzen(v === "none" ? { border: "none" } : { "border-style": v, "border-width": (px(st().borderTopWidth) || 1) + "px" }); popNeu(popRahmen); }));
      p.appendChild(zahl("Breite", px(st().borderTopWidth), (v) => setzen({ "border-width": v + "px", "border-style": st().borderTopStyle === "none" ? "solid" : st().borderTopStyle }), { einheit: "px", min: 0 }));
      p.appendChild(farbe("Farbe", st().borderTopColor, (v, live) => setzen({ "border-color": v }, { ohneSchritt: live })));
    };
    const popRadius = (p) => {
      const w = el("div", "dz-f"); w.appendChild(el("span", "dz-fl", "Radius"));
      const r = el("input"); r.type = "range"; r.min = 0; r.max = 64; r.value = px(st().borderTopLeftRadius);
      const n = zahl("", px(st().borderTopLeftRadius), (v) => { r.value = v; setzen({ "border-radius": v + "px" }); }, { einheit: "px", min: 0, kurz: true });
      r.addEventListener("input", () => { n.querySelector("input").value = r.value; setzen({ "border-radius": r.value + "px" }, { ohneSchritt: true }); });
      r.addEventListener("pointerdown", () => schritt());
      w.append(r, n); p.appendChild(w);
    };
    const popAbstand = (p) => {
      p.appendChild(el("div", "dz-fl", "Innenabstand"));
      p.appendChild(abstand4("padding"));
      p.appendChild(zahl("Alle Seiten", "", (v) => { setzen({ padding: v + "px" }); popNeu(popAbstand); }, { einheit: "px", min: 0 }));
      p.appendChild(zahl("Abstand zw. Kindern", px(st().gap), (v) => setzen({ gap: v + "px" }), { einheit: "px", min: 0 }));
    };
    const popNeu = (bauen) => { if (!ed.pop) return; const titel = ed.pop.firstChild; ed.pop.replaceChildren(titel); bauen(ed.pop); };
    function abstand4(art) {
      const g = el("div", "dz-vier");
      [["Top", "oben", "↑"], ["Right", "rechts", "→"], ["Bottom", "unten", "↓"], ["Left", "links", "←"]].forEach(([k, l, pfeil]) => {
        const f = zahl(pfeil, px(st()[art + k]), (v) => setzen({ [`${art}-${l === "oben" ? "top" : l === "rechts" ? "right" : l === "unten" ? "bottom" : "left"}`]: v + "px" }), { einheit: "px", kurz: true });
        f.title = `${art === "padding" ? "Innenabstand" : "Außenabstand"} ${l}`;
        g.appendChild(f);
      });
      return g;
    }

    // ---------- Eigenschaften-Panel (wie bei Claude Design)
    function panelUmschalten(an = !ed.panel) {
      ed.panel = an; dzStandard.panel = an; dzMerken(); if (z.modus !== "frei") requestAnimationFrame(anpassen);
      panel.hidden = !an || !ed.info; if (an) panelBauen();
      const ek = elLeiste.querySelector('[data-ic="eig"]'); if (ek) ek.setAttribute("aria-pressed", String(an));
    }
    function abschnitt(titel) { const s = el("section", "dz-ab"); s.appendChild(el("h4", "", titel)); return s; }
    function panelBauen() {
      if (!ed.panel || !ed.info) { panel.hidden = true; return; }
      panel.hidden = false;
      const fokus = panel.contains(document.activeElement) ? document.activeElement : null;
      if (fokus && /^(INPUT|SELECT)$/.test(fokus.tagName)) return;   // nicht unter den Fingern neu bauen
      const i = ed.info, s = i.stil;
      panel.replaceChildren();
      const kopf = el("div", "dz-eig-kopf");
      [["eig", "Eigenschaften"], ["code", "Code"], ["anp", "Anpassungen"]].forEach(([k, l]) => {
        const b = el("button", "dz-tab", l); b.type = "button"; b.setAttribute("aria-pressed", String(ed.tab === k));
        b.addEventListener("click", () => { ed.tab = k; panelBauen(); }); kopf.appendChild(b);
      });
      const zu = el("button", "dz-ib dz-eig-zu"); zu.type = "button"; zu.innerHTML = ED_IC.zu; zu.title = "Schließen"; zu.setAttribute("aria-label", "Eigenschaften schließen");
      zu.addEventListener("click", () => panelUmschalten(false));
      kopf.append(el("span", "vs-fill"), zu);
      const inhalt = el("div", "dz-eig-inhalt");
      panel.append(kopf, inhalt);

      if (ed.tab === "code") {
        inhalt.appendChild(el("div", "dz-fl", "HTML"));
        inhalt.appendChild(el("pre", "dz-code", i.html));
        const r = meine();
        inhalt.appendChild(el("div", "dz-fl", "Deine Anpassungen (nova_design.css)"));
        inhalt.appendChild(el("pre", "dz-code", Object.keys(r).length ? `${i.sel} {\n${Object.entries(r).map(([k, v]) => `  ${k}: ${v} !important;`).join("\n")}\n}` : "– noch keine –"));
        return;
      }
      if (ed.tab === "anp") {
        const alle = Object.entries(ed.regeln);
        if (!alle.length) inhalt.appendChild(el("p", "dz-hw", "Noch keine Anpassungen. Wähle ein Element in der Vorschau und ändere es."));
        alle.forEach(([sl, props]) => {
          const z1 = el("div", "dz-anp");
          const b = el("button", "dz-anp-sel", sl.replace(/^body > /, "")); b.type = "button"; b.title = "Auswählen";
          b.addEventListener("click", () => anIframe({ __jarvis: "waehle", sel: sl }));
          const x = el("button", "dz-mini", "×"); x.type = "button"; x.title = "Diese Anpassungen verwerfen";
          x.addEventListener("click", () => { schritt(); delete ed.regeln[sl]; senden(); panelBauen(); });
          z1.append(b, x, el("small", "", Object.entries(props).map(([k, v]) => `${k}: ${v}`).join(" · ")));
          inhalt.appendChild(z1);
        });
        if (alle.length) {
          const weg = el("button", "tool", "Alle Anpassungen verwerfen"); weg.type = "button";
          weg.addEventListener("click", () => {
            if (weg.dataset.sicher !== "1") { weg.dataset.sicher = "1"; weg.textContent = "Wirklich alle verwerfen?"; return; }
            schritt(); ed.regeln = {}; senden(); panelBauen();
          });
          inhalt.appendChild(weg);
        }
        return;
      }

      // Baum: Eltern, Element, Kinder
      const baum = el("div", "dz-baum");
      const knoten = (n, tiefe, aktiv) => {
        const b = el("button", "dz-kn" + (aktiv ? " aktiv" : "")); b.type = "button"; b.style.paddingLeft = (8 + tiefe * 12) + "px";
        b.append(el("b", "", n.name), el("span", "", n.text ? ` „${n.text}“` : ""));
        if (!aktiv) b.addEventListener("click", () => anIframe({ __jarvis: "waehle", sel: n.sel }));
        baum.appendChild(b);
      };
      i.eltern.forEach((n, k) => knoten(n, k, false));
      knoten(i, i.eltern.length, true);
      i.kinder.forEach((n) => knoten(n, i.eltern.length + 1, false));
      inhalt.appendChild(baum);
      if (gesperrt()) inhalt.appendChild(el("p", "dz-hw", "🔒 Gesperrt – zum Ändern oben in der Leiste entsperren."));

      // Größe
      const gr = abschnitt("Größe");
      const modus = (v) => v === "100%" ? "fuellen" : /fit-content|auto|max-content/.test(v || "") ? "umschl" : "fest";
      const r = meine();
      [["width", "Breite", 2], ["height", "Höhe", 3]].forEach(([k, l, idx]) => {
        const z2 = el("div", "dz-zeile");
        z2.appendChild(zahl(l, Math.round(i.rect[idx]), (v) => setzen({ [k]: v + "px" }), { einheit: "px", min: 0 }));
        z2.appendChild(auswahlFeld("", [["fest", "Fest"], ["umschl", "Umschließen"], ["fuellen", "Füllen"]], r[k] ? modus(r[k]) : "fest",
          (m) => setzen({ [k]: m === "fuellen" ? "100%" : m === "umschl" ? "fit-content" : Math.round(i.rect[idx]) + "px" })));
        gr.appendChild(z2);
      });
      gr.appendChild(auswahlFeld("Position", [["relative", "Im Seitenfluss"], ["absolute", "Absolut"], ["fixed", "Fixiert"]],
        s.position === "static" ? "relative" : s.position, (v) => setzen({ position: v === "relative" ? "" : v })));
      const [vx, vy] = verschiebung();
      const vz = el("div", "dz-zeile");
      vz.append(el("span", "dz-fl", "Versatz"), zahl("X", vx, (v) => setzen({ translate: `${v}px ${verschiebung()[1]}px` }), { einheit: "px", kurz: true }),
                zahl("Y", vy, (v) => setzen({ translate: `${verschiebung()[0]}px ${v}px` }), { einheit: "px", kurz: true }));
      if (vx || vy) { const zr = el("button", "dz-mini", "↺"); zr.type = "button"; zr.title = "Verschiebung zurücksetzen"; zr.addEventListener("click", () => setzen({ translate: "" })); vz.appendChild(zr); }
      gr.appendChild(vz);
      inhalt.appendChild(gr);

      // Layout
      const ly = abschnitt("Layout");
      const art = /flex/.test(s.display) ? "flex" : /grid/.test(s.display) ? "grid" : s.display === "none" ? "none" : "block";
      ly.appendChild(auswahlFeld("Layout", [["block", "Block"], ["flex", "Stapel"], ["grid", "Raster"], ["none", "Ausgeblendet"]], art, (v) => setzen({ display: v })));
      if (art === "flex") {
        ly.appendChild(segFeld("Richtung", [["row", "→", "Nebeneinander"], ["column", "↓", "Untereinander"]], /column/.test(s.flexDirection) ? "column" : "row", (v) => setzen({ "flex-direction": v })));
        ly.appendChild(segFeld("Umbruch", [["nowrap", "Nein"], ["wrap", "Ja"]], s.flexWrap === "wrap" ? "wrap" : "nowrap", (v) => setzen({ "flex-wrap": v })));
        ly.appendChild(segFeld("Verteilen", [["flex-start", "⇤", "Anfang"], ["center", "⇔", "Mitte"], ["flex-end", "⇥", "Ende"], ["space-between", "↔", "Verteilt"]],
          s.justifyContent === "normal" ? "flex-start" : s.justifyContent, (v) => setzen({ "justify-content": v })));
        ly.appendChild(segFeld("Ausrichten", [["flex-start", "⤒", "Anfang"], ["center", "⇕", "Mitte"], ["flex-end", "⤓", "Ende"], ["stretch", "⇳", "Strecken"]],
          s.alignItems === "normal" ? "stretch" : s.alignItems, (v) => setzen({ "align-items": v })));
      }
      if (art === "flex" || art === "grid") ly.appendChild(zahl("Abstand", px(s.gap), (v) => setzen({ gap: v + "px" }), { einheit: "px", min: 0 }));
      if (art === "grid") ly.appendChild(zahl("Spalten", "", (v) => setzen({ "grid-template-columns": `repeat(${Math.max(1, v)}, minmax(0, 1fr))` }), { min: 1 }));
      ly.appendChild(el("div", "dz-fl", "Innenabstand")); ly.appendChild(abstand4("padding"));
      ly.appendChild(el("div", "dz-fl", "Außenabstand")); ly.appendChild(abstand4("margin"));
      inhalt.appendChild(ly);

      // Darstellung
      const da = abschnitt("Darstellung");
      const leer = hexVon(s.backgroundColor).leer && s.backgroundImage === "none";
      da.appendChild(farbe("Füllung", leer ? "rgba(0,0,0,0)" : s.backgroundColor, (v, live) => setzen({ "background-color": v, "background-image": "none" }, { ohneSchritt: live }), { keineKnopf: true }));
      da.appendChild(zahl("Deckkraft", Math.round(+s.opacity * 100), (v) => setzen({ opacity: Math.max(0, Math.min(100, v)) / 100 }), { einheit: "%", min: 0, max: 100 }));
      da.appendChild(zahl("Radius", px(s.borderTopLeftRadius), (v) => setzen({ "border-radius": v + "px" }), { einheit: "px", min: 0 }));
      da.appendChild(segFeld("Rahmen", RAHMEN_ART, s.borderTopStyle, (v) => setzen(v === "none" ? { border: "none" } : { "border-style": v, "border-width": (px(s.borderTopWidth) || 1) + "px" })));
      if (s.borderTopStyle !== "none") {
        da.appendChild(farbe("Farbe", s.borderTopColor, (v, live) => setzen({ "border-color": v }, { ohneSchritt: live })));
        da.appendChild(zahl("Breite", px(s.borderTopWidth), (v) => setzen({ "border-width": v + "px" }), { einheit: "px", min: 0 }));
      }
      inhalt.appendChild(da);

      // Text
      const tx = abschnitt("Text");
      tx.appendChild(farbe("Farbe", s.color, (v, live) => setzen({ color: v }, { ohneSchritt: live })));
      tx.appendChild(zahl("Größe", px(s.fontSize), (v) => setzen({ "font-size": v + "px" }), { einheit: "px", min: 1 }));
      tx.appendChild(auswahlFeld("Gewicht", [["300", "Leicht"], ["400", "Normal"], ["500", "Mittel"], ["600", "Halbfett"], ["700", "Fett"], ["800", "Extrafett"]],
        String(Math.round((+s.fontWeight || 400) / 100) * 100), (v) => setzen({ "font-weight": v })));
      tx.appendChild(segFeld("Ausrichtung", [["left", "⟸", "Links"], ["center", "≡", "Mitte"], ["right", "⟹", "Rechts"]],
        /center/.test(s.textAlign) ? "center" : /right|end/.test(s.textAlign) ? "right" : "left", (v) => setzen({ "text-align": v })));
      inhalt.appendChild(tx);

      if (Object.keys(meine()).length) {
        const zr = el("button", "tool", "Anpassungen dieses Elements zurücksetzen"); zr.type = "button";
        zr.addEventListener("click", () => { schritt(); delete ed.regeln[sel()]; senden(); });
        inhalt.appendChild(zr);
      }
      if (!t.entwurf) inhalt.appendChild(el("p", "dz-hw", "Nur Entwürfe können gespeichert werden – Änderungen gelten hier nur bis zum Neuladen."));
    }

    // ---------- Größe ändern an den Ecken
    selRahmen.addEventListener("pointerdown", (e) => {
      const k = e.target.dataset && e.target.dataset.k;
      if (!k || !ed.info || e.button !== 0) return;
      e.preventDefault(); e.stopPropagation();
      if (gesperrt()) { hinweis("Element ist gesperrt"); return; }
      schritt();
      const [, , w0, h0] = ed.info.rect, [tx0, ty0] = verschiebung();
      const g = { k, sx: e.clientX, sy: e.clientY, w0, h0, tx0, ty0 };
      e.target.setPointerCapture(e.pointerId);
      const mv = (ev) => {
        const dx = (ev.clientX - g.sx) / z.zoom, dy = (ev.clientY - g.sy) / z.zoom;
        const links = /w/.test(g.k), oben = /n/.test(g.k);
        const w = Math.max(4, Math.round(g.w0 + (links ? -dx : dx))), h = Math.max(4, Math.round(g.h0 + (oben ? -dy : dy)));
        const tx = g.tx0 + (links ? g.w0 - w : 0), ty = g.ty0 + (oben ? g.h0 - h : 0);
        const props = { width: w + "px", height: h + "px" };
        if (links || oben || g.tx0 || g.ty0) props.translate = `${tx}px ${ty}px`;
        setzen(props, { ohneSchritt: true });
      };
      const up = () => { e.target.removeEventListener("pointermove", mv); e.target.removeEventListener("pointerup", up); e.target.removeEventListener("pointercancel", up); };
      e.target.addEventListener("pointermove", mv); e.target.addEventListener("pointerup", up); e.target.addEventListener("pointercancel", up);
    });

    // ---------- Nachrichten aus der Vorschau
    function elTaste(k, ctrl, shift) {
      if (ctrl && k.toLowerCase() === "z") { if (shift ? zurueckSpringen(ed.zukunft, ed.verlauf) : zurueckSpringen(ed.verlauf, ed.zukunft)) return true; return false; }
      if (ctrl && k.toLowerCase() === "y") return zurueckSpringen(ed.zukunft, ed.verlauf);
      if (!ed.info || ctrl) return false;
      const schr = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[k];
      if (schr) {
        if (gesperrt()) return true;
        const [x, y] = verschiebung(), f = shift ? 10 : 1;
        setzen({ translate: `${x + schr[0] * f}px ${y + schr[1] * f}px` }); return true;
      }
      if (k === "Escape") { anIframe({ __jarvis: "waehle", sel: null }); return true; }
      return false;
    }
    const nachricht = (e) => {
      if (e.source !== fr.contentWindow || !e.data || typeof e.data.__jarvis !== "string") return;
      const d = e.data;
      if (d.__jarvis === "design_bereit") { ed.bereit = true; body.classList.add("dz-edit"); }
      else if (z.werkzeug === "bedienen") return;
      else if (d.__jarvis === "auswahl") {
        const neu = !ed.info || !d.info || ed.info.sel !== d.info.sel;
        ed.info = d.info; hoverRahmen.hidden = true;
        if (d.info) { z.gewaehlt = -1; zeichnen(); }
        if (neu) { popZu(); leisteBauen(); }
        elZeichnen();
        panel.hidden = !ed.panel || !ed.info;
        if (!d.still || neu) panelBauen(); else if (ed.panel && ed.tab === "eig") panelBauen();
      } else if (d.__jarvis === "hover") {
        if (!d.rect || z.werkzeug !== "auswahl") { hoverRahmen.hidden = true; return; }
        const [x, y, w, h] = d.rect;
        Object.assign(hoverRahmen.style, { left: x + "px", top: y + "px", width: w + "px", height: h + "px" });
        hoverRahmen.hidden = false;
      } else if (d.__jarvis === "bewegt") {
        if (!d.fertig) {
          if (!ed.ziehStart) { ed.ziehStart = JSON.stringify({ r: ed.regeln, g: ed.gesperrt }); popZu(); }
          if (ed.info && d.rect) { ed.info.rect = d.rect; elZeichnen(); }
          return;
        }
        if (ed.ziehStart) { ed.verlauf.push(ed.ziehStart); ed.zukunft = []; ed.ziehStart = null; }
        ed.regeln[d.sel] = Object.assign({}, ed.regeln[d.sel] || {}, { translate: d.translate });
        senden();
      } else if (d.__jarvis === "taste") {
        if (elTaste(d.key, d.ctrl, d.shift)) return;
        tasten({ key: d.key, ctrlKey: d.ctrl, metaKey: false, shiftKey: d.shift, altKey: false, repeat: d.repeat, target: null, preventDefault() {} });
      } else if (d.__jarvis === "taste_hoch") tastenHoch({ key: d.key });
    };
    addEventListener("message", nachricht);
    async function designStarten() {
      if (!t.entwurf) return;
      try {
        const r = await fetch(`/api/entwurf/${encodeURIComponent(t.entwurf)}/design`);
        if (r.ok) { const d = await r.json(); ed.regeln = d.regeln || {}; ed.gesperrt = d.gesperrt || []; }
      } catch (x) { /* ohne gespeicherte Anpassungen weiter */ }
      anIframe({ __jarvis: "design", an: z.werkzeug !== "bedienen", regeln: ed.regeln, gesperrt: ed.gesperrt });
    }
    fr.addEventListener("load", designStarten);
    elLeiste.addEventListener("pointerdown", (e) => e.stopPropagation());
    panel.addEventListener("pointerdown", (e) => e.stopPropagation());
    panel.addEventListener("keydown", (e) => e.stopPropagation());

    // ---------- Tastatur
    const tasten = (e) => {
      if (dz !== tastenZiel || dzEditierbar(e.target) || e.altKey) return;
      if (e.target !== null && elTaste(e.key, e.ctrlKey || e.metaKey, e.shiftKey)) { e.preventDefault(); return; }
      if (e.key === " " && !e.repeat) { leertaste = true; body.dataset.wz = "hand"; e.preventDefault(); return; }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { if (z.marken.length) { e.preventDefault(); z.marken.pop(); z.gewaehlt = -1; zeichnen(); } return; }
      if (e.ctrlKey || e.metaKey) return;
      const k = { v: "auswahl", b: "bedienen", h: "hand", t: "text", n: "notiz", p: "stift", r: "form" }[e.key.toLowerCase()];
      if (k) { e.preventDefault(); werkzeug(k); return; }
      if (e.key.toLowerCase() === "g") { e.preventDefault(); rasterKnopf.click(); return; }
      if (e.key === "Escape") { werkzeug("auswahl"); z.gewaehlt = -1; zeichnen(); if (pop) { pop.remove(); pop = null; } return; }
      if ((e.key === "Delete" || e.key === "Backspace") && z.gewaehlt >= 0) { e.preventDefault(); z.marken.splice(z.gewaehlt, 1); z.gewaehlt = -1; zeichnen(); }
    };
    const tastenHoch = (e) => { if (e.key === " " && leertaste) { leertaste = false; body.dataset.wz = z.werkzeug; } };
    const tastenZiel = {};
    if (dz && dz.aufraeumen) dz.aufraeumen();
    dz = tastenZiel;
    dz.aufraeumen = () => { removeEventListener("keydown", tasten); removeEventListener("keyup", tastenHoch); removeEventListener("message", nachricht); ro.disconnect(); };
    addEventListener("keydown", tasten); addEventListener("keyup", tastenHoch);

    werkzeug(z.werkzeug);
    if (z.modus === "frei") lage(); else requestAnimationFrame(anpassen);
  }

  async function vsInhalt() {
    const t = vsTab(), body = $("vsBody");
    if (!t) { body.innerHTML = ""; return; }
    vsLeiste(t);
    const key = t.key;
    if (dz && dz.aufraeumen) { dz.aufraeumen(); dz = null; }
    body.className = "vs-body"; body.innerHTML = ""; delete body.dataset.wz;
    if (t.art === "bild") {
      body.classList.add("bild");
      const wrap = el("div", "vs-bildwrap"), img = el("img"); img.alt = t.name; img.draggable = false;
      img.src = (t.entwurf || t.quelle) ? vsUrl(t) : "";
      wrap.appendChild(img); body.appendChild(wrap);
      const passen = () => {
        if (!img.naturalWidth) return;
        const r = body.getBoundingClientRect();
        t._fit = Math.min(1, (r.width - 32) / img.naturalWidth, (r.height - 32) / img.naturalHeight);
        const z = vsZoomWert(t);
        img.style.width = Math.max(1, Math.round(img.naturalWidth * z)) + "px";
        img.style.height = Math.max(1, Math.round(img.naturalHeight * z)) + "px";
        body.classList.toggle("zoomed", t.zoom != null && t.zoom > t._fit);
        $("vsZoomV").textContent = Math.round(z * 100) + " %";
      };
      img.onload = passen; img.onerror = () => { body.innerHTML = ""; body.appendChild(el("p", "vs-fehler", "Bild konnte nicht geladen werden.")); };
      t._passen = passen;
      if (img.complete) passen();
      return;
    }
    if (t.inhalt == null) {
      body.appendChild(el("p", "vs-laden", "Wird geladen …"));
      const ok = await vsLaden(t);
      if (vs.aktiv !== key) return;
      if (!ok) { body.innerHTML = ""; body.appendChild(el("p", "vs-fehler", "Datei konnte nicht geladen werden.")); return; }
      body.innerHTML = "";
    }
    if (t.art === "html" && t.modus === "vorschau") { designAnsicht(t, body); return; }
    const code = el("div", "vs-code" + (t.art === "text" ? " text" : "")); code.style.setProperty("--z", vsZoomWert(t));
    const pre = el("pre");
    if (t.art === "text") {
      // Notizen & Markdown: lesbar umbrechen, Kopfzeilen von gelernten Notizen ausblenden
      pre.textContent = t.inhalt.replace(/^STICHWORTE:.*\n/, "").replace(/^# /m, "");
      code.appendChild(pre);
    } else {
      const zeilen = t.inhalt.replace(/\n$/, "").split("\n").length;
      const gut = el("div", "gut"); gut.textContent = Array.from({ length: zeilen }, (_, i) => i + 1).join("\n");
      pre.innerHTML = highlight(t.inhalt, t.pfad);
      code.append(gut, pre);
    }
    body.appendChild(code);
  }

  function vsZoom(z) {
    const t = vsTab(); if (!t) return;
    t.zoom = z == null ? null : Math.min(4, Math.max(0.1, Math.round(z * 100) / 100));
    if (t.art === "bild" && t._passen) t._passen(); else vsInhalt();
    $("vsZoomV").textContent = Math.round(vsZoomWert(t) * 100) + " %";
  }
  const STUFEN = [0.1, 0.25, 0.33, 0.5, 0.67, 0.75, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4];
  const vsStufe = (richtung) => {
    const t = vsTab(); if (!t) return;
    const z = vsZoomWert(t);
    const n = richtung > 0 ? STUFEN.find((s) => s > z + 0.001) : [...STUFEN].reverse().find((s) => s < z - 0.001);
    if (n) vsZoom(n);
  };

  // ---- Dropdowns
  function vsDropdown(knopf, bauen) {
    const warOffen = menu && menuKnopf === knopf;
    menuZu(false);
    if (warOffen) return;
    menuKnopf = knopf; knopf.dataset.dd = "1"; knopf.setAttribute("aria-expanded", "true");
    menu = el("div", "cmenu"); menu.setAttribute("role", "menu");
    bauen(menu);
    document.body.appendChild(menu);
    const r = knopf.getBoundingClientRect(), w = menu.offsetWidth, h = menu.offsetHeight;
    let x = Math.min(r.right - w, innerWidth - w - 8); x = Math.max(8, x);
    let y = r.bottom + 6; if (y + h > innerHeight - 8) y = Math.max(8, r.top - h - 6);
    menu.style.left = x + "px"; menu.style.top = y + "px";
    const f = menu.querySelector(".mi:not(:disabled)"); f && f.focus();
  }
  const mitIcon = (b, svg) => { const i = el("span", "ic"); i.innerHTML = svg; b.prepend(i); return b; };

  $("vsListe").addEventListener("click", (e) => {
    e.stopPropagation();
    vsDropdown($("vsListe"), (m) => {
      if (!vs.tabs.length) { const b = eintrag(m, "Keine Dateien geöffnet", "", () => {}); b.disabled = true; return; }
      vs.tabs.forEach((t) => {
        const b = eintrag(m, t.entwurf ? `${t.name}` : t.name, t.entwurf || "", () => { vs.aktiv = t.key; menuZu(false); vsRender(); }, { haken: t.key === vs.aktiv });
        b.title = t.entwurf ? `${t.entwurf}/${t.pfad}` : t.pfad;
      });
      trenner(m);
      eintrag(m, "Alle Tabs schließen", "", () => { menuZu(false); vs.tabs = []; vs.aktiv = null; vsGross(false); vsZeigen(false); });
    });
  });

  function vsPlusMenu(knopf) {
    vsDropdown(knopf, (m) => {
      const kit = eintrag(m, "Narco UI-Kit ansehen", "", () => { menuZu(false); vsOeffnen({ name: "UI-Kit", pfad: "kit.html", quelle: "/api/kit/kit.html" }); });
      mitIcon(kit, VS_IC.bild.replace(/18/g, "16"));
      trenner(m);
      m.appendChild(el("div", "mh", "FiveM-Entwürfe"));
      const ents = (lib.entwuerfe || []).slice(0, 12);
      if (!ents.length) { const b = eintrag(m, "Noch keine Entwürfe", "", () => {}); b.disabled = true; return; }
      ents.forEach((d) => {
        const b = eintrag(m, d.name, "", (knopfI) => vsUnter(d, knopfI), { sub: true });
        b.dataset.label = "e:" + d.name; mitIcon(b, VS_IC.ordner);
      });
    });
  }
  async function vsUnter(d, knopfI) {
    if (sub && sub.dataset.von === knopfI.dataset.label) return;
    if (sub) { sub.remove(); sub = null; }
    const s = el("div", "cmenu"); s.setAttribute("role", "menu"); s.dataset.von = knopfI.dataset.label; sub = s;
    let liste = [];
    try { const r = await fetch(`/api/entwurf/${encodeURIComponent(d.name)}`); liste = r.ok ? (await r.json()).dateien : []; } catch (e) {}
    if (sub !== s || !menu) return;
    const alle = eintrag(s, "Alle Dateien öffnen", "", () => { menuZu(false); vsEntwurf(d.name); });
    mitIcon(alle, VS_IC.ordner);
    trenner(s);
    liste.forEach((f) => {
      const b = eintrag(s, f.pfad, "", () => { menuZu(false); vsOeffnen({ pfad: f.pfad, entwurf: d.name, folder: d.folder }); });
      mitIcon(b, VS_IC[f.art === "bild" ? "bild" : /\.(md|txt)$/i.test(f.pfad) ? "text" : "code"].replace(/18/g, "16"));
    });
    const r = knopfI.getBoundingClientRect();
    platziere(s, r.right + 4, r.top - 5, r.left - 4);
  }
  $("vsPlus").addEventListener("click", (e) => { e.stopPropagation(); vsPlusMenu($("vsPlus")); });
  $("vsLeerOeffnen").addEventListener("click", (e) => { e.stopPropagation(); vsPlusMenu($("vsLeerOeffnen")); });

  $("vsZoom").addEventListener("click", (e) => {
    e.stopPropagation();
    const t = vsTab(); if (!t) return;
    vsDropdown($("vsZoom"), (m) => {
      eintrag(m, "Vergrößern", "Strg +", () => { menuZu(false); vsStufe(1); }, { haken: false });
      eintrag(m, "Verkleinern", "Strg −", () => { menuZu(false); vsStufe(-1); }, { haken: false });
      eintrag(m, t.art === "bild" ? "An Fenster anpassen" : "Originalgröße", "Strg 0", () => { menuZu(false); vsZoom(null); }, { haken: t.zoom == null });
      trenner(m);
      const z = vsZoomWert(t);
      [0.5, 0.75, 1, 1.5, 2].forEach((p) => eintrag(m, Math.round(p * 100) + " %", "", () => { menuZu(false); vsZoom(p); }, { haken: t.zoom != null && Math.abs(z - p) < 0.001 }));
    });
  });

  // ---- Herunterladen
  const imFenster = () => !!window.pywebview;
  async function vsHerunterladen(t) {
    if (!t) return;
    if (t.gemalt) {
      if (imFenster()) { send({ type: "bild_speichern", datei: t.pfad }); return; }
      const a = el("a"); a.download = t.name; a.href = vsUrl(t); document.body.appendChild(a); a.click(); a.remove(); return;
    }
    if (t.quelle && t.inhalt == null) await vsLaden(t);
    if (imFenster()) {
      send(t.entwurf ? { type: "datei_speichern", entwurf: t.entwurf, pfad: t.pfad } : { type: "datei_speichern", dateiname: t.name, inhalt: t.inhalt || "" });
      return;
    }
    const a = el("a"); a.download = t.name;
    if (t.entwurf) a.href = vsUrl(t);
    else a.href = URL.createObjectURL(new Blob([t.inhalt || ""], { type: "text/plain;charset=utf-8" }));
    document.body.appendChild(a); a.click(); a.remove();
    if (!t.entwurf) setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }
  $("vsDl").addEventListener("click", () => vsHerunterladen(vsTab()));
  $("vsDlMenu").addEventListener("click", (e) => {
    e.stopPropagation();
    const t = vsTab(); if (!t) return;
    vsExportMenu($("vsDlMenu"), t);
  });
  function vsExportMenu(knopf, t) {
    vsDropdown(knopf, (m) => {
      eintrag(m, `Als ${vsExt(t.pfad)} herunterladen`, "", () => { menuZu(false); vsHerunterladen(t); });
      if (t.entwurf) eintrag(m, "Ganzen Entwurf als ZIP herunterladen", "", () => { menuZu(false); send({ type: "datei_speichern", entwurf: t.entwurf, zip: true }); if (!imFenster()) hinweis("ZIP wird im Download-Ordner von Nova gespeichert"); });
      if (t.art !== "bild") eintrag(m, "Inhalt kopieren", "", async () => {
        menuZu(false);
        if (t.inhalt == null) await vsLaden(t);
        try { await navigator.clipboard.writeText(t.inhalt || ""); } catch (x) { const a = el("textarea"); a.value = t.inhalt || ""; document.body.appendChild(a); a.select(); document.execCommand("copy"); a.remove(); }
        hinweis("Inhalt kopiert");
      });
      if (t.folder) { trenner(m); eintrag(m, "Im Ordner anzeigen", "", () => { menuZu(false); send({ type: "open_folder", path: t.folder }); }); }
    });
  }

  $("vsModus").querySelectorAll("button").forEach((b) => b.addEventListener("click", () => { const t = vsTab(); if (!t) return; t.modus = b.dataset.modus; vsInhalt(); }));
  $("vsMax").addEventListener("click", () => vsGross(!vs.gross));
  $("vsToggle").addEventListener("click", () => vsZeigen($("vs").hidden));

  // Strg + Mausrad / Strg +/-/0 im Vorschaufenster
  $("vsBody").addEventListener("wheel", (e) => { if (!e.ctrlKey) return; e.preventDefault(); vsStufe(e.deltaY < 0 ? 1 : -1); }, { passive: false });
  $("vs").addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.target.tagName === "INPUT") return;
    if (e.key === "+" || e.key === "=") { e.preventDefault(); vsStufe(1); }
    else if (e.key === "-") { e.preventDefault(); vsStufe(-1); }
    else if (e.key === "0") { e.preventDefault(); vsZoom(null); }
    else if (e.key.toLowerCase() === "w") { e.preventDefault(); const t = vsTab(); t && vsSchliessen(t.key); }
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && vs.gross && !menu) vsGross(false); });
  new ResizeObserver(() => { const t = vsTab(); if (t && t.art === "bild" && t._passen) t._passen(); }).observe($("vsBody"));

  // ---- Breite ziehen
  function vsBreite(w, speichern = true) {
    const sw = document.querySelector(".side").getBoundingClientRect().width;
    const max = Math.max(360, innerWidth - sw - 380);
    w = Math.round(Math.min(max, Math.max(360, w)));
    $("vs").style.setProperty("--pw", w + "px");
    vs.breite = w;
    if (speichern) { try { localStorage.setItem("jarvis.vsw", w); } catch (e) {} send({ type: "ui_set", vorschaubreite: w }); }
    return w;
  }
  try { const w = +localStorage.getItem("jarvis.vsw"); vsBreite(w || VS_STD(), false); } catch (e) { vsBreite(VS_STD(), false); }
  window.addEventListener("resize", () => { if (vs.breite) vsBreite(vs.breite, false); });
  $("vsGrip").addEventListener("pointerdown", (ev) => {
    ev.preventDefault(); const g = $("vsGrip"); g.setPointerCapture(ev.pointerId);
    const x0 = ev.clientX, w0 = $("vs").getBoundingClientRect().width; let w = w0;
    document.body.classList.add("resizing-vs");
    const move = (e) => { w = vsBreite(w0 - (e.clientX - x0), false); };
    const up = () => { document.body.classList.remove("resizing-vs"); g.removeEventListener("pointermove", move); g.removeEventListener("pointerup", up); g.removeEventListener("pointercancel", up); vsBreite(w); };
    g.addEventListener("pointermove", move); g.addEventListener("pointerup", up); g.addEventListener("pointercancel", up);
  });
  $("vsGrip").addEventListener("dblclick", () => vsBreite(VS_STD()));
  $("vsGrip").addEventListener("keydown", (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault(); vsBreite($("vs").getBoundingClientRect().width + (e.key === "ArrowLeft" ? 1 : -1) * (e.shiftKey ? 60 : 20));
  });

  function chatCard(c) {
    const card = el("div", "card"); card.setAttribute("role", "button"); card.tabIndex = 0;
    const pv = el("div", "pv"); const inn = el("div", "in");
    inn.append(el("div", "u", c.titel), el("div", "a", c.vorschau || "…"));
    pv.appendChild(inn);
    card.append(pv, el("b", "", c.titel), el("small", "", "Geändert: " + wann(c.geaendert)));
    const tags = el("div", "tags");
    if (c.angepinnt) tags.appendChild(el("span", "tag", "Angepinnt"));
    if (c.projekt) tags.appendChild(el("span", "tag pj", c.projekt));
    if (c.code) tags.appendChild(el("span", "tag", "mit Code"));
    if (tags.children.length) card.appendChild(tags);
    const m = el("button", "more cmore"); m.type = "button"; m.innerHTML = DOTS;
    m.setAttribute("aria-label", "Weitere Aktionen: " + c.titel); m.setAttribute("aria-haspopup", "menu"); m.setAttribute("aria-expanded", "false");
    m.addEventListener("click", (e) => { e.stopPropagation(); menuAuf(c, m); });
    m.addEventListener("keydown", (e) => e.stopPropagation());
    card.appendChild(m);
    card.addEventListener("click", () => offen(c.id));
    card.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target === card) offen(c.id); });
    card.addEventListener("contextmenu", (e) => { e.preventDefault(); menuAuf(c, m); });
    return card;
  }

  function draftCard(d) {
    const card = el("button", "card"); card.type = "button";
    const pv = el("div", "pv"); const inn = el("div", "in cd"); const pre = el("pre", "", d.vorschau || "-- keine Vorschau");
    inn.appendChild(pre); pv.appendChild(inn);
    card.append(pv, el("b", "", d.name), el("small", "", `${d.dateien} Dateien · ${wann(d.geaendert)}`), el("span", "tag", "FiveM"));
    card.addEventListener("click", () => vsEntwurf(d.name));
    return card;
  }

  // „wetter_app“ → „Wetter App“, „dokument_roemer_2“ → „Dokument Roemer 2“
  const artTitel = (n) => (n || "").replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim().replace(/^./, (c) => c.toUpperCase());

  const ART_ICON = {
    dokument: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/>',
    folien: '<path d="M3 4h18M4.5 4v10a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1V4M12 15v3M8.5 21l3.5-3 3.5 3"/>',
    tabelle: '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M4 9.5h16M4 14.5h16M10 4v16"/>',
    design: '<path d="M12 3a9 9 0 1 0 0 18c1.2 0 1.8-.8 1.8-1.7 0-1.2-1-1.6-1-2.6 0-1 .8-1.7 1.8-1.7H17a4 4 0 0 0 4-4C21 6.6 17 3 12 3z"/>',
    daten: '<rect x="4" y="11" width="4.5" height="9" rx="1"/><rect x="9.75" y="4" width="4.5" height="16" rx="1"/><rect x="15.5" y="8" width="4.5" height="12" rx="1"/>',
    whiteboard: '<circle cx="9" cy="9" r="5.5"/><rect x="10" y="10" width="10" height="10" rx="2.5"/>',
    app: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M4 9h16"/>',
    fivem: '<path d="M8.5 7 3.5 12l5 5M15.5 7l5 5-5 5"/>',
  };

  function artListZeit(iso) {
    if (!iso) return "";
    const t = new Date(iso), sek = (Date.now() - t.getTime()) / 1000;
    if (sek < 60) return "gerade eben";
    if (sek < 3600) return `vor ${Math.floor(sek / 60)} m`;
    if (sek < 86400) return `vor ${Math.floor(sek / 3600)} Std.`;
    const o = { day: "numeric", month: "short" };
    if (t.getFullYear() !== new Date().getFullYear()) o.year = "numeric";
    return t.toLocaleDateString("de-DE", o);
  }
  const ART_LISTE_APP = '<rect x="9" y="3.5" width="11" height="13" rx="2"/><path d="M15 16.5v2a1.5 1.5 0 0 1-1.5 1.5H5.5A1.5 1.5 0 0 1 4 18.5v-10A1.5 1.5 0 0 1 5.5 7H9"/>';
  // Karte wie bei Claude: Vorschaubild in einem Rahmen, darunter Titel und „Geöffnet: vor 2 Std.“
  function artefaktCard(d) {
    const card = el("div", "card art-card"); card.setAttribute("role", "button"); card.tabIndex = 0;
    const fivem = d.art !== "web";
    const oeffnen = () => (fivem ? vsEntwurf(d.name) : artefaktOeffnen(d.name));
    if (fivem) d = { ...d, typ: "fivem" };
    card.title = `${d.titel || (fivem ? d.name : artTitel(d.name))} – ${artTypName(d)}${d.summary ? "\n" + d.summary : ""}`;
    const box = el("div", "art-box"), rahmen = el("div", "art-rahmen");
    const platzhalter = () => {
      rahmen.innerHTML = `<div class="art-leer" style="--i:${ART_FARBE[d.typ] || ART_FARBE.app}"><svg width="40" height="40" viewBox="0 0 24 24" aria-hidden="true">${ART_ICON[d.typ] || ART_ICON.app}</svg></div>`;
    };
    if (fivem) {
      const code = el("pre", "art-code", d.vorschau || "-- keine Vorschau");
      rahmen.appendChild(code);
    } else if (d.bild) {
      const img = el("img"); img.alt = ""; img.loading = "lazy"; img.decoding = "async";
      img.src = `/api/entwurf/${encodeURIComponent(d.name)}/titelbild?v=${d.bild}`;
      img.addEventListener("error", platzhalter);
      rahmen.appendChild(img);
    } else platzhalter();
    box.appendChild(rahmen);
    const text = el("div", "art-text");
    text.append(el("b", "", d.titel || (fivem ? d.name : artTitel(d.name))),
      el("small", "", fivem ? `${d.dateien} Dateien · ${wann(d.geaendert)}`
        : d.geoeffnet ? `Geöffnet: ${wann(d.geoeffnet)}` : `Erstellt: ${wann(d.geaendert)}`));
    const typ = el("span", "art-typ"); typ.style.setProperty("--i", ART_FARBE[d.typ] || ART_FARBE.app);
    typ.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24" aria-hidden="true">${ART_ICON[d.typ] || ART_ICON.app}</svg>`;
    typ.appendChild(document.createTextNode(artTypName(d)));
    // Symbol für die Listenansicht (wie bei Claude: farbiges Typ-Symbol links neben dem Namen)
    const lic = el("span", "art-lic"); lic.style.setProperty("--i", ART_FARBE[d.typ] || ART_FARBE.app);
    lic.innerHTML = `<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">${d.typ && ART_ICON[d.typ] ? ART_ICON[d.typ] : ART_LISTE_APP}</svg>`;
    // rechts in der Liste: „Geöffnet: vor 8 m“ / „vor 15 Std.“ / „17. Dez.“ (wie bei Claude)
    const lz = el("span", "art-lzeit", (d.geoeffnet ? "Geöffnet: " : "Erstellt: ") + artListZeit(d.geoeffnet || d.geaendert));
    card.append(lic, box, text, lz, typ);
    // ⋯-Menü wie bei Claude: im Raster oben rechts auf dem Vorschaubild, in der Liste direkt hinter dem Namen
    const mehr = el("button", "art-mehr"); mehr.type = "button"; mehr.innerHTML = DOTS;
    mehr.setAttribute("aria-label", "Weitere Aktionen: " + (d.titel || artTitel(d.name)));
    mehr.setAttribute("aria-haspopup", "menu"); mehr.setAttribute("aria-expanded", "false");
    const menue = (k) => (fivem ? fivemKartenMenue(d, k) : artKartenMenue(d, k));
    mehr.addEventListener("click", (e) => { e.stopPropagation(); menue(mehr); });
    mehr.addEventListener("keydown", (e) => e.stopPropagation());
    box.appendChild(mehr);
    const mehrL = mehr.cloneNode(true); mehrL.classList.add("art-mehr-l");
    mehrL.addEventListener("click", (e) => { e.stopPropagation(); menue(mehrL); });
    mehrL.addEventListener("keydown", (e) => e.stopPropagation());
    text.querySelector("b").after(mehrL);
    card.addEventListener("contextmenu", (e) => { e.preventDefault(); menue(artZustand.ansicht === "liste" ? mehrL : mehr); });
    card.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target === card) oeffnen(); });
    if (d.angepinnt) {
      const pin = el("span", "art-pin"); pin.title = "Angepinnt";
      pin.innerHTML = '<svg width="13" height="13" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 4h6l-1 6 4 3v2H6v-2l4-3zM12 15v6"/></svg>';
      card.appendChild(pin);
    }
    card.addEventListener("click", oeffnen);
    return card;
  }

  // ---------------------------------------------------------- Artefakt-Ansicht (Vollbild wie bei Claude)
  let avName = null;
  const avDaten = () => lib.entwuerfe.find((x) => x.name === avName);
  const avUrl = (name) => `/api/roh/${encodeURIComponent(name)}/html/index.html`;
  const avAktion = (aktion, wert) => send({ type: "artefakt_aktion", name: avName, aktion, wert });

  $("avFrame").addEventListener("load", () => { try { const w = $("avFrame").contentWindow; if (w && !w.__novaTasten) { w.__novaTasten = 1; seitenTasten(w); } } catch (e) {} });
  // Manche Artefakte setzen body auf 100vh und zentrieren senkrecht – längerer Inhalt ragt dann oben heraus und lässt
  // sich nicht hochscrollen. Dann die feste Höhe lösen (min-height bleibt, kurze Seiten bleiben also zentriert).
  function avScrollRetten() {
    try {
      const doc = $("avFrame").contentDocument; if (!doc || !doc.body) return;
      const b = doc.body, w = doc.defaultView, cs = w.getComputedStyle(b);
      const zuHoch = [...b.children].some((k) => k.getBoundingClientRect().top < -1 || k.scrollHeight > w.innerHeight);
      if ((cs.display.includes("flex") || cs.display.includes("grid")) && zuHoch && cs.overflowY !== "hidden") {
        const st = doc.createElement("style"); st.id = "nova-scroll";
        st.textContent = "html,body{height:auto!important;min-height:100vh}";
        if (!doc.getElementById("nova-scroll")) doc.head.appendChild(st);
      }
    } catch (e) { /* anderer Ursprung – nichts zu tun */ }
  }
  $("avFrame").addEventListener("load", () => { avScrollRetten(); setTimeout(avScrollRetten, 400); });
  function artefaktOeffnen(name) {
    avKomfortZurueck();
    const d = lib.entwuerfe.find((x) => x.name === name);
    avName = name;
    if (d) d.geoeffnet = new Date().toISOString();
    fetch(`/api/entwurf/${encodeURIComponent(name)}/geoeffnet`, { method: "POST" }).catch(() => {});
    $("avFrame").src = avUrl(name) + "?v=" + Date.now();
    avKopf();
    showView("artefakt");
  }

  function avKopf() {
    const d = avDaten();
    const titel = d ? d.titel || artTitel(d.name) : artTitel(avName);
    $("avTitel").textContent = titel;
    $("avFrame").title = titel;
    document.title = titel + " – Nova";
  }

  // Menü unter „…“/„+“ links am Knopf ausrichten (wie bei Claude), nicht rechtsbündig
  function avLinks(k) {
    if (!menu || menuKnopf !== k) return;
    const r = k.getBoundingClientRect();
    menu.style.left = Math.max(8, Math.min(r.left, innerWidth - menu.offsetWidth - 8)) + "px";
  }

  // Symbole vor den Menüpunkten der Artefakt-Ansicht (wie bei Claude)
  const AV_IC = {
    "Chat öffnen": '<path d="M20 11.5a7.5 7.5 0 0 1-10.9 6.7L4 19.5l1.3-4.6A7.5 7.5 0 1 1 20 11.5z"/><circle cx="15.5" cy="15.5" r="2.6"/><path d="M17.4 17.4 19.5 19.5"/>',
    "Öffnen in": '<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
    "Anpinnen": '<path d="M9 4h6l-1 6 4 3v2H6v-2l4-3zM12 15v6"/>', "Lösen": '<path d="M9 4h6l-1 6 4 3v2H6v-2l4-3zM12 15v6M4 4l16 16"/>',
    "Details bearbeiten": '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/>',
    "Duplizieren": '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
    "Link kopieren": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    "Verschieben nach": '<path d="M4 17c0-6 4-9 11-9h3M15 4l4 4-4 4"/>',
    "Exportieren": '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
    "Mehr": '<circle cx="5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="19" cy="12" r="1.3"/>',
    "Löschen": '<path d="M5 7h14M10 7V5h4v2M7 7l1 13h8l1-13"/>', "Wirklich löschen?": '<path d="M5 7h14M10 7V5h4v2M7 7l1 13h8l1-13"/>',
    "Link kopieren ": "",
    "In geteilter Ansicht öffnen": '<rect x="3.5" y="5" width="17" height="14" rx="2"/><path d="M12 5v14"/>',
    "An die Seitenleiste anpinnen": '<path d="M9 4h6l-1 6 4 3v2H6v-2l4-3zM12 15v6"/>', "Von der Seitenleiste lösen": '<path d="M9 4h6l-1 6 4 3v2H6v-2l4-3zM12 15v6M4 4l16 16"/>',
    "Umbenennen": '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/>',
    "Teilen": '<circle cx="9" cy="8" r="3.2"/><path d="M3.5 19a5.5 5.5 0 0 1 11 0M16 5.2a3 3 0 0 1 0 5.6M18 19a5 5 0 0 0-2.5-4.3"/>',
 "Im Browser öffnen": '<circle cx="12" cy="12" r="8"/><path d="M4 12h16M12 4c2.5 2.5 2.5 13.5 0 16M12 4c-2.5 2.5-2.5 13.5 0 16"/>',
    "Als PDF herunterladen": '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M9.5 17v-4h1.3a1.2 1.2 0 0 1 0 2.4H9.5"/>',
    "Als Word-Dokument herunterladen": '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M9 12l1.2 5 1.8-4 1.8 4 1.2-5"/>',
    "Als Markdown herunterladen": '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M9 17v-4l2 2 2-2v4"/>',
    "Als Excel herunterladen (.xlsx)": '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M9.5 12.5l4 5M13.5 12.5l-4 5"/>',
    "Als CSV herunterladen": '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M9.5 12h6M9.5 15h6M9.5 18h6M12.5 11v8"/>',
    "Als JSON herunterladen": '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M11 12c-1 0-1 .8-1 1.6s-.5 1.4-1 1.4c.5 0 1 .6 1 1.4s0 1.6 1 1.6M14 12c1 0 1 .8 1 1.6s.5 1.4 1 1.4c-.5 0-1 .6-1 1.4s0 1.6-1 1.6"/>',
    "Als PowerPoint herunterladen (.pptx)": '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M10.5 18v-6h2a1.8 1.8 0 0 1 0 3.6h-2"/>',
    "Als Bild herunterladen (.png)": '<rect x="4" y="5" width="16" height="14" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="M5 17l4.5-4 3 2.5 3-3 3.5 3.5"/>',
    "Quelldateien als ZIP": '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
    "Als ZIP exportieren": '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>', "Ordner öffnen": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  };
  function avSymbole(m) {
    m.classList.add("av-menu");
    m.querySelectorAll(".mi").forEach((b) => {
      const t = b.querySelector(".ml").textContent, ic = AV_IC[t];
      if (!ic) return;
      const sp = el("span", "av-mic"); sp.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">${ic}</svg>`;
      b.prepend(sp);
    });
  }

  function avSchliessen() {
    avKomfortZurueck();
    $("avFrame").src = "about:blank";
    document.title = "Nova";
    avName = null;
    libTab = "artefakte";
    document.querySelectorAll("#libTabs [data-tab]").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === "artefakte")));
    showView("library");
  }

  // „Chat anzeigen“: der Chat, in dem das Artefakt entstand – sonst ein neuer Chat; das Artefakt rechts in der Vorschau
  function avChatAnzeigen() {
    const d = avDaten(); if (!d) return;
    const cid = d.chat && lib.chats.some((c) => c.id === d.chat) ? d.chat : null;
    avSchliessen();
    if (cid && cid !== chatId) send({ type: "open_chat", id: cid });
    else if (!cid) newChat();
    showView("chat");
    vsNeuLaden({ pfad: "html/index.html", entwurf: d.name, folder: d.folder });
  }

  async function avLinkKopieren() {
    const url = `${location.origin}/?artefakt=${encodeURIComponent(avName)}`;
    try { await navigator.clipboard.writeText(url); }
    catch (e) { const t = el("textarea"); t.value = url; document.body.appendChild(t); t.select(); try { document.execCommand("copy"); } catch (x) { /* egal */ } t.remove(); }
    hinweis("Link kopiert – öffnet das Artefakt in Nova");
  }
  const avBrowser = () => send({ type: "url_oeffnen", url: location.origin + avUrl(avName) });
  const avFenster = () => window.open(avUrl(avName), "_blank", "width=1100,height=820");
  const avExport = () => { send({ type: "datei_speichern", zip: true, entwurf: avName }); hinweis("Wird als ZIP in Downloads gespeichert …"); };
  // Wie bei Claude: Dokumente als PDF, Word oder Markdown – der ZIP-Ordner ist nur noch für Apps/Code gedacht
  const avAls = (art) => { send({ type: "datei_speichern", export: art, entwurf: avName }); hinweis(art === "pdf" ? "PDF wird erstellt …" : "Wird in Downloads gespeichert …"); };
  function avExportEintraege(m, name = avName) {
    const d = lib.entwuerfe.find((x) => x.name === name), text = !d || ["dokument", "folien", "tabelle", "daten", "whiteboard", "design"].includes(d.typ);
    const WARTEN = { pdf: "PDF wird erstellt …", folien_pdf: "Folien werden fotografiert …", pptx: "Folien werden fotografiert …", png: "Bild wird erstellt …" };
    const als = (art) => { send({ type: "datei_speichern", export: art, entwurf: name }); hinweis(WARTEN[art] || "Wird in Downloads gespeichert …"); };
    const typ = d ? d.typ : "dokument";
    // passende Formate je Art zuerst, PDF für alle
    if (typ === "folien") {
      eintrag(m, "Als PowerPoint herunterladen (.pptx)", "", () => { menuZu(false); als("pptx"); });
      eintrag(m, "Als PDF herunterladen", "", () => { menuZu(false); als("folien_pdf"); });
    } else {
      if (typ === "tabelle" || typ === "daten") {
        eintrag(m, "Als Excel herunterladen (.xlsx)", "", () => { menuZu(false); als("xlsx"); });
        eintrag(m, "Als CSV herunterladen", "", () => { menuZu(false); als("csv"); });
        eintrag(m, "Als JSON herunterladen", "", () => { menuZu(false); als("json"); });
      }
      if (typ === "design") eintrag(m, "Als Bild herunterladen (.png)", "", () => { menuZu(false); als("png"); });
      eintrag(m, "Als PDF herunterladen", "", () => { menuZu(false); als("pdf"); });
    }
    if (typ === "dokument") {
      eintrag(m, "Als Word-Dokument herunterladen", "", () => { menuZu(false); als("docx"); });
      eintrag(m, "Als Markdown herunterladen", "", () => { menuZu(false); als("md"); });
    }
    eintrag(m, text ? "Quelldateien als ZIP" : "Als ZIP exportieren", "", () => {
      menuZu(false); send({ type: "datei_speichern", zip: true, entwurf: name }); hinweis("Wird als ZIP in Downloads gespeichert …");
    });
  }
  const avOrdner = () => { const d = avDaten(); if (d) send({ type: "open_folder", path: d.folder }); };

  function avUnter(knopf, label, bauen) {
    if (sub && sub.dataset.von === label) return;
    if (sub) sub.remove();
    sub = el("div", "cmenu"); sub.setAttribute("role", "menu"); sub.dataset.von = label;
    bauen(sub);
    const r = knopf.getBoundingClientRect();
    platziere(sub, r.right + 4, r.top - 5, r.left - 4);
  }

  function avDetails() {
    const d = avDaten(); if (!d) return;
    const box = el("div", "cmenu rbox av-details"); box.setAttribute("role", "dialog"); box.setAttribute("aria-label", "Details bearbeiten");
    const inp = el("input"); inp.value = d.titel || artTitel(d.name); inp.maxLength = 80; inp.setAttribute("aria-label", "Titel");
    const sel = el("select"); sel.setAttribute("aria-label", "Art");
    Object.entries(ART_EINZELN).forEach(([k, t]) => { const o = el("option", "", t); o.value = k; if (k === d.typ) o.selected = true; sel.appendChild(o); });
    const zeile = el("div", "rbtn");
    const ab = el("button", "", "Abbrechen"), ok = el("button", "pri", "Speichern"); ab.type = ok.type = "button";
    const zu = () => { box.remove(); document.removeEventListener("mousedown", aussen, true); };
    const speichern = () => {
      const t = inp.value.trim();
      if (t) { d.titel = t; d.typ = sel.value; avAktion("details", { titel: t, typ: sel.value }); avKopf(); hinweis("Details gespeichert"); }
      zu();
    };
    const aussen = (e) => { if (!box.contains(e.target)) zu(); };
    ab.addEventListener("click", zu); ok.addEventListener("click", speichern);
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") speichern(); if (e.key === "Escape") zu(); });
    zeile.append(ab, ok);
    box.append(el("b", "", "Details bearbeiten"), el("label", "av-lbl", "Titel"), inp, el("label", "av-lbl", "Art"), sel, zeile);
    const r = $("avMehr").getBoundingClientRect();
    platziere(box, r.left, r.bottom + 6);
    document.addEventListener("mousedown", aussen, true);
    inp.focus(); inp.select();
  }

  function avProjekte(m) {
    const d = avDaten(); if (!d) return;
    const alle = [...new Set([...projekte(), ...lib.entwuerfe.map((x) => x.projekt).filter(Boolean)])].sort((x, y) => x.localeCompare(y, "de"));
    const setzen = (n) => { d.projekt = n; avAktion("projekt", n); menuZu(false); hinweis(n ? `Verschoben nach „${n}“` : "Aus dem Projekt entfernt"); };
    alle.forEach((n) => eintrag(m, n, "", () => setzen(n), { haken: d.projekt === n }));
    if (alle.length) trenner(m);
    const zeile = el("div", "mnew"), inp = el("input");
    inp.placeholder = "Neues Projekt …"; inp.maxLength = 60; inp.setAttribute("aria-label", inp.placeholder);
    inp.addEventListener("keydown", (e) => { e.stopPropagation(); if (e.key === "Enter" && inp.value.trim()) setzen(inp.value.trim()); if (e.key === "Escape") menuZu(); });
    inp.addEventListener("click", (e) => e.stopPropagation());
    zeile.appendChild(inp); m.appendChild(zeile);
    if (d.projekt) { trenner(m); eintrag(m, "Aus Projekt entfernen", "", () => setzen("")); }
  }

  $("avMehr").addEventListener("click", (e) => {
    e.stopPropagation();
    vsDropdown($("avMehr"), (m) => {
      const d = avDaten() || {};
      m.classList.add("av-menu");
      m.appendChild(el("div", "mh", "Bearbeitet: " + (d.geaendert ? new Date(d.geaendert).toLocaleDateString("de-DE", { day: "numeric", month: "short" }) : "–")));
      eintrag(m, "Chat öffnen", "", () => { menuZu(false); avChatAnzeigen(); });
      eintrag(m, "Öffnen in", "", (b) => avUnter(b, "oeffnen", (s) => {
        eintrag(s, "Neuem Fenster", "", () => { menuZu(false); avFenster(); });
        eintrag(s, "Browser", "", () => { menuZu(false); avBrowser(); });
        eintrag(s, "Vorschau neben dem Chat", "", () => { menuZu(false); avChatAnzeigen(); });
        eintrag(s, "Explorer (Ordner)", "", () => { menuZu(false); avOrdner(); });
      }), { sub: true });
      trenner(m);
      eintrag(m, d.angepinnt ? "Lösen" : "Anpinnen", "", () => { d.angepinnt = !d.angepinnt; avAktion("angepinnt", d.angepinnt); menuZu(false); hinweis(d.angepinnt ? "Angepinnt – steht in Artefakte ganz vorn" : "Gelöst"); });
      eintrag(m, "Details bearbeiten", "", () => { menuZu(false); avDetails(); });
      eintrag(m, "Duplizieren", "", () => { menuZu(false); avAktion("duplizieren"); });
      eintrag(m, "Link kopieren", "", () => { menuZu(false); avLinkKopieren(); });
      eintrag(m, "Verschieben nach", "", (b) => avUnter(b, "projekt", avProjekte), { sub: true });
      trenner(m);
      eintrag(m, "Exportieren", "", (b) => avUnter(b, "export", (sm) => { avExportEintraege(sm); avSymbole(sm); }), { sub: true });
      eintrag(m, "Mehr", "", (b) => avUnter(b, "mehr", (s) => {
        eintrag(s, "Code ansehen", "", () => { const n = avName; menuZu(false); avSchliessen(); showView("chat"); vsEntwurf(n); });
        eintrag(s, "Neu laden", "", () => { menuZu(false); $("avFrame").src = avUrl(avName) + "?v=" + Date.now(); });
        eintrag(s, "Im Ordner zeigen", "", () => { menuZu(false); avOrdner(); });
      }), { sub: true });
      trenner(m);
      eintrag(m, "Löschen", "", (b) => {
        if (!b.classList.contains("sure")) { b.classList.add("sure"); b.querySelector(".ml").textContent = "Wirklich löschen?"; return; }
        const n = avName; menuZu(false); avAktion("loeschen");
        lib.entwuerfe = lib.entwuerfe.filter((x) => x.name !== n);
        avSchliessen(); renderLib(); hinweis("In Novas Papierkorb verschoben (entwuerfe › .papierkorb)");
      }, { cls: "rot" });
      avSymbole(m);
    });
    avLinks($("avMehr"));
  });
  $("avNeu").addEventListener("click", (e) => {
    e.stopPropagation();
    vsDropdown($("avNeu"), (m) => {
      Object.entries(ART_EINZELN).filter(([k]) => k !== "app").forEach(([k, t]) => eintrag(m, t, "", () => { menuZu(false); avSchliessen(); neuErstellen(k); }));
    });
    avLinks($("avNeu"));
  });
  $("avTeilen").addEventListener("click", (e) => {
    e.stopPropagation();
    vsDropdown($("avTeilen"), (m) => {
      m.appendChild(el("div", "mh", "Nova läuft nur auf diesem PC"));
      eintrag(m, "Link kopieren", "", () => { menuZu(false); avLinkKopieren(); });
      eintrag(m, "Im Browser öffnen", "", () => { menuZu(false); avBrowser(); });
      avExportEintraege(m);
      eintrag(m, "Ordner öffnen", "", () => { menuZu(false); avOrdner(); });
      avSymbole(m);
    });
  });
  // Sprechblase: Änderungswunsch fürs ganze Artefakt – Nova setzt ihn im Chat um (oder: nur eine Stelle ändern)
  $("avAendern").addEventListener("click", (e) => {
    e.stopPropagation();
    if (document.querySelector(".av-wunsch")) { avWunschZu(); return; }
    if (avWaehlt()) avStelleModus(false);
    avWunschOeffnen(null);
  });
  $("avEinklappen").addEventListener("click", () => {
    const zu = $("viewArtefakt").classList.toggle("eingeklappt");
    $("avEinklappen").setAttribute("aria-expanded", String(!zu));
    $("avEinklappen").setAttribute("aria-label", zu ? "Leiste ausklappen" : "Leiste einklappen");
    $("avEinklappen").title = zu ? "Leiste ausklappen" : "Leiste einklappen";
  });
  $("avChat").addEventListener("click", avChatAnzeigen);
  $("avFab").addEventListener("click", avChatAnzeigen);
  $("avZurueck").addEventListener("click", avSchliessen);

  function noteCard(n) {
    const card = el("div", "card");
    const pv = el("div", "pv"); const inn = el("div", "in nt", n.text); pv.appendChild(inn);
    card.append(pv, el("b", "", n.text), el("small", "", n.geaendert ? wann(n.geaendert) : "Notiz"));
    card.style.cursor = "default";
    return card;
  }

  function gelerntCard(g) {
    const card = el("div", "card"); card.setAttribute("role", "button"); card.tabIndex = 0;
    const pv = el("div", "pv"); const inn = el("div", "in nt", g.vorschau || "…"); pv.appendChild(inn);
    card.append(pv, el("b", "", g.frage), el("small", "", `Gelernt am ${g.datum || wann(g.geaendert)} · ${g.quellen.length} ${g.quellen.length === 1 ? "Quelle" : "Quellen"}`));
    const tags = el("div", "tags"); tags.appendChild(el("span", "tag pj", "Gelernt"));
    if (g.quellen[0]) tags.appendChild(el("span", "tag", domain(g.quellen[0].url)));
    card.appendChild(tags);
    const oeffnen = () => vsOeffnen({ name: g.frage.length > 40 ? g.frage.slice(0, 38) + " …" : g.frage, pfad: g.id + ".md", quelle: "/api/gelernt/" + encodeURIComponent(g.id) });
    const m = el("button", "more cmore"); m.type = "button"; m.innerHTML = DOTS;
    m.setAttribute("aria-label", "Weitere Aktionen: " + g.frage); m.setAttribute("aria-haspopup", "menu"); m.setAttribute("aria-expanded", "false");
    m.addEventListener("click", (e) => {
      e.stopPropagation();
      vsDropdown(m, (menuEl) => {
        eintrag(menuEl, "In Vorschau öffnen", "", () => { menuZu(false); oeffnen(); });
        if (g.quellen.length) { trenner(menuEl); menuEl.appendChild(el("div", "mh", "Quellen")); }
        g.quellen.forEach((q, i) => eintrag(menuEl, `${i + 1}. ${domain(q.url)}`, "", () => { menuZu(false); linkOeffnen(q.url); }));
        trenner(menuEl);
        eintrag(menuEl, "Vergessen", "", (b) => {
          if (!b.classList.contains("sure")) { b.classList.add("sure"); b.querySelector(".ml").textContent = "Wirklich vergessen?"; return; }
          send({ type: "gelernt_loeschen", id: g.id }); lib.gelernt = lib.gelernt.filter((x) => x.id !== g.id);
          const t = vs.tabs.find((x) => x.quelle === "/api/gelernt/" + encodeURIComponent(g.id)); if (t) vsSchliessen(t.key);
          menuZu(false); renderLib(); hinweis("Vergessen");
        }, { cls: "rot" });
      });
    });
    m.addEventListener("keydown", (e) => e.stopPropagation());
    card.appendChild(m);
    card.addEventListener("click", oeffnen);
    card.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target === card) oeffnen(); });
    return card;
  }

  function renderLib() {
    const q = $("libSearch").value.trim().toLowerCase();
    const hit = (...t) => !q || t.join(" ").toLowerCase().includes(q);
    const cards = $("cards"); cards.innerHTML = "";
    // „Etwas Neues erstellen“ und die Werkzeugleiste gibt es nur unter „Artefakte“
    $("libNeu").hidden = $("artLeiste").hidden = libTab !== "artefakte";
    cards.classList.toggle("art-liste", libTab === "artefakte" && artZustand.ansicht === "liste");
    // „Neueste“ ist eine Liste wie bei Claude – die Klasse muss beim Tab-Wechsel wieder weg, sonst bricht das Raster
    $("neuLeiste").hidden = libTab !== "neu";
    cards.classList.toggle("neu-liste", libTab === "neu");
    if (libTab === "artefakte") {
      $("artRaster").setAttribute("aria-pressed", String(artZustand.ansicht !== "liste"));
      $("artListe").setAttribute("aria-pressed", String(artZustand.ansicht === "liste"));
      $("artTypText").textContent = artZustand.typ ? ART_TYPEN[artZustand.typ] || "Typ" : "Typ";
      const zeit = (d) => (artZustand.sort === "geaendert" ? d.geaendert : (d.geoeffnet || d.geaendert)) || "";
      $("artZeitText").textContent = (ART_ZEITEN.find((z) => z[0] === artZustand.zeit) || ART_ZEITEN[0])[1];
      const ab = artZustand.zeit === "1" ? new Date(new Date().setHours(0, 0, 0, 0)).getTime()
        : artZustand.zeit ? Date.now() - Number(artZustand.zeit) * 86400000 : 0;
      const typVon = (d) => (d.art !== "web" ? "fivem" : d.typ);
      const liste = lib.entwuerfe.filter((d) => (!artZustand.typ || typVon(d) === artZustand.typ)
        && (!ab || new Date(d.geoeffnet || d.geaendert).getTime() >= ab)
        && hit(d.name, d.titel, d.summary, d.art !== "web" ? d.vorschau : "", artTypName(d)));
      liste.sort((a, b) => (b.angepinnt ? 1 : 0) - (a.angepinnt ? 1 : 0)        // Angepinnte zuerst
        || (artZustand.sort === "name" ? (a.titel || a.name).localeCompare(b.titel || b.name, "de") : zeit(b).localeCompare(zeit(a))));
      liste.forEach((d) => cards.appendChild(artefaktCard(d)));
      $("libEmpty").textContent = q || artZustand.typ || artZustand.zeit ? "Nichts gefunden." : "Noch keine Artefakte. Oben eine Art wählen – Nova baut es und es erscheint hier.";
      $("libEmpty").hidden = liste.length > 0;
      return;
    }
    if (libTab === "neu") { renderNeueste(q, hit); return; }
    const aktiv = lib.chats.filter((c) => !c.archiviert);
    if (libTab === "projekte") {
      let n = 0;
      projekte().forEach((p) => {
        const liste = aktiv.filter((c) => c.projekt === p && hit(c.titel, c.vorschau, p));
        if (!liste.length) return;
        const h = el("h3", "pjh", p); h.appendChild(el("small", "", `${liste.length} ${liste.length === 1 ? "Chat" : "Chats"}`));
        cards.appendChild(h); liste.forEach((c) => cards.appendChild(chatCard(c))); n += liste.length;
      });
      $("libEmpty").textContent = "Noch keine Projekte. Über ⋯ › „Zum Projekt hinzufügen“ ordnest du einen Chat einem Projekt zu.";
      $("libEmpty").hidden = n > 0;
      return;
    }
    let items = [];
    const quelle = libTab === "archiv" ? lib.chats.filter((c) => c.archiviert) : aktiv;
    if (["neu", "chats", "archiv"].includes(libTab)) items.push(...quelle.filter((c) => hit(c.titel, c.vorschau, c.projekt)).map((c) => [c.geaendert, chatCard(c)]));
    // FiveM-Entwürfe nur noch FiveM; Web-Apps und Dokumente usw. sind Artefakte (unter „Neueste“ erscheint beides)
    if (libTab === "neu") items.push(...lib.entwuerfe.filter((d) => hit(d.name, d.summary, d.vorschau)).map((d) => [d.geaendert, d.art === "web" ? artefaktCard(d) : draftCard(d)]));
    if (libTab === "neu" || libTab === "notizen") items.push(...lib.notizen.filter((n) => hit(n.text)).map((n) => [n.geaendert, noteCard(n)]));
    if (libTab === "neu" || libTab === "gelernt") items.push(...(lib.gelernt || []).filter((g) => hit(g.frage, g.vorschau, g.stichworte)).map((g) => [g.geaendert, gelerntCard(g)]));
    items.sort((a, b) => (b[0] || "").localeCompare(a[0] || ""));
    if (libTab === "neu") items = items.slice(0, 24);
    items.forEach(([, c]) => cards.appendChild(c));
    $("libEmpty").textContent = q ? "Nichts gefunden." : libTab === "gelernt" ? "Noch nichts gelernt. Frag Nova etwas, das nachgeschlagen werden muss – das Wichtigste landet hier." : libTab === "archiv" ? "Das Archiv ist leer. Über ⋯ › „Archivieren“ landen Chats hier." : "Hier ist noch nichts. Deine Chats, Entwürfe und Notizen erscheinen automatisch.";
    $("libEmpty").hidden = items.length > 0;
  }

  // ------------------------------------------------------------ Plugins
  function row(icon, titel, text, meta, aktiv, onToggle, badge) {
    const r = el("div", "prow" + (aktiv ? "" : " off"));
    const ic = el("div", "ic"); ic.innerHTML = svgIcon(icon);
    const tx = el("div", "tx");
    const b = el("b", "", titel);
    if (badge) { const d = el("span", "dot " + badge); d.title = badge === "err" ? "Fehler" : "bereit"; b.appendChild(d); }
    tx.append(b, el("p", "", text), el("small", "", meta));
    const sw = el("button", "sw"); sw.type = "button"; sw.setAttribute("role", "switch");
    sw.setAttribute("aria-checked", String(aktiv)); sw.setAttribute("aria-label", titel + (aktiv ? " ausschalten" : " einschalten"));
    sw.addEventListener("click", () => onToggle(!aktiv));
    r.append(ic, tx, sw);
    return r;
  }

  function renderPlugins() {
    const eigen = plugTab === "stimme" || plugTab === "bilder";
    $("modSec").hidden = plugTab === "skills" || eigen;
    $("skillSec").hidden = plugTab === "module" || eigen;
    $("stimmeSec").hidden = plugTab !== "stimme";
    $("bilderSec").hidden = plugTab !== "bilder";
    $("plugSearch").closest("label").hidden = eigen;
    if (!plug) return;
    const q = $("plugSearch").value.trim().toLowerCase();
    const hit = (...t) => !q || t.join(" ").toLowerCase().includes(q);
    const ml = $("modList"); ml.innerHTML = "";
    plug.module.filter((m) => hit(m.name, m.beschreibung)).forEach((m) => {
      const badge = m.zustand === "fehler" ? "err" : m.zustand === "ok" ? "ok" : "";
      ml.appendChild(row(m.icon, m.name, m.beschreibung, `Modul · lokal${m.aktiv ? "" : " · ausgeschaltet"}`, m.aktiv,
        (a) => send({ type: "plugin_set", id: m.id, aktiv: a }), m.aktiv ? badge : ""));
    });
    const sl = $("skillList"); sl.innerHTML = "";
    plug.skills.filter((s) => hit(s.name, s.titel, s.stichworte)).forEach((s) => {
      sl.appendChild(row("skill", s.titel, "Stichworte: " + s.stichworte, `Skill · wissen/muster/${s.name}.md`, s.aktiv,
        (a) => send({ type: "skill_set", name: s.name, aktiv: a })));
    });
  }

  function tabs(boxId, onPick) {
    const box = $(boxId);
    box.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => {
      box.querySelectorAll("[data-tab]").forEach((x) => x.setAttribute("aria-selected", String(x === b)));
      onPick(b.dataset.tab);
    }));
  }

  // ------------------------------------------------------------ Modal
  function openModal(m) {
    modalCode = m;
    $("mTitle").textContent = m.title;
    const body = $("mBody"); body.innerHTML = "";
    body.appendChild(codeCard(m));
    $("modal").hidden = false;
    $("mClose").focus();
  }
  const closeModal = () => { $("modal").hidden = true; modalCode = null; };

  // ------------------------------------------------------------ Verbindung
  // Smart-Home-Abfragen nur, solange das Fenster sichtbar ist und benutzt wird – jede Abfrage belastet die
  // WLAN-Steckdosen. Nach 15 Minuten ohne Maus/Tastatur pausiert die Live-Anzeige, bei der nächsten Bewegung geht sie weiter.
  let letzteBenutzung = Date.now(), livePausiert = false;
  const homeAktiv = () => !document.hidden && Date.now() - letzteBenutzung < 15 * 60 * 1000;
  function liveAbgleich() {
    const soll = view === "home" && homeAktiv();
    if (soll && livePausiert) { livePausiert = false; send({ type: "live", an: true }); send({ type: "home" }); }
    else if (!soll && !livePausiert && view === "home") { livePausiert = true; send({ type: "live", an: false }); }
  }
  ["pointermove", "keydown", "wheel", "pointerdown"].forEach((ev) => window.addEventListener(ev, () => {
    const lange = Date.now() - letzteBenutzung > 5000; letzteBenutzung = Date.now(); if (lange) liveAbgleich();
  }, { passive: true }));
  document.addEventListener("visibilitychange", liveAbgleich);
  setInterval(liveAbgleich, 60000);

  function connect() {
    ws = new WebSocket(`ws://${location.host}/ws`);
    ws.onopen = () => {
      $("connDot").classList.add("on"); $("connText").textContent = "Verbunden";
      send({ type: "library" });
      if (view === "plugins") send({ type: "plugins" });
      if (view === "home") { send({ type: "home" }); send({ type: "live", an: true }); }
    };
    ws.onclose = () => {
      $("connDot").classList.remove("on"); $("connText").textContent = "Getrennt – verbinde neu …";
      setTimeout(connect, 1500);
    };
    ws.onmessage = (ev) => {
      const m = JSON.parse(ev.data);
      switch (m.type) {
        case "snapshot":
          anrede = m.anrede || "Sir"; chatId = m.chat_id || null;
          // eigene Akzentfarbe nur, wenn in config.json gesetzt – das alte Orange (#C2613F) gilt als „nicht gesetzt“
          if (m.akzent && !/^#c2613f$/i.test(m.akzent)) document.documentElement.style.setProperty("--accent", m.akzent);
          else document.documentElement.style.removeProperty("--accent");
          if (m.name) { $("brandName").textContent = m.name; document.title = m.name; }
          if (m.tokens) { tokenStand = m.tokens; tokenZahl(); }
          kapitelRender(m.kapitel);
          claudeModus = m.claude_modus || "aus"; claudeModi = m.claude_modi || {}; claudeBereit = !!m.claude_bereit; claudeAufwand = m.claude_aufwand || "auto"; claudeAufwaende = m.claude_aufwaende || {}; geminiAn = !!m.gemini_an; geminiKey = !!m.gemini_schluessel; groqKey = !!m.groq_schluessel;
          $("hint").textContent = ({
            fragen: "Alles läuft lokal – kommt Nova nicht weiter, fragt sie dich: mit Claude, Gemini oder Groq.",
            auto: "Alles läuft lokal – kommt Nova nicht weiter, hilft Gemini, dann Groq, notfalls Claude.",
            gemini: "Cloud-Hilfe: nur Gemini.",
            groq: "Cloud-Hilfe: nur Groq.",
            immer: "Cloud-Hilfe: nur Claude.",
          })[m.claude_modus] || "Alles läuft lokal auf diesem PC.";
          if ($("plusMenu")) plusMenuBauen();
          if (m.model) { $("modelName").textContent = "Lokal · " + m.model; $("modelChip").textContent = m.model; }
          renderChat(m.chat || [], m.codes || []);
          setVoice(m.voice_on !== false);
          $("log").innerHTML = ""; (m.logs || []).forEach(addLog);
          setState(m.state); setStatus(m.status || {}); setStats(m.stats || {}); setWeather(m.weather);
          if (m.seitenbreite) { setSide(m.seitenbreite); try { localStorage.setItem("jarvis.sidew", m.seitenbreite); } catch (e) {} }
          if (m.titel && m.chat && m.chat.length) $("title").textContent = m.titel;
          if (m.akt) aktUpdate(m.akt);
          if (m.vorschaubreite) vsBreite(m.vorschaubreite, false);
          renderRecent();
          if (m.einrichtung_fertig === false && !assiGezeigt) assiAuf();
          verlaufMerken();
          if (linkChat) { const id = linkChat; linkChat = null; history.replaceState(null, "", "/"); if (id !== chatId) send({ type: "open_chat", id }); }
          if (linkArtefakt) { const n = linkArtefakt; linkArtefakt = null; history.replaceState(null, "", "/"); send({ type: "library" }); artefaktOeffnen(n); }
          break;
        case "state": setState(m.state); break;
        case "status": setStatus(m.status); if (view === "plugins") send({ type: "plugins" }); break;
        case "stats": setStats(m); break;
        case "weather": setWeather(m); break;
        case "chat": addChat(m); break;
        case "frage_erledigt": {
          const box = document.querySelector(`.frage-k[data-frage="${m.id}"]`);
          if (box) box.querySelectorAll("button").forEach((x) => { x.disabled = true; x.classList.toggle("gewaehlt", x.textContent === m.gewaehlt); });
          break;
        }
        case "einstellungen": case "einst_ok": case "einst_fehler": case "einst_hinweis": case "modell_pull": case "pegel": case "orte":
        case "update_info": case "update_status": case "update_verfuegbar": einstNachricht(m); break;
        case "assistent": case "assistent_ollama": case "assistent_suche": case "assistent_geraete": assiNachricht(m); break;
        case "chat_entfernen": {
          const n = document.querySelector(`.msg[data-id="${m.id}"]`); if (n) { const f = n.querySelector(".fb-form"); if (f) f.remove(); n.remove(); }
          if (m.akt) { const a = document.querySelector(`.akt[data-id="${m.akt}"]`); if (a) a.remove(); }
          break;
        }
        case "hinweis_neu": hinweisKarte(m); hinweisListe.unshift(m); renderHinweise(); break;
        case "einschalt": einschaltZeigen(m); break;
        case "bewertung": {
          const n = document.querySelector(`.msg[data-id="${m.id}"]`);
          if (n) n.querySelectorAll(".ma.bw").forEach((b) => { const an = b.classList.contains(m.wert || "-"); b.classList.toggle("an", an); b.setAttribute("aria-pressed", String(an)); });
          break;
        }
        case "code": addCode(m); break;
        case "log": addLog(m); break;
        case "level": document.body.style.setProperty("--lvl", m.value); welleStoss(m.value); break;
        case "diktat": diktatNachricht(m); break;
        case "tokens": tokenStand = m; tokenRender(); break;
        case "kapitel": kapitelRender(m.liste); break;
        case "library": lib = m; if (!umbenennenId) renderRecent(); if (view === "library") renderLib(); if (view === "artefakt" && avName) avKopf(); break;
        case "artefakt_ok":
          if (m.aktion === "duplizieren" && m.neu) { if (artDuplLeise) { artDuplLeise = false; hinweis("Kopie erstellt"); } else { artefaktOeffnen(m.neu); hinweis("Kopie erstellt"); } }
          else if (!m.ok && m.aktion !== "loeschen") hinweis("Das hat nicht geklappt");
          else if (!m.ok) hinweis("Löschen fehlgeschlagen");
          break;
        case "titel": if (m.titel) $("title").textContent = m.titel; break;
        case "akt": aktUpdate(m); break;
        case "tarif": scrollHalten(() => renderTarif(m)); break;
        case "anker": scrollHalten(() => renderSolarbank(m)); break;
        case "layout": if (m.layout && !anordnen && !document.body.classList.contains("raster-zieht")) { layout = m.layout; try { localStorage.setItem("jarvis.layout", JSON.stringify(layout)); } catch (e) { /* egal */ } rU.laden(); rG.laden(); rU.zeichnen(); rG.zeichnen(); } break;
        case "klima": scrollHalten(() => renderKlima(m)); renderKlimaKurz(m); break;
        case "wetter": renderWetter(m); break;
        case "hinweise": hinweisListe = m.liste || []; renderHinweise(); break;
        case "stimmen": probeLaeuft = null; renderStimmen(m); break;
        case "bilder": renderBilder(m); break;
        case "stimme_info": stimmeInfo(m.text, m.fehler); break;
        case "stimme_laden": if (stimmen) { stimmen.laden = { ...(stimmen.laden || {}), [m.id]: m.prozent }; renderStimmen(stimmen); } break;
        case "klima_url": linkOeffnen(m.url); klimaInfo("Daikin-Anmeldung im Browser geöffnet – danach die Adresse aus der Adresszeile unten einfügen."); $("klimaCode").focus(); break;
        case "klima_info": klimaInfo(m.text, m.fehler); break;
        case "anrede": anrede = m.anrede || anrede; if ($("main").classList.contains("empty")) greeting(); break;
        case "vorschau_oeffnen":
          vsNeuLaden(m);
          if (m.entwurf) fetch(`/api/entwurf/${encodeURIComponent(m.entwurf)}/geoeffnet`, { method: "POST" }).catch(() => {});
          send({ type: "library" }); break;
        case "gespeichert":
          if (m.auftrag && aufgaben.has(m.auftrag)) { dlFertig(m); break; }
          if (m.ok) hinweis(`In Downloads gespeichert: ${m.name}`, "Im Ordner zeigen", () => send({ type: "download_zeigen", pfad: m.pfad }));
          else hinweis(m.fehler ? `Speichern fehlgeschlagen: ${m.fehler}` : "Speichern fehlgeschlagen");
          break;
        case "open_url": window.open(m.url, "_blank", "width=900,height=820"); break;
        case "szenen": case "szenen_fehler": szNachricht(m); break;
        case "szene_ergebnis":
          hinweis(m.text.replace(/\.$/, ""));
          if (!m.ok) document.querySelectorAll(".sz-k.laeuft").forEach((k) => k.classList.remove("laeuft"));
          break;
        case "artefakt_teil_ok": avTeilErgebnis(m); break;
        case "artefakt_version_ok": avVersionOk(m); break;
        case "plugins": plug = m; renderPlugins(); if ($("plusMenu")) plusMenuBauen(); break;
        case "draft": openModal(m); break;
        case "home":
          home = m; if (editId === null) scrollHalten(renderHome); if ($("pal")) palRender();
          if (!$("szEditor").hidden && $("szEditor").querySelector(".sz-geraete .sz-leer")) szEditor(szEditAktuell);   // Geräteliste kam erst nach dem Öffnen
          break;
        case "live": scrollHalten(() => liveUpdate(m)); break;
        case "live_pause": livePausiert = true; break;
        case "berichte": renderBerichte(m); break;
        case "energie": if (m.zeitraum === histZeit && m.offset === histOffset) renderHist(m); break;
        case "home_namen": {
          const n = $("homeNote"), a = m.aenderungen || [], det = (m.details || []).filter((x) => x.info !== "schon aktuell");
          n.innerHTML = "";
          const x = el("button", "x", "✕"); x.type = "button"; x.setAttribute("aria-label", "Hinweis schließen"); x.addEventListener("click", () => { n.hidden = true; });
          n.appendChild(x);
          n.appendChild(el("p", "", a.length ? `${a.length} ${a.length === 1 ? "Name" : "Namen"} übernommen: ${a.map((y) => y.neu).join(", ")}.` : "Es wurden keine neuen Namen gefunden."));
          if (det.length) {
            const ul = el("ul");
            det.forEach((d) => { const li = el("li"); li.append(el("b", "", d.name + ": "), d.info); ul.appendChild(li); });
            n.append(ul, el("p", "", "Tipp: Mit dem Stift an jeder Kachel kannst du Name, Raum und Art direkt hier in Nova vergeben."));
          }
          n.hidden = false; $("homeNames").disabled = false;
          break;
        }
        case "home_geraet":
          if (home) { home.geraete = home.geraete.map((e) => (e.id === m.id ? m : e)); renderHome(); }
          break;
        case "voice": setVoice(m.on); if (view === "plugins") send({ type: "plugins" }); break;
      }
    };
  }

  // ------------------------------------------------------------ Bedienung
  const cmd = $("cmd");
  const grow = () => { cmd.style.height = "auto"; cmd.style.height = Math.min(cmd.scrollHeight, 220) + "px"; };
  const fill = (t) => { showView("chat"); cmd.value = t; grow(); cmd.focus(); cmd.setSelectionRange(t.length, t.length); };
  const newChat = () => {
    send({ type: "reset" });
    chatId = null; renderChat([], []); renderRecent(); showView("chat");
    setTimeout(() => send({ type: "library" }), 300);
  };
  cmd.addEventListener("input", grow);
  cmd.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("composer").requestSubmit(); } });
  // ---- Dateien anhängen: Büroklammer, Drag & Drop, Strg+V
  let anhaenge = [];   // {lokal, name, groesse, bild, id?, fehler?, url?}
  function anhListe() {
    const ul = $("anhListe"); ul.innerHTML = ""; ul.hidden = !anhaenge.length;
    anhaenge.forEach((a) => {
      const li = el("li", "anh-chip" + (a.fehler ? " fehler" : a.id ? "" : " laedt"));
      if (a.bild && a.url) { const img = el("img"); img.src = a.url; img.alt = ""; li.appendChild(img); }
      else { const ic = el("span", "anh-ic"); ic.innerHTML = ANH_IC; li.appendChild(ic); }
      const t = el("span", "anh-t"); t.append(el("b", "", a.name), el("small", "", a.fehler ? a.fehler : a.id ? `${ANH_ART(a.name)} · ${groesseText(a.groesse)}` : "Wird hochgeladen …"));
      const x = el("button", "anh-weg"); x.type = "button"; x.setAttribute("aria-label", `${a.name} entfernen`);
      x.innerHTML = '<svg width="12" height="12" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';
      x.addEventListener("click", () => { anhaenge = anhaenge.filter((b) => b !== a); if (a.url) URL.revokeObjectURL(a.url); anhListe(); cmd.focus(); });
      li.append(t, x); ul.appendChild(li);
    });
    anhVorschlaege();
  }
  async function anhHochladen(dateien) {
    for (const f of dateien) {
      if (anhaenge.length >= 6) { hinweis("Höchstens 6 Dateien pro Nachricht"); break; }
      const a = { lokal: f, name: f.name || "Bild.png", groesse: f.size, bild: /^image\//.test(f.type) };
      if (f.size > 30 * 1048576) { a.fehler = "Zu groß (max. 30 MB)"; anhaenge.push(a); anhListe(); continue; }
      if (a.bild) a.url = URL.createObjectURL(f);
      anhaenge.push(a); anhListe();
      try {
        const r = await fetch("/api/anhang", { method: "POST", headers: { "X-Dateiname": encodeURIComponent(a.name) }, body: f });
        const j = await r.json();
        if (!r.ok) throw new Error(j.fehler || "Fehler");
        Object.assign(a, j);
      } catch (err) { a.fehler = String(err.message || err); }
      anhListe();
    }
  }
  // ------------------------------------------------------------ +-Menü (Dateien, Claude-Hilfe, Funktionen)
  const PM_IC = {
    datei: '<svg viewBox="0 0 24 24"><path d="M20.5 11.5 12 20a5.5 5.5 0 0 1-7.8-7.8l8.8-8.8a3.7 3.7 0 0 1 5.2 5.2l-8.7 8.7a1.8 1.8 0 0 1-2.6-2.6l8-8"/></svg>',
    claude: '<svg viewBox="0 0 24 24"><path d="M12 3v4M12 17v4M3 12h4M17 12h4M5.6 5.6l2.8 2.8M15.6 15.6l2.8 2.8M5.6 18.4l2.8-2.8M15.6 8.4l2.8-2.8"/></svg>',
    funk: '<svg viewBox="0 0 24 24"><path d="M9 3v4M15 3v4M7 7h10v4a5 5 0 0 1-10 0zM12 16v5"/></svg>',
    aufwand: '<svg viewBox="0 0 24 24"><path d="M4 19a8 8 0 1 1 16 0M12 19l4.5-6"/></svg>',
    pfeil: '<svg viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg>',
    haken: '<svg viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
  };
  const PM_TEXT = {
    aus: "Nova arbeitet nur lokal. Nichts geht in die Cloud.",
    fragen: "Nova arbeitet zuerst selbst. Kommt sie nicht weiter, fragt sie dich im Chat: „Mit Claude“, „Mit Gemini“ oder „Mit Groq“.",
    auto: "Nova arbeitet zuerst selbst. Kommt sie nicht weiter, hilft erst Gemini, dann Groq – ohne Nachfrage. Schaffen beide es nicht, übernimmt Claude – mit Hinweis.",
    gemini: "Cloud-Anfragen gehen nur an Gemini (gratis). UI-Entwürfe schreibt Gemini direkt.",
    groq: "Cloud-Anfragen gehen nur an Groq (gratis, sehr schnell). UI-Entwürfe schreibt Groq direkt.",
    immer: "Cloud-Anfragen gehen nur an Claude. UI-Entwürfe schreibt Claude direkt.",
  };
  let claudeModus = "aus", claudeModi = {}, claudeBereit = false, pmOffen = "", geminiAn = false, geminiKey = false, groqKey = false;
  let claudeAufwand = "auto", claudeAufwaende = {};
  const PM_AUFWAND_KURZ = { auto: "Auto", low: "Niedrig", medium: "Mittel", high: "Hoch", xhigh: "Sehr hoch", max: "Max" };
  function plusMenuZu() {
    const m = $("plusMenu"); if (m) m.remove();
    $("anhBtn").setAttribute("aria-expanded", "false");
    removeEventListener("pointerdown", plusAussen, true); removeEventListener("keydown", plusTaste, true);
  }
  const plusAussen = (e) => { const m = $("plusMenu"); if (m && !m.contains(e.target) && !$("anhBtn").contains(e.target)) plusMenuZu(); };
  const plusTaste = (e) => { if (e.key === "Escape") { e.preventDefault(); plusMenuZu(); $("anhBtn").focus(); } };
  function pmZeile(ic, text, rechts, onClick, sub) {
    const b = el("button", "pm-z"); b.type = "button"; b.setAttribute("role", "menuitem");
    b.innerHTML = `<span class="pm-ic">${PM_IC[ic] || ""}</span>`;
    b.appendChild(el("span", "pm-t", text));
    if (rechts) b.appendChild(el("span", "pm-r", rechts));
    if (sub) { b.insertAdjacentHTML("beforeend", `<span class="pm-pf">${PM_IC.pfeil}</span>`); b.setAttribute("aria-haspopup", "menu"); b.setAttribute("aria-expanded", String(pmOffen === sub)); }
    if (pmOffen && pmOffen === sub) b.classList.add("offen");
    b.addEventListener("click", onClick);
    if (sub) b.addEventListener("mouseenter", () => { if (pmOffen !== sub) { pmOffen = sub; plusMenuBauen(); } });
    return b;
  }
  function plusMenuBauen() {
    let m = $("plusMenu");
    if (!m) { m = el("div", "plus-menu"); m.id = "plusMenu"; m.setAttribute("role", "menu"); $("anhBtn").closest(".row").appendChild(m); }
    m.innerHTML = "";
    const haupt = el("div", "pm-liste");
    haupt.append(
      pmZeile("datei", "Dateien oder Fotos hinzufügen", "Strg+U", () => { plusMenuZu(); $("anhDatei").click(); }),
      pmZeile("claude", "Cloud-Hilfe", { aus: "Nur Nova", fragen: "Fragen", auto: "Auto", gemini: "Gemini", groq: "Groq", immer: "Claude" }[claudeModus] || "",
        () => { pmOffen = pmOffen === "claude" ? "" : "claude"; plusMenuBauen(); }, "claude"),
      pmZeile("aufwand", "Claude-Aufwand", PM_AUFWAND_KURZ[claudeAufwand] || "",
        () => { pmOffen = pmOffen === "aufwand" ? "" : "aufwand"; plusMenuBauen(); }, "aufwand"),
      pmZeile("funk", "Funktionen", "", () => { pmOffen = pmOffen === "funk" ? "" : "funk"; plusMenuBauen(); if (!plug) send({ type: "plugins" }); }, "funk"));
    m.appendChild(haupt);
    if (pmOffen === "claude") {
      const sub = el("div", "pm-liste pm-sub"); sub.setAttribute("role", "menu");
      if (!claudeBereit) sub.appendChild(el("p", "pm-leer", "Claude ist nicht installiert (Paket anthropic fehlt)."));
      else {
        Object.entries(claudeModi).forEach(([k, t]) => {
          const b = el("button", "pm-wahl" + (k === claudeModus ? " an" : "")); b.type = "button"; b.setAttribute("role", "menuitemradio");
          b.setAttribute("aria-checked", String(k === claudeModus));
          const ohne = (k === "gemini" && !geminiKey) || (k === "groq" && !groqKey);   // ohne Schlüssel führt die Wahl zu den Einstellungen
          const tx = el("span", "pm-wt"); tx.append(el("b", "", t), el("span", "", ohne ? `Noch kein ${KI_NAME[k]}-Schlüssel – hier klicken, um ihn in den Einstellungen einzutragen.` : PM_TEXT[k]));
          b.appendChild(tx);
          b.insertAdjacentHTML("beforeend", `<span class="pm-check">${k === claudeModus ? PM_IC.haken : ""}</span>`);
          b.addEventListener("click", () => { if (ohne) { plusMenuZu(); einstAuf("ki"); return; } claudeModus = k; ePfad("design.claude_modus", k); plusMenuBauen(); });
          sub.appendChild(b);
        });
        const l = el("button", "pm-link", "Modelle und Schlüssel in den Einstellungen …"); l.type = "button";
        l.addEventListener("click", () => { plusMenuZu(); einstAuf("ki"); });
        sub.appendChild(l);
      }
      m.appendChild(sub);
    } else if (pmOffen === "aufwand") {
      const sub = el("div", "pm-liste pm-sub"); sub.setAttribute("role", "menu");
      if (!claudeBereit) sub.appendChild(el("p", "pm-leer", "Claude ist nicht installiert (Paket anthropic fehlt)."));
      else {
        Object.entries(claudeAufwaende).forEach(([k, t]) => {
          const an = k === claudeAufwand;
          const b = el("button", "pm-wahl" + (an ? " an" : "")); b.type = "button"; b.setAttribute("role", "menuitemradio");
          b.setAttribute("aria-checked", String(an));
          const [kopf, rest] = t.split(" – ");
          const tx = el("span", "pm-wt"); tx.append(el("b", "", kopf));
          if (rest) tx.append(el("span", "", rest));
          b.appendChild(tx);
          b.insertAdjacentHTML("beforeend", `<span class="pm-check">${an ? PM_IC.haken : ""}</span>`);
          b.addEventListener("click", () => { claudeAufwand = k; ePfad("design.claude_aufwand", k); plusMenuBauen(); });
          sub.appendChild(b);
        });
      }
      m.appendChild(sub);
    } else if (pmOffen === "funk") {
      const sub = el("div", "pm-liste pm-sub"); sub.setAttribute("role", "menu");
      if (!plug) sub.appendChild(el("p", "pm-leer", "Lade …"));
      else (plug.module || []).forEach((p) => {
        const b = el("button", "pm-schalter"); b.type = "button"; b.setAttribute("role", "menuitemcheckbox");
        b.setAttribute("aria-checked", String(!!p.aktiv)); b.title = p.beschreibung || "";
        b.append(el("span", "pm-t", p.name), el("span", "pm-sw" + (p.aktiv ? " an" : "")));
        b.addEventListener("click", () => { p.aktiv = !p.aktiv; send({ type: "plugin_set", id: p.id, aktiv: p.aktiv }); plusMenuBauen(); });
        sub.appendChild(b);
      });
      m.appendChild(sub);
    }
  }
  $("anhBtn").addEventListener("click", () => {
    if ($("plusMenu")) { plusMenuZu(); return; }
    pmOffen = ""; plusMenuBauen(); send({ type: "plugins" });
    $("anhBtn").setAttribute("aria-expanded", "true");
    addEventListener("pointerdown", plusAussen, true); addEventListener("keydown", plusTaste, true);
    const erstes = $("plusMenu").querySelector("button"); if (erstes) erstes.focus();
  });
  addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "u" && view === "chat") { e.preventDefault(); $("anhDatei").click(); }
  });
  $("anhDatei").addEventListener("change", () => { anhHochladen([...$("anhDatei").files]); $("anhDatei").value = ""; cmd.focus(); });
  cmd.addEventListener("paste", (e) => {
    const dateien = [...(e.clipboardData && e.clipboardData.files || [])];
    if (dateien.length) { e.preventDefault(); anhHochladen(dateien); }
  });
  let ziehTiefe = 0;
  const istDateiZug = (e) => e.dataTransfer && [...e.dataTransfer.types].includes("Files");
  window.addEventListener("dragenter", (e) => { if (!istDateiZug(e)) return; ziehTiefe++; document.body.classList.add("datei-zug"); });
  window.addEventListener("dragleave", (e) => { if (!istDateiZug(e)) return; if (--ziehTiefe <= 0) { ziehTiefe = 0; document.body.classList.remove("datei-zug"); } });
  window.addEventListener("dragover", (e) => { if (istDateiZug(e)) { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; } });
  window.addEventListener("drop", (e) => {
    if (!istDateiZug(e)) return;
    e.preventDefault(); ziehTiefe = 0; document.body.classList.remove("datei-zug");
    showView("chat"); anhHochladen([...e.dataTransfer.files]); cmd.focus();
  });
  $("composer").addEventListener("submit", (e) => {
    e.preventDefault();
    if (diktatLauf) { diktatSenden = true; send({ type: "mic_stop" }); return; }     // erst die Aufnahme abschließen, dann senden
    const v = cmd.value.trim();
    if (anhaenge.some((a) => !a.id && !a.fehler)) { hinweis("Einen Moment – die Datei wird noch hochgeladen"); return; }
    const ids = anhaenge.filter((a) => a.id).map((a) => a.id);
    if (!v && !ids.length) return;
    const text = zitat ? `> ${zitat.replace(/\n/g, "\n> ")}\n\n${v}` : v;
    send(ids.length ? { type: "text", text, anhaenge: ids } : { type: "text", text });
    anhaenge.forEach((a) => { if (a.url) URL.revokeObjectURL(a.url); }); anhaenge = []; anhListe();
    zitat = ""; zitatZeigen();
    cmd.value = ""; grow();
  });
  $("micBtn").addEventListener("click", diktatUmschalten);
  $("diktatStop").addEventListener("click", () => send({ type: "mic_stop" }));
  $("stopBtn").addEventListener("click", () => send({ type: "stop" }));
  $("voiceBtn").addEventListener("click", () => { setVoice(!voiceOn); send({ type: "plugin_set", id: "stimme", aktiv: voiceOn }); });
  $("newChat").addEventListener("click", newChat);
  document.querySelectorAll(".nav [data-view]").forEach((b) => b.addEventListener("click", () => showView(b.dataset.view)));
  document.querySelectorAll("[data-say]").forEach((b) => b.addEventListener("click", () => { showView("chat"); send({ type: "text", text: b.dataset.say }); }));
  document.querySelectorAll("[data-fill]").forEach((b) => b.addEventListener("click", () => fill(b.dataset.fill)));
  const NEU = { script: "Schreib mir ein FiveM-Script für ", notiz: "Notiere: ", timer: "Stell einen Timer auf ", haus: "Mach im Wohnzimmer das Licht ",
    // Artefakte: neuer Chat mit vorbereitetem Auftrag – Nova erkennt den Typ und baut sofort (brain._vorab_artefakt)
    dokument: "Erstelle ein Dokument über ", folien: "Erstelle Folien über ", tabelle: "Erstelle eine Tabelle für ",
    design: "Erstelle ein Design: ", daten: "Erstelle ein Daten-Dashboard zu ", whiteboard: "Erstelle ein Whiteboard zu " };
  function neuErstellen(art) {
    if (art === "chat") { newChat(); return; }
    if (ART_EINZELN[art] && art !== "app") newChat();     // jedes Artefakt beginnt in einem eigenen Chat
    fill(NEU[art]);
  }
  document.querySelectorAll("[data-new]").forEach((b) => b.addEventListener("click", () => neuErstellen(b.dataset.new)));
  $("artMehr").addEventListener("click", () => { if (!IPLUG_GESPERRT) showView("iplugins"); });

  // ------------------------------------------------------------ Interaktive Plugins (wie „Empfohlene interaktive Plugins“ bei Claude)
  // Dieselben Einträge wie bei Claude. Nova hat zu diesen Diensten noch keine Verbindung – „Hinzufügen“ öffnet die Seite des Anbieters.
  const IP_LOGO = {
    adobe: '<rect width="28" height="28" rx="6" fill="#fff" fill-opacity="0"/><path d="M10.2 5H4v18zM17.8 5H24v18zM14 11.2l3.9 9.3h-2.6l-1.1-2.8h-2.9z" fill="#FA0F00"/>',
    atlassian: '<path d="M9.3 13.3c-.3-.4-.8-.4-1 .1L3.6 22.8c-.2.4.1.9.6.9h6.6c.3 0 .5-.1.6-.4 1.4-3 .6-7.5-2.1-10z" fill="#2684FF"/><path d="M12.8 4.6c-2.6 4.2-2.4 8.8-.6 12.4l3.2 6.3c.1.3.4.4.6.4h6.6c.5 0 .8-.5.6-.9L14 4.6c-.2-.5-.9-.5-1.2 0z" fill="#2684FF"/>',
    hubspot: '<circle cx="18" cy="16.5" r="3.6" fill="none" stroke="#FF7A59" stroke-width="2.4"/><path d="M18 12.9V8.6M18 8.6a1.6 1.6 0 1 0 0-.1M15.4 14.4L7.6 8.6M15.3 19.2l-3.4 3.2" stroke="#FF7A59" stroke-width="2.2" stroke-linecap="round" fill="none"/><circle cx="18" cy="7.2" r="1.9" fill="#FF7A59"/><circle cx="6.8" cy="7.9" r="1.7" fill="#FF7A59"/><circle cx="11" cy="23.2" r="1.7" fill="#FF7A59"/>',
    carta: '<rect width="28" height="28" rx="5" fill="#000"/><path d="M18.6 10.2a6 6 0 1 0 0 7.6" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="square"/>',
    box: '<rect width="28" height="28" rx="5" fill="#0061D5"/><text x="14" y="18.3" text-anchor="middle" font-family="Arial,Helvetica,sans-serif" font-weight="700" font-size="11.5" fill="#fff">box</text>',
    dropbox: '<path d="M9 6l-5 3.2 5 3.2 5-3.2zM19 6l-5 3.2 5 3.2 5-3.2zM4 15.6l5 3.2 5-3.2-5-3.2zM19 12.4l-5 3.2 5 3.2 5-3.2zM9 19.9l5 3.2 5-3.2-5-3.2z" fill="#0061FF"/>',
    notion: '<rect x="3.5" y="3.5" width="21" height="21" rx="3" fill="#fff" stroke="#000" stroke-width="1.6"/><path d="M9.3 8.4v11.2M9.3 8.4l9.4 11.2M18.7 8.4v11.2" stroke="#000" stroke-width="2.1" fill="none"/><path d="M7.6 8.4h3.4M17 8.4h3.4M7.6 19.6h3.4" stroke="#000" stroke-width="1.6"/>',
    asana: '<circle cx="14" cy="8.6" r="4.4" fill="#F06A6A"/><circle cx="7.6" cy="18.4" r="4.4" fill="#F06A6A"/><circle cx="20.4" cy="18.4" r="4.4" fill="#F06A6A"/>',
    vercel: '<rect width="28" height="28" rx="5" fill="#000" stroke="#333" stroke-width=".8"/><path d="M14 7.5l7.5 13H6.5z" fill="#fff"/>',
    webflow: '<rect width="28" height="28" rx="5" fill="#146EF5"/><path d="M5.5 9.2h3.3l2.2 6.6 2.4-6.6h2.7l1.5 6.4 2.5-6.4h3.3l-4.6 10.4h-2.7l-1.6-5.8-2.4 5.8H9.4z" fill="#fff"/>',
    smartsheet: '<rect width="28" height="28" rx="5" fill="#0B347D"/><path d="M8 7.5l12 2v11l-12 2zM11 12l2.4 6.2L17.6 9.8" fill="none" stroke="#fff" stroke-width="1.8" stroke-linejoin="round"/>',
    canva: '<defs><linearGradient id="ipCanva" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="#7D2AE8"/><stop offset=".5" stop-color="#3C8CE7"/><stop offset="1" stop-color="#00C4CC"/></linearGradient></defs><circle cx="14" cy="14" r="12.5" fill="url(#ipCanva)"/><path d="M17.8 17.4c-1 1.5-2.4 2.4-4 2.4-2.6 0-4-2.3-3.4-5.3.6-3.2 3-5.4 5.2-5.4 1.5 0 2.2 1 2 2.2" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round"/>',
    monday: '<rect width="28" height="28" rx="6" fill="#fff"/><path d="M5.5 19l4-8.5M12.2 19l4-8.5" stroke="#F62B54" stroke-width="3.6" stroke-linecap="round"/><path d="M12.2 19l4-8.5" stroke="#FFCC00" stroke-width="3.6" stroke-linecap="round"/><circle cx="21.4" cy="18.4" r="2.2" fill="#00CA72"/><path d="M5.5 19l4-8.5" stroke="#F62B54" stroke-width="3.6" stroke-linecap="round"/>',
  };
  const IP_LISTE = [
    { id: "adobe", name: "Adobe", text: "Brings together Adobe Creative Cloud tools for images, vectors, video and documents", art: "Konnektor & skills", quelle: "adobe/skills", git: true, url: "https://www.adobe.com" },
    { id: "atlassian", name: "Atlassian MCP", text: "Connect to Atlassian products including Jira and Confluence.", art: "Konnektor & skills", quelle: "atlassian/atlassian-mcp-server", git: true, url: "https://www.atlassian.com" },
    { id: "hubspot", name: "HubSpot Sales", text: "HubSpot sales workflows: contact import, call prep, daily brief, pipeline review", art: "Agents, konnektor & skills", quelle: "hubspot/hubspot-mcp-plugins", git: true, url: "https://www.hubspot.com" },
    { id: "carta", name: "Carta", text: "The connected ERP and legal platform for private capital", art: "Konnektor", quelle: "Von Carta", url: "https://carta.com" },
    { id: "box", name: "Box", text: "Find, analyze and create with Box content in Claude", art: "Konnektor", quelle: "Von Box", url: "https://www.box.com" },
    { id: "dropbox", name: "Dropbox", text: "The Dropbox plugin for Claude connects your Dropbox files and folders", art: "Konnektor & skills", quelle: "dropbox/dropbox-ai-plugins", git: true, url: "https://www.dropbox.com" },
    { id: "notion", name: "Notion", text: "Notion Skills + Notion MCP server packaged as a Claude Code plugin", art: "Befehle, konnektor & skills", quelle: "makenotion/claude-code-notion-plugin", git: true, url: "https://www.notion.com" },
    { id: "asana", name: "Asana", text: "Connect to Asana to coordinate tasks, projects, and goals", art: "Konnektor", quelle: "Von Asana", url: "https://asana.com" },
    { id: "vercel", name: "Vercel", text: "Build and deploy web apps and agents", art: "Hooks, agents, befehle und konnektor & skills", quelle: "vercel/vercel-plugin", git: true, url: "https://vercel.com" },
    { id: "webflow", name: "Webflow", text: "Design pages, manage CMS content, add motion, analyze traffic and more", art: "Konnektor", quelle: "Von Webflow", konto: true, url: "https://webflow.com" },
    { id: "smartsheet", name: "Smartsheet", text: "Analyze and manage Smartsheet data with Claude", art: "Konnektor", quelle: "Von Smartsheet Inc.", url: "https://www.smartsheet.com" },
    { id: "canva", name: "Canva", text: "Search, create, autofill, and export Canva designs", art: "Konnektor", quelle: "Von Canva", url: "https://www.canva.com" },
    { id: "monday", name: "monday.com", text: "monday.com project management & CRM for projects, tasks, and workflows", art: "Konnektor", quelle: "Von monday.com", konto: true, url: "https://monday.com" },
  ];
  const IP_FILTER = [["alle", "Alle"], ["konnektor", "Nur Konnektor"], ["skills", "Mit Skills"]];
  let ipFilter = "alle";
  const ipHaken = '<svg class="ip-ok" width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5"/><path d="M8.5 12.2l2.4 2.4 4.6-4.8"/></svg>';
  const ipGit = '<svg class="ip-git" width="12" height="12" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 0C3.6 0 0 3.6 0 8c0 3.5 2.3 6.5 5.5 7.6.4.1.5-.2.5-.4v-1.4c-2.2.5-2.7-1-2.7-1-.4-.9-.9-1.2-.9-1.2-.7-.5.1-.5.1-.5.8.1 1.2.8 1.2.8.7 1.2 1.9.9 2.3.7.1-.5.3-.9.5-1.1-1.8-.2-3.6-.9-3.6-4 0-.9.3-1.6.8-2.1-.1-.2-.4-1 .1-2.1 0 0 .7-.2 2.2.8.6-.2 1.3-.3 2-.3s1.4.1 2 .3c1.5-1 2.2-.8 2.2-.8.4 1.1.2 1.9.1 2.1.5.6.8 1.3.8 2.1 0 3.1-1.9 3.7-3.6 3.9.3.3.5.8.5 1.5v2.2c0 .2.1.5.6.4C13.7 14.5 16 11.5 16 8c0-4.4-3.6-8-8-8z"/></svg>';
  const ipLogo = (p, gr) => `<svg class="flow" width="${gr}" height="${gr}" viewBox="0 0 28 28" aria-hidden="true">${IP_LOGO[p.id] || ""}</svg>`;
  function renderIPlug() {
    if (!$("ipListe")) return;
    $("ipFilterTxt").textContent = IP_FILTER.find(([k]) => k === ipFilter)[1];
    const q = $("ipSuche").value.trim().toLowerCase();
    const liste = IP_LISTE.filter((p) => (!q || (p.name + " " + p.text + " " + p.art + " " + p.quelle).toLowerCase().includes(q))
      && (ipFilter === "alle" || (ipFilter === "konnektor" && p.art === "Konnektor") || (ipFilter === "skills" && /skills/.test(p.art))));
    const box = $("ipListe"); box.innerHTML = "";
    liste.forEach((p) => {
      const r = el("button", "ip-eintrag"); r.type = "button"; r.setAttribute("role", "listitem"); r.setAttribute("aria-label", p.name);
      const ic = el("span", "ip-logo-k"); ic.innerHTML = ipLogo(p, 28);
      const tx = el("span", "ip-tx");
      const kopf = el("span", "ip-name"); kopf.append(el("b", "", p.name)); kopf.insertAdjacentHTML("beforeend", ipHaken);
      tx.append(kopf, el("span", "ip-text", p.text));
      if (p.konto) { const t = el("span", "ip-tipp"); t.innerHTML = "<b>Noch kein Konto?</b> Klicke auf „Hinzufügen“,<br>um dich mit Nova zu registrieren."; tx.append(t); }
      const meta = el("span", "ip-meta"); meta.append(el("span", "", p.art), el("span", "ip-pkt", "·"));
      const q2 = el("span", "ip-quelle"); if (p.git) q2.insertAdjacentHTML("beforeend", ipGit); q2.append(el("span", "ip-qt", p.quelle)); meta.append(q2);
      tx.append(meta);
      r.append(ic, tx);
      r.addEventListener("click", () => ipDetails(p));
      box.appendChild(r);
    });
    $("ipLeer").textContent = "Nichts gefunden.";
    $("ipLeer").hidden = liste.length > 0;
  }
  function ipDetails(p) {
    const hg = el("div", "ip-hg"), d = el("div", "ip-dlg"); d.setAttribute("role", "dialog"); d.setAttribute("aria-modal", "true"); d.setAttribute("aria-label", p.name);
    const ic = el("span", "ip-logo-k gross"); ic.innerHTML = ipLogo(p, 44);
    const kopf = el("div", "ip-dkopf"); const t = el("div"); t.append(el("h2", "", p.name), el("small", "", p.art + " · " + p.quelle)); kopf.append(ic, t);
    const zu = () => { hg.remove(); document.removeEventListener("keydown", esc, true); };
    const esc = (e) => { if (e.key === "Escape") { e.stopPropagation(); zu(); } };
    const x = el("button", "ip-x"); x.type = "button"; x.setAttribute("aria-label", "Schließen"); x.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
    x.addEventListener("click", zu);
    const zeile = el("div", "ip-dknoepfe");
    const abbr = el("button", "ip-sek", "Abbrechen"); abbr.type = "button"; abbr.addEventListener("click", zu);
    const haupt = el("button", "ip-pri", "Hinzufügen"); haupt.type = "button";
    haupt.addEventListener("click", () => { zu(); linkOeffnen(p.url); });
    zeile.append(abbr, haupt);
    d.append(x, kopf, el("p", "ip-dtext", p.text),
      el("p", "ip-status", `Nova hat zu ${p.name} noch keine Verbindung. „Hinzufügen“ öffnet ${p.url.replace(/^https:\/\/(www\.)?/, "")} im Browser.`), zeile);
    hg.appendChild(d); document.body.appendChild(hg);
    hg.addEventListener("mousedown", (e) => { if (e.target === hg) zu(); });
    document.addEventListener("keydown", esc, true);
    haupt.focus();
  }
  $("ipSuche").addEventListener("input", renderIPlug);
  $("ipAlle").addEventListener("click", () => { showView("plugins"); const tb = document.querySelector('#plugTabs [data-tab="alle"]'); if (tb) tb.click(); });
  $("ipFilter").addEventListener("click", (e) => {
    e.stopPropagation();
    vsDropdown($("ipFilter"), (m) => {
      IP_FILTER.forEach(([k, t]) => eintrag(m, t, "", () => { menuZu(false); ipFilter = k; renderIPlug(); }, { haken: ipFilter === k }));
    });
  });
  $("ipNeu").addEventListener("click", (e) => {
    e.stopPropagation();
    vsDropdown($("ipNeu"), (m) => {
      eintrag(m, "Eigenen Skill erstellen", "", () => { menuZu(false); send({ type: "open_muster" }); });
      eintrag(m, "Nova-Plugins verwalten", "", () => { menuZu(false); showView("plugins"); });
    });
  });

  // ------------------------------------------------------------ Bibliothek › Neueste (Liste wie bei Claude, nach Tagen gruppiert)
  const NEU_ARTEN = [["", "Alle"], ["chat", "Chats"], ["artefakt", "Artefakte"], ["fivem", "FiveM-Entwürfe"], ["notiz", "Notizen"], ["gelernt", "Gelernt"]];
  const NEU_STATUS = [["aktiv", "Aktive"], ["archiv", "Archivierte"], ["alle", "Alle"]];
  const neuZustand = (() => { try { return Object.assign({ art: "", status: "aktiv" }, JSON.parse(localStorage.getItem("nova_neueste") || "{}")); } catch (e) { return { art: "", status: "aktiv" }; } })();
  const neuSpeichern = () => { try { localStorage.setItem("nova_neueste", JSON.stringify(neuZustand)); } catch (e) { /* egal */ } renderLib(); };
  const tagBeginn = (t) => new Date(new Date(t).setHours(0, 0, 0, 0)).getTime();
  function neuTag(iso) {
    const t = new Date(iso), heute = tagBeginn(Date.now()), tag = tagBeginn(t);
    if (tag === heute) return "Heute";
    if (tag === heute - 86400000 || (heute - tag > 80000000 && heute - tag < 90000000)) return "Gestern";
    const o = { weekday: "long", day: "numeric", month: "short" };
    if (t.getFullYear() !== new Date().getFullYear()) o.year = "numeric";
    return t.toLocaleDateString("de-DE", o).replace(/(\d+)\. (\w+)\.?$/, "$1. $2.");
  }
  function neuZeit(iso) {
    if (!iso) return "";
    if (tagBeginn(iso) === tagBeginn(Date.now())) return wann(iso);
    return new Date(iso).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  }
  const chatTitel = (id) => { const c = id && lib.chats.find((x) => x.id === id); return c ? c.titel : ""; };
  function neuZeile({ titel, teile, zeit, bild, platzhalter, oeffnen, menue }) {
    const r = el("div", "nz"); r.setAttribute("role", "button"); r.tabIndex = 0;
    const tx = el("div", "nz-tx");
    const kopf = el("div", "nz-kopf"); kopf.append(el("b", "", titel));
    if (menue) {
      const m = el("button", "more nz-mehr"); m.type = "button"; m.innerHTML = DOTS;
      m.setAttribute("aria-label", "Weitere Aktionen: " + titel); m.setAttribute("aria-haspopup", "menu"); m.setAttribute("aria-expanded", "false");
      m.addEventListener("click", (e) => { e.stopPropagation(); menue(m); });
      m.addEventListener("keydown", (e) => e.stopPropagation());
      kopf.append(m);
      r.addEventListener("contextmenu", (e) => { e.preventDefault(); menue(m); });
    }
    tx.append(kopf, el("small", "", [...teile.slice(0, 1), zeit, ...teile.slice(1)].filter(Boolean).join(" · ")));
    r.append(tx);
    if (bild || platzhalter) {
      const b = el("div", "nz-bild");
      if (bild) { const img = el("img"); img.alt = ""; img.loading = "lazy"; img.decoding = "async"; img.src = bild; img.addEventListener("error", () => { b.innerHTML = platzhalter || ""; if (!platzhalter) b.remove(); }); b.append(img); }
      else b.innerHTML = platzhalter;
      r.append(b);
    }
    r.addEventListener("click", oeffnen);
    r.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target === r) oeffnen(); });
    return r;
  }
  function artefaktMenue(d, m) {
    const aktion = (a, w) => send({ type: "artefakt_aktion", name: d.name, aktion: a, wert: w });
    vsDropdown(m, (menuEl) => {
      eintrag(menuEl, "Öffnen", "", () => { menuZu(false); artefaktOeffnen(d.name); });
      eintrag(menuEl, d.angepinnt ? "Lösen" : "Anpinnen", "", () => { menuZu(false); d.angepinnt = !d.angepinnt; aktion("angepinnt", d.angepinnt); renderLib(); });
      eintrag(menuEl, "Duplizieren", "", () => { menuZu(false); aktion("duplizieren"); hinweis("Dupliziert"); });
      trenner(menuEl);
      eintrag(menuEl, "Löschen", "", (b) => {
        if (!b.classList.contains("sure")) { b.classList.add("sure"); b.querySelector(".ml").textContent = "Wirklich löschen?"; return; }
        menuZu(false); aktion("loeschen"); lib.entwuerfe = lib.entwuerfe.filter((x) => x.name !== d.name); renderLib(); hinweis("In den Papierkorb verschoben");
      }, { cls: "rot" });
    });
  }
  function gelerntMenue(g, m, oeffnen) {
    vsDropdown(m, (menuEl) => {
      eintrag(menuEl, "In Vorschau öffnen", "", () => { menuZu(false); oeffnen(); });
      if (g.quellen.length) { trenner(menuEl); menuEl.appendChild(el("div", "mh", "Quellen")); }
      g.quellen.forEach((q, i) => eintrag(menuEl, `${i + 1}. ${domain(q.url)}`, "", () => { menuZu(false); linkOeffnen(q.url); }));
    });
  }
  function renderNeueste(q, hit) {
    const cards = $("cards");
    $("neuArtText").textContent = (NEU_ARTEN.find(([k]) => k === neuZustand.art) || NEU_ARTEN[0])[1];
    $("neuStatusText").textContent = (NEU_STATUS.find(([k]) => k === neuZustand.status) || NEU_STATUS[0])[1];
    const will = (a) => !neuZustand.art || neuZustand.art === a;
    const items = [];
    if (will("chat")) lib.chats.filter((c) => (neuZustand.status === "alle" || (neuZustand.status === "archiv") === !!c.archiviert) && hit(c.titel, c.vorschau, c.projekt))
      .forEach((c) => items.push([c.geaendert, (zeit) => {
        const z = neuZeile({ titel: c.titel, teile: ["Chat", c.projekt || "", c.archiviert ? "Archiviert" : ""], zeit, oeffnen: () => offen(c.id), menue: (m) => menuAuf(c, m) });
        return z;
      }]));
    if (neuZustand.status !== "archiv") {
      lib.entwuerfe.forEach((d) => {
        const web = d.art === "web";
        if (!will(web ? "artefakt" : "fivem") || !hit(d.name, d.titel, d.summary, d.vorschau, ART_EINZELN[d.typ])) return;
        const wannIso = web ? (d.geoeffnet && d.geoeffnet > d.geaendert ? d.geoeffnet : d.geaendert) : d.geaendert;
        if (web) {
          const aus = chatTitel(d.chat) || d.projekt || "";
          const ph = `<div class="nz-leer" style="--i:${ART_FARBE[d.typ] || ART_FARBE.app}"><svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">${ART_ICON[d.typ] || ART_ICON.app}</svg></div>`;
          items.push([wannIso, (zeit) => neuZeile({ titel: d.titel || artTitel(d.name), teile: [ART_EINZELN[d.typ] || "App", aus ? "Aus " + aus : ""], zeit,
            bild: d.bild ? `/api/entwurf/${encodeURIComponent(d.name)}/titelbild?v=${d.bild}` : "", platzhalter: ph,
            oeffnen: () => artefaktOeffnen(d.name), menue: (m) => artefaktMenue(d, m) })]);
        } else {
          items.push([wannIso, (zeit) => neuZeile({ titel: d.name, teile: ["FiveM-Entwurf", `${d.dateien} Dateien`], zeit, oeffnen: () => vsEntwurf(d.name) })]);
        }
      });
      if (will("notiz")) lib.notizen.filter((n) => hit(n.text)).forEach((n) => items.push([n.geaendert, (zeit) => {
        const z = neuZeile({ titel: n.text.length > 90 ? n.text.slice(0, 88) + " …" : n.text, teile: ["Notiz"], zeit, oeffnen: () => {} });
        z.classList.add("nz-still"); return z;
      }]));
      if (will("gelernt")) (lib.gelernt || []).filter((g) => hit(g.frage, g.vorschau, g.stichworte)).forEach((g) => {
        const oeffnen = () => vsOeffnen({ name: g.frage.length > 40 ? g.frage.slice(0, 38) + " …" : g.frage, pfad: g.id + ".md", quelle: "/api/gelernt/" + encodeURIComponent(g.id) });
        items.push([g.geaendert, (zeit) => neuZeile({ titel: g.frage, teile: ["Gelernt", g.quellen[0] ? domain(g.quellen[0].url) : ""], zeit, oeffnen, menue: (m) => gelerntMenue(g, m, oeffnen) })]);
      });
    }
    items.sort((a, b) => (b[0] || "").localeCompare(a[0] || ""));
    let letzterTag = null;
    items.slice(0, 80).forEach(([iso, bau]) => {
      const tag = iso ? neuTag(iso) : "Älter";
      if (tag !== letzterTag) { cards.appendChild(el("h3", "nz-tag", tag)); letzterTag = tag; }
      cards.appendChild(bau(neuZeit(iso)));
    });
    $("libEmpty").textContent = q || neuZustand.art || neuZustand.status !== "aktiv" ? "Nichts gefunden." : "Hier ist noch nichts. Deine Chats, Artefakte und Notizen erscheinen automatisch.";
    $("libEmpty").hidden = items.length > 0;
  }
  $("neuArt").addEventListener("click", (e) => {
    e.stopPropagation();
    vsDropdown($("neuArt"), (m) => NEU_ARTEN.forEach(([k, t]) => eintrag(m, t, "", () => { menuZu(false); neuZustand.art = k; neuSpeichern(); }, { haken: neuZustand.art === k })));
  });
  $("neuStatus").addEventListener("click", (e) => {
    e.stopPropagation();
    vsDropdown($("neuStatus"), (m) => NEU_STATUS.forEach(([k, t]) => eintrag(m, t, "", () => { menuZu(false); neuZustand.status = k; neuSpeichern(); }, { haken: neuZustand.status === k })));
  });
  $("neuNeu").addEventListener("click", (e) => {
    e.stopPropagation();
    vsDropdown($("neuNeu"), (m) => {
      eintrag(m, "Chat", "", () => { menuZu(false); newChat(); });
      trenner(m);
      Object.entries(ART_EINZELN).filter(([k]) => NEU[k]).forEach(([k, t]) => eintrag(m, t, "", () => { menuZu(false); neuErstellen(k); }));
    });
  });
  // Strg+F springt in der Bibliothek ins Suchfeld (wie bei Claude)
  window.addEventListener("keydown", (e) => {
    if (view !== "library" || !(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.key.toLowerCase() !== "f") return;
    e.preventDefault(); $("libSearch").focus(); $("libSearch").select();
  });

  // ---------------------------------------------------------- ⋯-Menü der Artefakt-Karten (wie bei Claude)
  let artTasten = null, artDuplLeise = false;
  // ⋯-Menü einer FiveM-Script-Karte: öffnen und (mit Rückfrage) in Novas Papierkorb legen
  function fivemKartenMenue(d, knopf) {
    let loeschKnopf = null;
    const loeschen = () => {
      const b = loeschKnopf; if (!b) return;
      if (!b.classList.contains("sure")) { b.classList.add("sure"); b.querySelector(".ml").textContent = "Wirklich löschen?"; b.focus(); return; }
      menuZu(false); send({ type: "artefakt_aktion", name: d.name, aktion: "loeschen" });
      lib.entwuerfe = lib.entwuerfe.filter((x) => x.name !== d.name); renderLib(); renderRecent();
      hinweis("In Novas Papierkorb verschoben (entwuerfe › .papierkorb)");
    };
    vsDropdown(knopf, (m) => {
      eintrag(m, "Öffnen", "", () => { menuZu(false); vsEntwurf(d.name); });
      trenner(m);
      loeschKnopf = eintrag(m, "Löschen", "", loeschen, { cls: "rot" });
    });
  }

  function artKartenMenue(d, knopf) {
    avName = d.name;                       // die av*-Helfer (Link, Teilen, Verschieben) arbeiten mit avName
    const anpinnen = () => {
      menuZu(false); d.angepinnt = !d.angepinnt;
      send({ type: "artefakt_aktion", name: d.name, aktion: "angepinnt", wert: d.angepinnt });
      renderLib(); renderRecent(); hinweis(d.angepinnt ? "An die Seitenleiste angepinnt" : "Von der Seitenleiste gelöst");
    };
    const umbenennen = () => { menuZu(false); artUmbenennen(d, knopf); };
    const link = () => { menuZu(false); avLinkKopieren(); };
    let loeschKnopf = null;
    const loeschen = () => {
      const b = loeschKnopf; if (!b) return;
      if (!b.classList.contains("sure")) { b.classList.add("sure"); b.querySelector(".ml").textContent = "Wirklich löschen?"; b.focus(); return; }
      menuZu(false); send({ type: "artefakt_aktion", name: d.name, aktion: "loeschen" });
      lib.entwuerfe = lib.entwuerfe.filter((x) => x.name !== d.name); renderLib(); renderRecent();
      hinweis("In Novas Papierkorb verschoben (entwuerfe › .papierkorb)");
    };
    vsDropdown(knopf, (m) => {
      eintrag(m, "In geteilter Ansicht öffnen", "", () => {
        menuZu(false); showView("chat"); vsNeuLaden({ pfad: "html/index.html", entwurf: d.name, folder: d.folder });
      });
      trenner(m);
      eintrag(m, d.angepinnt ? "Von der Seitenleiste lösen" : "An die Seitenleiste anpinnen", "P", anpinnen);
      eintrag(m, "Umbenennen", "R", umbenennen);
      eintrag(m, "Duplizieren", "", () => { menuZu(false); artDuplLeise = true; send({ type: "artefakt_aktion", name: d.name, aktion: "duplizieren" }); });
      eintrag(m, "Link kopieren", "C", link);
      eintrag(m, "Teilen", "", (b) => avUnter(b, "teilen", (sm) => {
        sm.appendChild(el("div", "mh", "Nova läuft nur auf diesem PC"));
        eintrag(sm, "Link kopieren", "", link);
        eintrag(sm, "Im Browser öffnen", "", () => { menuZu(false); avBrowser(); });
        avExportEintraege(sm);
        eintrag(sm, "Ordner öffnen", "", () => { menuZu(false); avOrdner(); });
        avSymbole(sm);
      }), { sub: true });
      eintrag(m, "Verschieben nach", "", (b) => avUnter(b, "projekt", avProjekte), { sub: true });
      trenner(m);
      loeschKnopf = eintrag(m, "Löschen", "Rücktaste", loeschen, { cls: "rot" });
      avSymbole(m);
    });
    if (knopf.classList.contains("art-mehr-l")) avLinks(knopf);
    knopf.classList.add("auf");
    artTasten = menu ? { p: anpinnen, r: umbenennen, c: link, backspace: loeschen } : null;
  }
  // Kürzel wie bei Claude, solange das Menü offen ist: P, R, C, Rücktaste
  document.addEventListener("keydown", (e) => {
    if (!artTasten || !menu || !menuKnopf || !menuKnopf.classList.contains("art-mehr") || e.ctrlKey || e.altKey || e.metaKey) return;
    const f = artTasten[e.key.toLowerCase()];
    if (f) { e.preventDefault(); e.stopPropagation(); f(); }
  }, true);

  function artUmbenennen(d, knopf) {
    const box = el("div", "cmenu rbox av-details"); box.setAttribute("role", "dialog"); box.setAttribute("aria-label", "Umbenennen");
    const inp = el("input"); inp.value = d.titel || artTitel(d.name); inp.maxLength = 80; inp.setAttribute("aria-label", "Neuer Name");
    const zeile = el("div", "rbtn");
    const ab = el("button", "", "Abbrechen"), ok = el("button", "pri", "Speichern"); ab.type = ok.type = "button";
    const zu = () => { box.remove(); document.removeEventListener("mousedown", aussen, true); };
    const speichern = () => {
      const t = inp.value.trim();
      if (t && t !== (d.titel || artTitel(d.name))) {
        d.titel = t; send({ type: "artefakt_aktion", name: d.name, aktion: "details", wert: { titel: t, typ: d.typ || "" } });
        renderLib(); renderRecent(); hinweis("Umbenannt");
      }
      zu();
    };
    const aussen = (e) => { if (!box.contains(e.target)) zu(); };
    ab.addEventListener("click", zu); ok.addEventListener("click", speichern);
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") speichern(); if (e.key === "Escape") zu(); });
    zeile.append(ab, ok);
    box.append(el("b", "", "Umbenennen"), inp, zeile);
    const r = (document.contains(knopf) ? knopf : $("cards")).getBoundingClientRect();
    platziere(box, Math.max(8, Math.min(r.left, innerWidth - 340)), r.bottom + 6);
    document.addEventListener("mousedown", aussen, true);
    inp.focus(); inp.select();
  }

  // Angepinnte Artefakte stehen in der Seitenleiste über den Chats (wie bei Claude „An die Seitenleiste anpinnen“)
  function artSeitenleiste(box) {
    const pins = lib.entwuerfe.filter((d) => d.art === "web" && d.angepinnt);
    if (!pins.length) return 0;
    box.appendChild(el("h2", "", "Artefakte"));
    pins.forEach((d) => {
      const r = el("div", "ritem art-ritem" + (view === "artefakt" && avName === d.name ? " on" : ""));
      const b = el("button", "rt"); b.type = "button"; b.title = d.titel || artTitel(d.name);
      const ic = el("span", "art-ric"); ic.style.setProperty("--i", ART_FARBE[d.typ] || ART_FARBE.app);
      ic.innerHTML = `<svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true">${d.typ && ART_ICON[d.typ] ? ART_ICON[d.typ] : ART_LISTE_APP}</svg>`;
      b.append(ic, el("span", "", d.titel || artTitel(d.name)));
      b.addEventListener("click", () => artefaktOeffnen(d.name));
      const m = el("button", "more"); m.type = "button"; m.innerHTML = DOTS;
      m.setAttribute("aria-label", "Weitere Aktionen: " + (d.titel || artTitel(d.name))); m.setAttribute("aria-haspopup", "menu");
      m.classList.add("art-mehr");
      m.addEventListener("click", (e) => { e.stopPropagation(); artKartenMenue(d, m); });
      r.append(b, m); box.appendChild(r);
    });
    return pins.length;
  }

  // ---------------------------------------------------------- Kacheln „Etwas Neues erstellen“: Erklärung beim Überfahren
  const ART_ERKLAERUNG = {
    dokument: ["Dokumente", "Ein Dokument zum Lesen, Weitergeben und Drucken, das Nova für dich schreibt und auf dem neuesten Stand hält."],
    folien: ["Folien", "Eine Präsentation im 16:9-Format, die du mit den Pfeiltasten Folie für Folie durchblätterst."],
    tabelle: ["Tabelle", "Eine Tabelle, die du direkt bearbeitest – Summen rechnen sich selbst neu, speichern geht als CSV."],
    design: ["Design", "Ein visueller Entwurf wie Poster, Karte oder Startbildschirm, mit sorgfältigen Farben und Schrift."],
    daten: ["Daten", "Ein Dashboard mit Kennzahlen, Diagrammen und Tabelle, damit du Daten auf einen Blick verstehst."],
    whiteboard: ["Whiteboard", "Eine freie Fläche für Ideen, Notizen und Verbindungen, die du verschieben und ergänzen kannst."],
  };
  let tipBox = null, tipZeit = null, tipKachel = null;
  const tipWeg = () => { clearTimeout(tipZeit); tipZeit = setTimeout(() => { if (tipBox) { tipBox.remove(); tipBox = null; tipKachel = null; } }, 120); };
  function tipZeigen(kachel) {
    const k = kachel.dataset.new, info = ART_ERKLAERUNG[k]; if (!info) return;
    clearTimeout(tipZeit);
    if (tipKachel === kachel && tipBox) return;
    if (tipBox) tipBox.remove();
    tipKachel = kachel;
    tipBox = el("div", "art-tip"); tipBox.setAttribute("role", "tooltip");
    const los = el("button", "art-tip-los", "Mit einem Prompt beginnen"); los.type = "button";
    los.addEventListener("click", () => { if (tipBox) { tipBox.remove(); tipBox = null; tipKachel = null; } neuErstellen(k); });
    tipBox.append(el("b", "", info[0]), el("p", "", info[1]), los);
    tipBox.addEventListener("mouseenter", () => clearTimeout(tipZeit));
    tipBox.addEventListener("mouseleave", tipWeg);
    document.body.appendChild(tipBox);
    const r = kachel.getBoundingClientRect();
    const unten = Math.max(r.bottom, (kachel.lastElementChild || kachel).getBoundingClientRect().bottom);
    let x = Math.min(r.left, innerWidth - tipBox.offsetWidth - 8);
    tipBox.style.left = Math.max(8, x) + "px"; tipBox.style.top = (unten + 10) + "px";
  }
  document.querySelectorAll(".art-tiles [data-new]").forEach((t) => {
    t.addEventListener("mouseenter", () => { clearTimeout(tipZeit); tipZeit = setTimeout(() => tipZeigen(t), 350); });
    t.addEventListener("mouseleave", tipWeg);
    t.addEventListener("click", () => { if (tipBox) { tipBox.remove(); tipBox = null; tipKachel = null; } });
  });
  window.addEventListener("scroll", () => { if (tipBox) { tipBox.remove(); tipBox = null; tipKachel = null; } }, true);
  // Werkzeugleiste der Artefakte (Einstellungen bleiben im Browser gespeichert)
  Object.assign(artZustand, (() => { try { return JSON.parse(localStorage.getItem("nova_artefakte") || "{}"); } catch (e) { return {}; } })());
  const artSpeichern = () => { try { localStorage.setItem("nova_artefakte", JSON.stringify(artZustand)); } catch (e) { /* egal */ } renderLib(); };
  $("artTyp").addEventListener("click", (e) => {
    e.stopPropagation();
    vsDropdown($("artTyp"), (m) => {
      eintrag(m, "Alle Typen", "", () => { menuZu(false); artZustand.typ = ""; artSpeichern(); }, { haken: !artZustand.typ });
      trenner(m);
      Object.entries(ART_TYPEN).forEach(([k, t]) => eintrag(m, t, "", () => { menuZu(false); artZustand.typ = k; artSpeichern(); }, { haken: artZustand.typ === k }));
    });
  });
  $("artZeit").addEventListener("click", (e) => {
    e.stopPropagation();
    vsDropdown($("artZeit"), (m) => {
      ART_ZEITEN.forEach(([k, t]) => eintrag(m, t, "", () => { menuZu(false); artZustand.zeit = k; artSpeichern(); }, { haken: artZustand.zeit === k }));
    });
  });
  $("artSort").addEventListener("click", (e) => {
    e.stopPropagation();
    vsDropdown($("artSort"), (m) => {
      m.appendChild(el("div", "mh", "Sortieren nach"));
      [["geoeffnet", "Zuletzt geöffnet"], ["geaendert", "Zuletzt geändert"], ["name", "Name"]]
        .forEach(([k, t]) => eintrag(m, t, "", () => { menuZu(false); artZustand.sort = k; artSpeichern(); }, { haken: artZustand.sort === k }));
    });
  });
  $("artNeu").addEventListener("click", (e) => {
    e.stopPropagation();
    vsDropdown($("artNeu"), (m) => {
      Object.entries(ART_EINZELN).filter(([k]) => k !== "app").forEach(([k, t]) => eintrag(m, t, "", () => { menuZu(false); neuErstellen(k); }));
    });
  });
  $("artRaster").addEventListener("click", () => { artZustand.ansicht = "raster"; artSpeichern(); });
  $("artListe").addEventListener("click", () => { artZustand.ansicht = "liste"; artSpeichern(); });
  tabs("libTabs", (t) => { libTab = t; renderLib(); verlaufMerken(); });
  tabs("plugTabs", (t) => { plugTab = t; renderPlugins(); if (t === "stimme") send({ type: "stimmen" }); if (t === "bilder") send({ type: "bilder" }); });
  $("libSearch").addEventListener("input", renderLib);
  $("plugSearch").addEventListener("input", renderPlugins);
  tabs("flowGroup", (t) => { flowGroup = t; renderFlow(); });
  tabs("flowMode", (t) => { flowMode = t; renderFlow(); });
  flowObs.observe($("flowCard"));
  tabs("homeTabs", (t) => {
    homeTab = t;
    $("layoutBtn").hidden = t === "historie" || t === "szenen";
    if ((t === "historie" || t === "szenen") && anordnen) anordnenSetzen(false);
    $("homeUebersicht").hidden = t !== "uebersicht"; $("homeGeraete").hidden = t !== "geraete"; $("histSec").hidden = t !== "historie";
    $("homeSzenen").hidden = t !== "szenen";
    if (t === "szenen") { send({ type: "szenen" }); szRender(); }
    if (t === "historie") ladeHist();
    if (t === "uebersicht") { send({ type: "tarif" }); requestAnimationFrame(() => rasterZeichnen()); }
    if (t === "geraete") requestAnimationFrame(() => rG.zeichnen());
    layoutHinweisSetzen(); rU.zeichnen(); rG.zeichnen();
  });
  tabs("histZeit", (t) => { histZeit = t; histOffset = 0; ladeHist(); });
  $("histPrev").addEventListener("click", () => { histOffset++; ladeHist(); });
  $("histNext").addEventListener("click", () => { if (histOffset > 0) { histOffset--; ladeHist(); } });
  $("berBtn").addEventListener("click", () => berichtAuf($("berSec").hidden));
  $("berLaden").addEventListener("click", () => { if ($("berMonat").value) berichtLaden($("berMonat").value); });
  new ResizeObserver(() => { if (histDaten && homeTab === "historie" && view === "home") histChart($("histChart"), histDaten); }).observe($("histSec"));
  $("allOff").addEventListener("click", () => send({ type: "home_alle", art: "licht", an: false }));
  $("homeNames").addEventListener("click", () => { $("homeNames").disabled = true; send({ type: "home_namen" }); });
  $("homeRefresh").addEventListener("click", () => send({ type: "home" }));
  $("addSkill").addEventListener("click", () => send({ type: "open_muster" }));

  const panel = $("panel");
  const togglePanel = (open) => { panel.hidden = !open; $("statusBtn").setAttribute("aria-expanded", String(open)); };
  $("statusBtn").addEventListener("click", () => togglePanel(panel.hidden));
  $("panelClose").addEventListener("click", () => togglePanel(false));
  $("mClose").addEventListener("click", closeModal);
  $("modal").addEventListener("click", (e) => { if (e.target === $("modal")) closeModal(); });
  $("mToChat").addEventListener("click", () => {
    const name = modalCode && modalCode.title;
    closeModal();
    if (name) fill(`Prüf mal den Entwurf ${name}/server.lua: `);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (!$("einst").hidden) einstZu(); else if (!$("modal").hidden) closeModal(); else if (!panel.hidden) togglePanel(false);
  });

  // ================================================================ Einrichtungsassistent (erster Start)
  let assi = null, assiSchritt = 0, assiGezeigt = false, assiGeraete = null, assiSucht = false, assiOllama = null;
  let ortZiel = { eingabe: "eOrt", liste: "eOrtListe" };
  const A_SCHRITTE = [
    { id: "start", titel: "Willkommen" }, { id: "ki", titel: "KI" }, { id: "cloud", titel: "Cloud-Hilfe" }, { id: "audio", titel: "Mikrofon" },
    { id: "stimme", titel: "Stimme" }, { id: "ort", titel: "Wetter" }, { id: "haus", titel: "Smart Home" },
    { id: "fivem", titel: "FiveM" }, { id: "fertig", titel: "Fertig" },
  ];
  const A_STIMMEN = [
    { engine: "edge", id: "de-DE-SeraphinaMultilingualNeural", name: "Seraphina", info: "weiblich · Microsoft, sehr natürlich (Internet)" },
    { engine: "edge", id: "de-DE-KatjaNeural", name: "Katja", info: "weiblich · Microsoft, klar (Internet)" },
    { engine: "piper", id: "de_DE-kerstin-low", name: "Kerstin", info: "weiblich · lokal, ohne Internet" },
    { engine: "piper", id: "de_DE-thorsten-high", name: "Thorsten", info: "männlich · lokal, ohne Internet" },
  ];
  function assiAuf() {
    assiGezeigt = true; assiSchritt = 0; assi = null;
    $("assi").hidden = false; document.body.classList.add("assi-auf");
    send({ type: "assistent" }); assiRender();
    setTimeout(() => $("aWeiter").focus(), 50);
  }
  function assiZu(fertig) {
    $("assi").hidden = true; document.body.classList.remove("assi-auf");
    if (fertig) send({ type: "assistent_fertig" });
  }
  $("aUeber").addEventListener("click", () => { assiZu(true); hinweis("Du kannst den Assistenten jederzeit unter Einstellungen › System neu starten."); });
  $("aZurueck").addEventListener("click", () => { if (assiSchritt > 0) { assiSchritt--; assiRender(); } });
  $("aSpaeter").addEventListener("click", () => { assiSchritt++; assiRender(); });
  $("aWeiter").addEventListener("click", () => {
    const s = A_SCHRITTE[assiSchritt].id;
    if (s === "start") {
      const n = $("aName").value.trim();
      if (!n) { $("aName").focus(); hinweis("Wie soll Nova dich nennen?"); return; }
      ePfad("anrede", n);
    }
    if (s === "fertig") { assiZu(true); return; }
    assiSchritt++; assiRender();
  });
  function assiRender() {
    const ol = $("aSchritte"); ol.innerHTML = "";
    A_SCHRITTE.forEach((s, i) => {
      const li = el("li", i < assiSchritt ? "fertig" : i === assiSchritt ? "jetzt" : "", "");
      li.title = s.titel; li.appendChild(el("span", "sr", `${s.titel}${i < assiSchritt ? " – erledigt" : i === assiSchritt ? " – aktueller Schritt" : ""}`));
      if (i === assiSchritt) li.setAttribute("aria-current", "step");
      ol.appendChild(li);
    });
    const s = A_SCHRITTE[assiSchritt].id;
    $("aZurueck").hidden = assiSchritt === 0;
    $("aSpaeter").hidden = !["ki", "cloud", "haus", "fivem", "ort"].includes(s);
    $("aWeiter").textContent = s === "start" ? "Los geht's" : s === "fertig" ? "Nova benutzen" : "Weiter";
    $("aUeber").hidden = s === "fertig";
    const box = $("aInhalt"); box.innerHTML = "";
    const h = el("h2", "", ""); h.id = "aTitel"; box.appendChild(h);
    if (!assi) { h.textContent = "Einen Moment …"; box.appendChild(el("p", "a-text", "Ich schaue mir kurz deinen PC an.")); return; }
    ({ start: aStart, ki: aKI, cloud: aCloud, audio: aAudio, stimme: aStimme, ort: aOrt, haus: aHaus, fivem: aFivem, fertig: aFertig })[s](box, h);
    if (s === "audio") send({ type: "mic_test" });
  }
  const aText = (t) => el("p", "a-text", t);
  const aKarte = (klasse) => el("div", "a-karte " + (klasse || ""));
  function aStatus(ok, text, unter) {
    const k = aKarte("status " + (ok === true ? "ok" : ok === false ? "warn" : ""));
    k.append(el("span", "a-ic", ok === true ? "✓" : ok === false ? "!" : "…"));
    const t = el("div"); t.append(el("b", "", text)); if (unter) t.append(el("span", "a-s", unter));
    k.appendChild(t); return k;
  }
  function aStart(box, h) {
    const a = assi.einst.allgemein;
    h.textContent = "Hallo, ich bin Nova.";
    box.append(aText("In ein paar kurzen Schritten richte ich mich auf deinem PC ein – ganz ohne Befehle. Du kannst jeden Schritt später unter Einstellungen ändern."));
    const f = el("div", "a-feld");
    const l = el("label", "", "Wie soll ich dich nennen?"); l.htmlFor = "aName";
    const i = el("input", "e-in a-in"); i.id = "aName"; i.maxLength = 40; i.autocomplete = "off";
    i.value = a.anrede && a.anrede !== "Sir" ? a.anrede : ""; i.placeholder = "Dein Vorname";
    i.addEventListener("keydown", (e) => { if (e.key === "Enter") $("aWeiter").click(); });
    f.append(l, i);
    const f2 = el("div", "a-feld"); f2.append(el("span", "a-lab", "Wie sollen wir miteinander reden?"), eSeg("du", [[true, "Du"], [false, "Sie"]], a.du !== false, "Anrede"));
    box.append(f, f2);
  }
  function aKI(box, h) {
    h.textContent = "Das Gehirn: ein KI-Modell auf deinem PC";
    const o = assi.ollama, e = assi.empfehlung, k = assi.einst.ki, inst = k.installiert || [];
    box.append(aText("Ich denke lokal auf deinem PC – ohne Cloud, solange du die Cloud-Hilfe im nächsten Schritt nicht einschaltest. Dafür brauche ich das Programm Ollama und ein KI-Modell, das zu deiner Grafikkarte passt."));
    // Grafikkarte
    const karte = (assi.einst.gpu.karten || [])[0];
    box.append(aStatus(assi.vram >= 4 ? true : null, karte ? `${karte.name}` : "Keine Grafikkarte gefunden", assi.vram ? `${String(assi.vram).replace(".", ",")} GB Grafikspeicher` : "Nova läuft dann auf dem Prozessor – langsamer, aber es geht."));
    // Ollama
    if (!o.laeuft) {
      const k1 = aStatus(false, o.installiert ? "Ollama ist installiert, läuft aber nicht" : "Ollama fehlt noch", assiOllama && assiOllama.text ? assiOllama.text : o.installiert ? "Ich kann es für dich starten." : "Ich lade es von ollama.com und installiere es – ohne Admin-Rechte.");
      if (o.windows && !(assiOllama && !["fehler", "fertig"].includes(assiOllama.phase))) {
        const b = eKnopf(o.installiert ? "Ollama starten" : "Ollama installieren", "pri", () => {
          b.disabled = true; assiOllama = { phase: "laden", prozent: 0, text: "Startet …" };
          send({ type: o.installiert ? "assistent_ollama_starten" : "assistent_ollama_installieren" }); assiRender();
        });
        k1.appendChild(b);
      }
      if (assiOllama && assiOllama.phase === "laden") {
        const bar = el("div", "e-bar"); bar.append(el("i")); bar.firstChild.style.width = (assiOllama.prozent || 0) + "%";
        k1.querySelector("div").appendChild(bar);
      }
      box.append(k1);
      return;
    }
    box.append(aStatus(true, `Ollama läuft (Version ${k.ollama.version})`));
    // Modelle
    const hat = (n) => inst.some((m) => m.name === n || m.name === n + ":latest");
    const modellZeile = (name, gb, titel, text) => {
      const z = aKarte("modell"); z.dataset.pull = name;
      const t = el("div", "e-l"); t.append(el("b", "", `${titel}: ${name}`), el("span", "a-s", hat(name) ? "Installiert ✓" : `${text} · Download ca. ${String(gb).replace(".", ",")} GB`));
      const bar = el("div", "e-bar"); bar.hidden = true; bar.append(el("i")); const bt = el("span", "a-s e-bt"); bt.hidden = true;
      t.append(bar, bt);
      const r = el("div", "e-mr");
      if (!hat(name)) { const b = eKnopf("Installieren", "pri", () => modellLaden(name)); b.setAttribute("aria-label", `${name} installieren`); r.append(b); }
      else r.append(el("span", "a-ok", "✓"));
      z.append(t, r); pullAnzeigen(z, pullStand[name]); return z;
    };
    box.append(el("p", "a-text klein", e.text));
    box.append(modellZeile(e.chat, e.chat_gb, "Gespräch", "Für Antworten, Smart Home und Recherche"));
    box.append(modellZeile(e.code, e.code_gb, "Optional – Code", "Schreibt FiveM-Skripte"));
    if (e.bild) box.append(modellZeile(e.bild, e.bild_gb, "Optional – Bilder", "Sieht Bilder und Screenshots an, prüft deine UI-Entwürfe"));
    if (inst.length && !hat(e.chat)) box.append(el("p", "a-text klein", `Du hast schon ${inst.map((m) => m.name).join(", ")} installiert – damit geht es auch.`));
    // gewähltes Modell automatisch setzen, sobald es installiert ist
    if (hat(e.chat) && k.chat !== e.chat && !inst.some((m) => m.name === k.chat)) ePfad("llm.model", e.chat);
    if (hat(e.code) && k.code !== e.code && !inst.some((m) => m.name === k.code)) ePfad("coding.model", e.code);
    if (e.bild && hat(e.bild) && k.bild !== e.bild && !inst.some((m) => m.name === k.bild)) ePfad("design.vision_model", e.bild);
  }
  function aCloud(box, h) {
    h.textContent = "Hilfe aus der Cloud (optional)";
    const k = assi.einst.ki, cl = k.claude || {}, ge = k.gemini || {}, gq = k.groq || {};
    box.append(aText("Ich arbeite immer zuerst selbst. Komme ich nicht weiter, kann eine Cloud-KI helfen. Dann geht nur die Aufgabe ins Internet – nie Smart Home, Chatverlauf, Dateien oder Zugangsdaten. Ohne Schlüssel bleibt alles auf deinem PC."));
    const hatKey = (z) => z && z.zugang && z.zugang !== "keiner";
    const modi = cl.modi || {};
    const KI = [
      { id: "gemini", name: "Gemini", von: "Google · gratis", text: "Allrounder mit Google-Suche, kann Bilder ansehen.", hilfe: "Schlüssel: aistudio.google.com → Get API key", z: ge, platz: "Gemini-API-Schlüssel", pfad: "gemini_schluessel" },
      { id: "groq", name: "Groq", von: "Groq · gratis", text: "Sehr schnell für Fragen, Texte und Code-Korrekturen.", hilfe: "Schlüssel: console.groq.com → API Keys (beginnt mit gsk_)", z: gq, platz: "gsk_…", pfad: "groq_schluessel" },
      { id: "claude", name: "Claude", von: "Anthropic · kostet pro Anfrage", text: "Die stärkste Hilfe für schwierige Aufgaben und großen Code.", hilfe: "Schlüssel: console.anthropic.com → API Keys", z: cl, platz: "sk-ant-…", pfad: "claude_schluessel" },
    ];
    KI.forEach((x) => {
      if (x.id === "claude" && !cl.verfuegbar) return;
      const karte = aKarte("cloud");
      const t = el("div"); t.append(el("b", "", `${x.name} – ${x.von}`), el("span", "a-s", `${x.text} ${hatKey(x.z) ? "Schlüssel gespeichert ✓" : x.hilfe}`));
      const inp = el("input", "e-in"); inp.type = "password"; inp.autocomplete = "off"; inp.spellcheck = false; inp.id = "aKey-" + x.id;
      inp.placeholder = hatKey(x.z) ? "•••••••• (gespeichert)" : x.platz; inp.setAttribute("aria-label", `${x.name}-Schlüssel`);
      const speichern = () => {
        const v = inp.value.trim(); if (!v) return; ePfad(x.pfad, v); inp.value = "";
        // erster Schlüssel: Cloud-Hilfe gleich einschalten (gratis-KIs automatisch, Claude kostet → erst fragen)
        if ((cl.modus || "aus") === "aus" && modi[x.id === "claude" ? "fragen" : "auto"]) ePfad("design.claude_modus", x.id === "claude" ? "fragen" : "auto");
        setTimeout(() => send({ type: "assistent" }), 400);
      };
      inp.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); speichern(); } });
      const zeile = el("div", "e-inline"); zeile.append(inp, eKnopf("Speichern", "e-klein", speichern));
      t.append(zeile); karte.append(t); box.append(karte);
    });
    const irgendeiner = hatKey(ge) || hatKey(gq) || hatKey(cl);
    if (irgendeiner && Object.keys(modi).length) {
      const f = el("div", "a-feld");
      const l = el("label", "", "Wann soll die Cloud helfen?"); l.htmlFor = "aCloudModus";
      f.append(l, eAuswahl("design.claude_modus", Object.entries(modi), cl.modus || "aus", "aCloudModus"));
      box.append(f);
    }
    box.append(el("p", "a-text klein", irgendeiner ? "Später änderbar unter Einstellungen › KI-Modelle und im +-Menü am Eingabefeld."
      : "Kein Schlüssel? Kein Problem – einfach überspringen. Nachholen kannst du das unter Einstellungen › KI-Modelle."));
  }
  function aAudio(box, h) {
    h.textContent = "Kannst du mich hören – und ich dich?";
    const s = assi.einst.sprache;
    box.append(aText("Sag einfach etwas. Der Balken sollte sich bewegen."));
    const f = el("div", "a-feld");
    const l = el("label", "", "Mikrofon"); l.htmlFor = "aMic";
    const mic = eAuswahl("audio.input_device", [[null, "Windows-Standard"], ...s.mikrofone.map((m) => [m.id, m.name])], s.mikrofon, "aMic");
    mic.addEventListener("change", () => setTimeout(() => send({ type: "mic_test" }), 700));
    const p = el("div", "e-pegel a-pegel"); p.id = "aPegel"; p.setAttribute("role", "meter"); p.setAttribute("aria-label", "Mikrofonpegel"); p.setAttribute("aria-valuemin", "0"); p.setAttribute("aria-valuemax", "100"); p.append(el("i"));
    const nochmal = eKnopf("Nochmal testen", "e-klein", () => send({ type: "mic_test" }));
    const zeile = el("div", "e-inline"); zeile.append(mic, nochmal);
    f.append(l, zeile, p);
    const f2 = el("div", "a-feld");
    const l2 = el("label", "", "Lautsprecher"); l2.htmlFor = "aLs";
    const ls = eAuswahl("audio.output_device", [[null, "Windows-Standard"], ...s.lautsprecher.map((m) => [m.id, m.name])], s.lautsprecher_id, "aLs");
    const z2 = el("div", "e-inline"); z2.append(ls, eKnopf("Testton", "e-klein", () => send({ type: "ton_test" })));
    f2.append(l2, z2);
    const f3 = el("div", "a-feld");
    f3.append(el("span", "a-lab", "Mich per Sprache wecken"), aText(`Sag „${s.wake_modelle[s.wake_modell] || "Hey Nova"}“ – dann höre ich zu. Du kannst auch einfach tippen.`));
    if (!s.mikrofon_ok) box.append(aStatus(false, "Kein Mikrofon gefunden", "Schließ eins an und wähle es hier aus – oder schreib einfach im Chat."));
    box.append(f, f2, f3);
  }
  function aStimme(box, h) {
    h.textContent = "Wie soll ich klingen?";
    const s = assi.einst.sprache;
    box.append(aText("Hör dir die Stimmen an und nimm die, die dir gefällt. Die Microsoft-Stimmen klingen am natürlichsten, brauchen aber Internet – ohne Internet spreche ich dann automatisch lokal weiter."));
    const g = el("div", "a-stimmen");
    A_STIMMEN.forEach((v) => {
      const k = aKarte("stimme" + (s.stimme === v.name ? " an" : ""));
      const t = el("div"); t.append(el("b", "", v.name), el("span", "a-s", v.info));
      const knoepfe = el("div", "e-inline");
      knoepfe.append(eKnopf("Anhören", "e-klein", () => send({ type: "stimme_probe", engine: v.engine, id: v.id })),
        eKnopf(s.stimme === v.name ? "Gewählt ✓" : "Nehmen", "e-klein" + (s.stimme === v.name ? "" : " pri"), () => {
          send({ type: "stimme_setzen", engine: v.engine, id: v.id }); s.stimme = v.name; s.stimme_engine = v.engine; assiRender();
        }));
      k.append(t, knoepfe); g.appendChild(k);
    });
    const f = el("div", "a-feld zeile"); f.append(el("span", "a-lab", "Antworten laut vorlesen"), eSchalter("vorlesen", s.vorlesen, "Antworten laut vorlesen"));
    box.append(g, f);
  }
  function aOrt(box, h) {
    h.textContent = "Wo wohnst du ungefähr?";
    const ort = assi.einst.allgemein.ort || {};
    box.append(aText("Für Wetter und Uhrzeit-Fragen. Es reicht der Ort oder die Postleitzahl."));
    const f = el("div", "a-feld e-ort");
    const l = el("label", "", ort.city ? `Aktuell: ${ort.city}` : "Ort oder PLZ"); l.htmlFor = "aOrt";
    const i = el("input", "e-in a-in"); i.id = "aOrt"; i.placeholder = "z.B. Aurich oder 26603"; i.autocomplete = "off";
    const ul = el("ul", "e-ortliste a-ortliste"); ul.id = "aOrtListe"; ul.setAttribute("role", "listbox"); ul.setAttribute("aria-label", "Gefundene Orte");
    let t = null;
    i.addEventListener("input", () => { ortZiel = { eingabe: "aOrt", liste: "aOrtListe" }; clearTimeout(t); t = setTimeout(() => send({ type: "ort_suchen", q: i.value }), 350); });
    f.append(l, i, ul); box.append(f);
  }
  function aHaus(box, h) {
    h.textContent = "Smart Home";
    box.append(aText(`Ich suche in deinem Heimnetz nach Shelly-, Tasmota- und Tapo-Geräten. ${assi.geraete_anzahl ? `Eingerichtet sind schon ${assi.geraete_anzahl} Geräte.` : ""}`));
    const tapo = el("details", "a-tapo");
    tapo.append(el("summary", "", "Tapo-Geräte? Dann hier die Anmeldung der Tapo-App eingeben"));
    const tm = el("input", "e-in"); tm.id = "aTapoMail"; tm.type = "email"; tm.placeholder = "E-Mail der Tapo-App"; tm.autocomplete = "off";
    const tp = el("input", "e-in"); tp.id = "aTapoPw"; tp.type = "password"; tp.placeholder = "Passwort"; tp.autocomplete = "off";
    tapo.append(el("div", "e-inline", ""), aText("Bleibt nur auf deinem PC (geraete.json)."));
    tapo.children[1].append(tm, tp);
    const such = eKnopf(assiSucht ? "Suche läuft …" : assiGeraete ? "Nochmal suchen" : "Geräte suchen", "pri", () => {
      assiSucht = true; assiGeraete = null; assiRender();
      send({ type: "assistent_geraete_suchen", tapo_email: ($("aTapoMail") || {}).value || "", tapo_passwort: ($("aTapoPw") || {}).value || "" });
    });
    such.disabled = assiSucht; such.id = "aSuch";
    box.append(tapo, such);
    if (assiSucht) box.append(aStatus(null, "Suche läuft …", assiGeraete && assiGeraete.text ? assiGeraete.text : "Das dauert etwa 20 Sekunden."));
    if (assiGeraete && assiGeraete.geraete) {
      const g = assiGeraete.geraete;
      if (!g.length) box.append(aStatus(false, "Keine Geräte gefunden", "Sind sie eingeschaltet und im selben WLAN wie dein PC?"));
      else {
        const liste = el("div", "a-geraete");
        g.forEach((d, i) => {
          const z = el("div", "a-gerat");
          const cb = el("input"); cb.type = "checkbox"; cb.checked = true; cb.id = `aG${i}`; cb.setAttribute("aria-label", `${d.name} übernehmen`);
          const n = el("input", "e-in"); n.value = d.name; n.setAttribute("aria-label", "Name"); n.dataset.f = "name";
          const r = el("input", "e-in"); r.value = d.raum || ""; r.placeholder = "Raum"; r.setAttribute("aria-label", "Raum"); r.dataset.f = "raum";
          const art = el("select", "e-sel"); art.setAttribute("aria-label", "Art"); art.dataset.f = "art";
          [["licht", "Licht"], ["steckdose", "Steckdose"], ["schalter", "Schalter"], ["messgeraet", "Strommesser"]].forEach(([v, t]) => { const o = el("option", "", t); o.value = v; if (v === d.art) o.selected = true; art.appendChild(o); });
          const info = el("span", "a-s", `${d.modell || d.typ} · ${d.host}${d.bekannt ? " · schon eingerichtet" : ""}`);
          z.dataset.i = i; z.append(cb, el("div", "a-gfeld", ""), info);
          z.children[1].append(n, r, art);
          liste.appendChild(z);
        });
        const speichern = eKnopf("Geräte übernehmen", "pri", () => {
          const auswahl = [...liste.children].filter((z) => z.querySelector("input[type=checkbox]").checked).map((z) => {
            const d = g[+z.dataset.i]; const o = { ...d };
            z.querySelectorAll("[data-f]").forEach((x) => { o[x.dataset.f] = x.value; }); return o;
          });
          send({ type: "assistent_geraete_speichern", geraete: auswahl, tapo_email: ($("aTapoMail") || {}).value || "", tapo_passwort: ($("aTapoPw") || {}).value || "" });
          speichern.disabled = true; speichern.textContent = "Gespeichert ✓";
        });
        box.append(el("p", "a-text klein", `${g.length} gefunden – gib ihnen Namen und Räume, dann verstehe ich „Licht im Wohnzimmer an“.`), liste, speichern);
      }
    }
    box.append(el("p", "a-text klein", "Daikin-Klimageräte und die Anker Solarbank verbindest du später unter Smart Home – dort führe ich dich Schritt für Schritt durch."));
  }
  function aFivem(box, h) {
    h.textContent = "FiveM-Skripte (optional)";
    box.append(aText("Wenn du einen FiveM-Server hast: Zeig mir den Ordner mit deinen Resources. Dann schreibe ich neue Skripte im Stil deiner vorhandenen."));
    box.append(aStatus(assi.code_ordner ? true : null, assi.code_ordner ? "Ordner gesetzt" : "Noch kein Ordner", assi.code_ordner || "Kein Problem, wenn du keinen Server hast – einfach überspringen."));
    if (assi.fenster) box.append(eKnopf("Ordner auswählen …", "pri", () => send({ type: "assistent_ordner" })));
    else {
      const f = el("form", "e-inline"); const i = el("input", "e-in"); i.placeholder = "C:\\FiveM\\resources"; i.setAttribute("aria-label", "Pfad zum Resources-Ordner");
      const b = el("button", "tool pri", "Übernehmen"); b.type = "submit"; f.append(i, b);
      f.addEventListener("submit", (e) => { e.preventDefault(); send({ type: "assistent_ordner_text", pfad: i.value }); });
      box.append(f);
    }
  }
  function aFertig(box, h) {
    const z = assi.einst, name = z.allgemein.anrede;
    h.textContent = `Alles bereit${name && name !== "Sir" ? `, ${name}` : ""}!`;
    const liste = el("div", "a-liste");
    const chatOk = (z.ki.installiert || []).some((m) => m.name === z.ki.chat);
    liste.append(
      aStatus(z.ki.ollama.ok && chatOk, chatOk ? `KI-Modell ${z.ki.chat}` : "Noch kein KI-Modell", chatOk ? "" : "Installiere eins unter Einstellungen › KI-Modelle."),
      aStatus(z.sprache.mikrofon_ok, z.sprache.mikrofon_ok ? `Mikrofon: ${z.sprache.mikrofon_aktiv || "Standard"}` : "Kein Mikrofon – du kannst tippen"),
      aStatus(true, `Stimme: ${z.sprache.stimme || "Standard"}`),
      aStatus(!!(z.allgemein.ort && z.allgemein.ort.city), `Wetter: ${(z.allgemein.ort && z.allgemein.ort.city) || "kein Ort"}`),
      aStatus(assi.geraete_anzahl > 0 ? true : null, `${assi.geraete_anzahl} Smart-Home-Geräte`),
      (() => { const c = z.ki.claude || {}; const m = c.modus || "aus"; const an = m !== "aus";
        return aStatus(an ? true : null, an ? `Cloud-Hilfe: ${(c.modi || {})[m] || m}` : "Cloud-Hilfe aus – alles bleibt lokal"); })());
    box.append(liste, el("h3", "a-h3", "Probier mal:"));
    const tipps = el("ul", "a-tipps");
    [`„${z.sprache.wake_modelle[z.sprache.wake_modell] || "Hey Nova"}, wie wird das Wetter morgen?“`, "„Mach das Licht im Wohnzimmer an.“", "„Vergleiche die RTX 5060 Ti mit der RTX 3080.“", "„Mal mir ein Bild von einem Leuchtturm.“"]
      .forEach((t) => tipps.appendChild(el("li", "", t)));
    box.append(tipps, aText("Alles lässt sich später über das Zahnrad unten links ändern."));
  }
  function assiNachricht(m) {
    switch (m.type) {
      case "assistent":
        assi = m;
        if (!$("assi").hidden) assiRender();
        break;
      case "assistent_ollama":
        assiOllama = m;
        if (m.phase === "fertig" || m.phase === "fehler") send({ type: "assistent" });
        if (!$("assi").hidden && A_SCHRITTE[assiSchritt].id === "ki") assiRender();
        break;
      case "assistent_suche":
        assiGeraete = { text: m.text };
        if (!$("assi").hidden && A_SCHRITTE[assiSchritt].id === "haus") assiRender();
        break;
      case "assistent_geraete":
        assiSucht = false; assiGeraete = m;
        if (!$("assi").hidden && A_SCHRITTE[assiSchritt].id === "haus") assiRender();
        break;
    }
  }

  // ================================================================ Einstellungen (Zahnrad unten links)
  let einst = null, einstSek = "allgemein", einstFokus = null;
  const pullStand = {};   // name -> {prozent, status, fehler, fertig}
  const SEK_TITEL = { allgemein: "Allgemein", ki: "KI-Modelle", gpu: "Grafikkarte", sprache: "Sprache & Stimme", lernen: "Lernen & Hinweise", system: "System" };
  const ePfad = (pfad, wert) => send({ type: "einst_setzen", pfad, wert });
  function einstAuf(sek) {
    einstFokus = document.activeElement;
    $("einst").hidden = false;
    einstZeigen(sek || einstSek);
    send({ type: "einstellungen" });
    setTimeout(() => { const b = $("einst").querySelector(`.enav [data-sek="${einstSek}"]`); if (b) b.focus(); }, 0);
  }
  function einstZu() {
    $("einst").hidden = true;
    if (einstFokus && einstFokus.focus) einstFokus.focus();
  }
  function einstZeigen(sek) {
    const wechsel = sek !== einstSek;
    einstSek = sek;
    $("einst").querySelectorAll(".enav [data-sek]").forEach((b) => {
      if (b.dataset.sek === sek) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
    });
    $("eSekTitel").textContent = SEK_TITEL[sek];
    einstRender();
    if (wechsel) $("eBody").scrollTop = 0;
  }
  $("einstBtn").addEventListener("click", () => einstAuf());
  $("einstZu").addEventListener("click", einstZu);
  $("einst").addEventListener("mousedown", (e) => { if (e.target === $("einst")) einstZu(); });
  $("einst").querySelectorAll(".enav [data-sek]").forEach((b) => b.addEventListener("click", () => einstZeigen(b.dataset.sek)));
  $("einst").addEventListener("keydown", (e) => {   // Fokus im Dialog halten
    if (e.key !== "Tab") return;
    const f = [...$("einst").querySelectorAll("button:not([disabled]), select:not([disabled]), input:not([disabled]), [tabindex='0']")].filter((x) => x.offsetParent !== null);
    if (!f.length) return;
    if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
    else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
  });

  // ---- Bausteine
  const eGruppe = (titel, text) => { const g = el("div", "e-gruppe"); if (titel) g.appendChild(el("h4", "", titel)); if (text) g.appendChild(el("p", "e-erkl", text)); return g; };
  let eId = 0;
  function eZeile(titel, text, steuer, id) {
    const z = el("div", "e-zeile");
    const l = el("div", "e-l");
    const t = el(id ? "label" : "span", "e-t", titel); if (id) t.htmlFor = id;
    l.appendChild(t); if (text) l.appendChild(el("span", "e-s", text));
    z.append(l); if (steuer) z.append(steuer);
    return z;
  }
  function eSchalter(pfad, an, label) {
    const b = el("button", "e-sw"); b.type = "button"; b.setAttribute("role", "switch"); b.setAttribute("aria-checked", String(!!an));
    if (label) b.setAttribute("aria-label", label);
    b.addEventListener("click", () => { const neu = b.getAttribute("aria-checked") !== "true"; b.setAttribute("aria-checked", String(neu)); ePfad(pfad, neu); });
    return b;
  }
  function eAuswahl(pfad, optionen, wert, id) {
    const s = el("select", "e-sel"); if (id) s.id = id;
    optionen.forEach(([v, t]) => { const o = el("option", "", t); o.value = v == null ? "" : String(v); if (String(v ?? "") === String(wert ?? "")) o.selected = true; s.appendChild(o); });
    s.addEventListener("change", () => {
      const roh = s.value, v = roh === "" ? null : (/^-?\d+$/.test(roh) && /input_device|output_device/.test(pfad) ? +roh : roh);
      ePfad(pfad, v);
    });
    return s;
  }
  function eRegler(pfad, min, max, step, wert, format, id) {
    const box = el("div", "e-reg");
    const r = el("input"); r.type = "range"; r.min = min; r.max = max; r.step = step; r.value = wert; if (id) r.id = id;
    const o = el("output", "", format(+wert));
    r.addEventListener("input", () => { o.textContent = format(+r.value); });
    r.addEventListener("change", () => ePfad(pfad, +r.value));
    box.append(r, o); return box;
  }
  function eSeg(pfad, optionen, wert, label, onWahl) {
    const s = el("div", "seg e-seg"); s.setAttribute("role", "radiogroup"); s.setAttribute("aria-label", label);
    optionen.forEach(([v, t]) => {
      const b = el("button", "", t); b.type = "button"; b.setAttribute("role", "radio"); b.setAttribute("aria-checked", String(v === wert));
      b.addEventListener("click", () => {
        s.querySelectorAll("button").forEach((x) => x.setAttribute("aria-checked", String(x === b)));
        if (onWahl) onWahl(v); if (pfad) ePfad(pfad, v);
      });
      s.appendChild(b);
    });
    return s;
  }
  const eKnopf = (text, klasse, fn) => { const b = el("button", "tool " + (klasse || ""), text); b.type = "button"; b.addEventListener("click", fn); return b; };
  const eBadge = (text, art) => el("span", "e-badge " + (art || ""), text);
  const gb = (x) => x == null ? "–" : `${String(x).replace(".", ",")} GB`;

  function einstRender() {
    const body = $("eBody");
    if (!einst) { body.innerHTML = ""; body.appendChild(el("p", "e-lade", "Lade Einstellungen …")); return; }
    const oben = body.scrollTop;
    body.innerHTML = "";
    ({ allgemein: eAllgemein, ki: eKI, gpu: eGPU, sprache: eSprache, lernen: eLernen, system: eSystem })[einstSek](body);
    body.scrollTop = oben;
  }

  // ---- Allgemein
  function eAllgemein(body) {
    const a = einst.allgemein;
    const g1 = eGruppe("Persönlich");
    const name = el("input", "e-in"); name.id = "eName"; name.value = a.anrede || ""; name.maxLength = 40; name.autocomplete = "off";
    const nameSpeichern = () => { const v = name.value.trim(); if (v && v !== a.anrede) { a.anrede = v; ePfad("anrede", v); } };
    name.addEventListener("change", nameSpeichern);
    name.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); name.blur(); } });
    const aname = el("input", "e-in"); aname.id = "eAName"; aname.value = a.name || "Nova"; aname.maxLength = 30; aname.autocomplete = "off";
    aname.addEventListener("change", () => { const v = aname.value.trim(); if (v && v !== a.name) { a.name = v; ePfad("name", v); } });
    aname.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); aname.blur(); } });
    g1.append(eZeile("Name des Assistenten", "So heißt dein Assistent im Fenster und wenn er sich vorstellt. Das Wake Word bleibt unter „Sprache“.", aname, "eAName"),
      eZeile("Dein Name", "So spricht Nova dich an.", name, "eName"),
      eZeile("Anrede", "Wie Nova mit dir redet.", eSeg("du", [[true, "Du"], [false, "Sie"]], !!a.du, "Anrede")),
      eZeile("Begrüßung beim Start", "„Guten Abend, … Alle Systeme sind online.“", eSchalter("begruessung", a.begruessung !== false, "Begrüßung beim Start")));
    const g2 = eGruppe("Wetter");
    const ortBox = el("div", "e-ort");
    const ortIn = el("input", "e-in"); ortIn.id = "eOrt"; ortIn.placeholder = "Ort oder PLZ suchen …"; ortIn.autocomplete = "off";
    const liste = el("ul", "e-ortliste"); liste.id = "eOrtListe"; liste.setAttribute("role", "listbox"); liste.setAttribute("aria-label", "Gefundene Orte");
    let t = null;
    ortIn.addEventListener("input", () => { ortZiel = { eingabe: "eOrt", liste: "eOrtListe" }; clearTimeout(t); t = setTimeout(() => send({ type: "ort_suchen", q: ortIn.value }), 350); });
    ortBox.append(ortIn, liste);
    g2.append(eZeile("Ort fürs Wetter", `Aktuell: ${a.ort && a.ort.city ? a.ort.city : "nicht gesetzt"}`, ortBox, "eOrt"));
    const g3 = eGruppe("Darstellung");
    g3.append(eZeile("Design", "„System“ folgt der Windows-Einstellung.",
      eSeg("ui.theme", [["system", "System"], ["hell", "Hell"], ["dunkel", "Dunkel"]], a.theme || "system", "Design", themeSetzen)));
    body.append(g1, g2, g3);
  }
  function themeSetzen(t) {
    if (t === "hell" || t === "dunkel") document.documentElement.dataset.theme = t; else delete document.documentElement.dataset.theme;
    try { localStorage.setItem("jarvis.theme", t); } catch (e) { /* egal */ }
    if (typeof renderFlow === "function") renderFlow();
  }
  function orteZeigen(liste) {
    const ul = $(ortZiel.liste), ein = $(ortZiel.eingabe); if (!ul || !ein) return;
    ul.innerHTML = "";
    if (!liste.length) { if (ein.value.trim().length > 1) ul.appendChild(el("li", "e-leer", "Nichts gefunden")); return; }
    liste.forEach((o) => {
      const li = el("li"); const b = el("button", "", ""); b.type = "button"; b.setAttribute("role", "option");
      b.append(el("b", "", o.name), el("span", "", o.zusatz || ""));
      b.addEventListener("click", () => { ePfad("ort", o); ein.value = ""; ul.innerHTML = ""; if (assi) { assi.einst.allgemein.ort = { city: o.name, lat: o.lat, lon: o.lon }; if (!$("assi").hidden) assiRender(); } });
      li.appendChild(b); ul.appendChild(li);
    });
  }

  // ---- KI-Modelle
  const FAEHIG = { tools: "Werkzeuge", vision: "Bilder", thinking: "Denkmodus" };
  function eKI(body) {
    const k = einst.ki, inst = k.installiert || [];
    const vram = (einst.gpu.nvidia && einst.gpu.nvidia.vram_gb) || Math.max(0, ...(einst.gpu.karten || []).map((x) => x.vram_gb || 0)) || 0;
    // Status
    const st = el("div", "e-status " + (k.ollama.ok ? "ok" : "fehler"));
    st.append(el("span", "e-punkt"), el("b", "", k.ollama.ok ? `Ollama läuft (Version ${k.ollama.version})` : "Ollama nicht erreichbar"));
    if (k.fehler) st.appendChild(el("span", "e-s", k.fehler));
    body.appendChild(st);
    if (!k.ollama.ok) return;
    // Auswahl
    const g1 = eGruppe("Modelle für Nova", "Welches installierte Modell wofür benutzt wird. Gilt sofort.");
    const opts = (aktuell) => {
      const o = inst.map((m) => [m.name, `${m.name} · ${gb(m.gb)}`]);
      if (aktuell && !inst.some((m) => m.name === aktuell)) o.unshift([aktuell, `${aktuell} (nicht installiert)`]);
      return o;
    };
    const warnung = (name, faehig, text) => {
      const m = inst.find((x) => x.name === name);
      return m && Array.isArray(m.faehig) && !m.faehig.includes(faehig) ? text : "";
    };
    const z1 = eZeile("Gespräch", warnung(k.chat, "tools", "⚠ Dieses Modell kann keine Werkzeuge benutzen – Licht, Recherche & Co. gehen damit nicht.") || "Antwortet dir, steuert Smart Home, recherchiert.", eAuswahl("llm.model", opts(k.chat), k.chat, "eChat"), "eChat");
    const z2 = eZeile("Code", "Schreibt FiveM-Skripte und UIs.", eAuswahl("coding.model", opts(k.code), k.code, "eCode"), "eCode");
    const z3 = eZeile("Bildprüfung", warnung(k.bild, "vision", "⚠ Dieses Modell kann keine Bilder ansehen.") || "Prüft UI-Entwürfe per Screenshot.", eAuswahl("design.vision_model", opts(k.bild), k.bild, "eBild"), "eBild");
    [z1, z3].forEach((z) => { if (z.querySelector(".e-s").textContent.startsWith("⚠")) z.classList.add("warn"); });
    const optsLeer = (aktuell) => [[null, "wie Gespräch"], ...opts(aktuell || null)];
    const zDenk = eZeile("Denkmodus", warnung(k.denk, "tools", "⚠ Dieses Modell kann keine Werkzeuge benutzen.") || "Für kniffelige Fragen: Rätsel, Logik, Beweise, lange Aufgaben. Gut dafür: gpt-oss:20b. Leer = das Gesprächsmodell.", eAuswahl("llm.think_model", optsLeer(k.denk), k.denk || "", "eDenk"), "eDenk");
    const zWerk = eZeile("Werkzeugmodus", warnung(k.werkzeug, "tools", "⚠ Dieses Modell kann keine Werkzeuge benutzen – Licht, Recherche & Co. gehen damit nicht.") || "Ruft Werkzeuge auf: Geräte schalten, Wetter, Recherche, Dateien. Gut dafür: gpt-oss:20b. Leer = das Gesprächsmodell.", eAuswahl("llm.tool_model", optsLeer(k.werkzeug), k.werkzeug || "", "eWerk"), "eWerk");
    [zDenk, zWerk].forEach((z) => { if (z.querySelector(".e-s").textContent.startsWith("⚠")) z.classList.add("warn"); });
    g1.append(z1, zDenk, zWerk, z2, z3, eZeile("UI-Entwürfe prüfen", "Nach jedem Entwurf schaut das Bildmodell auf einen Screenshot.", eSchalter("design.pruefen", k.pruefen !== false, "UI-Entwürfe prüfen")));
    // Installiert
    const g2 = eGruppe("Installierte Modelle", inst.length ? "" : "Noch keine Modelle installiert.");
    const benutzt = { [k.chat]: "Gespräch", [k.code]: "Code", [k.bild]: "Bildprüfung" };
    inst.forEach((m) => {
      const z = el("div", "e-modell");
      const l = el("div", "e-l");
      const kopf = el("div", "e-mk"); kopf.append(el("b", "", m.name));
      if (benutzt[m.name]) kopf.append(eBadge(benutzt[m.name], "an"));
      (m.faehig || []).filter((f) => FAEHIG[f]).forEach((f) => kopf.append(eBadge(FAEHIG[f])));
      l.append(kopf);
      const info = [m.parameter, m.quant, gb(m.gb)].filter(Boolean).join(" · ");
      l.append(el("span", "e-s", m.geladen ? `${info} · geladen, ${m.gpu_prozent ?? "?"} % auf der Grafikkarte` : info));
      const r = el("div", "e-mr");
      const del = eKnopf("Löschen", "e-klein", () => {
        if (del.dataset.sicher !== "1") { del.dataset.sicher = "1"; del.textContent = "Wirklich löschen?"; del.classList.add("gefahr"); setTimeout(() => { if (del.isConnected) { del.dataset.sicher = ""; del.textContent = "Löschen"; del.classList.remove("gefahr"); } }, 4000); return; }
        del.disabled = true; del.textContent = "Lösche …"; send({ type: "modell_loeschen", name: m.name });
      });
      if (benutzt[m.name]) { del.disabled = true; del.title = "Wird gerade benutzt"; }
      del.setAttribute("aria-label", `${m.name} löschen`);
      r.append(del); z.append(l, r); g2.appendChild(z);
    });
    // Empfohlen
    const fehlt = (k.katalog || []).filter((c) => !inst.some((m) => m.name === c.name || m.name === c.name + ":latest"));
    const g3 = eGruppe("Empfohlen für deine Grafikkarte", vram ? `Deine Karte hat ${String(vram).replace(".", ",")} GB Grafikspeicher. Größen sind ungefähre Download-Größen.` : "");
    fehlt.forEach((c) => g3.appendChild(modellKarte(c.name, `${k.rollen[c.rolle]} · ca. ${gb(c.gb)}`, c.text, vram ? (c.gb * 1.15 + 1 <= vram ? ["passt in den Grafikspeicher", "ok"] : ["größer als dein Grafikspeicher – läuft teils auf dem Prozessor", "warn"]) : null)));
    if (!fehlt.length) g3.appendChild(el("p", "e-erkl", "Alle empfohlenen Modelle sind installiert."));
    // Anderes
    const g4 = eGruppe("Anderes Modell installieren", "Den Namen findest du auf ollama.com/library, z.B. „qwen3:4b“ oder „gemma4:12b“.");
    const box = el("form", "e-inline"); const inp = el("input", "e-in"); inp.id = "eAnders"; inp.placeholder = "modell:größe"; inp.autocomplete = "off"; inp.spellcheck = false;
    inp.setAttribute("aria-label", "Name des Modells");
    const los = el("button", "tool pri", "Installieren"); los.type = "submit";
    box.append(inp, los);
    box.addEventListener("submit", (e) => { e.preventDefault(); const n = inp.value.trim(); if (n) { modellLaden(n); inp.value = ""; } });
    g4.appendChild(box);
    const eigene = Object.values(pullStand).filter((p) => !(k.katalog || []).some((c) => c.name === p.name) && !inst.some((m) => m.name === p.name));
    eigene.forEach((p) => g4.appendChild(modellKarte(p.name, "", "", null)));
    // Antworten
    const g5 = eGruppe("Antworten");
    g5.append(
      eZeile("Kreativität", "Links sachlich und genau, rechts freier und abwechslungsreicher.", eRegler("llm.temperature", 0, 1.2, 0.05, k.temperatur, (v) => v.toFixed(2).replace(".", ","), "eTemp"), "eTemp"),
      eZeile("Gesprächsgedächtnis", "Wie viele Nachrichten Nova im Chat im Blick behält.", eRegler("llm.max_history", 4, 40, 2, k.verlauf, (v) => `${v} Nachr.`, "eHist"), "eHist"),
      eZeile("Code-Kontext", "Wie viel Text das Code-Modell auf einmal liest. Mehr = mehr Grafikspeicher.", eAuswahl("coding.num_ctx", [[8192, "8.000 Token"], [12288, "12.000 Token"], [16384, "16.000 Token"], [24576, "24.000 Token"], [32768, "32.000 Token"]], k.kontext, "eCtx"), "eCtx"));
    // ---- Cloud-Helfer: drei KIs, klar getrennt. Farbe = dieselbe wie im Chat („Antwort von …“) und im Token-Zähler
    const cl = k.claude || {}, ge = k.gemini || {}, gq = k.groq || {};
    const modus = cl.modus || "aus";
    const kiGruppe = (id, titel, text) => {
      const g = eGruppe(titel, text); g.classList.add("ki-gruppe"); g.id = "eKi-" + id;
      const h = g.querySelector("h4"); const d = el("i", "ki-punkt"); d.style.background = KI_FARBE[KI_NAME[id]]; h.prepend(d);
      return g;
    };
    const schluesselBox = (id, zugang, platzhalter, pfad) => {
      const inp = el("input", "e-in e-breit"); inp.id = id; inp.type = "password"; inp.autocomplete = "off"; inp.spellcheck = false;
      inp.placeholder = zugang === "schluessel" ? "•••••••• (gespeichert)" : platzhalter;
      const speichern = () => { const v = inp.value.trim(); if (!v) return; ePfad(pfad, v); inp.value = ""; setTimeout(() => send({ type: "einstellungen" }), 300); };
      inp.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); speichern(); } });
      const box = el("div", "e-inline"); box.append(inp, eKnopf("Speichern", "e-klein", speichern));
      if (zugang === "schluessel") box.append(eKnopf("Entfernen", "e-klein", () => { ePfad(pfad, ""); setTimeout(() => send({ type: "einstellungen" }), 300); }));
      return box;
    };
    const verbrauchText = (v, leer) => v && v.anfragen ? `Seit dem Start: ${v.anfragen} Anfragen, ${Math.round((v.eingabe || 0) / 1000)}k Eingabe- und ${Math.round((v.ausgabe || 0) / 1000)}k Ausgabe-Token.` : leer;
    const LIMITS = [[0, "kein Limit"], [100000, "100.000"], [250000, "250.000"], [500000, "500.000"], [1000000, "1 Mio."], [2000000, "2 Mio."], [5000000, "5 Mio."], [10000000, "10 Mio."]];
    const hatKey = { gemini: ge.zugang && ge.zugang !== "keiner", groq: gq.zugang && gq.zugang !== "keiner", claude: !!cl.verfuegbar };
    // Welche Rolle hat jede KI gerade – je nach „Wann hilft die Cloud-KI?“
    const rolle = (id) => {
      if (!hatKey[id]) return ["noch nicht eingerichtet", "warn"];
      if (modus === "aus") return ["pausiert – „Nur Nova“", ""];
      if (modus === "fragen") return [`Knopf „Mit ${KI_NAME[id]}“ im Chat`, "an"];
      if (modus === "auto") {
        const reihe = ["gemini", "groq"].filter((x) => hatKey[x]).concat(["claude"]);
        const i = reihe.indexOf(id);
        return [id === "claude" ? `${i + 1}. Helfer – Reserve, wenn die anderen es nicht schaffen` : `${i + 1}. Helfer – wird ohne Nachfrage gefragt`, "an"];
      }
      const allein = { gemini: "gemini", groq: "groq", immer: "claude" }[modus];
      return allein === id ? ["bekommt alle Cloud-Anfragen", "an"] : ["pausiert", ""];
    };
    const gUe = eGruppe("Cloud-Helfer – wer macht was?", "Nova arbeitet immer zuerst lokal auf diesem PC. Kommt sie nicht weiter, hilft eine dieser drei Cloud-KIs. " +
      "Gesendet wird nur die Aufgabe – nie Smart Home, Chatverlauf, Dateien oder Zugangsdaten. Jede KI hat ihre Farbe: dieselbe siehst du im Chat („Antwort von …“, „Erstellt mit …“) und im Token-Zähler.");
    if (cl.verfuegbar) gUe.appendChild(eZeile("Wann hilft die Cloud-KI?", "Gilt für alle drei und für alles: UI-Entwürfe, FiveM-Code und Fragen. Auch im +-Menü am Eingabefeld umschaltbar.",
      eAuswahl("design.claude_modus", Object.entries(cl.modi || {}), modus, "eClaudeModus"), "eClaudeModus"));
    const KARTEN = [
      { id: "gemini", von: "Google", preis: ["gratis", "ok"], modell: (ge.modelle || {})[ge.modell],
        wofuer: "Der Allrounder: beantwortet Fragen mit Google-Suche, schreibt UI-Entwürfe und kann Bilder ansehen (Vorlagen, Screenshot-Check).",
        kann: ["Websuche", "Bilder", "UI-Entwürfe"] },
      { id: "groq", von: "Groq", preis: ["gratis", "ok"], modell: (gq.modelle || {})[gq.modell],
        wofuer: "Der Schnelle: offene Modelle (GPT-OSS, Llama) antworten in Sekunden. Gut für schnelle Fragen, Texte und Code-Korrekturen. Kleines Limit pro Minute – große UI-Entwürfe können daran scheitern.",
        kann: ["sehr schnell", "Websuche (GPT-OSS)", "Bilder (Vorschau)"] },
      { id: "claude", von: "Anthropic", preis: ["kostet Guthaben", "warn"], modell: (cl.modelle || {})[cl.modell],
        wofuer: "Der Stärkste: schwierige UIs, FiveM-Code und knifflige Fragen. Bei „Auto“ kommt Claude erst, wenn Gemini und Groq es nicht schaffen.",
        kann: ["beste Qualität", "Websuche", "Bilder"] },
    ];
    const karten = el("div", "ki-karten");
    KARTEN.forEach((c) => {
      const kt = el("div", "ki-karte ki-" + c.id); kt.style.setProperty("--ki", KI_FARBE[KI_NAME[c.id]]);
      const kopf = el("div", "ki-kk"); const pt = el("i", "ki-punkt"); pt.style.background = KI_FARBE[KI_NAME[c.id]];
      const nm = el("div", "ki-kn"), unter = el("span", "");
      unter.append(document.createTextNode(c.von + " · "), el("em", "ki-preis " + c.preis[1], c.preis[0]));
      nm.append(el("b", "", KI_NAME[c.id]), unter);
      kopf.append(pt, nm);
      const [rt, ra] = rolle(c.id);
      const r = el("div", "ki-rolle"); r.append(el("span", "", "Jetzt: "), eBadge(rt, ra));
      const kann = el("div", "ki-kann"); c.kann.forEach((x) => kann.appendChild(el("span", "", x)));
      const fuss = el("div", "ki-kf");
      fuss.append(el("span", "e-s", c.modell ? "Modell: " + c.modell.split(" (")[0] : ""),
        eKnopf(hatKey[c.id] ? "Einstellungen" : "Einrichten", "e-klein", () => { const z = $("eKi-" + c.id); if (z) z.scrollIntoView({ behavior: "smooth", block: "start" }); }));
      kt.append(kopf, el("p", "ki-wofuer", c.wofuer), kann, r, fuss);
      karten.appendChild(kt);
    });
    gUe.appendChild(karten);

    // Gemini (Google, Gratis-Kontingent)
    const gG = kiGruppe("gemini", "Gemini · Google · gratis", "Im Gratis-Tarif darf Google die gesendeten Fragen zur Verbesserung seiner Produkte nutzen.");
    gG.append(
      eZeile("Gemini-Modell", "Flash reicht meistens und hat im Gratis-Tarif die großzügigsten Limits.", eAuswahl("design.gemini_model", Object.entries(ge.modelle || {}), ge.modell, "eGeminiModell"), "eGeminiModell"),
      eZeile("Zugang", ({ schluessel: "Schlüssel ist gespeichert (nur auf diesem PC).", umgebung: "Nutzt GEMINI_API_KEY aus der Umgebung.", keiner: "Noch kein Schlüssel." }[ge.zugang] || "") +
        " Den kostenlosen Schlüssel gibt es auf aistudio.google.com → Get API key.", schluesselBox("eGeminiKey", ge.zugang, "Gemini-API-Schlüssel", "gemini_schluessel"), "eGeminiKey"),
      eZeile("Tageslimit (Token)", "Optional: Dann zeigt der Token-Zähler im Chat, wie viel heute noch übrig ist.", eAuswahl("design.limit_gemini", LIMITS, k.limit_gemini || 0, "eGeminiLimit"), "eGeminiLimit"),
      eZeile("Verbindung", verbrauchText(ge.verbrauch, "Prüft, ob der Schlüssel funktioniert."),
        eKnopf("Testen", "e-klein", () => { send({ type: "gemini_test" }); hinweis("Prüfe die Verbindung zu Gemini …"); })));

    // Groq (schnelle offene Modelle, Gratis-Kontingent)
    const gQ = kiGruppe("groq", "Groq · schnell · gratis", "Groq rechnet offene Modelle auf eigenen Chips – Antworten kommen in Sekunden. Im Gratis-Tarif gibt es ein Limit pro Minute und pro Tag.");
    gQ.append(
      eZeile("Groq-Modell", "GPT-OSS 120B ist am stärksten und kann im Web suchen. Bilder (Vorlage, Screenshot-Check) sieht Groq automatisch mit Qwen an.", eAuswahl("design.groq_model", Object.entries(gq.modelle || {}), gq.modell, "eGroqModell"), "eGroqModell"),
      eZeile("Zugang", ({ schluessel: "Schlüssel ist gespeichert (nur auf diesem PC).", umgebung: "Nutzt GROQ_API_KEY aus der Umgebung.", keiner: "Noch kein Schlüssel." }[gq.zugang] || "") +
        " Den kostenlosen Schlüssel gibt es auf console.groq.com → API Keys (beginnt mit gsk_).", schluesselBox("eGroqKey", gq.zugang, "gsk_…", "groq_schluessel"), "eGroqKey"),
      eZeile("Tageslimit (Token)", "Optional: Dann zeigt der Token-Zähler im Chat, wie viel heute noch übrig ist.", eAuswahl("design.limit_groq", LIMITS, k.limit_groq || 0, "eGroqLimit"), "eGroqLimit"),
      eZeile("Verbindung", verbrauchText(gq.verbrauch, "Prüft kostenlos, ob der Schlüssel funktioniert."),
        eKnopf("Testen", "e-klein", () => { send({ type: "groq_test" }); hinweis("Prüfe die Verbindung zu Groq …"); })));

    // Claude (Anthropic, kostet Guthaben)
    const gC = kiGruppe("claude", "Claude · Anthropic · kostet Guthaben", "Bei „Nova zuerst, dann fragen“ siehst du im Chat vorher, was gesendet wird. Jede Anfrage kostet etwas Guthaben bei Anthropic.");
    if (!cl.verfuegbar) gC.appendChild(el("p", "e-erkl", "Das Paket „anthropic“ fehlt – im Nova-Ordner „.venv\\Scripts\\pip install anthropic“ ausführen und Nova neu starten."));
    else {
      const zugangText = { schluessel: "API-Schlüssel ist gespeichert (nur auf diesem PC).", umgebung: "Nutzt ANTHROPIC_API_KEY aus der Umgebung.",
        anmeldung: "Noch kein Schlüssel eingetragen – Nova versucht die Anmeldung von „ant auth login“." }[cl.zugang] || "";
      gC.append(
        eZeile("Claude-Modell", "Opus ist am stärksten, Sonnet ist günstiger.", eAuswahl("design.claude_model", Object.entries(cl.modelle || {}), cl.modell, "eClaudeModell"), "eClaudeModell"),
        eZeile("Aufwand", "Wie gründlich Claude nachdenkt. Mehr Aufwand = bessere Ergebnisse bei schwierigen Aufgaben, aber langsamer und mehr Token. „Automatisch“: hoch für UI und Code, mittel für Fragen, niedrig für Bildprüfungen.",
          eAuswahl("design.claude_aufwand", Object.entries(cl.aufwaende || {}), cl.aufwand || "auto", "eClaudeAufwand"), "eClaudeAufwand"),
        eZeile("Zugang", zugangText + " Schlüssel gibt es unter console.anthropic.com → API Keys.", schluesselBox("eClaudeKey", cl.zugang, "sk-ant-…", "claude_schluessel"), "eClaudeKey"),
        eZeile("Tageslimit (Token)", "Optional: Dann zeigt der Token-Zähler im Chat, wie viel du heute noch verbrauchen willst.", eAuswahl("design.limit_claude", LIMITS, k.limit_claude || 0, "eClaudeLimit"), "eClaudeLimit"),
        eZeile("Verbindung", verbrauchText(cl.verbrauch, "Prüft kostenlos, ob der Zugang funktioniert."),
          eKnopf("Testen", "e-klein", () => { send({ type: "claude_test" }); hinweis("Prüfe die Verbindung zu Claude …"); })));
    }
    body.append(g1, gUe, gG, gQ, gC, g2, g3, g4, g5);
  }
  function modellKarte(name, unter, text, passt) {
    const z = el("div", "e-modell neu"); z.dataset.pull = name;
    const l = el("div", "e-l");
    const kopf = el("div", "e-mk"); kopf.append(el("b", "", name));
    if (passt) kopf.append(eBadge(passt[0], passt[1]));
    l.append(kopf);
    if (unter) l.append(el("span", "e-s", unter));
    if (text) l.append(el("span", "e-s", text));
    const bar = el("div", "e-bar"); bar.hidden = true; bar.append(el("i")); const btxt = el("span", "e-s e-bt"); btxt.hidden = true;
    l.append(bar, btxt);
    const r = el("div", "e-mr");
    const b = eKnopf("Installieren", "pri e-klein", () => modellLaden(name)); b.setAttribute("aria-label", `${name} installieren`);
    r.append(b); z.append(l, r);
    pullAnzeigen(z, pullStand[name]);
    return z;
  }
  function modellLaden(name) {
    pullStand[name] = { name, prozent: 0, status: "Startet …", fehler: "", fertig: false };
    send({ type: "modell_laden", name });
    if (einstSek === "ki") einstRender();
  }
  function pullAnzeigen(z, p) {
    if (!z || !p) return;
    const bar = z.querySelector(".e-bar"), t = z.querySelector(".e-bt"), b = z.querySelector(".e-mr button");
    if (!bar || !t) return;
    if (!b) { bar.hidden = true; t.hidden = true; return; }   // schon installiert – nichts anzuzeigen
    bar.hidden = !!p.fehler || (p.fertig && !p.fehler);
    bar.firstChild.style.width = (p.prozent || 0) + "%";
    t.hidden = false; t.textContent = p.fehler ? p.fehler : p.fertig ? "Installiert" : `${p.prozent || 0} % · ${p.status || ""}`;
    t.classList.toggle("fehler", !!p.fehler);
    if (p.fehler) { b.disabled = false; b.textContent = "Erneut versuchen"; }
    else if (p.fertig) { b.disabled = true; b.textContent = "Installiert"; }
    else { b.disabled = true; b.textContent = "Lädt …"; }
  }

  // ---- Grafikkarte
  function eGPU(body) {
    const g = einst.gpu, n = g.nvidia;
    const g1 = eGruppe("Gefundene Grafikkarten", `Zuletzt gesucht um ${g.zeit}.`);
    (g.karten || []).forEach((k) => {
      const z = el("div", "e-karte" + (n && k.name === n.name ? " haupt" : ""));
      const l = el("div", "e-l");
      const kopf = el("div", "e-mk"); kopf.append(el("b", "", k.name));
      if (n && k.name === n.name) kopf.append(eBadge("wird für KI benutzt", "an"));
      l.append(kopf, el("span", "e-s", [k.vram_gb ? `${String(k.vram_gb).replace(".", ",")} GB Grafikspeicher` : "", k.treiber_nvidia ? `NVIDIA-Treiber ${k.treiber_nvidia}` : k.treiber ? `Treiber ${k.treiber}` : ""].filter(Boolean).join(" · ")));
      z.append(l); g1.appendChild(z);
    });
    if (!(g.karten || []).length) g1.appendChild(el("p", "e-erkl", "Keine Grafikkarte gefunden."));
    const knoepfe = el("div", "e-knoepfe");
    const such = eKnopf("Neu suchen", "", () => { such.disabled = true; such.textContent = "Sucht …"; send({ type: "einstellungen", gpu_neu: true }); });
    const frei = eKnopf("Grafikspeicher freigeben", "", () => { frei.disabled = true; send({ type: "vram_frei" }); });
    frei.title = "Entlädt alle KI-Modelle aus dem Grafikspeicher – das nächste lädt automatisch wieder";
    knoepfe.append(such, frei); g1.appendChild(knoepfe);
    // Live
    const a = g.anzeige || {};
    const g2 = eGruppe("Gerade");
    const kach = el("div", "e-kacheln");
    const kachel = (t, w, u) => { const c = el("div", "e-kach"); c.append(el("span", "e-s", t), el("b", "", w)); if (u) c.append(el("span", "e-s", u)); return c; };
    kach.append(
      kachel("Auslastung", a.gpu != null ? `${Math.round(a.gpu)} %` : n && n.last != null ? `${Math.round(n.last)} %` : "–"),
      kachel("Grafikspeicher", a.vram_total ? `${(a.vram_used / 2 ** 30).toFixed(1).replace(".", ",")} / ${(a.vram_total / 2 ** 30).toFixed(0)} GB` : n && n.vram_gb ? `${String(n.belegt_gb).replace(".", ",")} / ${n.vram_gb} GB` : "–"),
      kachel("Temperatur", n && n.temp != null ? `${Math.round(n.temp)} °C` : "–", n ? "beim Suchen" : ""),
      kachel("Leistung", n && n.watt != null ? `${Math.round(n.watt)} W` : "–", n && n.watt_max ? `max. ${Math.round(n.watt_max)} W` : ""));
    g2.appendChild(kach);
    // Was läuft wo
    const g3 = eGruppe("Was Nova auf der Grafikkarte macht");
    const geladen = (einst.ki.installiert || []).filter((m) => m.geladen);
    const zeile = (t, wert, ok, s) => { const z = eZeile(t, s || "", el("span", "e-wert " + (ok === true ? "ok" : ok === false ? "warn" : ""), wert)); return z; };
    if (geladen.length) geladen.forEach((m) => g3.appendChild(zeile(`KI-Modell ${m.name}`, `${m.gpu_prozent ?? "?"} % Grafikkarte`, m.gpu_prozent >= 100, m.gpu_prozent < 100 ? `${gb(m.vram_gb)} im Grafikspeicher, der Rest läuft auf dem Prozessor (langsamer). Ein kleineres Modell passt komplett.` : `${gb(m.vram_gb)} im Grafikspeicher`)));
    else g3.appendChild(zeile("KI-Modell", "gerade nicht geladen", null, "Wird beim nächsten Gespräch automatisch geladen."));
    const sttGpu = /Grafikkarte/.test(g.whisper || "");
    g3.appendChild(zeile("Spracherkennung", g.whisper || "nicht geladen", sttGpu ? true : g.whisper ? null : false,
      !sttGpu && g.whisper_cuda ? "Deine Karte kann das schneller – unter „Sprache & Stimme“ auf Grafikkarte stellen." : g.whisper_cuda === 0 ? "Whisper findet keine CUDA-Grafikkarte." : ""));
    g3.appendChild(zeile("Bilder malen", g.bilder.geladen ? "geladen" : g.bilder.bereit ? "bereit, nicht geladen" : "nicht eingerichtet", g.bilder.bereit ? true : null));
    body.append(g1, g2, g3);
    if ((g.hinweise || []).length) {
      const g4 = eGruppe("Hinweise");
      g.hinweise.forEach((h) => g4.appendChild(el("p", "e-hinweis", h)));
      body.append(g4);
    }
  }

  // ---- Sprache & Stimme
  function eSprache(body) {
    const s = einst.sprache;
    const g1 = eGruppe("Mikrofon & Lautsprecher");
    const mic = eAuswahl("audio.input_device", [[null, "Windows-Standard"], ...s.mikrofone.map((m) => [m.id, m.name + (m.standard ? " (Standard)" : "")])], s.mikrofon, "eMic");
    const micBox = el("div", "e-inline");
    const pegel = el("div", "e-pegel"); pegel.id = "ePegel"; pegel.setAttribute("role", "meter"); pegel.setAttribute("aria-label", "Mikrofonpegel"); pegel.setAttribute("aria-valuemin", "0"); pegel.setAttribute("aria-valuemax", "100"); pegel.append(el("i")); pegel.hidden = true;
    const test = eKnopf("Testen", "e-klein", () => { test.disabled = true; test.textContent = "Sprich jetzt …"; pegel.hidden = false; send({ type: "mic_test" }); });
    test.id = "eMicTest";
    micBox.append(mic, test);
    const micZ = eZeile("Mikrofon", s.mikrofon_ok ? `Aktiv: ${s.mikrofon_aktiv || "Standard"}` : "⚠ Mikrofon konnte nicht geöffnet werden.", micBox, "eMic");
    micZ.querySelector(".e-l").appendChild(pegel);
    const ls = eAuswahl("audio.output_device", [[null, "Windows-Standard"], ...s.lautsprecher.map((m) => [m.id, m.name + (m.standard ? " (Standard)" : "")])], s.lautsprecher_id, "eLs");
    const lsBox = el("div", "e-inline"); lsBox.append(ls, eKnopf("Testton", "e-klein", () => send({ type: "ton_test" })));
    g1.append(micZ, eZeile("Lautsprecher", "Für Novas Stimme und Signaltöne.", lsBox, "eLs"));
    const g2 = eGruppe("Wake Word", "Mit dem Wake Word weckst du Nova per Sprache.");
    g2.append(
      eZeile("Wake Word aktiv", "", eSchalter("wake_an", s.wake_an, "Wake Word aktiv")),
      eZeile("Wort", "Darauf hört Nova, ohne dass du klicken musst.", eAuswahl("wakeword.model", Object.entries(s.wake_modelle), s.wake_modell, "eWake"), "eWake"),
      eZeile("Empfindlichkeit", "Links reagiert Nova schneller, rechts seltener versehentlich.", eRegler("wakeword.threshold", 0.2, 0.9, 0.05, s.wake_wert, (v) => v <= 0.35 ? "sehr empfindlich" : v <= 0.55 ? "normal" : v <= 0.7 ? "streng" : "sehr streng", "eWakeW"), "eWakeW"));
    const g3 = eGruppe("Aufnahme");
    g3.append(
      eZeile("Pause bis zum Ende", "So lange musst du schweigen, bis Nova loslegt.", eRegler("audio.silence_seconds", 0.4, 3, 0.1, s.pause, (v) => `${v.toFixed(1).replace(".", ",")} s`, "ePause"), "ePause"),
      eZeile("Mindestlautstärke", "Höher, wenn Geräusche im Raum als Sprache erkannt werden.", eRegler("audio.min_threshold", 100, 2000, 50, s.schwelle, (v) => String(v), "eSchw"), "eSchw"),
      eZeile("Längste Aufnahme", "", eRegler("audio.max_record_seconds", 5, 60, 1, s.max, (v) => `${v} s`, "eMax"), "eMax"));
    const g4 = eGruppe("Spracherkennung", `Aktiv: ${s.stt_aktiv || "nicht geladen"}`);
    g4.append(
      eZeile("Läuft auf", "„Automatisch“ nimmt die Grafikkarte, wenn möglich.", eSeg("stt.device", [["auto", "Automatisch"], ["cuda", "Grafikkarte"], ["cpu", "Prozessor"]], s.stt_geraet, "Spracherkennung läuft auf")),
      eZeile("Genauigkeit auf der Grafikkarte", "", eAuswahl("stt.model_gpu", Object.entries(s.stt_gpu_liste), s.stt_gpu, "eSttG"), "eSttG"),
      eZeile("Genauigkeit auf dem Prozessor", "", eAuswahl("stt.model", Object.entries(s.stt_cpu_liste), s.stt_cpu, "eSttC"), "eSttC"));
    const g5 = eGruppe("Stimme");
    const zuStimme = eKnopf("Stimme auswählen", "e-klein", () => { einstZu(); showView("plugins"); const t = document.querySelector('#plugTabs [data-tab="stimme"]'); if (t) t.click(); });
    g5.append(
      eZeile("Antworten vorlesen", "Wie der Knopf „Stimme an“ unten im Chat.", eSchalter("vorlesen", s.vorlesen, "Antworten vorlesen")),
      eZeile("Stimme", s.stimme ? `${s.stimme} (${s.stimme_engine === "edge" ? "Microsoft" : "lokal"})` : "", zuStimme),
      eZeile("Sprechtempo", "", eRegler("tempo", 0.7, 1.5, 0.05, s.tempo, (v) => `${v.toFixed(2).replace(".", ",")}×`, "eTempo"), "eTempo"));
    body.append(g1, g2, g3, g4, g5);
  }

  // ---- Lernen & Hinweise
  const datumKurz = (iso) => { try { const d = new Date(iso); return d.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" }) + " " + d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" }); } catch (e) { return ""; } };
  function eLernen(body) {
    const l = einst.lernen; if (!l) { body.appendChild(el("p", "e-lade", "Nicht verfügbar – bitte Nova neu starten.")); return; }
    // Gelernt
    const g1 = eGruppe("Gelernt aus deinen Korrekturen", "Bei Daumen runter kannst du die richtige Antwort eintragen. Bei ähnlichen Fragen hält sich Nova daran.");
    const b = l.bewertungen || {};
    g1.append(eZeile("Bewertungen", "", el("span", "e-wert", `${b.gut || 0} × gut · ${b.schlecht || 0} × schlecht`)));
    if (!l.gelernt.length) g1.appendChild(el("p", "e-leer", "Noch nichts gelernt."));
    const ul = el("ul", "e-lliste");
    l.gelernt.forEach((x) => {
      const li = el("li", "e-litem");
      const t = el("div", "e-ltxt"); t.append(el("b", "", x.frage), el("span", "", x.korrektur), el("small", "", datumKurz(x.zeit)));
      const del = el("button", "tool e-klein", "Vergessen"); del.type = "button"; del.setAttribute("aria-label", `„${x.frage}“ vergessen`);
      del.addEventListener("click", () => send({ type: "gelernt_loeschen", eid: x.id }));
      li.append(t, del); ul.appendChild(li);
    });
    if (l.gelernt.length) g1.appendChild(ul);
    if (b.letzte && b.letzte.length) {
      const d = el("details", "e-det"); d.appendChild(el("summary", "", "Letzte schlechte Antworten (ohne Korrektur)"));
      const ul2 = el("ul", "e-lliste");
      b.letzte.forEach((x) => { const li = el("li", "e-litem"); const t = el("div", "e-ltxt"); t.append(el("b", "", x.frage || "–"), el("span", "", x.grund || "kein Grund angegeben"), el("small", "", datumKurz(x.zeit))); li.appendChild(t); ul2.appendChild(li); });
      d.appendChild(ul2); g1.appendChild(d);
    }
    // Server-Handbuch
    const h = l.handbuch || {};
    const g2 = eGruppe("Server-Handbuch", "Nova liest deine Resourcen (nur lesen) und weiß dann, welche Events, Exports, Befehle und Tabellen sie haben. Ändert sich eine Datei, liest sie automatisch neu ein.");
    const ord = el("input", "e-in e-breit"); ord.id = "eResDir"; ord.value = l.resources_dir || ""; ord.placeholder = "z. B. C:\\FiveM-Server\\resources\\[narco]"; ord.autocomplete = "off"; ord.spellcheck = false;
    ord.addEventListener("change", () => ePfad("coding.resources_dir", ord.value.trim()));
    ord.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); ord.blur(); } });
    g2.append(eZeile("Resources-Ordner", "Der Ordner mit deinen narco_*-Resourcen.", ord, "eResDir"),
      eZeile("Eingelesen", h.resourcen ? `${h.resourcen} Resourcen · Stand ${h.stand || "–"}` : "Noch nichts gefunden",
        (() => { const box = el("div", "e-inline"); box.append(eKnopf("Neu einlesen", "e-klein", () => send({ type: "handbuch_neu" }))); if (h.resourcen && einst.system.windows) box.append(eKnopf("Ansehen", "e-klein", () => send({ type: "handbuch_oeffnen" }))); return box; })()));
    // Wikipedia
    const g3 = eGruppe("Wissensfragen");
    const wk = el("input", "e-in e-breit"); wk.id = "eWikiK"; wk.type = "email"; wk.value = l.wiki_kontakt || ""; wk.placeholder = "deine@email.de"; wk.autocomplete = "email"; wk.spellcheck = false;
    wk.addEventListener("change", () => ePfad("wissen.wikipedia_kontakt", wk.value.trim()));
    wk.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); wk.blur(); } });
    g3.append(eZeile("Wikipedia-Schnellcheck", "Bei Fragen wie „Was ist …“ oder „Wie viele Einwohner …“ schaut Nova kurz in der Wikipedia nach (1–3 Sekunden).", eSchalter("wissen.wikipedia", l.wikipedia, "Wikipedia-Schnellcheck")),
      eZeile("Kontakt für Wikipedia", l.wiki_kontakt ? "Wird bei jeder Abfrage an Wikipedia mitgeschickt – das verlangt Wikipedia von Programmen." : "⚠ Pflicht: Wikipedia beantwortet Programme nur mit Kontaktangabe. Ohne sucht Nova stattdessen normal im Internet.", wk, "eWikiK"));
    if (!l.wiki_kontakt) g3.lastChild.classList.add("warn");
    // Hinweise
    const w = l.hinweise || {};
    const g4 = eGruppe("Hinweise von selbst", "Nova schaut alle 5 Minuten nach und meldet sich, wenn etwas auffällt – jeder Hinweis höchstens einmal am Tag.");
    g4.append(
      eZeile("Hinweise an", "", eSchalter("hinweise.an", w.an, "Hinweise an")),
      eZeile("Festplatte fast voll", "", eSchalter("hinweise.festplatte", w.festplatte, "Hinweis bei voller Festplatte")),
      eZeile("Ab wie viel Prozent", "", eRegler("hinweise.festplatte_prozent", 70, 99, 1, w.festplatte_prozent || 90, (v) => `${v} %`, "eHwPlatte"), "eHwPlatte"),
      eZeile("Ungewöhnlicher Stromverbrauch", "Ein Gerät braucht heute deutlich mehr als an einem normalen Tag (Vergleich mit den letzten 7 Tagen).", eSchalter("hinweise.verbrauch", w.verbrauch, "Hinweis bei ungewöhnlichem Verbrauch")),
      eZeile("Ab wie viel mehr", "", eRegler("hinweise.verbrauch_faktor", 1.2, 4, 0.1, w.verbrauch_faktor || 1.5, (v) => `${v.toFixed(1).replace(".", ",")}× so viel`, "eHwFaktor"), "eHwFaktor"),
      eZeile("Gerät nicht erreichbar", "Wenn ein Smart-Home-Gerät über 30 Minuten weg ist.", eSchalter("hinweise.offline", w.offline, "Hinweis bei nicht erreichbarem Gerät")),
      eZeile("Gerät von selbst ausgegangen", "Wenn eine Steckdose ausgeht, ohne dass Nova sie geschaltet hat – mit Grund (Neustart, App, Taste, Zeitplan …).", eSchalter("hinweise.ausgegangen", w.ausgegangen !== false, "Hinweis bei von selbst ausgegangenem Gerät")),
      eZeile("Hinweise vorlesen", "Sonst erscheinen sie nur oben rechts im Fenster.", eSchalter("hinweise.vorlesen", w.vorlesen, "Hinweise vorlesen")));
    if (w.liste && w.liste.length) {
      const ul3 = el("ul", "e-lliste");
      w.liste.forEach((x) => { const li = el("li", "e-litem"); const t = el("div", "e-ltxt"); t.append(el("span", "", x.text), el("small", "", datumKurz(x.zeit))); li.appendChild(t); ul3.appendChild(li); });
      const d = el("details", "e-det"); d.appendChild(el("summary", "", `Letzte Hinweise (${w.liste.length})`)); d.append(ul3, eKnopf("Liste leeren", "e-klein", () => send({ type: "hinweise_leeren" }))); g4.appendChild(d);
    }
    // Steckdosen: Zustand nach Neustart
    const g5 = eGruppe("Steckdosen nach Neustart", "Startet eine Shelly-Steckdose neu (Absturz, WLAN-Problem, kurzer Stromausfall), bleibt sie je nach Einstellung aus. Mit „letzter Zustand“ geht sie danach wieder so an, wie sie vorher war.");
    const liste5 = el("div", "e-einschalt"); liste5.id = "eEinschalt";
    liste5.appendChild(el("p", "e-leer", "Noch nicht geprüft."));
    const k5 = el("div", "e-inline");
    k5.append(eKnopf("Prüfen", "e-klein", () => { liste5.innerHTML = ""; liste5.appendChild(el("p", "e-leer", "Frage die Steckdosen ab …")); send({ type: "einschalt_lesen" }); }),
      eKnopf("Alle auf „letzter Zustand“ stellen", "e-klein pri", () => { liste5.innerHTML = ""; liste5.appendChild(el("p", "e-leer", "Stelle um …")); send({ type: "einschalt_setzen", wert: "restore_last" }); }));
    g5.append(liste5, k5);
    body.append(g1, g2, g3, g4, g5);
  }
  function einschaltZeigen(m) {
    const box = $("eEinschalt"); if (!box) return;
    box.innerHTML = "";
    if (!m.liste || !m.liste.length) { box.appendChild(el("p", "e-leer", "Keine Shelly-Steckdosen gefunden.")); return; }
    const ul = el("ul", "e-lliste");
    m.liste.forEach((x) => {
      const li = el("li", "e-litem"); const t = el("div", "e-ltxt");
      const gut = x.zustand === "restore_last";
      t.append(el("b", "", x.name),
        el("span", x.fehler ? "warn-txt" : gut ? "" : "warn-txt", x.fehler ? `Nicht erreichbar: ${x.fehler}` : `Nach Neustart: ${x.text}${gut ? " ✓" : " – bleibt nach einem Absturz aus"}`),
        el("small", "", [x.uptime != null ? `läuft seit ${x.uptime >= 86400 ? Math.floor(x.uptime / 86400) + " Tg. " : ""}${Math.floor(x.uptime % 86400 / 3600)} Std. ${Math.floor(x.uptime % 3600 / 60)} Min.` : "", x.update ? `Firmware-Update ${x.update} verfügbar` : ""].filter(Boolean).join(" · ")));
      li.appendChild(t); ul.appendChild(li);
    });
    box.appendChild(ul);
    if (m.gesetzt) hinweis("Einschaltzustand umgestellt");
  }

  // ---- System
  const STATUS_NAMEN = { llm: "Sprachmodell", stt: "Spracherkennung", tts: "Stimme", wake: "Wake Word", mic: "Mikrofon", code: "Coding", haus: "Smart Home" };
  function eSystem(body) {
    const y = einst.system;
    const g1 = eGruppe("Start");
    if (y.windows) g1.append(eZeile("Mit Windows starten", "Nova startet automatisch nach dem Anmelden (minimiert).", eSchalter("autostart", y.autostart, "Mit Windows starten")));
    g1.append(eZeile("Im Vollbild starten", "Gilt ab dem nächsten Start.", eSchalter("window.fullscreen", y.vollbild, "Im Vollbild starten")));
    g1.append(eZeile("Einrichtungsassistent", "Führt dich noch einmal Schritt für Schritt durch die Einrichtung.", eKnopf("Starten", "e-klein", () => { einstZu(); assiAuf(); })));
    const g2 = eGruppe("Zustand");
    Object.entries(STATUS_NAMEN).forEach(([key, name]) => {
      const v = y.status[key]; if (v == null) return;
      const art = v === "ok" ? "ok" : v === "fehler" ? "warn" : "";
      g2.appendChild(eZeile(name, "", el("span", "e-wert " + art, v === "ok" ? "läuft" : v === "fehler" ? "Fehler" : v === "aus" ? "aus" : v)));
    });
    const fr = einst.dateien || { ordner: [] };
    const gD = eGruppe("Dateien lesen", "In diesen Ordnern darf Nova Dateien lesen, wenn du sie darum bittest (z. B. „Lies die server.cfg auf dem Desktop“) – nur lesen, nie ändern. Dateien mit Passwörtern oder Schlüsseln liest sie nie. Dein Resources-Ordner ist immer dabei.");
    const ulD = el("ul", "e-lliste");
    fr.ordner.forEach((o) => {
      const li = el("li", "e-litem"); const t = el("div", "e-ltxt"); t.appendChild(el("span", "", o));
      const weg = el("button", "tool e-klein", "Entfernen"); weg.type = "button"; weg.setAttribute("aria-label", `Freigabe für ${o} entfernen`);
      weg.addEventListener("click", () => { fr.ordner = fr.ordner.filter((x) => x !== o); ePfad("dateien.ordner", fr.ordner); einstRender(); });
      li.append(t, weg); ulD.appendChild(li);
    });
    if (!fr.ordner.length) gD.appendChild(el("p", "e-leer", "Kein Ordner freigegeben – Nova liest nur Dateien, die du in den Chat ziehst."));
    else gD.appendChild(ulD);
    const neuO = el("input", "e-in e-breit"); neuO.id = "eNeuOrdner"; neuO.placeholder = "z. B. C:\\Users\\…\\Desktop\\FiveM-Server"; neuO.spellcheck = false; neuO.autocomplete = "off";
    const dazu = () => { const v = neuO.value.trim(); if (v) ePfad("dateien.ordner", [...fr.ordner, v]); };
    neuO.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); dazu(); } });
    const boxO = el("div", "e-inline"); boxO.append(neuO, eKnopf("Freigeben", "e-klein", dazu));
    gD.appendChild(eZeile("Ordner freigeben", "", boxO, "eNeuOrdner"));
    const g3 = eGruppe("Dateien");
    const vBox = el("div", "e-inline"); vBox.append(el("span", "e-wert", (einst.update && einst.update.version) || "unbekannt"), eKnopf("Was ist neu", "e-klein", () => wasIstNeu()));
    g3.append(eZeile("Nova-Version", "", vBox),
      eZeile("Programmordner", y.ordner, eKnopf("Öffnen", "e-klein", () => send({ type: "jarvis_ordner" }))),
      eZeile("Python", y.python, null));
    body.append(g1, eUpdate(), gD, g2, g3);
  }

  // ---- Updates über GitHub (unter System)
  let updStatus = null;    // {phase, text}, solange ein Update / Neustart läuft
  let updSicher = false;   // erster Klick auf „Update installieren“ fragt nach
  const updOhneVersion = (t) => String(t || "").replace(/^Version \d+\.\d+\.\d+:\s*/, "");
  const updDatum = (iso) => {
    if (!iso) return "";
    const d = new Date(iso);
    return isNaN(d) ? "" : d.toLocaleString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
  };
  function eUpdate() {
    const u = einst.update || {}, l = u.letzte, st0 = u.stand || {};
    const laeuft = !!(updStatus && (updStatus.phase === "laeuft" || updStatus.phase === "neustart")) || !!u.laeuft;
    const g = eGruppe("Updates über GitHub", "Nova holt neue Versionen von GitHub. Ersetzt werden nur Programmdateien – " +
      "deine Einstellungen, Schlüssel, Chats, Entwürfe, Bilder und Gelerntes bleiben, wie sie sind. Vor jedem Update wird gesichert; es lässt sich mit einem Klick zurücknehmen.");
    // Status-Karte
    let art = "", titel = "Noch nicht geprüft", zeile = "";
    if (laeuft) { art = "laeuft"; titel = (updStatus && updStatus.text) || u.phase || "Update läuft …"; zeile = "Bitte Nova nicht schließen."; }
    else if (l && !l.ok) { art = "fehler"; titel = "Prüfen fehlgeschlagen"; zeile = l.text || ""; }
    else if (l && l.verfuegbar) { art = "neu"; titel = l.text || "Update verfügbar"; zeile = l.neu ? `Neuester Stand: ${l.neu.version ? "Version " + l.neu.version : l.neu.sha.slice(0, 7)} vom ${updDatum(l.neu.datum)}` : ""; }
    else if (l) { art = "ok"; titel = l.text || "Nova ist auf dem neuesten Stand."; zeile = `Geprüft: ${updDatum(l.zeit)}`; }
    const karte = el("div", "e-status upd " + art); karte.setAttribute("role", "status"); karte.setAttribute("aria-live", "polite");
    karte.append(el("span", "e-punkt"), el("b", "", titel));
    if (zeile) karte.appendChild(el("span", "e-s", zeile));
    const stText = updOhneVersion(st0.nachricht);
    karte.appendChild(el("span", "e-s", st0.sha || u.version
      ? `Installiert: ${u.version ? "Version " + u.version : st0.sha.slice(0, 7)}${stText ? ` – ${stText}` : ""}${st0.installiert ? ` (seit ${updDatum(st0.installiert)})` : ""}`
      : "Installierter Stand: unbekannt (noch kein Update über GitHub)"));
    if (l && l.verfuegbar && !laeuft && (l.aenderungen || []).length) {
      const ul = el("ul", "upd-liste"); ul.setAttribute("aria-label", "Änderungen im Update");
      l.aenderungen.slice(0, 8).forEach((a) => {
        const m = /^Version (\d+\.\d+\.\d+):\s*(.*)$/.exec(a.text || "");
        const li = el("li"); li.append(el("code", "", m ? m[1] : a.sha), el("span", "", (m ? m[2] : a.text) || "(ohne Beschreibung)")); ul.appendChild(li);
      });
      if (l.aenderungen.length > 8) ul.appendChild(el("li", "upd-mehr", `… und ${l.aenderungen.length - 8} weitere`));
      karte.appendChild(ul);
    }
    if (l && l.verfuegbar && !l.bekannt && !laeuft) karte.appendChild(el("span", "e-s upd-warn", "Achtung: Hast du Nova hier auf dem PC selbst geändert, werden diese Dateien mit dem GitHub-Stand überschrieben (sie landen in der Sicherung)."));
    const knoepfe = el("div", "upd-knoepfe");
    const pruefen = eKnopf("Jetzt prüfen", "e-klein", () => { updSicher = false; updStatus = { phase: "laeuft", text: "Frage GitHub …" }; einstRender(); send({ type: "update_pruefen" }); });
    pruefen.disabled = laeuft;
    knoepfe.appendChild(pruefen);
    if (l && l.verfuegbar) {
      const inst = eKnopf(updSicher ? "Wirklich installieren? Nova startet danach neu" : "Update installieren", "e-klein pri", () => {
        if (!updSicher) { updSicher = true; einstRender(); return; }
        updSicher = false; updStatus = { phase: "laeuft", text: "Update startet …" }; einstRender(); send({ type: "update_installieren" });
      });
      inst.disabled = laeuft;
      knoepfe.appendChild(inst);
      if (updSicher) knoepfe.appendChild(eKnopf("Abbrechen", "e-klein", () => { updSicher = false; einstRender(); }));
    }
    if (u.ruecknahme) {
      const zur = eKnopf("Letztes Update zurücknehmen", "e-klein", () => { updStatus = { phase: "laeuft", text: "Nehme das letzte Update zurück …" }; einstRender(); send({ type: "update_zurueck" }); });
      zur.disabled = laeuft;
      knoepfe.appendChild(zur);
    }
    karte.appendChild(knoepfe);
    g.appendChild(karte);
    g.appendChild(eZeile("Automatisch aktualisieren", "Beim Start und alle 12 Stunden – ohne Nachfrage, sobald Nova gerade nichts zu tun hat. Danach startet sie kurz neu.", eSchalter("update.auto", u.auto !== false, "Automatisch aktualisieren")));
    const neu = eKnopf("Neu starten", "e-klein", () => { updStatus = { phase: "neustart", text: "Nova startet neu …" }; einstRender(); send({ type: "nova_neustart" }); });
    neu.disabled = laeuft;
    g.appendChild(eZeile("Nova neu starten", "Beendet Nova und startet sie sofort wieder.", neu));
    return g;
  }

  function einstNachricht(m) {
    switch (m.type) {
      case "einstellungen":
        einst = m;
        if (assi) { assi.einst = m; if (!$("assi").hidden && !["audio", "haus"].includes(A_SCHRITTE[assiSchritt].id)) assiRender(); }
        try { if (!localStorage.getItem("jarvis.theme") && m.allgemein.theme) themeSetzen(m.allgemein.theme); } catch (e) { /* egal */ }
        Object.values(m.ki.laeuft || []).forEach((p) => { pullStand[p.name] = p; });
        if (!$("einst").hidden) einstRender();
        break;
      case "einst_ok":
        if (m.pfad === "update") updStatus = null;
        if (m.text) hinweis(m.text);
        break;
      case "einst_fehler":
        if (m.pfad === "update") updStatus = null;
        hinweis(m.text || "Das hat nicht geklappt");
        send({ type: "einstellungen" });
        break;
      case "einst_hinweis":
        hinweis(m.text); if (!$("einst").hidden) send({ type: "einstellungen" });
        break;
      case "modell_pull": {
        pullStand[m.name] = m;
        aufgabePull(m);
        document.querySelectorAll(`#eBody [data-pull="${CSS.escape(m.name)}"], #aInhalt [data-pull="${CSS.escape(m.name)}"]`).forEach((z) => pullAnzeigen(z, m));
        if (m.fertig) { if (!m.fehler) hinweis(`${m.name} ist installiert`); send({ type: "einstellungen" }); if (!$("assi").hidden) send({ type: "assistent" }); }
        break;
      }
      case "pegel": {
        const ap = $("aPegel");
        if (ap && !$("assi").hidden) { const pr = m.wert == null ? 0 : Math.min(100, Math.round(Math.sqrt(m.wert) * 100)); ap.firstChild.style.width = pr + "%"; ap.setAttribute("aria-valuenow", String(pr)); }
        const p = $("ePegel"), b = $("eMicTest");
        if (!p) break;
        if (m.wert == null) { p.hidden = true; if (b) { b.disabled = false; b.textContent = "Testen"; } break; }
        const proz = Math.min(100, Math.round(Math.sqrt(m.wert) * 100));
        p.firstChild.style.width = proz + "%"; p.setAttribute("aria-valuenow", String(proz));
        break;
      }
      case "orte": orteZeigen(m.liste || []); break;
      case "update_info": {
        const { type, ...rest } = m;   // eslint-disable-line no-unused-vars
        if (einst) einst.update = rest;
        if (updStatus && updStatus.text === "Frage GitHub …") updStatus = null;
        if (!$("einst").hidden && einstSek === "system") einstRender();
        break;
      }
      case "update_status":
        if (m.phase === "fertig" || m.phase === "fehler") { updStatus = null; hinweis(m.text); }
        else { updStatus = m; if (m.phase === "neustart") hinweis(m.text); }
        if (!$("einst").hidden && einstSek === "system") einstRender();
        break;
      case "update_verfuegbar":
        hinweis(m.text, "Ansehen", () => einstAuf("system"));
        break;
    }
  }

  // ============================================================ Aufgaben: lange Arbeiten mit Fortschritt, Abbrechen, Öffnen
  const aufgaben = new Map();
  let aufgKlein = false, dlNr = 0;
  const AUFG_HAKEN = '<svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
  function aufgabe(id, d) {
    const alt = aufgaben.get(id);
    const a = Object.assign(alt || { id, start: Date.now() }, { status: "laeuft" }, d);
    clearTimeout(a._weg);
    if (a.status !== "laeuft") a._weg = setTimeout(() => aufgabeWeg(id), a.status === "fehler" ? 30000 : 120000);
    aufgaben.set(id, a);
    aufgabenRender();
    return a;
  }
  function aufgabeWeg(id) {
    const a = aufgaben.get(id); if (a) clearTimeout(a._weg);
    aufgaben.delete(id); aufgabenRender();
  }
  function restZeit(a) {
    if (a.prozent == null || a.prozent < 3 || a.prozent >= 100) return "";
    const s = (Date.now() - a.start) / 1000; if (s < 4) return "";
    const rest = s / a.prozent * (100 - a.prozent);
    return rest < 60 ? `noch etwa ${Math.max(1, Math.round(rest))} Sekunden` : rest < 3600 ? `noch etwa ${Math.round(rest / 60)} Minuten` : `noch etwa ${Math.round(rest / 3600)} Std.`;
  }
  function aufgabenRender() {
    let p = $("aufgaben");
    if (!p) { p = el("section", "aufg"); p.id = "aufgaben"; p.setAttribute("aria-label", "Aufgaben"); document.body.appendChild(p); }
    const liste = [...aufgaben.values()].sort((x, y) => ((x.status === "laeuft") === (y.status === "laeuft") ? y.start - x.start : x.status === "laeuft" ? -1 : 1));
    p.hidden = !liste.length;
    p.innerHTML = "";
    if (!liste.length) return;
    const laufen = liste.filter((a) => a.status === "laeuft").length, fertig = liste.length - laufen;
    const zahl = [laufen && `${laufen} ${laufen === 1 ? "läuft" : "laufen"}`, fertig && `${fertig} fertig`].filter(Boolean).join(" · ");
    p.classList.toggle("klein", aufgKlein);
    const kopf = el("button", "aufg-kopf"); kopf.type = "button"; kopf.setAttribute("aria-expanded", String(!aufgKlein));
    kopf.innerHTML = laufen ? '<span class="aufg-dreh" aria-hidden="true"></span>' : `<span class="aufg-ok">${AUFG_HAKEN}</span>`;
    kopf.append(el("b", "", aufgKlein ? (laufen ? `${laufen} ${laufen === 1 ? "Aufgabe läuft" : "Aufgaben laufen"}` : `${fertig} fertig`) : "Aufgaben"),
      el("span", "aufg-anz", aufgKlein ? "" : zahl));
    kopf.insertAdjacentHTML("beforeend", '<svg class="aufg-pf" width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 15l6-6 6 6"/></svg>');
    kopf.setAttribute("aria-label", aufgKlein ? `Aufgaben aufklappen – ${zahl}` : `Aufgaben zuklappen – ${zahl}`);
    kopf.addEventListener("click", () => { aufgKlein = !aufgKlein; aufgabenRender(); const k = $("aufgaben").querySelector(".aufg-kopf"); if (k) k.focus(); });
    p.appendChild(kopf);
    if (aufgKlein) return;
    const ul = el("ul", "aufg-liste");
    liste.forEach((a) => {
      const li = el("li", "aufg-z " + a.status);
      const z1 = el("div", "aufg-z1");
      if (a.status === "fertig") { const i = el("span", "aufg-ok"); i.innerHTML = AUFG_HAKEN; z1.appendChild(i); }
      z1.appendChild(el("b", "", a.titel || "Aufgabe"));
      if (a.rechts && a.status === "laeuft") z1.appendChild(el("span", "aufg-r", a.rechts));
      if (a.status !== "laeuft") {
        const x = el("button", "aufg-x"); x.type = "button"; x.setAttribute("aria-label", `${a.titel || "Aufgabe"} ausblenden`);
        x.innerHTML = '<svg width="12" height="12" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';
        x.addEventListener("click", () => aufgabeWeg(a.id)); z1.appendChild(x);
      }
      li.appendChild(z1);
      if (a.status === "laeuft") {
        const bar = el("div", "aufg-bar" + (a.prozent == null ? " offen" : "")); bar.setAttribute("role", "progressbar");
        bar.setAttribute("aria-label", a.titel || "Fortschritt"); bar.setAttribute("aria-valuemin", "0"); bar.setAttribute("aria-valuemax", "100");
        if (a.prozent != null) bar.setAttribute("aria-valuenow", String(a.prozent));
        const i = el("i"); if (a.prozent != null) i.style.width = Math.max(2, a.prozent) + "%";
        bar.appendChild(i); li.appendChild(bar);
      }
      const z2 = el("div", "aufg-z2");
      z2.appendChild(el("span", "aufg-t" + (a.status === "fehler" ? " fehler" : ""),
        a.status === "laeuft" ? [a.text, restZeit(a)].filter(Boolean).join(" · ") : a.text || ""));
      const kn = el("span", "aufg-kn");
      if (a.status === "laeuft" && a.abbrechen) {
        const b = el("button", "tool e-klein", a.bricht ? "Bricht ab …" : "Abbrechen"); b.type = "button"; b.disabled = !!a.bricht;
        b.addEventListener("click", () => { a.bricht = true; a.abbrechen(); aufgabenRender(); });
        kn.appendChild(b);
      }
      (a.status === "laeuft" ? [] : a.aktionen || []).forEach((k) => {
        const b = el("button", "tool e-klein" + (k.pri ? " pri" : ""), k.label); b.type = "button";
        b.addEventListener("click", () => { k.fn(); aufgabeWeg(a.id); });
        kn.appendChild(b);
      });
      if (kn.childNodes.length) z2.appendChild(kn);
      li.appendChild(z2); ul.appendChild(li);
    });
    p.appendChild(ul);
  }
  // Downloads/Exporte: send() meldet sie hier an, „gespeichert“ meldet sie fertig
  const DL_TITEL = { pptx: "PowerPoint wird erstellt", folien_pdf: "PDF der Folien wird erstellt", pdf: "PDF wird erstellt",
    docx: "Word-Datei wird erstellt", md: "Markdown wird gespeichert", xlsx: "Excel-Datei wird erstellt",
    csv: "CSV wird gespeichert", json: "JSON wird gespeichert", png: "Bild wird erstellt", energiebericht: "Energiebericht wird erstellt" };
  function dlStart(obj) {
    const id = "dl" + (++dlNr); obj.auftrag = id;
    const d = obj.entwurf && lib && lib.entwuerfe ? lib.entwuerfe.find((x) => x.name === obj.entwurf) : null;
    aufgabe(id, { titel: DL_TITEL[obj.export] || "ZIP wird erstellt", text: d ? d.titel || artTitel(d.name) : obj.entwurf || (obj.monat ? new Date(obj.monat + "-01T12:00").toLocaleDateString("de-DE", { month: "long", year: "numeric" }) : "") });
  }
  function dlFertig(m) {
    const a = aufgaben.get(m.auftrag);
    if (m.ok) {
      aufgabe(m.auftrag, { status: "fertig", titel: `Fertig: ${m.name}`, text: "In Downloads gespeichert", aktionen: [
        { label: "Öffnen", pri: true, fn: () => send({ type: "download_oeffnen", pfad: m.pfad }) },
        { label: "Im Ordner zeigen", fn: () => send({ type: "download_zeigen", pfad: m.pfad }) }] });
    } else {
      aufgabe(m.auftrag, { status: "fehler", titel: (a && a.titel || "Speichern").replace(/ wird (erstellt|gespeichert)$/, "") + " – fehlgeschlagen",
        text: m.fehler || "Speichern fehlgeschlagen" });
    }
  }
  function aufgabePull(m) {
    const id = "pull:" + m.name;
    if (m.fertig && m.fehler === "Abgebrochen") { aufgabeWeg(id); hinweis(`Download von ${m.name} abgebrochen`); return; }
    if (m.fertig && !aufgaben.has(id)) return;
    aufgabe(id, m.fertig
      ? (m.fehler ? { status: "fehler", titel: `KI-Modell ${m.name}`, text: m.fehler }
        : { status: "fertig", titel: `Installiert: ${m.name}`, text: "Steht in den Einstellungen zur Wahl", aktionen: [{ label: "Einstellungen", fn: () => einstAuf("ki") }] })
      : { titel: `KI-Modell ${m.name} wird geladen`, prozent: m.prozent, rechts: /GB/.test(m.status || "") ? m.status : "",
        text: /GB/.test(m.status || "") ? "" : m.status, abbrechen: () => send({ type: "modell_abbrechen", name: m.name }) });
  }

  // ============================================================ Befehlspalette (Strg+K)
  const PAL_IC = {
    chat: '<path d="M5 5h14v10H9l-4 4z"/>',
    geraet: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
    stecker: '<rect x="5" y="4" width="14" height="16" rx="3"/><path d="M10 9v2M14 9v2M10 15h4"/>',
    neu: '<path d="M12 5v14M5 12h14"/>',
    einst: '<circle cx="12" cy="12" r="3"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4"/>',
    ansicht: '<path d="M4 12h16M14 6l6 6-6 6"/>',
    aus: '<path d="M12 3v8M7 6.3a7 7 0 1 0 10 0"/>',
  };
  const palNorm = (t) => String(t || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ß/g, "ss");
  let palListe = [], palWahl = 0;
  function palEintraege() {
    const out = [];
    const add = (gruppe, ic, titel, los, x = {}) => out.push({ gruppe, ic, titel, los, ...x });
    ((home && !home.aus && home.geraete) || []).filter((e) => !e.messgeraet && !istPV(e)).forEach((e) => {
      add("Smart Home", e.art === "licht" ? "geraet" : "stecker", `${e.name} ${e.an ? "ausschalten" : "einschalten"}`, () => {
        send({ type: "home_set", id: e.id, umschalten: true }); e.an = !e.an; hinweis(`${e.name} ${e.an ? "an" : "aus"}`);
      }, { rechts: !e.erreichbar ? "nicht erreichbar" : e.an ? "an" : "aus", an: e.erreichbar && e.an, worte: `${e.raum || ""} geraet licht schalten ${e.an ? "aus" : "an ein"}` });
    });
    ((szDaten && szDaten.szenen) || []).forEach((s) => add("Smart Home", "szene", `Szene „${s.name}“ starten`, () => {
      send({ type: "szene_starten", id: s.id }); hinweis(`Szene „${s.name}“ startet …`);
    }, { sym: s.symbol, worte: "szene" }));
    (lib && lib.chats || []).filter((c) => !c.archiviert).slice(0, 200).forEach((c) => add("Chats und Artefakte", "chat", c.titel || "Chat", () => {
      send({ type: "open_chat", id: c.id }); showView("chat");
    }, { rechts: "Chat", worte: "chat", zeit: c.geaendert || "" }));
    (lib && lib.entwuerfe || []).forEach((d) => add("Chats und Artefakte", "art", d.titel || (d.art !== "web" ? d.name : artTitel(d.name)), () => {
      if (d.art !== "web") { showView("chat"); vsEntwurf(d.name); } else artefaktOeffnen(d.name);
    }, { rechts: artTypName(d), typ: d.art !== "web" ? "fivem" : d.typ, worte: `artefakt ${artTypName(d)} ${d.name}`, zeit: d.geoeffnet || d.geaendert || "" }));
    add("Aktionen", "neu", "Neuer Chat", () => newChat(), { worte: "neu chat gespraech" });
    const NEU_TEXT = { dokument: "Neues Dokument", folien: "Neue Präsentation (Folien)", tabelle: "Neue Tabelle", design: "Neues Design",
      daten: "Neue Datenauswertung", whiteboard: "Neues Whiteboard" };
    Object.entries(ART_EINZELN).filter(([k]) => NEU_TEXT[k]).forEach(([k, t]) => add("Aktionen", "neu", NEU_TEXT[k], () => neuErstellen(k), { worte: `neu erstellen artefakt ${t}` }));
    add("Aktionen", "aus", "Alle Lichter aus", () => { send({ type: "home_alle", art: "licht", an: false }); hinweis("Alle Lichter aus"); }, { worte: "smart home licht aus" });
    add("Aktionen", "ansicht", "Szenen und Zeitpläne", () => homeTabOeffnen("szenen"), { worte: "smart home szene zeitplan timer" });
    [["chat", "Chat"], ["library", "Bibliothek"], ["plugins", "Plugins"], ["home", "Smart Home"]].forEach(([v, t]) =>
      add("Aktionen", "ansicht", `Zu ${t} wechseln`, () => showView(v), { worte: `ansicht oeffnen ${t}` }));
    Object.entries(SEK_TITEL).forEach(([k, t]) => add("Einstellungen", "einst", `Einstellungen › ${t}`, () => einstAuf(k), { worte: "einstellungen optionen" }));
    add("Einstellungen", "einst", "Was ist neu in Nova", () => wasIstNeu(), { worte: "changelog neuigkeiten update version aenderungen" });
    return out;
  }
  function palSuchen(q) {
    const alle = palEintraege(), worte = palNorm(q).split(/\s+/).filter(Boolean);
    const GRUPPEN = ["Smart Home", "Chats und Artefakte", "Aktionen", "Einstellungen"];
    let treffer;
    if (!worte.length) {
      const neu = (x) => [...x].sort((a, b) => String(b.zeit).localeCompare(String(a.zeit)));
      treffer = [...alle.filter((x) => x.ic === "szene").slice(0, 4), ...neu(alle.filter((x) => x.gruppe === "Chats und Artefakte")).slice(0, 5),
        ...alle.filter((x) => x.gruppe === "Aktionen").slice(0, 4)];
    } else {
      treffer = alle.map((x) => {
        const t = palNorm(x.titel), voll = t + " " + palNorm(x.worte);
        if (!worte.every((w) => voll.includes(w))) return null;
        const wert = t.startsWith(worte[0]) ? 0 : t.split(/\s+/).some((w) => w.startsWith(worte[0])) ? 1 : t.includes(worte[0]) ? 2 : 3;
        return { x, wert };
      }).filter(Boolean).sort((a, b) => a.wert - b.wert).map((t) => t.x);
      const proGruppe = {};
      treffer = treffer.filter((x) => (proGruppe[x.gruppe] = (proGruppe[x.gruppe] || 0) + 1) <= 6);
    }
    return GRUPPEN.flatMap((g) => treffer.filter((x) => x.gruppe === g));
  }
  function palIcon(x) {
    if (x.ic === "szene") return szSvg(x.sym, 18);
    if (x.ic === "art") return `<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">${ART_ICON[x.typ] || ART_ICON.app}</svg>`;
    return `<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">${PAL_IC[x.ic] || PAL_IC.ansicht}</svg>`;
  }
  function palRender() {
    const box = $("pal"); if (!box) return;
    const inp = box.querySelector("input"), ul = box.querySelector(".pal-liste");
    palListe = palSuchen(inp.value);
    palWahl = Math.min(palWahl, Math.max(0, palListe.length - 1));
    ul.innerHTML = "";
    let gruppe = "";
    palListe.forEach((x, i) => {
      if (x.gruppe !== gruppe) { gruppe = x.gruppe; const h = el("li", "pal-gr", gruppe); h.setAttribute("role", "presentation"); ul.appendChild(h); }
      const li = el("li", "pal-it" + (i === palWahl ? " an" : "")); li.id = "palO" + i; li.setAttribute("role", "option"); li.setAttribute("aria-selected", String(i === palWahl));
      const ic = el("span", "pal-ic" + (x.an ? " ein" : "")); ic.innerHTML = palIcon(x);
      li.append(ic, el("span", "pal-t", x.titel));
      if (x.rechts) li.appendChild(el("span", "pal-r" + (x.an ? " ein" : ""), x.rechts));
      if (i === palWahl) li.insertAdjacentHTML("beforeend", '<kbd class="pal-kbd">Enter</kbd>');
      li.addEventListener("mousemove", () => { if (palWahl !== i) { palWahl = i; palRender(); } });
      li.addEventListener("click", () => palLos(i));
      ul.appendChild(li);
    });
    if (!palListe.length) { const l = el("li", "pal-leer", "Nichts gefunden."); l.setAttribute("role", "presentation"); ul.appendChild(l); }
    inp.setAttribute("aria-activedescendant", palListe.length ? "palO" + palWahl : "");
    const an = ul.querySelector(".pal-it.an"); if (an) an.scrollIntoView({ block: "nearest" });
  }
  function palLos(i) { const x = palListe[i]; if (!x) return; palZu(false); x.los(); }
  function palZu(fokus = true) {
    const box = $("pal"); if (!box) return;
    box.remove(); if (fokus && palZu._vorher && palZu._vorher.focus) palZu._vorher.focus();
  }
  function palAuf() {
    if ($("pal")) { palZu(); return; }
    palZu._vorher = document.activeElement;
    if (!home) send({ type: "home" });
    send({ type: "szenen" });
    const hg = el("div", "pal-hg"); hg.id = "pal";
    const box = el("div", "pal"); box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true"); box.setAttribute("aria-label", "Befehlspalette");
    const kopf = el("div", "pal-kopf");
    kopf.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>';
    const inp = el("input"); inp.type = "text"; inp.placeholder = "Suchen oder Befehl – Geräte, Szenen, Chats, Artefakte, Einstellungen";
    inp.setAttribute("aria-label", "Suchen oder Befehl"); inp.setAttribute("role", "combobox"); inp.setAttribute("aria-expanded", "true");
    inp.setAttribute("aria-controls", "palListe"); inp.setAttribute("aria-autocomplete", "list"); inp.autocomplete = "off"; inp.spellcheck = false;
    kopf.append(inp, el("kbd", "pal-kbd", "Esc"));
    const ul = el("ul", "pal-liste"); ul.id = "palListe"; ul.setAttribute("role", "listbox"); ul.setAttribute("aria-label", "Treffer");
    const fuss = el("div", "pal-fuss");
    fuss.innerHTML = "<span><kbd>↑</kbd> <kbd>↓</kbd> wählen</span><span><kbd>Enter</kbd> ausführen</span><span><kbd>Strg</kbd>+<kbd>K</kbd> von überall</span>";
    box.append(kopf, ul, fuss); hg.appendChild(box); document.body.appendChild(hg);
    palWahl = 0;
    inp.addEventListener("input", () => { palWahl = 0; palRender(); });
    inp.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); palWahl = palListe.length ? (palWahl + 1) % palListe.length : 0; palRender(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); palWahl = palListe.length ? (palWahl - 1 + palListe.length) % palListe.length : 0; palRender(); }
      else if (e.key === "Enter") { e.preventDefault(); palLos(palWahl); }
      else if (e.key === "Escape") { e.preventDefault(); palZu(); }
      else if (e.key === "Tab") e.preventDefault();
    });
    hg.addEventListener("mousedown", (e) => { if (e.target === hg) palZu(); });
    palRender(); inp.focus();
  }
  function palTaste(e) {
    if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && (e.key === "k" || e.key === "K")) { e.preventDefault(); e.stopPropagation(); palAuf(); return; }
    if (e.key === "Escape" && $("pal")) { e.preventDefault(); e.stopPropagation(); palZu(); }   // auch wenn der Fokus nicht mehr im Suchfeld ist
  }
  addEventListener("keydown", palTaste, true);
  $("avFrame").addEventListener("load", () => { try { const w = $("avFrame").contentWindow; if (w && !w.__novaPal) { w.__novaPal = 1; w.addEventListener("keydown", palTaste, true); } } catch (e) { /* fremd */ } });

  // ============================================================ Dateien ablegen: passende Vorschläge
  const ANH_VORSCHLAG = {
    bild: [["Beschreiben", "Beschreibe, was auf dem Bild zu sehen ist."], ["Text herauslesen", "Lies den ganzen Text aus dem Bild heraus."],
      ["Als App nachbauen", "Baue diese Oberfläche als Web-App nach."]],
    tabelle: [["Auswerten", "Werte die Tabelle aus: Summen, Auffälligkeiten und die wichtigsten Erkenntnisse."],
      ["Als Tabelle übernehmen", "Übernimm die Daten als Tabelle-Artefakt."], ["Diagramm daraus", "Mach aus den Daten ein Daten-Artefakt mit Diagramm."]],
    dok: [["Zusammenfassen", "Fasse das Dokument kurz zusammen."], ["Wichtigste Punkte", "Liste die wichtigsten Punkte als Stichpunkte."],
      ["Beträge als Tabelle", "Übernimm alle Beträge, Daten und Posten daraus als Tabelle-Artefakt."]],
    code: [["Erklären", "Erkläre, was diese Datei macht."], ["Fehler suchen", "Prüfe die Datei auf Fehler und schlag Verbesserungen vor."]],
  };
  const anhArt = (a) => (a.bild ? "bild" : /\.(xlsx|xlsm|csv|tsv)$/i.test(a.name) ? "tabelle" : /\.(pdf|docx|pptx|txt|md|rtf)$/i.test(a.name) ? "dok" : "code");
  function anhVorschlaege() {
    let ul = $("anhVorschlag");
    if (!ul) { ul = el("ul", "anh-vs"); ul.id = "anhVorschlag"; ul.setAttribute("aria-label", "Vorschläge für die Datei"); $("anhListe").after(ul); }
    ul.innerHTML = "";
    const fertig = anhaenge.filter((a) => a.id && !a.fehler);
    ul.hidden = !fertig.length || anhaenge.length !== fertig.length;
    if (ul.hidden) return;
    const arten = [...new Set(fertig.map(anhArt))];
    let liste = arten.length === 1 ? ANH_VORSCHLAG[arten[0]] : [["Zusammenfassen", "Fasse die Dateien kurz zusammen."]];
    if (fertig.length > 1) liste = [...liste.slice(0, 2), ["Vergleichen", "Vergleiche die Dateien: Gemeinsamkeiten und Unterschiede."]];
    liste.forEach(([t, text]) => {
      const li = el("li"); const b = el("button", "anh-v", t); b.type = "button";
      b.addEventListener("click", () => { cmd.value = text; $("composer").requestSubmit(); });
      li.appendChild(b); ul.appendChild(li);
    });
    const li = el("li"); const b = el("button", "anh-v leise", "Frage dazu stellen"); b.type = "button";
    b.addEventListener("click", () => { cmd.focus(); cmd.placeholder = "Was willst du zur Datei wissen?"; });
    li.appendChild(b); ul.appendChild(li);
  }

  // ============================================================ Artefakt: Stelle anklicken und nur sie ändern
  let avWahl = null, avTeilLetzt = null, avNochmal = null;
  const AV_WAHL_CSS = "[data-nova-hover]{outline:2px dashed #8C96F2!important;outline-offset:3px!important;cursor:pointer!important}"
    + "[data-nova-auswahl]{outline:2px solid #4F5BD5!important;outline-offset:4px!important;background-color:rgba(79,91,213,.10)!important}";
  const AV_TAGNAME = { H1: "Überschrift", H2: "Überschrift", H3: "Überschrift", H4: "Überschrift", H5: "Überschrift", H6: "Überschrift",
    P: "Absatz", LI: "Stichpunkt", TD: "Zelle", TH: "Spaltenkopf", IMG: "Bild", BUTTON: "Knopf", A: "Link", TABLE: "Tabelle",
    TR: "Zeile", UL: "Liste", OL: "Liste", FIGURE: "Abbildung", BLOCKQUOTE: "Zitat", LABEL: "Beschriftung", INPUT: "Feld" };
  const avDoc = () => { try { return $("avFrame").contentDocument; } catch (e) { return null; } };
  const avWaehlt = () => $("avStelle").getAttribute("aria-pressed") === "true";
  function avZiel(t) {
    let z = t && t.nodeType === 1 ? t : t && t.parentElement;
    const doc = z && z.ownerDocument;
    while (z && /^(b|i|em|strong|span|small|sup|sub|mark|u|s|br|svg|path|g|circle|rect|line|polyline|polygon|tspan|text|use)$/i.test(z.tagName)
      && z.parentElement && z.parentElement !== doc.body) z = z.parentElement;
    if (!z || z === doc.body || z === doc.documentElement) return null;
    return z;
  }
  function avPfad(z) {
    const teile = [];
    for (let k = z, n = 0; k && k.nodeType === 1 && k.tagName !== "BODY" && n < 5; k = k.parentElement, n++) {
      let t = k.tagName.toLowerCase();
      if (k.id) { teile.unshift(`${t}#${k.id}`); break; }
      if (k.classList.length) t += "." + [...k.classList].filter((c) => !/^nova/.test(c)).slice(0, 2).join(".");
      const gleich = k.parentElement ? [...k.parentElement.children].filter((x) => x.tagName === k.tagName) : [];
      if (gleich.length > 1) t += `:nth-of-type(${gleich.indexOf(k) + 1})`;
      teile.unshift(t);
    }
    return teile.join(" > ");
  }
  function avStelleModus(an) {
    $("avStelle").setAttribute("aria-pressed", String(an));
    $("viewArtefakt").classList.toggle("waehlt", an);
    const doc = avDoc();
    if (!doc || !doc.body) return;
    if (an && !doc.getElementById("nova-wahl-css")) { const st = doc.createElement("style"); st.id = "nova-wahl-css"; st.textContent = AV_WAHL_CSS; (doc.head || doc.body).appendChild(st); }
    if (an && !doc.__novaWahl) {
      doc.__novaWahl = true;
      doc.addEventListener("mouseover", (e) => {
        if (!avWaehlt()) return;
        doc.querySelectorAll("[data-nova-hover]").forEach((x) => x.removeAttribute("data-nova-hover"));
        const z = avZiel(e.target); if (z) z.setAttribute("data-nova-hover", "");
      }, true);
      doc.addEventListener("click", (e) => {
        if (!avWaehlt()) return;
        e.preventDefault(); e.stopPropagation();
        const z = avZiel(e.target); if (z) avGewaehlt(z);
      }, true);
      doc.addEventListener("keydown", (e) => { if (e.key === "Escape" && avWaehlt()) { avStelleModus(false); avWunschZu(); } }, true);
    }
    if (!an) doc.querySelectorAll("[data-nova-hover]").forEach((x) => x.removeAttribute("data-nova-hover"));
    if (an) hinweis("Klick auf die Stelle, die sich ändern soll – Esc bricht ab");
  }
  function avGewaehlt(z) {
    const doc = z.ownerDocument;
    doc.querySelectorAll("[data-nova-auswahl],[data-nova-hover]").forEach((x) => { x.removeAttribute("data-nova-auswahl"); x.removeAttribute("data-nova-hover"); });
    const html = z.outerHTML;
    z.setAttribute("data-nova-auswahl", "");
    const text = (z.innerText || z.textContent || z.getAttribute("alt") || "").replace(/\s+/g, " ").trim();
    const art = AV_TAGNAME[z.tagName] || (z.tagName === "IMG" ? "Bild" : "Bereich");
    avWahl = { html: html.slice(0, 6000), text: text.slice(0, 400), pfad: avPfad(z),
      kurz: text ? `${art}: „${text.length > 48 ? text.slice(0, 46) + " …" : text}“` : art };
    avStelleModus(false);
    avWunschOeffnen(avWahl);
  }
  function avWunschZu() {
    const b = document.querySelector(".av-wunsch"); if (b) { if (b._zu) b._zu(); else b.remove(); }
    $("avAendern").setAttribute("aria-expanded", "false");
  }
  function avAuswahlWeg() { const doc = avDoc(); if (doc) doc.querySelectorAll("[data-nova-auswahl]").forEach((x) => x.removeAttribute("data-nova-auswahl")); avWahl = null; }
  // Der Änderungs-Dialog: ohne Auswahl für das ganze Artefakt (Umsetzung im Chat), mit Auswahl nur für diese Stelle
  function avWunschOeffnen(stelle, vorgabe = "") {
    avWunschZu();
    const box = el("div", "cmenu rbox av-wunsch"); box.setAttribute("role", "dialog"); box.setAttribute("aria-label", stelle ? "Diese Stelle ändern" : "Änderung wünschen");
    const ta = el("textarea"); ta.rows = 3; ta.maxLength = 2000; ta.value = vorgabe;
    ta.placeholder = stelle ? "Was soll sich hier ändern? z. B. „Kürzer“, „Erwähn die Vogelzüge“, „Rot statt Blau“" : "Was soll Nova ändern? z. B. „Mach die Überschriften größer“";
    ta.setAttribute("aria-label", stelle ? "Änderungswunsch für die ausgewählte Stelle" : "Änderungswunsch");
    const zeile = el("div", "rbtn");
    const ab = el("button", "", "Abbrechen"), ok = el("button", "pri", stelle ? "Ändern" : "Ändern lassen"); ab.type = ok.type = "button";
    const aussen = (ev) => { if (!box.contains(ev.target) && ev.target !== $("avAendern") && ev.target !== $("avStelle")) zu(); };
    const zu = () => { box.remove(); $("avAendern").setAttribute("aria-expanded", "false"); document.removeEventListener("mousedown", aussen, true); if (stelle && !box._wartet) avAuswahlWeg(); };
    box._zu = zu;
    const los = () => {
      const t = ta.value.trim(); if (!t) { ta.focus(); return; }
      const d = avDaten();
      if (!stelle) {
        send({ type: "artefakt_aendern", name: avName, text: t }); zu();
        avSchliessen(); showView("chat");
        if (d) vsNeuLaden({ pfad: "html/index.html", entwurf: d.name, folder: d.folder });
        hinweis("Nova ändert das Artefakt im Chat");
        return;
      }
      avTeilLetzt = { name: avName, text: t, auswahl: stelle };
      send({ type: "artefakt_teil", name: avName, text: t, auswahl: { html: stelle.html, text: stelle.text, pfad: stelle.pfad } });
      aufgabe("teil:" + avName, { titel: `Nova ändert „${d ? d.titel || artTitel(d.name) : avName}“`, text: "nur die ausgewählte Stelle" });
      box._wartet = true;
      box.innerHTML = "";
      const w = el("div", "av-w-warte"); w.setAttribute("role", "status");
      w.innerHTML = '<span class="aufg-dreh" aria-hidden="true"></span>';
      w.appendChild(el("span", "", "Nova ändert nur diese Stelle …"));
      box.appendChild(w);
    };
    ab.addEventListener("click", zu); ok.addEventListener("click", los);
    ta.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && (ev.ctrlKey || !ev.shiftKey)) { ev.preventDefault(); los(); } if (ev.key === "Escape") zu(); });
    zeile.append(ab, ok);
    box.appendChild(el("b", "", stelle ? "Diese Stelle ändern" : "Änderung wünschen"));
    if (stelle) box.appendChild(el("span", "av-chip", stelle.kurz));
    box.append(ta, zeile);
    if (!stelle) {
      const nur = el("button", "av-link", "Nur eine bestimmte Stelle ändern …"); nur.type = "button";
      nur.addEventListener("click", () => { zu(); avStelleModus(true); });
      box.appendChild(nur);
    }
    const r = (stelle ? $("avStelle") : $("avAendern")).getBoundingClientRect();
    platziere(box, Math.max(8, r.right - 360), r.bottom + 6);
    $("avAendern").setAttribute("aria-expanded", String(!stelle));
    document.addEventListener("mousedown", aussen, true);
    ta.focus();
  }
  function avTeilErgebnis(m) {
    aufgabeWeg("teil:" + m.name);
    const box = document.querySelector(".av-wunsch");
    const letzt = avTeilLetzt;
    if (!m.ok && m.weiter && letzt) {
      if (box) { box._wartet = false; box._zu(); }
      // keine eindeutige Stelle gefunden → wie bisher: Nova ändert das Artefakt im Chat
      const d = lib.entwuerfe.find((x) => x.name === m.name);
      send({ type: "artefakt_aendern", name: m.name, text: `Ändere nur diese Stelle („${(letzt.auswahl.text || "").slice(0, 200)}“): ${letzt.text}` });
      if (view === "artefakt" && avName === m.name) { avSchliessen(); showView("chat"); }
      if (d) vsNeuLaden({ pfad: "html/index.html", entwurf: d.name, folder: d.folder });
      hinweis("Die Stelle war nicht eindeutig – Nova ändert es im Chat");
      return;
    }
    if (!m.ok) { if (box) { box._wartet = false; box._zu(); } hinweis(m.fehler || "Die Änderung hat nicht geklappt"); return; }
    if (view === "artefakt" && avName === m.name) $("avFrame").src = avUrl(m.name) + "?v=" + Date.now();
    if (avVersAn) avVersLaden();
    const ziel = box || (() => { const b = el("div", "cmenu rbox av-wunsch"); b.setAttribute("role", "dialog"); b.setAttribute("aria-label", "Ergebnis der Änderung"); document.body.appendChild(b); const r = $("avStelle").getBoundingClientRect(); platziere(b, Math.max(8, r.right - 360), r.bottom + 6); return b; })();
    ziel._wartet = false; ziel.innerHTML = "";
    const kopf = el("b", "av-w-ok"); kopf.innerHTML = AUFG_HAKEN; kopf.appendChild(document.createTextNode("Nur diese Stelle geändert"));
    const diff = el("div", "av-diff");
    if (m.alt) diff.appendChild(el("del", "", m.alt));
    if (m.neu) diff.appendChild(el("ins", "", m.neu));
    const zeile = el("div", "rbtn");
    const passt = el("button", "pri", "Passt"), weg = el("button", "", "Rückgängig"), anders = el("button", "", "Andere Idee");
    passt.type = weg.type = anders.type = "button";
    const zu = () => { ziel.remove(); avWahl = null; };
    ziel._zu = zu;
    passt.addEventListener("click", zu);
    weg.addEventListener("click", () => { send({ type: "artefakt_version", name: m.name, id: m.version, rueckgaengig: true }); zu(); });
    anders.addEventListener("click", () => {
      if (!letzt) return zu();
      avNochmal = { ...letzt, text: `${letzt.text} (bitte anders als beim letzten Versuch${m.neu ? `: „${m.neu.slice(0, 160)}“` : ""})` };
      send({ type: "artefakt_version", name: m.name, id: m.version, rueckgaengig: true });
      ziel.innerHTML = ""; const w = el("div", "av-w-warte"); w.setAttribute("role", "status");
      w.innerHTML = '<span class="aufg-dreh" aria-hidden="true"></span>'; w.appendChild(el("span", "", "Nova probiert es anders …"));
      ziel.appendChild(w); ziel._wartet = true;
    });
    zeile.append(weg, anders, passt);
    ziel.append(kopf, diff, el("small", "av-w-rest", "Der Rest bleibt, wie er war."), zeile);
    passt.focus();
  }
  function avVersionOk(m) {
    if (!m.ok) { hinweis(m.fehler || "Wiederherstellen fehlgeschlagen"); return; }
    if (view === "artefakt" && avName === m.name) { avVersSicht = null; avVersHinweis(); $("avFrame").src = avUrl(m.name) + "?v=" + Date.now(); }
    if (avVersAn) avVersLaden();
    if (avNochmal && avNochmal.name === m.name) {
      const n = avNochmal; avNochmal = null; avTeilLetzt = n;
      send({ type: "artefakt_teil", name: n.name, text: n.text, auswahl: { html: n.auswahl.html, text: n.auswahl.text, pfad: n.auswahl.pfad } });
      aufgabe("teil:" + n.name, { titel: "Nova probiert es anders", text: "nur die ausgewählte Stelle" });
      return;
    }
    hinweis(m.rueckgaengig ? "Rückgängig gemacht" : "Stand wiederhergestellt – über „Versionen“ auch wieder zurück");
  }

  // ============================================================ Artefakt: Versionen ansehen und zurückholen
  let avVersAn = false, avVersDaten = null, avVersSicht = null;
  const avUhr = (iso) => new Date(iso).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  function avTag(iso) {
    const d = new Date(iso), h = new Date(), g = new Date(); g.setDate(h.getDate() - 1);
    if (d.toDateString() === h.toDateString()) return "Heute";
    if (d.toDateString() === g.toDateString()) return "Gestern";
    return d.toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long" });
  }
  async function avVersLaden() {
    const name = avName; if (!name) return;
    try { const r = await fetch(`/api/entwurf/${encodeURIComponent(name)}/versionen`); if (r.ok && avName === name) avVersDaten = await r.json(); }
    catch (e) { avVersDaten = { versionen: [] }; }
    avVersRender();
  }
  function avVersOeffnen(an) {
    avVersAn = an;
    $("avVersionen").setAttribute("aria-pressed", String(an));
    $("avVers").hidden = !an;
    document.querySelector(".av-buehne").classList.toggle("mit-vers", an);
    if (an) { avVersDaten = null; avVersRender(); avVersLaden(); }
    else if (avVersSicht) avVersZeigen(null);
  }
  function avVersRender() {
    const box = $("avVers"); if (!box || !avVersAn) return;
    box.innerHTML = "";
    const kopf = el("div", "avv-kopf");
    const zu = el("button", "av-ic"); zu.type = "button"; zu.setAttribute("aria-label", "Versionen schließen");
    zu.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';
    zu.addEventListener("click", () => { avVersOeffnen(false); $("avVersionen").focus(); });
    kopf.append(el("h2", "", "Versionen"), el("span", "avv-info", "automatisch gesichert"), zu);
    box.appendChild(kopf);
    if (!avVersDaten) { box.appendChild(el("p", "avv-leer", "Lade …")); return; }
    const liste = el("ul", "avv-liste");
    const punkt = (titel, unter, vid, aktuell) => {
      const li = el("li"); const b = el("button", "avv-v" + ((avVersSicht || null) === vid ? " an" : "")); b.type = "button";
      b.setAttribute("aria-pressed", String((avVersSicht || null) === vid));
      b.append(el("b", "", titel), el("span", "avv-u" + (aktuell ? " jetzt" : ""), unter));
      b.addEventListener("click", () => avVersZeigen(vid));
      li.appendChild(b); return li;
    };
    let tag = "";
    const kopfTag = (iso) => { const t = avTag(iso); if (t !== tag) { tag = t; const h = el("li", "avv-tag", t); h.setAttribute("role", "presentation"); liste.appendChild(h); } };
    if (avVersDaten.geaendert) { kopfTag(avVersDaten.geaendert); }
    liste.appendChild(punkt(avVersDaten.geaendert ? `${avUhr(avVersDaten.geaendert)} · Aktueller Stand` : "Aktueller Stand", "Aktuell", null, true));
    (avVersDaten.versionen || []).forEach((v) => {
      kopfTag(v.zeit);
      liste.appendChild(punkt(avUhr(v.zeit), v.grund ? `Stand vor: ${v.grund.length > 70 ? v.grund.slice(0, 68) + " …" : v.grund}` : "Gesicherter Stand", v.id));
    });
    box.appendChild(liste);
    if (!(avVersDaten.versionen || []).length) box.appendChild(el("p", "avv-leer", "Noch keine älteren Stände. Nova sichert vor jeder Änderung automatisch."));
    else box.appendChild(el("p", "avv-leer", "Wiederherstellen sichert den aktuellen Stand vorher – nichts geht verloren."));
  }
  function avVersHinweis() {
    const h = $("avVHinweis"), v = avVersSicht && avVersDaten && (avVersDaten.versionen || []).find((x) => x.id === avVersSicht);
    h.hidden = !v; h.innerHTML = "";
    if (!v) return;
    const t = el("span"); t.append("Du siehst den Stand von ", el("b", "", `${avTag(v.zeit) === "Heute" ? "" : avTag(v.zeit) + ", "}${avUhr(v.zeit)}`), " – nur ansehen, nichts ist verändert.");
    const hol = el("button", "tool e-klein pri", "Diesen Stand wiederherstellen"), zur = el("button", "tool e-klein", "Zurück zum aktuellen");
    hol.type = zur.type = "button";
    hol.addEventListener("click", () => { send({ type: "artefakt_version", name: avName, id: v.id }); hol.disabled = true; hol.textContent = "Stellt wieder her …"; });
    zur.addEventListener("click", () => avVersZeigen(null));
    h.append(t, hol, zur);
  }
  function avVersZeigen(vid) {
    if (!avName) return;
    if (vid && avWaehlt()) avStelleModus(false);
    avVersSicht = vid || null;
    $("avFrame").src = vid ? `/api/version/${encodeURIComponent(avName)}/${encodeURIComponent(vid)}/html/index.html?v=${Date.now()}` : avUrl(avName) + "?v=" + Date.now();
    $("avStelle").disabled = !!vid;
    avVersHinweis(); avVersRender();
  }
  // Tabellen-Helfer im Artefakt meldet: speichert / gespeichert / geht nicht
  let avStatusZeit = 0;
  addEventListener("message", (e) => {
    if (e.origin !== location.origin || !e.data || e.data.nova !== "tabelle") return;
    const ausAv = $("avFrame") && e.source === $("avFrame").contentWindow;
    const s = $("avStatus");
    if (e.data.status === "geht_nicht") { hinweis(e.data.text || "Diese Tabelle lässt sich hier nicht speichern"); if (ausAv) { s.textContent = "Nicht speicherbar"; s.className = "av-status warn"; } return; }
    if (!ausAv) { if (e.data.status === "fehler") hinweis("Tabelle nicht gespeichert: " + e.data.text); return; }
    clearTimeout(avStatusZeit);
    if (e.data.status === "speichert") { s.textContent = "Speichert …"; s.className = "av-status"; }
    else if (e.data.status === "gespeichert") {
      s.innerHTML = AUFG_HAKEN; s.appendChild(document.createTextNode("Gespeichert")); s.className = "av-status ok";
      if (avVersAn) avVersLaden();
    } else { s.textContent = "Nicht gespeichert"; s.className = "av-status warn"; hinweis("Tabelle nicht gespeichert: " + e.data.text); }
  });
  function avKomfortZurueck() {
    if (avWaehlt()) avStelleModus(false);
    avWunschZu(); avWahl = null;
    if (avVersAn) { avVersAn = false; $("avVersionen").setAttribute("aria-pressed", "false"); $("avVers").hidden = true; document.querySelector(".av-buehne").classList.remove("mit-vers"); }
    avVersSicht = null; $("avVHinweis").hidden = true; $("avStelle").disabled = false;
    $("avStatus").textContent = ""; $("avStatus").className = "av-status";
  }
  $("avStelle").addEventListener("click", (e) => { e.stopPropagation(); if (avWaehlt()) { avStelleModus(false); return; } avWunschZu(); avStelleModus(true); });
  $("avVersionen").addEventListener("click", () => avVersOeffnen(!avVersAn));
  addEventListener("keydown", (e) => { if (e.key === "Escape" && view === "artefakt" && avWaehlt()) { avStelleModus(false); } });

  // ============================================================ Smart Home: Szenen und Zeitpläne
  let szDaten = null, szWartet = false, szFehler = false;
  const SZ_IC = {
    film: '<rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8 21h8"/>',
    mond: '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
    sonne: '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4"/>',
    haus: '<path d="M4 11l8-7 8 7v9H4z"/><path d="M10 20v-5h4v5"/>',
    licht: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
    kaffee: '<path d="M5 9h11v5a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5z"/><path d="M16 10h1.5a2.5 2.5 0 0 1 0 5H16M8 3v3M11 3v3"/>',
    party: '<path d="M4 20l5-14 9 9z"/><path d="M14 4v2M18 6l-1.5 1.5M20 10h-2"/>',
    buch: '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 19V5"/>',
  };
  const SZ_NAME = { film: "Film", mond: "Nacht", sonne: "Morgen", haus: "Unterwegs", licht: "Licht", kaffee: "Kaffee", party: "Feier", buch: "Lesen" };
  const szSvg = (k, g = 22) => `<svg width="${g}" height="${g}" viewBox="0 0 24 24" aria-hidden="true">${SZ_IC[k] || SZ_IC.licht}</svg>`;
  const szSchaltbar = () => ((home && home.geraete) || []).filter((e) => !e.messgeraet && !istPV(e));
  function szText(s) {
    const a = s.aktionen || [];
    if (a.length <= 2) return a.map((x) => `${x.name} ${x.an ? (x.helligkeit ? x.helligkeit + " %" : "an") : "aus"}`).join(", ");
    const an = a.filter((x) => x.an).length;
    return `${a.length} Geräte · ${an} an, ${a.length - an} aus`;
  }
  function homeTabOeffnen(t) {
    showView("home");
    const b = document.querySelector(`#homeTabs [data-tab="${t}"]`); if (b) b.click();
  }
  function szRender() {
    if (view !== "home" || homeTab !== "szenen") return;
    const grid = $("szGrid"); grid.innerHTML = "";
    const sz = (szDaten && szDaten.szenen) || [];
    if (!szDaten) grid.appendChild(el("p", "sz-leer", "Lade …"));
    else if (!sz.length) grid.appendChild(el("p", "sz-leer", "Noch keine Szene. Eine Szene schaltet mehrere Geräte mit einem Klick – z. B. „Filmabend“: Licht gedimmt, Fernseher an."));
    sz.forEach((s) => {
      const k = el("div", "sz-k");
      const b = el("button", "sz-start"); b.type = "button"; b.innerHTML = szSvg(s.symbol);
      b.append(el("b", "", s.name), el("span", "", szText(s)));
      b.setAttribute("aria-label", `Szene ${s.name} starten: ${szText(s)}`);
      b.addEventListener("click", () => {
        send({ type: "szene_starten", id: s.id }); k.classList.add("laeuft"); hinweis(`Szene „${s.name}“ startet …`);
        setTimeout(() => k.classList.remove("laeuft"), 1600);
      });
      const m = el("button", "sz-mehr"); m.type = "button"; m.innerHTML = DOTS;
      m.setAttribute("aria-label", `Szene ${s.name}: weitere Aktionen`); m.setAttribute("aria-haspopup", "menu"); m.setAttribute("aria-expanded", "false");
      m.addEventListener("click", (e) => {
        e.stopPropagation();
        vsDropdown(m, (menuEl) => {
          eintrag(menuEl, "Bearbeiten", "", () => { menuZu(false); szEditor(s); });
          eintrag(menuEl, "Löschen", "", (bt) => {
            if (!bt.classList.contains("sure")) { bt.classList.add("sure"); bt.querySelector(".ml").textContent = "Wirklich löschen?"; return; }
            menuZu(false); send({ type: "szene_loeschen", id: s.id }); hinweis(`Szene „${s.name}“ gelöscht`);
          }, { cls: "rot" });
        });
      });
      k.append(b, m); grid.appendChild(k);
    });
    zpRender();
  }
  function szFormular(box, titel, inhalt, speichern) {
    box.hidden = false; box.innerHTML = "";
    const f = el("form", "sz-form"); f.setAttribute("aria-label", titel); f.noValidate = true;
    f.appendChild(el("h3", "", titel));
    inhalt(f);
    const z = el("div", "sz-fbtn");
    const ab = el("button", "tool", "Abbrechen"), ok = el("button", "tool pri", "Speichern"); ab.type = "button"; ok.type = "submit";
    ab.addEventListener("click", () => { box.hidden = true; box.innerHTML = ""; });
    z.append(ab, ok); f.appendChild(z);
    f.addEventListener("submit", (e) => { e.preventDefault(); if (speichern() !== false) { szWartet = true; szFehler = false; } });
    f.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); box.hidden = true; box.innerHTML = ""; } });
    box.appendChild(f);
    const erstes = f.querySelector("input,select"); if (erstes) erstes.focus();
    box.scrollIntoView({ block: "nearest" });
  }
  let szEditAktuell = null;
  function szEditor(s) {
    szEditAktuell = s || null;
    $("zpEditor").hidden = true;
    const zeilen = []; let name, sym = (s && s.symbol) || "licht";
    szFormular($("szEditor"), s ? `Szene „${s.name}“ bearbeiten` : "Neue Szene", (f) => {
      const nl = el("label", "sz-feld"); nl.appendChild(el("span", "", "Name"));
      name = el("input"); name.maxLength = 40; name.value = s ? s.name : ""; name.placeholder = "z. B. Filmabend"; nl.appendChild(name);
      const sf = el("fieldset", "sz-sym"); sf.appendChild(el("legend", "", "Symbol"));
      Object.keys(SZ_IC).forEach((k) => {
        const b = el("button", "sz-symb"); b.type = "button"; b.innerHTML = szSvg(k, 20); b.title = SZ_NAME[k];
        b.setAttribute("aria-label", SZ_NAME[k]); b.setAttribute("aria-pressed", String(k === sym));
        b.addEventListener("click", () => { sym = k; sf.querySelectorAll(".sz-symb").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); });
        sf.appendChild(b);
      });
      const kopf = el("div", "sz-feld-r"); kopf.append(nl, sf);
      const gl = el("fieldset", "sz-geraete"); gl.appendChild(el("legend", "", "Welche Geräte – und wie?"));
      const geraete = szSchaltbar();
      if (!geraete.length) gl.appendChild(el("p", "sz-leer", home ? "Keine schaltbaren Geräte gefunden." : "Lade Geräte …"));
      geraete.forEach((e) => {
        const alt = s && (s.aktionen || []).find((a) => a.key === e.key || a.name === e.name);
        const z = el("div", "sz-gz"), id = "szg" + e.id;
        const cb = el("input"); cb.type = "checkbox"; cb.id = id; cb.checked = !!alt;
        const lab = el("label", "", e.name); lab.htmlFor = id;
        const t = el("span", "sz-gn"); t.append(lab, el("small", "", e.raum || ""));
        const wahl = el("select"); wahl.setAttribute("aria-label", `${e.name}: an oder aus`);
        [["an", "An"], ["aus", "Aus"]].forEach(([v, tx]) => { const o = el("option", "", tx); o.value = v; wahl.appendChild(o); });
        wahl.value = alt && !alt.an ? "aus" : "an";
        let hell = null; const hw = el("span", "sz-hw");
        if (e.dimmbar) {
          hell = el("input"); hell.type = "range"; hell.min = "1"; hell.max = "100"; hell.value = String((alt && alt.helligkeit) || e.helligkeit || 100);
          hell.setAttribute("aria-label", `${e.name}: Helligkeit`); hw.textContent = hell.value + " %";
          hell.addEventListener("input", () => { hw.textContent = hell.value + " %"; });
        }
        const sync = () => { z.classList.toggle("aus", !cb.checked); wahl.disabled = !cb.checked; if (hell) hell.disabled = !cb.checked || wahl.value !== "an"; };
        cb.addEventListener("change", sync); wahl.addEventListener("change", sync);
        z.append(cb, t, wahl); if (hell) z.append(hell, hw);
        gl.appendChild(z); sync(); zeilen.push({ e, cb, wahl, hell, hw, sync });
      });
      const jetzt = el("button", "tool e-klein", "Aktuellen Zustand übernehmen"); jetzt.type = "button";
      jetzt.title = "Setzt jedes Gerät auf das, was es gerade ist – praktisch: erst alles einstellen, dann speichern";
      jetzt.addEventListener("click", () => zeilen.forEach((r) => {
        r.cb.checked = true; r.wahl.value = r.e.an ? "an" : "aus";
        if (r.hell && r.e.helligkeit) { r.hell.value = String(r.e.helligkeit); r.hw.textContent = r.e.helligkeit + " %"; }
        r.sync();
      }));
      if (geraete.length) gl.appendChild(jetzt);
      f.append(kopf, gl);
    }, () => {
      const n = name.value.trim();
      if (!n) { hinweis("Bitte einen Namen eingeben"); name.focus(); return false; }
      const aktionen = zeilen.filter((r) => r.cb.checked).map((r) => ({ key: r.e.key, name: r.e.name, an: r.wahl.value === "an",
        helligkeit: r.hell && r.wahl.value === "an" ? +r.hell.value : null }));
      if (!aktionen.length) { hinweis("Wähle mindestens ein Gerät"); return false; }
      send({ type: "szene_setzen", id: s ? s.id : null, name: n, symbol: sym, aktionen });
      return true;
    });
  }
  const zpWann = (iso) => {
    const d = new Date(iso), h = new Date(), mo = new Date(); mo.setDate(h.getDate() + 1);
    const uhr = d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
    if (d.toDateString() === h.toDateString()) return `heute ${uhr}`;
    if (d.toDateString() === mo.toDateString()) return `morgen ${uhr}`;
    return d.toLocaleDateString("de-DE", { weekday: "short", day: "numeric", month: "short" }) + " " + uhr;
  };
  function zpRender() {
    const box = $("zpListe"); box.innerHTML = "";
    const zp = (szDaten && szDaten.zeitplaene) || [];
    if (szDaten && !zp.length) box.appendChild(el("p", "sz-leer", "Noch kein Zeitplan. Ein Zeitplan startet eine Szene oder schaltet ein Gerät – z. B. werktags um 7 die Kaffeemaschine."));
    zp.forEach((z) => {
      const aktiv = z.aktiv !== false;
      const r = el("div", "zp-z" + (aktiv ? "" : " pausiert"));
      const t = el("span", "zp-t");
      t.append(el("span", "", z.text), el("small", "", `${z.tage_text} · ${aktiv ? (z.naechster ? "nächstes Mal " + zpWann(z.naechster) : "–") : "pausiert"}`));
      const sw = el("button", "zp-sw"); sw.type = "button"; sw.setAttribute("role", "switch"); sw.setAttribute("aria-checked", String(aktiv));
      sw.setAttribute("aria-label", `Zeitplan ${z.zeit_text}: ${z.text}`);
      sw.addEventListener("click", () => { z.aktiv = !aktiv; send({ type: "zeitplan_aktiv", id: z.id, aktiv: z.aktiv }); zpRender(); });
      const m = el("button", "sz-mehr"); m.type = "button"; m.innerHTML = DOTS;
      m.setAttribute("aria-label", `Zeitplan ${z.zeit_text}: weitere Aktionen`); m.setAttribute("aria-haspopup", "menu"); m.setAttribute("aria-expanded", "false");
      m.addEventListener("click", (e) => {
        e.stopPropagation();
        vsDropdown(m, (menuEl) => {
          eintrag(menuEl, "Bearbeiten", "", () => { menuZu(false); zpEditor(z); });
          eintrag(menuEl, "Löschen", "", (bt) => {
            if (!bt.classList.contains("sure")) { bt.classList.add("sure"); bt.querySelector(".ml").textContent = "Wirklich löschen?"; return; }
            menuZu(false); send({ type: "zeitplan_loeschen", id: z.id }); hinweis("Zeitplan gelöscht");
          }, { cls: "rot" });
        });
      });
      r.append(el("b", "zp-zeit", z.zeit_text), t, sw, m); box.appendChild(r);
    });
  }
  function zpEditor(z) {
    $("szEditor").hidden = true;
    let art, uhr, versatz, wahl; const tage = new Set(z ? z.tage : [0, 1, 2, 3, 4]);
    szFormular($("zpEditor"), z ? "Zeitplan bearbeiten" : "Neuer Zeitplan", (f) => {
      const wann = el("div", "sz-feld-r");
      const al = el("label", "sz-feld"); al.appendChild(el("span", "", "Wann"));
      art = el("select"); [["uhr", "Uhrzeit"], ["sonnenaufgang", "Sonnenaufgang"], ["sonnenuntergang", "Sonnenuntergang"]].forEach(([v, t]) => { const o = el("option", "", t); o.value = v; art.appendChild(o); });
      art.value = z && /^sonnen/.test(z.zeit) ? z.zeit : "uhr"; al.appendChild(art);
      const ul = el("label", "sz-feld"); ul.appendChild(el("span", "", "Uhrzeit"));
      uhr = el("input"); uhr.type = "time"; uhr.value = z && !/^sonnen/.test(z.zeit) ? z.zeit : "07:00"; ul.appendChild(uhr);
      const vl = el("label", "sz-feld"); vl.appendChild(el("span", "", "Verschieben"));
      versatz = el("select");
      [[-60, "1 Std. früher"], [-30, "30 min früher"], [-15, "15 min früher"], [0, "genau dann"], [15, "15 min später"], [30, "30 min später"], [60, "1 Std. später"]]
        .forEach(([v, t]) => { const o = el("option", "", t); o.value = String(v); versatz.appendChild(o); });
      versatz.value = String((z && z.versatz) || 0); vl.appendChild(versatz);
      const sync = () => { ul.hidden = art.value !== "uhr"; vl.hidden = art.value === "uhr"; };
      art.addEventListener("change", sync); sync();
      wann.append(al, ul, vl);
      const tf = el("fieldset", "zp-tage"); tf.appendChild(el("legend", "", "An welchen Tagen"));
      const knoepfe = [];
      ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"].forEach((t, i) => {
        const b = el("button", "zp-tag", t); b.type = "button"; b.setAttribute("aria-pressed", String(tage.has(i)));
        b.setAttribute("aria-label", ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"][i]);
        b.addEventListener("click", () => { if (tage.has(i)) tage.delete(i); else tage.add(i); b.setAttribute("aria-pressed", String(tage.has(i))); });
        knoepfe.push(b); tf.appendChild(b);
      });
      const setze = (l) => { tage.clear(); l.forEach((i) => tage.add(i)); knoepfe.forEach((b, i) => b.setAttribute("aria-pressed", String(tage.has(i)))); };
      [["Täglich", [0, 1, 2, 3, 4, 5, 6]], ["Mo–Fr", [0, 1, 2, 3, 4]], ["Wochenende", [5, 6]]].forEach(([t, l]) => {
        const b = el("button", "zp-schnell", t); b.type = "button"; b.addEventListener("click", () => setze(l)); tf.appendChild(b);
      });
      const wl = el("label", "sz-feld sz-breit"); wl.appendChild(el("span", "", "Was passiert"));
      wahl = el("select");
      const gs = el("optgroup"); gs.label = "Szene starten";
      ((szDaten && szDaten.szenen) || []).forEach((s) => { const o = el("option", "", s.name); o.value = "s:" + s.id; gs.appendChild(o); });
      if (gs.children.length) wahl.appendChild(gs);
      [["an", "Gerät einschalten"], ["aus", "Gerät ausschalten"]].forEach(([a, t]) => {
        const g = el("optgroup"); g.label = t;
        szSchaltbar().forEach((e) => { const o = el("option", "", `${e.name} ${a === "an" ? "an" : "aus"}`); o.value = `${a}:${e.key}`; g.appendChild(o); });
        if (g.children.length) wahl.appendChild(g);
      });
      if (z) {
        const zi = z.ziel || {};
        wahl.value = zi.szene ? "s:" + zi.szene : `${zi.an ? "an" : "aus"}:${zi.key}`;
      }
      wl.appendChild(wahl);
      f.append(wann, tf, wl);
    }, () => {
      if (!tage.size) { hinweis("Wähle mindestens einen Tag"); return false; }
      if (!wahl.value) { hinweis("Wähle eine Szene oder ein Gerät"); return false; }
      const [a, rest] = [wahl.value.slice(0, wahl.value.indexOf(":")), wahl.value.slice(wahl.value.indexOf(":") + 1)];
      const e = szSchaltbar().find((x) => x.key === rest);
      const ziel = a === "s" ? { szene: rest } : { key: rest, name: e ? e.name : "", an: a === "an" };
      send({ type: "zeitplan_setzen", zeitplan: { id: z ? z.id : null, zeit: art.value === "uhr" ? uhr.value : art.value,
        versatz: +versatz.value, tage: [...tage], ziel } });
      return true;
    });
  }
  function szNachricht(m) {
    if (m.type === "szenen_fehler") { szFehler = true; hinweis(m.text); return; }
    szDaten = m;
    if (szWartet) { if (!szFehler) { $("szEditor").hidden = true; $("zpEditor").hidden = true; $("szEditor").innerHTML = ""; $("zpEditor").innerHTML = ""; hinweis("Gespeichert"); } szWartet = false; szFehler = false; }
    szRender();
    if ($("pal")) palRender();
  }
  $("szNeu").addEventListener("click", () => szEditor(null));
  $("zpNeu").addEventListener("click", () => zpEditor(null));

  // ============================================================ Was ist neu (CHANGELOG.md)
  function wnInline(t) {
    const f = document.createDocumentFragment();
    String(t).split(/(\*\*[^*]+\*\*|`[^`]+`)/).forEach((x) => {
      if (/^\*\*[^*]+\*\*$/.test(x)) f.appendChild(el("b", "", x.slice(2, -2)));
      else if (/^`[^`]+`$/.test(x)) f.appendChild(el("code", "", x.slice(1, -1)));
      else if (x) f.appendChild(document.createTextNode(x));
    });
    return f;
  }
  function wnInhalt(text) {
    const box = el("div", "wn-inhalt"); let ul = null;
    text.split(/\r?\n/).forEach((z) => {
      if (/^#\s/.test(z)) { ul = null; return; }                       // Titel steht schon im Kopf
      let m;
      if ((m = /^##\s+(.*)$/.exec(z))) { ul = null; const h = el("h3", "wn-v"); h.appendChild(wnInline(m[1])); box.appendChild(h); }
      else if ((m = /^###\s+(.*)$/.exec(z))) { ul = null; const h = el("h4", "wn-g"); h.appendChild(wnInline(m[1])); box.appendChild(h); }
      else if ((m = /^\s*[-*]\s+(.*)$/.exec(z))) { if (!ul) { ul = el("ul"); box.appendChild(ul); } const li = el("li"); li.appendChild(wnInline(m[1])); ul.appendChild(li); }
      else if (z.trim()) { ul = null; const p = el("p"); p.appendChild(wnInline(z.trim())); box.appendChild(p); }
    });
    return box;
  }
  async function wasIstNeu() {
    if ($("wasNeu")) return;
    let d;
    try { d = await (await fetch("/api/changelog", { cache: "no-store" })).json(); } catch (e) { hinweis("Änderungsliste nicht erreichbar"); return; }
    if (!d.text) { hinweis("Keine Änderungsliste vorhanden"); return; }
    const vorher = document.activeElement;
    const hg = el("div", "wn-hg"); hg.id = "wasNeu";
    const dlg = el("div", "wn-dlg"); dlg.setAttribute("role", "dialog"); dlg.setAttribute("aria-modal", "true"); dlg.setAttribute("aria-labelledby", "wnTitel");
    const kopf = el("div", "wn-kopf"), h = el("h2", "", "Was ist neu"); h.id = "wnTitel";
    const zu = el("button", "wn-zu"); zu.type = "button"; zu.setAttribute("aria-label", "Schließen");
    zu.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';
    kopf.append(h, d.version ? el("span", "wn-ist", `Installiert: Version ${d.version}`) : "", zu);
    dlg.append(kopf, wnInhalt(d.text)); hg.appendChild(dlg); document.body.appendChild(hg);
    const schliessen = () => { hg.remove(); removeEventListener("keydown", taste, true); if (vorher && vorher.focus) vorher.focus(); };
    const taste = (e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); schliessen(); } };
    addEventListener("keydown", taste, true);
    zu.addEventListener("click", schliessen);
    hg.addEventListener("mousedown", (e) => { if (e.target === hg) schliessen(); });
    zu.focus();
    if (d.version) { try { localStorage.setItem("nova_version_gesehen", d.version); } catch (e) { /* egal */ } verKnopf(d.version, false); }
  }
  // Versionsknopf unten links (neben den Einstellungen); Punkt = Neuerungen noch nicht angesehen
  function verKnopf(version, neu) {
    const b = $("verBtn"); if (!b || !version) return;
    b.hidden = false; b.textContent = "v" + version;
    b.classList.toggle("neu", !!neu);
    const z = $("einstBtn"); z.classList.toggle("neu", !!neu);    // Punkt auch am Zahnrad, bis „Was ist neu“ angesehen wurde
    z.setAttribute("aria-label", neu ? `Einstellungen – Neuerungen in Version ${version}` : "Einstellungen");
    b.setAttribute("aria-label", `Nova-Version ${version}${neu ? " – Neuerungen ansehen" : " – Was ist neu"}`);
  }
  $("verBtn").addEventListener("click", () => wasIstNeu());
  // Nach einem Update einmal Bescheid sagen (bei Neuinstallation nicht)
  fetch("/api/changelog", { cache: "no-store" }).then((r) => r.json()).then((d) => {
    if (!d.version) return;
    let alt = null; try { alt = localStorage.getItem("nova_version_gesehen"); } catch (e) { verKnopf(d.version, false); return; }
    if (!alt) { try { localStorage.setItem("nova_version_gesehen", d.version); } catch (e) { /* egal */ } verKnopf(d.version, false); return; }
    const neu = alt !== d.version && !!d.text;
    verKnopf(d.version, neu);
    if (neu) hinweis(`Nova ist jetzt Version ${d.version}`, "Was ist neu", wasIstNeu);
  }).catch(() => {});

  greeting();
  connect();
  cmd.focus();
})();
