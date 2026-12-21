/* =====================================================================
   NARCO NATION – UI-Kit  (narco_ui.js)
   Kleine Helfer für NUI-Menüs. Wird vor script.js geladen.
     nn.vorschau        true außerhalb von FiveM (Jarvis-Vorschau, Browser)
     nn.post(name, d)   NUI-Callback an client.lua (RegisterNUICallback)
     nn.on(action, fn)  Nachricht aus client.lua (SendNUIMessage({action=...}))
     nn.open()/close()  Menü zeigen/verstecken – Esc schließt automatisch
     nn.money(n)        12500 -> "12.500 $"
     nn.toast(t, typ)   Benachrichtigung (typ: success|error|info)
     nn.icon(name)      SVG-Icon als HTML-Text
     nn.esc(text)       Text sicher in HTML einsetzen
     nn.demo(fn)        fn nur in der Vorschau ausführen (Beispieldaten)
   ===================================================================== */
(function () {
  const vorschau = typeof GetParentResourceName !== "function";
  const resource = vorschau ? "vorschau" : GetParentResourceName();
  const handler = {};
  let onClose = null;

  const ICONS = {
    close: '<path d="M6 6l12 12M18 6L6 18"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    minus: '<path d="M5 12h14"/>',
    cart: '<path d="M3 4h2.5l2.2 11h10.6l2-8H6.4"/><circle cx="9" cy="19.5" r="1.4"/><circle cx="17" cy="19.5" r="1.4"/>',
    bag: '<path d="M5 8h14l-1.2 12H6.2z"/><path d="M9 8V6.5a3 3 0 0 1 6 0V8"/>',
    money: '<rect x="2.5" y="6" width="19" height="12" rx="2"/><circle cx="12" cy="12" r="2.6"/><path d="M6 9.5v5M18 9.5v5"/>',
    wallet: '<path d="M4 7h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a1 1 0 0 1-1-1z"/><path d="M4 7l11-3v3M16 13.5h2"/>',
    box: '<path d="M3.5 7.5L12 3l8.5 4.5v9L12 21l-8.5-4.5z"/><path d="M3.5 7.5L12 12l8.5-4.5M12 12v9"/>',
    user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14a6.5 6.5 0 0 1 3.5 6"/>',
    car: '<path d="M4 16v-4l2-5h12l2 5v4"/><path d="M3 16h18v3H3z"/><circle cx="7.5" cy="16" r="1.5"/><circle cx="16.5" cy="16" r="1.5"/>',
    key: '<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M17 6l3 3M15 8l2 2"/>',
    lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    shield: '<path d="M12 3l8 3v6c0 4.5-3.4 8.2-8 9-4.6-.8-8-4.5-8-9V6z"/>',
    star: '<path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    map: '<path d="M9 4L3 6.5v13L9 17l6 2.5 6-2.5v-13L15 6.5z"/><path d="M9 4v13M15 6.5v13"/>',
    pin: '<path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
    phone: '<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18.5h2"/>',
    leaf: '<path d="M5 19c0-8 5-14 15-14 0 10-6 15-14 15"/><path d="M5 19l8-8"/>',
    pill: '<rect x="3" y="8.5" width="18" height="7" rx="3.5" transform="rotate(-35 12 12)"/><path d="M9.5 8.3l5 7.4"/>',
    flask: '<path d="M9 3h6M10 3v6l-5.5 9.5A1.7 1.7 0 0 0 6 21h12a1.7 1.7 0 0 0 1.5-2.5L14 9V3"/><path d="M7.5 15h9"/>',
    gun: '<path d="M3 8h17v4h-7l-1 2h-3l-1 5H5l1-7H3z"/>',
    warning: '<path d="M12 3.5l9.5 16.5h-19z"/><path d="M12 10v4.5M12 17.5v.01"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.5v.01"/>',
    trash: '<path d="M4 7h16M9 7V4h6v3M6.5 7l1 13h9l1-13"/>',
    settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
    search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
    back: '<path d="M19 12H5M11 6l-6 6 6 6"/>',
    truck: '<path d="M2.5 6h11v10h-11zM13.5 9.5h4l3 3.5V16h-7"/><circle cx="6.5" cy="17.5" r="1.8"/><circle cx="17" cy="17.5" r="1.8"/>',
    house: '<path d="M3.5 11L12 4l8.5 7"/><path d="M5.5 9.5V20h13V9.5"/><path d="M10 20v-5h4v5"/>',
    briefcase: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V5h6v2M3 12.5h18"/>',
  };

  const nn = {
    vorschau,
    resource,
    post(name, data) {
      if (vorschau) { console.log("[NUI → client]", name, data || {}); return Promise.resolve({ ok: true }); }
      return fetch(`https://${resource}/${name}`, {
        method: "POST",
        headers: { "Content-Type": "application/json; charset=UTF-8" },
        body: JSON.stringify(data || {}),
      }).then((r) => r.json()).catch(() => ({}));
    },
    on(action, fn) { handler[action] = fn; },
    open(sel) { const r = document.querySelector(sel || ".nn-root"); if (r) r.classList.add("is-open"); },
    close(senden = true) {
      document.querySelectorAll(".nn-root.is-open").forEach((r) => r.classList.remove("is-open"));
      if (onClose) onClose();
      if (senden) nn.post("close");
    },
    onClose(fn) { onClose = fn; },
    money(n, waehrung = "$") {
      return Math.round(Number(n) || 0).toLocaleString("de-DE") + " " + waehrung;
    },
    esc(t) { return String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); },
    icon(name, cls = "") { return `<svg class="nn-ic ${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ICONS.box}</svg>`; },
    toast(text, typ = "info", ms = 3500) {
      let box = document.querySelector(".nn-toasts");
      if (!box) { box = document.createElement("div"); box.className = "nn-toasts"; document.body.appendChild(box); }
      const t = document.createElement("div");
      t.className = "nn-toast nn-toast--" + typ;
      const ic = typ === "success" ? "check" : typ === "error" ? "warning" : "info";
      t.innerHTML = nn.icon(ic) + "<span></span>";
      t.querySelector("span").textContent = text;
      box.appendChild(t);
      setTimeout(() => { t.classList.add("is-weg"); setTimeout(() => t.remove(), 300); }, ms);
    },
    demo(fn) { if (vorschau) document.addEventListener("DOMContentLoaded", () => setTimeout(fn, 0)); },
  };

  window.addEventListener("message", (e) => {
    const d = e.data || {};
    if (d.action === "close") { nn.close(false); return; }
    if (d.action && handler[d.action]) handler[d.action](d);
  });
  document.addEventListener("keydown", (e) => {
    if ((e.key === "Escape" || e.key === "Backspace") && document.querySelector(".nn-root.is-open")) {
      if (e.key === "Backspace" && /INPUT|TEXTAREA/.test(document.activeElement.tagName)) return;
      e.preventDefault(); nn.close();
    }
  });
  // Icons per Attribut: <span data-icon="cart"></span>
  document.addEventListener("DOMContentLoaded", () => {
    if (vorschau) document.body.classList.add("nn-vorschau");
    document.querySelectorAll("[data-icon]").forEach((el) => { el.innerHTML = nn.icon(el.dataset.icon); });
  });
  window.nn = nn;
})();
