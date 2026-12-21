/* Jarvis-Vorschau für echte FiveM-NUIs.
   Im Spiel blendet sich ein Menü erst ein, wenn der Client per SendNUIMessage z.B. {action: 'open'} schickt.
   In der Vorschau passiert das nie – darum bleibt die Seite weiß. Dieses Skript schickt die passenden
   Nachrichten selbst (die Namen hat Jarvis vorher aus den Scripts gelesen) und blendet notfalls
   versteckte Bereiche ein. Eingebaute Demo-Modi (z.B. "if (!GetParentResourceName)") bleiben unberührt. */
(function () {
  "use strict";
  const AKTIONEN = Array.isArray(window.__JARVIS_NUI_AKTIONEN) ? window.__JARVIS_NUI_AKTIONEN : [];
  const SCHLUESSEL = window.__JARVIS_NUI_SCHLUESSEL || "action";
  // automatisch probiert werden nur "Öffnen"-artige Nachrichten
  const AUTO = AKTIONEN.filter((a) => /open|show|toggle|display|menu|ui|start|enable/i.test(a) && !/close|hide/i.test(a));
  let leiste = null;

  // Ist schon etwas Sinnvolles zu sehen? (die eigene Leiste zählt nicht)
  function sichtbar() {
    const alle = document.body ? document.body.querySelectorAll("*") : [];
    let n = 0;
    for (const e of alle) {
      if (++n > 4000) break;
      if (leiste && leiste.contains(e)) continue;
      if (/^(SCRIPT|STYLE|LINK|META|TEMPLATE|BR)$/.test(e.tagName)) continue;
      const r = e.getBoundingClientRect();
      if (r.width * r.height < 2000 || r.bottom < 0 || r.right < 0) continue;
      const s = getComputedStyle(e);
      if (s.visibility === "hidden" || +s.opacity < 0.05 || s.display === "none") continue;
      const hatInhalt = (e.innerText || "").trim().length > 0 || s.backgroundImage !== "none" ||
        (s.backgroundColor && !/rgba\(0, 0, 0, 0\)|transparent/.test(s.backgroundColor)) || e.tagName === "IMG" || e.tagName === "CANVAS";
      if (hatInhalt) return true;
    }
    return false;
  }

  function senden(name) {
    const nachricht = { [SCHLUESSEL]: name, type: name, show: true, display: true, visible: true, open: true,
                        status: true, data: {}, payload: {}, items: [], list: [] };
    try { window.postMessage(nachricht, "*"); } catch (e) { /* egal */ }
  }

  // Letzter Ausweg: typische "versteckt"-Klassen und display:none auf den obersten Ebenen entfernen
  function aufdecken() {
    const ebenen = [...document.body.children].flatMap((e) => [e, ...e.children]);
    ebenen.forEach((e) => {
      if (leiste && leiste.contains(e)) return;
      if (/^(SCRIPT|STYLE|LINK|TEMPLATE)$/.test(e.tagName)) return;
      ["hidden", "hide", "d-none", "invisible", "closed", "is-hidden"].forEach((k) => e.classList.remove(k));
      if (e.hidden) e.hidden = false;
      const s = getComputedStyle(e);
      if (s.display === "none") e.style.display = "block";
      if (s.visibility === "hidden") e.style.visibility = "visible";
      if (+s.opacity < 0.05) e.style.opacity = "1";
    });
  }

  function leisteBauen(info) {
    leiste = document.createElement("div");
    leiste.setAttribute("style", "position:fixed;left:10px;bottom:10px;z-index:2147483647;display:flex;flex-wrap:wrap;gap:6px;" +
      "align-items:center;max-width:calc(100% - 20px);padding:7px 9px;border-radius:10px;background:rgba(20,20,22,.86);" +
      "color:#eee;font:12px/1.3 system-ui,Segoe UI,sans-serif;box-shadow:0 4px 18px rgba(0,0,0,.35)");
    const t = document.createElement("span");
    t.textContent = "Jarvis-Vorschau: " + info;
    t.style.marginRight = "4px";
    leiste.appendChild(t);
    AKTIONEN.slice(0, 12).forEach((a) => {
      const b = document.createElement("button");
      b.textContent = a;
      b.title = "Nachricht {" + SCHLUESSEL + ": '" + a + "'} an die UI schicken";
      b.setAttribute("style", "border:0;border-radius:6px;padding:4px 8px;background:#3a3a40;color:#fff;font:inherit;cursor:pointer");
      b.onclick = () => senden(a);
      leiste.appendChild(b);
    });
    const zu = document.createElement("button");
    zu.textContent = "×";
    zu.title = "Leiste ausblenden";
    zu.setAttribute("style", "border:0;background:none;color:#aaa;font-size:15px;cursor:pointer;padding:0 4px");
    zu.onclick = () => leiste.remove();
    leiste.appendChild(zu);
    document.body.appendChild(leiste);
  }

  function los() {
    if (sichtbar()) return;                                  // Demo-Modus der UI hat schon etwas gezeigt
    let i = 0;
    const naechste = () => {
      if (sichtbar()) { leisteBauen("geöffnet mit '" + AUTO[i - 1] + "'"); return; }
      if (i < AUTO.length && i < 6) { senden(AUTO[i++]); setTimeout(naechste, 350); return; }
      aufdecken();
      leisteBauen(sichtbar() ? "versteckte Bereiche eingeblendet (ohne Spieldaten)" : "die UI wartet auf Daten aus dem Spiel");
    };
    naechste();
  }

  // Jarvis-Design-Ansicht fragt: "Welches Element liegt an diesem Punkt?" (für Markierungen)
  function beschreiben(e) {
    if (!e || e === document.body || e === document.documentElement || (leiste && leiste.contains(e))) return null;
    let s = e.tagName.toLowerCase();
    if (e.id) s += "#" + e.id;
    const k = [...e.classList].slice(0, 3);
    if (k.length) s += "." + k.join(".");
    const txt = (e.innerText || e.value || e.alt || "").trim().replace(/\s+/g, " ").slice(0, 50);
    let p = e.parentElement, kette = [];
    while (p && p !== document.body && kette.length < 2) {
      kette.unshift(p.id ? "#" + p.id : p.classList.length ? "." + p.classList[0] : p.tagName.toLowerCase());
      p = p.parentElement;
    }
    return (kette.length ? kette.join(" > ") + " > " : "") + s + (txt ? " (\"" + txt + "\")" : "");
  }
  window.addEventListener("message", (e) => {
    const d = e.data;
    if (!d || d.__jarvis !== "elemente") return;
    const elemente = (d.punkte || []).map(([x, y]) => beschreiben(document.elementFromPoint(x, y)));
    try { parent.postMessage({ __jarvis: "elemente_antwort", id: d.id, elemente }, "*"); } catch (x) { /* egal */ }
  });

  // ================================================================ Design-Modus (Elemente auswählen, verschieben, Stile setzen)
  // Die Design-Ansicht von Nova schickt {__jarvis: "design", an: true, regeln}. Dann wählt ein Klick ein Element aus
  // (statt die UI zu bedienen – Alt+Klick bedient sie weiter), Ziehen verschiebt es (translate), und alle Anpassungen
  // werden als Inline-Stile mit !important gesetzt. Die gespeicherte nova_design.css wird dabei abgeschaltet, damit
  // Rückgängig sauber funktioniert – die Ansicht schickt immer den kompletten Stand.
  const D = { an: false, regeln: {}, gesperrt: [], gesetzt: new Map(), wahl: null, zieh: null, hoverRaf: 0 };
  const melden = (d) => { try { parent.postMessage(Object.assign({ __jarvis: "" }, d), "*"); } catch (x) { /* egal */ } };
  const eigen = (e) => !e || e === document.body || e === document.documentElement || (leiste && leiste.contains(e));
  const esc = (s) => (window.CSS && CSS.escape) ? CSS.escape(s) : String(s).replace(/[^\w-]/g, "\\$&");

  function selVon(e) {
    const teile = [];
    let x = e;
    while (x && x !== document.body && x !== document.documentElement) {
      if (x.id && document.querySelectorAll("#" + esc(x.id)).length === 1) { teile.unshift("#" + esc(x.id)); return teile.join(" > "); }
      const klasse = [...x.classList].find((k) => /^[a-z][\w-]*$/i.test(k) && document.querySelectorAll("." + esc(k)).length === 1);
      if (klasse) { teile.unshift("." + esc(klasse)); return teile.join(" > "); }
      const p = x.parentElement;
      if (!p) break;
      teile.unshift(x.tagName.toLowerCase() + ":nth-child(" + ([...p.children].indexOf(x) + 1) + ")");
      x = p;
    }
    teile.unshift("body");
    return teile.join(" > ");
  }
  const finde = (sel) => { try { return document.querySelector(sel); } catch (x) { return null; } };
  function kurzname(e) {
    let s = e.tagName.toLowerCase();
    if (e.id) s += "#" + e.id; else if (e.classList.length) s += "." + e.classList[0];
    const t = (e.innerText || e.value || e.alt || "").trim().replace(/\s+/g, " ").slice(0, 34);
    return { name: s, text: t };
  }
  const rect = (e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; };
  const STIL = ["width", "height", "display", "position", "flexDirection", "flexWrap", "justifyContent", "alignItems", "gap",
    "paddingTop", "paddingRight", "paddingBottom", "paddingLeft", "marginTop", "marginRight", "marginBottom", "marginLeft",
    "backgroundColor", "backgroundImage", "opacity", "borderTopLeftRadius", "borderTopStyle", "borderTopWidth", "borderTopColor",
    "color", "fontSize", "fontWeight", "textAlign", "translate"];
  function info(e) {
    if (!e || !e.isConnected) return null;
    const cs = getComputedStyle(e), stil = {};
    STIL.forEach((k) => { stil[k] = cs[k]; });
    const sel = selVon(e);
    const eltern = [];
    for (let p = e.parentElement; p && p !== document.documentElement && eltern.length < 6; p = p.parentElement) {
      eltern.unshift(Object.assign({ sel: selVon(p) }, kurzname(p)));
      if (p === document.body) break;
    }
    const kinder = [...e.children].filter((k) => !/^(SCRIPT|STYLE|LINK|META|TEMPLATE|BR)$/.test(k.tagName) && !eigen(k))
      .slice(0, 30).map((k) => Object.assign({ sel: selVon(k), anzahl: k.children.length }, kurzname(k)));
    return Object.assign({ sel, rect: rect(e), stil, eltern, kinder, html: e.outerHTML.slice(0, 6000),
                           gesperrt: D.gesperrt.includes(sel), anzahl: e.children.length }, kurzname(e));
  }
  function anwenden() {
    // erst alles zurücknehmen, was wir gesetzt haben, dann den vollständigen Stand setzen
    D.gesetzt.forEach((props, e) => props.forEach((p) => e.style.removeProperty(p)));
    D.gesetzt.clear();
    Object.entries(D.regeln || {}).forEach(([sel, props]) => {
      const e = finde(sel);
      if (!e) return;
      const liste = [];
      Object.entries(props || {}).forEach(([p, v]) => { if (v !== "" && v != null) { e.style.setProperty(p, String(v), "important"); liste.push(p); } });
      D.gesetzt.set(e, liste);
    });
  }
  function designCss(aus) {
    document.querySelectorAll('link[href*="nova_design.css"]').forEach((l) => { l.disabled = aus; });
  }
  function waehlen(e) {
    D.wahl = e || null;
    melden({ __jarvis: "auswahl", info: e ? info(e) : null });
  }
  const neuMelden = () => { if (D.wahl) melden({ __jarvis: "auswahl", info: info(D.wahl), still: true }); };

  window.addEventListener("message", (ev) => {
    const d = ev.data;
    if (!d || ev.source !== parent) return;
    if (d.__jarvis === "design") {
      D.an = !!d.an; D.regeln = d.regeln || {}; D.gesperrt = d.gesperrt || [];
      designCss(D.an); anwenden();
      if (!D.an) { D.wahl = null; melden({ __jarvis: "hover", rect: null }); }
      melden({ __jarvis: "design_bereit" });
    } else if (d.__jarvis === "regeln") {
      D.regeln = d.regeln || {}; if (d.gesperrt) D.gesperrt = d.gesperrt;
      anwenden(); requestAnimationFrame(neuMelden);
    } else if (d.__jarvis === "waehle") {
      waehlen(d.sel ? finde(d.sel) : null);
    } else if (d.__jarvis === "elementAn") {
      const e = document.elementFromPoint(d.x, d.y);
      waehlen(eigen(e) ? null : e);
    }
  });

  // Klicks im Design-Modus abfangen (Alt+Klick bedient die UI)
  const fangen = (ev) => { if (D.an && !ev.altKey) { ev.preventDefault(); ev.stopImmediatePropagation(); } };
  ["click", "dblclick", "mousedown", "mouseup", "contextmenu", "auxclick"].forEach((t) => window.addEventListener(t, fangen, true));
  const tx = (e) => {   // aktuelle Verschiebung aus unserer Regel lesen
    const r = (D.regeln[selVon(e)] || {}).translate || "";
    const m = /(-?[\d.]+)px\s+(-?[\d.]+)px/.exec(r);
    return m ? [+m[1], +m[2]] : [0, 0];
  };
  window.addEventListener("pointerdown", (ev) => {
    if (!D.an || ev.altKey || ev.button !== 0) return;
    ev.preventDefault(); ev.stopImmediatePropagation();
    const e = document.elementFromPoint(ev.clientX, ev.clientY);
    if (eigen(e)) { waehlen(null); return; }
    // Klick in das schon gewählte Element (oder eins seiner Kinder) zieht das gewählte – sonst neu wählen
    const ziel = D.wahl && D.wahl.contains(e) ? D.wahl : e;
    if (ziel !== D.wahl) waehlen(ziel);
    const sel = selVon(ziel);
    if (D.gesperrt.includes(sel)) return;
    D.zieh = { e: ziel, sel, sx: ev.clientX, sy: ev.clientY, start: tx(ziel), bewegt: false };
    try { document.documentElement.setPointerCapture(ev.pointerId); } catch (x) { /* egal */ }
  }, true);
  window.addEventListener("pointermove", (ev) => {
    if (!D.an) return;
    if (D.zieh) {
      const z = D.zieh, dx = ev.clientX - z.sx, dy = ev.clientY - z.sy;
      if (!z.bewegt && Math.abs(dx) + Math.abs(dy) < 4) return;
      z.bewegt = true;
      const wert = Math.round(z.start[0] + dx) + "px " + Math.round(z.start[1] + dy) + "px";
      z.e.style.setProperty("translate", wert, "important");
      melden({ __jarvis: "bewegt", sel: z.sel, translate: wert, fertig: false, rect: rect(z.e) });
      return;
    }
    if (D.hoverRaf) return;
    const x = ev.clientX, y = ev.clientY;
    D.hoverRaf = requestAnimationFrame(() => {
      D.hoverRaf = 0;
      const e = document.elementFromPoint(x, y);
      melden(eigen(e) || e === D.wahl ? { __jarvis: "hover", rect: null } : Object.assign({ __jarvis: "hover", rect: rect(e) }, kurzname(e)));
    });
  }, true);
  const loslassen = () => {
    if (!D.zieh) return;
    const z = D.zieh; D.zieh = null;
    if (z.bewegt) melden({ __jarvis: "bewegt", sel: z.sel, translate: z.e.style.getPropertyValue("translate"), fertig: true });
  };
  window.addEventListener("pointerup", loslassen, true);
  window.addEventListener("pointercancel", loslassen, true);
  document.addEventListener("mouseleave", () => { if (D.an) melden({ __jarvis: "hover", rect: null }); });
  // Tasten im Design-Modus an die Ansicht weitergeben (der Fokus liegt nach einem Klick hier im Rahmen)
  window.addEventListener("keydown", (ev) => {
    if (!D.an) return;
    const t = ev.target;
    if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)) && !ev.ctrlKey) return;
    ev.preventDefault(); ev.stopImmediatePropagation();
    melden({ __jarvis: "taste", key: ev.key, ctrl: ev.ctrlKey || ev.metaKey, shift: ev.shiftKey, repeat: ev.repeat });
  }, true);
  window.addEventListener("keyup", (ev) => { if (D.an) melden({ __jarvis: "taste_hoch", key: ev.key }); }, true);
  // Layout ändert sich (Fenster, Animation, Schriften) → Auswahlrahmen nachziehen
  window.addEventListener("resize", neuMelden);
  setInterval(() => { if (D.an && D.wahl && !D.zieh) neuMelden(); }, 1500);

  if (document.readyState === "complete") setTimeout(los, 700);
  else window.addEventListener("load", () => setTimeout(los, 700));
})();
