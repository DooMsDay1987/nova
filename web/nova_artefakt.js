// Nova-Helfer für Artefakte (wird beim Anzeigen eingebunden, steht nicht in den Dateien des Artefakts):
// 1. Summen-, Durchschnitts- und Anzahl-Zeilen in Tabellen richtig berechnen (auch „1.240,00 €“, „25,00“).
// 2. Was du in Tabellen-Zellen tippst, wird gespeichert – nach dem Neustart und im Excel-Export ist es noch da.
(function () {
  "use strict";
  if (window.__novaArtefakt) return;
  window.__novaArtefakt = true;
  const teile = location.pathname.split("/");                 // /api/roh/<name>/html/index.html
  if (teile[1] !== "api" || teile[2] !== "roh" || !teile[3]) return;
  const NAME = decodeURIComponent(teile[3]);
  const melden = (status, text) => { try { parent.postMessage({ nova: "tabelle", status, text: text || "" }, location.origin); } catch (e) { /* allein geöffnet */ } };

  // ---------------------------------------------------------------- Zahlen
  function zahl(t) {
    let s = String(t || "").replace(/[\s\u00a0\u202f]/g, "").replace(/[€$£%]|EUR|USD|CHF|kWh|kW|Wh|W|h|Std\.?|Stk\.?|x/gi, "");
    s = s.replace(/^\+/, "").replace(/[−–]/g, "-");
    if (!s) return NaN;
    if (/^-?\d{1,3}(\.\d{3})+(,\d+)?$/.test(s) || /^-?\d+,\d+$/.test(s)) s = s.replace(/\./g, "").replace(",", ".");
    else if (/^-?\d{1,3}(,\d{3})+(\.\d+)?$/.test(s)) s = s.replace(/,/g, "");
    else if (!/^-?\d+(\.\d+)?$/.test(s)) return NaN;
    const n = parseFloat(s);
    return Number.isFinite(n) ? n : NaN;
  }
  const stellen = (t) => { const m = String(t).match(/[.,](\d+)\s*\D*$/); return m && !/^\d{3}$/.test(m[1]) ? m[1].length : 0; };
  const format = (n, nk) => n.toLocaleString("de-DE", { minimumFractionDigits: nk, maximumFractionDigits: nk });
  const LABEL = /^\s*(summe|gesamt(summe|betrag)?|insgesamt|total|zwischensumme|durchschnitt|mittelwert|schnitt|ø|average|avg|sum|anzahl|count|minimum|maximum|min|max)\b/i;
  const art = (l) => (/durch|mittel|schnitt|ø|aver|avg/i.test(l) ? "avg" : /anzahl|count/i.test(l) ? "anz" : /^\s*min/i.test(l) ? "min" : /^\s*max/i.test(l) ? "max" : "sum");

  // Zeilen einer Tabelle als Raster (colspan beachtet): [{tr, zellen: [{td, spalte}]}]
  function raster(tab) {
    return [...tab.rows].map((tr) => {
      let sp = 0;
      return { tr, zellen: [...tr.cells].map((td) => { const z = { td, spalte: sp }; sp += td.colSpan || 1; return z; }) };
    });
  }
  const zellText = (td) => (td.innerText || td.textContent || "").trim();

  function rechnen() {
    document.querySelectorAll("table").forEach((tab) => {
      const zeilen = raster(tab);
      const istLabel = (z) => { const erste = z.zellen.find((c) => zellText(c.td)); return erste && LABEL.test(zellText(erste.td)) ? erste : null; };
      const daten = zeilen.filter((z) => !istLabel(z) && z.tr.parentElement.tagName !== "THEAD" && z.zellen.some((c) => c.td.tagName === "TD"));
      zeilen.forEach((z) => {
        const lab = istLabel(z); if (!lab) return;
        const wie = art(zellText(lab.td));
        z.zellen.forEach((c) => {
          if (c === lab || c.spalte < lab.spalte + (lab.td.colSpan || 1)) return;
          const jetzt = zellText(c.td);
          if (jetzt && !/^[-–—]$/.test(jetzt) && Number.isNaN(zahl(jetzt))) return;     // z. B. „€“ – nicht anfassen
          const texte = daten.map((r) => r.zellen.find((x) => x.spalte === c.spalte && (x.td.colSpan || 1) === 1)).filter(Boolean).map((x) => zellText(x.td)).filter(Boolean);
          const werte = texte.map(zahl).filter((n) => !Number.isNaN(n));
          if (!werte.length || werte.length < texte.length / 2) return;
          let n;
          if (wie === "anz") n = werte.length;
          else if (wie === "avg") n = werte.reduce((a, b) => a + b, 0) / werte.length;
          else if (wie === "min") n = Math.min(...werte);
          else if (wie === "max") n = Math.max(...werte);
          else n = werte.reduce((a, b) => a + b, 0);
          let nk = wie === "anz" ? 0 : Math.max(0, ...texte.map(stellen));
          if (wie === "avg" && nk === 0 && !Number.isInteger(n)) nk = 2;
          const einheit = /€/.test(jetzt) || (jetzt === "" && texte.some((t) => /€/.test(t))) ? " €" : /%/.test(jetzt) ? " %" : "";
          const neu = format(n, nk) + (wie === "anz" ? "" : einheit);
          if (jetzt !== neu) c.td.textContent = neu;
        });
      });
    });
  }

  // ---------------------------------------------------------------- Speichern
  const stand = () => [...document.querySelectorAll("table")].map((t) => {
    const k = t.cloneNode(true);
    k.querySelectorAll("[data-nova-auswahl]").forEach((x) => x.removeAttribute("data-nova-auswahl"));
    return k.outerHTML;
  });
  let zuletzt = "", benutzt = 0, timer = 0, aus = false;
  function planen() {
    if (aus || Date.now() - benutzt > 4000) return;           // nur nach echter Bedienung, nie bei Live-Daten
    clearTimeout(timer);
    timer = setTimeout(speichern, 900);
  }
  async function speichern() {
    const t = stand(), sig = t.join("\n");
    if (!t.length || sig === zuletzt) return;
    melden("speichert");
    try {
      const r = await fetch(`/api/entwurf/${encodeURIComponent(NAME)}/tabellen`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tabellen: t }),
      });
      const j = await r.json().catch(() => ({}));
      if (r.status === 409) { aus = true; melden("geht_nicht", j.fehler); return; }
      if (!r.ok) throw new Error(j.fehler || r.status);
      zuletzt = sig; melden("gespeichert");
    } catch (e) { melden("fehler", String(e.message || e)); }
  }

  function start() {
    if (!document.querySelector("table")) return;
    rechnen();
    zuletzt = stand().join("\n");
    const bedient = () => { benutzt = Date.now(); };
    ["input", "keydown", "click", "paste", "cut", "drop"].forEach((ev) => document.addEventListener(ev, bedient, true));
    document.addEventListener("input", (e) => {
      if (!e.target.closest || !e.target.closest("table")) return;
      setTimeout(() => { rechnen(); planen(); }, 0);   // nach dem Skript der Seite – unsere Summe gewinnt
    });
    new MutationObserver(() => { if (Date.now() - benutzt < 4000) setTimeout(() => { rechnen(); planen(); }, 0); })
      .observe(document.body, { childList: true, subtree: true });
  }
  // nach den Skripten der Seite (die bauen Tabellen oft erst bei DOMContentLoaded)
  if (document.readyState === "complete") setTimeout(start, 50);
  else addEventListener("load", () => setTimeout(start, 50));
})();
