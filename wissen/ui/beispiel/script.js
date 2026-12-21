// Zustand
let daten = { kategorien: [], waren: [], bargeld: 0, schwarzgeld: 0 };
let kategorie = null;
const korb = {}; // name -> menge

// Daten von client.lua: SendNUIMessage({ action = "oeffnen", kategorien = {...}, waren = {...}, ... })
nn.on("oeffnen", (d) => {
  daten = d;
  kategorie = d.kategorien[0]?.id || null;
  for (const k in korb) delete korb[k];
  zeichnen();
  nn.open();
});

function zeichnen() {
  document.getElementById("bargeld").textContent = nn.money(daten.bargeld);
  document.getElementById("schwarzgeld").textContent = nn.money(daten.schwarzgeld);

  const tabs = document.getElementById("tabs");
  tabs.innerHTML = daten.kategorien.map((k) =>
    `<button class="nn-tab ${k.id === kategorie ? "is-active" : ""}" data-id="${nn.esc(k.id)}">${nn.esc(k.label)}</button>`).join("");
  tabs.querySelectorAll(".nn-tab").forEach((b) => b.onclick = () => { kategorie = b.dataset.id; zeichnen(); });

  const waren = daten.waren.filter((w) => w.kategorie === kategorie);
  const liste = document.getElementById("liste");
  liste.innerHTML = waren.length ? waren.map((w) => `
    <div class="nn-item ${korb[w.name] ? "is-active" : ""}" data-name="${nn.esc(w.name)}">
      <div class="nn-item__icon">${nn.icon(w.icon || "box")}</div>
      <div class="nn-item__text">
        <span class="nn-item__title">${nn.esc(w.label)}</span>
        <span class="nn-item__meta">${nn.esc(w.info || "")}</span>
      </div>
      <div class="nn-item__end">
        <span class="nn-money preis">${nn.money(w.preis)}</span>
        <div class="nn-qty">
          <button data-d="-1">${nn.icon("minus")}</button>
          <input value="${korb[w.name] || 0}" readonly>
          <button data-d="1">${nn.icon("plus")}</button>
        </div>
      </div>
    </div>`).join("") : `<div class="nn-empty">Hier gibt es gerade nichts.</div>`;

  liste.querySelectorAll(".nn-item").forEach((el) => {
    el.querySelectorAll("[data-d]").forEach((b) => b.onclick = (e) => {
      e.stopPropagation();
      const n = Math.max(0, (korb[el.dataset.name] || 0) + Number(b.dataset.d));
      if (n) korb[el.dataset.name] = n; else delete korb[el.dataset.name];
      zeichnen();
    });
  });

  const summe = daten.waren.reduce((s, w) => s + (korb[w.name] || 0) * w.preis, 0);
  document.getElementById("summe").textContent = nn.money(summe);
  document.getElementById("kaufen").disabled = summe === 0;
}

document.getElementById("schliessen").onclick = () => nn.close();
document.getElementById("leeren").onclick = () => { for (const k in korb) delete korb[k]; zeichnen(); };
document.getElementById("kaufen").onclick = async () => {
  const res = await nn.post("kaufen", { korb });   // Server prüft Preise und Geld selbst!
  if (res.ok) { nn.toast("Ware übergeben.", "success"); nn.close(); }
  else nn.toast(res.grund || "Kauf abgelehnt.", "error");
};

// Nur in der Jarvis-Vorschau: Beispieldaten
nn.demo(() => window.postMessage({
  action: "oeffnen", bargeld: 8450, schwarzgeld: 23900,
  kategorien: [{ id: "werkzeug", label: "Werkzeug" }, { id: "chemie", label: "Chemie" }, { id: "papiere", label: "Papiere" }],
  waren: [
    { name: "dietrich", label: "Dietrich", info: "Für einfache Schlösser", preis: 450, kategorie: "werkzeug", icon: "key" },
    { name: "bolzenschneider", label: "Bolzenschneider", info: "Zäune und Ketten", preis: 1200, kategorie: "werkzeug", icon: "settings" },
    { name: "funkgeraet", label: "Funkgerät", info: "Verschlüsselt", preis: 2500, kategorie: "werkzeug", icon: "phone" },
    { name: "aceton", label: "Aceton", info: "5 Liter Kanister", preis: 300, kategorie: "chemie", icon: "flask" },
    { name: "ausweis", label: "Gefälschter Ausweis", info: "Sieht echt aus", preis: 5000, kategorie: "papiere", icon: "user" },
  ],
}, "*"));
