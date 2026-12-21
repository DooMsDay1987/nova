# NARCO NATION UI-KIT – Kurzreferenz

Dateien im Ordner html/ (Kit-Dateien legt Jarvis selbst hinein – NICHT schreiben):
  narco_ui.css  narco_ui.js
Du schreibst NUR: html/index.html, html/style.css (kleine Ergänzungen), html/script.js

index.html lädt immer in dieser Reihenfolge:
  <link rel="stylesheet" href="narco_ui.css"> <link rel="stylesheet" href="style.css">
  ... Inhalt ...
  <script src="narco_ui.js"></script> <script src="script.js"></script>

## Aufbau
<div class="nn-root nn-root--right">        Position: --center | --right | --left | --bottom
  <div class="nn-panel">                     Breite: nn-panel--sm (360) | normal (460) | --lg (720) | --xl (980)
    <div class="nn-head">
      <div class="nn-head__icon" data-icon="bag"></div>      (optional)
      <div class="nn-head__text"><div class="nn-eyebrow">Ort/Kategorie</div><h1 class="nn-title">Titel</h1><p class="nn-sub">Untertitel</p></div>
      <button class="nn-close" id="schliessen" data-icon="close"></button>
    </div>
    <div class="nn-body"> ... </div>         scrollt selbst, Abstand zwischen Teilen automatisch
    <div class="nn-foot nn-foot--split"> ... Buttons ... </div>
  </div>
</div>

## Bausteine
Abschnitt   <div class="nn-section"><div class="nn-section__title">Titel</div>...</div>
Zeile       <div class="nn-row">...</div>  <span class="nn-spacer"></span> schiebt nach rechts
Buttons     nn-btn + nn-btn--primary (Hauptaktion, max. 1 pro Panel) | --success | --danger | --ghost | --sm | --icon | --block
Liste       <div class="nn-list"><div class="nn-item [is-active]"><div class="nn-item__icon">ICON</div>
              <div class="nn-item__text"><span class="nn-item__title">Name</span><span class="nn-item__meta">Info</span></div>
              <div class="nn-item__end">Preis/Badge/Buttons</div></div></div>
Karten      <div class="nn-grid"><div class="nn-card [is-active]"><div class="nn-card__img">ICON/Bild</div>
              <span class="nn-card__title">Name</span><span class="nn-card__meta">Info</span><span class="nn-money">60 $</span></div></div>
Tabs        <div class="nn-tabs"><button class="nn-tab is-active">A</button><button class="nn-tab">B</button></div>
Formular    <div class="nn-field"><label class="nn-label">Name</label><input class="nn-input"><span class="nn-hint">Hinweis</span></div>
            nn-select (select) | nn-textarea | <label class="nn-check"><input type="checkbox">Text</label> | <input type="range" class="nn-range">
Menge       <div class="nn-qty"><button data-d="-1">−</button><input value="1" readonly><button data-d="1">+</button></div>
Werte       <div class="nn-stats"><div class="nn-stat"><span class="nn-stat__label">Kasse</span><span class="nn-stat__value [nn-stat__value--green|--red|--gold]">…</span></div></div>
Geld        <span class="nn-money">12.500 $</span>  (--black rot für Schwarzgeld, --lg groß)
Badge       <span class="nn-badge nn-badge--gold|--green|--red|--blue">VIP</span>
Fortschritt <div class="nn-progress" style="--p:64%"><div class="nn-progress__bar"></div></div>  (--green | --red)
Hinweisbox  <div class="nn-alert [nn-alert--red|--green]"><span data-icon="warning"></span>Text</div>
Tasten      <div class="nn-keys"><span><span class="nn-kbd">E</span>Auswählen</span><span><span class="nn-kbd">ESC</span>Schließen</span></div>
Leer        <div class="nn-empty">Keine Einträge.</div>
Trenner     <div class="nn-divider"></div>     Textfarben: nn-muted, nn-gold

## Icons
Statisch: <span data-icon="NAME"></span>   In JS: nn.icon("NAME")
close check plus minus cart bag money wallet box user users car key lock shield star clock map pin phone
leaf pill flask gun warning info trash settings search arrow back truck house briefcase

## JavaScript (narco_ui.js stellt `nn` bereit)
nn.on("oeffnen", (d) => { ...zeichnen...; nn.open(); })   Daten aus client.lua (SendNUIMessage({action="oeffnen", ...}))
nn.post("kaufen", {...}).then((res) => ...)               an client.lua (RegisterNUICallback('kaufen', ...))
nn.close()                                                 schließt + meldet 'close' an client.lua (Esc macht das automatisch)
nn.money(12500) -> "12.500 $"   nn.esc(text)   nn.toast("Text", "success"|"error"|"info")
nn.demo(() => window.postMessage({action:"oeffnen", ...Beispieldaten...}, "*"))   NUR für die Vorschau in Jarvis

## Regeln
- Keine eigenen Farben, Schriften, Schatten oder Rundungen erfinden – alles kommt aus dem Kit (var(--nn-...)).
- style.css nur für Layout-Feinheiten (Breiten, Höhen, Spalten). Meist reichen 0–10 Zeilen.
- Texte auf Deutsch, Titel kurz. Eine Hauptaktion (nn-btn--primary) pro Panel.
- Immer nn.demo(...) mit realistischen Beispieldaten, damit die Vorschau etwas zeigt.
- Werte vom Spieler werden auf dem Server geprüft – die UI zeigt nur an und schickt Wünsche.
- Benutzertexte immer mit nn.esc(...) einsetzen.
