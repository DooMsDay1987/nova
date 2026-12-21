"""Weitere Export-Formate für Artefakte – passend zur Art:

- Tabelle / Daten: Excel (.xlsx), CSV (Semikolon, für deutsches Excel) und JSON
- Folien: PowerPoint (.pptx) und PDF mit einer Folie pro Seite
- Design: Bild (.png)

Die Artefakte sind Webseiten, deren Inhalt oft erst JavaScript aufbaut (Tabellen, Diagramme, Folien).
Darum wird die Seite in einem unsichtbaren Edge/Chrome geöffnet (DevTools-Protokoll) und das fertig
gezeichnete Ergebnis ausgelesen bzw. abfotografiert – nicht der HTML-Quelltext geraten.
"""
import base64
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from html import escape
from pathlib import Path


# ------------------------------------------------------------------ unsichtbarer Browser
class Browser:
    """Startet Edge/Chrome ohne Fenster und steuert eine Seite über das DevTools-Protokoll."""

    def __init__(self, programm, breite=1600, hoehe=1000):
        if not programm:
            raise RuntimeError("Kein Edge/Chrome gefunden – dieser Export braucht einen Browser.")
        self.programm, self.breite, self.hoehe = programm, breite, hoehe
        self.proc = self.ws = None
        self.nr = 0

    def __enter__(self):
        from websockets.sync.client import connect
        self.profil = Path(tempfile.mkdtemp(prefix="nova_export_"))
        cmd = [self.programm, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
               "--hide-scrollbars", "--remote-debugging-port=0", f"--user-data-dir={self.profil}", "about:blank"]
        if sys.platform != "win32" and hasattr(os, "geteuid") and os.geteuid() == 0:
            cmd.insert(1, "--no-sandbox")
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        port_datei = self.profil / "DevToolsActivePort"
        for _ in range(100):
            if port_datei.exists() and port_datei.read_text().strip():
                break
            time.sleep(0.15)
        else:
            self.__exit__(None, None, None)
            raise RuntimeError("Browser hat keinen DevTools-Port geöffnet")
        port = int(port_datei.read_text().split()[0])
        seiten = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=5).read())
        seite = next(x for x in seiten if x.get("type") == "page")
        self.ws = connect(seite["webSocketDebuggerUrl"], max_size=500_000_000, open_timeout=10)
        self.rufen("Page.enable")
        self.rufen("Emulation.setDeviceMetricsOverride", width=self.breite, height=self.hoehe,
                   deviceScaleFactor=1, mobile=False)
        return self

    def __exit__(self, *_):
        if self.ws:
            try:
                self._senden("Browser.close")
            except Exception:  # noqa: BLE001
                pass
            try:
                self.ws.close()
            except Exception:  # noqa: BLE001
                pass
        if self.proc:
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        time.sleep(0.3)
        shutil.rmtree(getattr(self, "profil", ""), ignore_errors=True)

    def _senden(self, methode, **params):
        self.nr += 1
        self.ws.send(json.dumps({"id": self.nr, "method": methode, "params": params}))
        return self.nr

    def _warten(self, id_=None, ereignis=None, sek=30):
        ende = time.time() + sek
        while time.time() < ende:
            try:
                msg = json.loads(self.ws.recv(timeout=max(0.05, ende - time.time())))
            except TimeoutError:
                return None
            if (id_ is not None and msg.get("id") == id_) or (ereignis and msg.get("method") == ereignis):
                return msg
        return None

    def rufen(self, methode, sek=60, **params):
        r = self._warten(id_=self._senden(methode, **params), sek=sek)
        if not r:
            raise RuntimeError(f"Browser antwortet nicht ({methode})")
        if "error" in r:
            raise RuntimeError(f"Browser-Fehler bei {methode}: {r['error'].get('message')}")
        return r.get("result", {})

    def oeffnen(self, index: Path, pause=1.2):
        self._senden("Page.navigate", url=index.resolve().as_uri())
        self._warten(ereignis="Page.loadEventFired", sek=20)
        time.sleep(pause)      # Schriften, Skripte und Übergänge fertig werden lassen

    def js(self, code):
        r = self.rufen("Runtime.evaluate", expression=code, returnByValue=True, awaitPromise=True)
        if r.get("exceptionDetails"):
            raise RuntimeError("Skriptfehler in der Seite: " + str(r["exceptionDetails"].get("text", ""))[:200])
        return (r.get("result") or {}).get("value")

    def taste(self, name, code, vk):
        for art in ("keyDown", "keyUp"):
            self.rufen("Input.dispatchKeyEvent", type=art, key=name, code=code, windowsVirtualKeyCode=vk)

    def bild(self, clip=None, format_="png", qualitaet=90, ganze_seite=False):
        p = {"format": format_, "captureBeyondViewport": bool(ganze_seite)}
        if format_ == "jpeg":
            p["quality"] = qualitaet
        if clip:
            p["clip"] = clip
        return base64.b64decode(self.rufen("Page.captureScreenshot", **p)["data"])


# ------------------------------------------------------------------ Tabellen (Tabelle / Daten)
TABELLEN_JS = r"""(() => {
  const ueber = (t) => {
    if (t.caption && t.caption.innerText.trim()) return t.caption.innerText.trim();
    let e = t;
    while (e && e !== document.body) {
      let v = e.previousElementSibling;
      while (v) {
        if (/^H[1-4]$/.test(v.tagName)) return v.innerText.trim();
        const h = v.querySelector && v.querySelector("h1,h2,h3,h4");
        if (h && v.contains(h) && !v.contains(t)) return h.innerText.trim();
        v = v.previousElementSibling;
      }
      e = e.parentElement;
    }
    return "";
  };
  return [...document.querySelectorAll("table")].map((t) => ({
    name: ueber(t),
    zeilen: [...t.rows].map((r) => ({
      kopf: r.parentElement.tagName === "THEAD" || [...r.cells].every((c) => c.tagName === "TH"),
      z: [...r.cells].flatMap((c) => {
        const f = c.querySelector("input,select,textarea");
        const v = ((f && f.value != null && f.value !== "") ? f.value : c.innerText).replace(/\s+/g, " ").trim();
        return [v, ...Array(Math.max(0, (c.colSpan | 0) - 1)).fill("")];
      }),
    })).filter((r) => r.z.some((x) => x)),
  })).filter((t) => t.zeilen.length);
})()"""

_BUCHSTABEN = re.compile(r"^[A-Z]{1,2}$")


def _aufraeumen(roh):
    """Entfernt bei Tabellenkalkulationen die Spaltenbuchstaben (A, B, C …) und die Zeilennummern.
    Gibt (zeilen, kopf) zurück – kopf = die erste Zeile ist eine echte Kopfzeile mit Spaltennamen."""
    zeilen = [list(r["z"]) for r in roh]
    kopfzeilen = [bool(r.get("kopf")) for r in roh]
    breite = max(len(z) for z in zeilen)
    for z in zeilen:
        z.extend([""] * (breite - len(z)))
    erste = [x for x in zeilen[0] if x]
    if len(erste) >= 2 and all(_BUCHSTABEN.match(x) for x in erste):
        zeilen, kopfzeilen = zeilen[1:], kopfzeilen[1:]
    if not zeilen:
        return [], False
    kopf = kopfzeilen[0] or not any(zahl(x)[1] is not None or isinstance(zahl(x)[0], (int, float)) for x in zeilen[0] if x) and len(zeilen) > 1 \
        and any(isinstance(zahl(x)[0], (int, float)) for z in zeilen[1:] for x in z if x) and len(set(zeilen[0])) == len(zeilen[0])
    if kopf and len(zeilen) > 2 and zeilen[0][0] in ("", "#"):
        nummern = [z[0] for z in zeilen[1:]]
        if all(n.isdigit() for n in nummern[:-1]) and [int(n) for n in nummern if n.isdigit()] == list(range(1, sum(n.isdigit() for n in nummern) + 1)):
            zeilen = [z[1:] for z in zeilen]
    return zeilen, bool(kopf)


def tabellen_lesen(index: Path, programm):
    with Browser(programm) as b:
        b.oeffnen(index)
        roh = b.js(TABELLEN_JS) or []
    tabellen = []
    for i, t in enumerate(roh, 1):
        zeilen, kopf = _aufraeumen(t["zeilen"])
        if zeilen:
            tabellen.append({"name": t.get("name") or f"Tabelle {i}", "zeilen": zeilen, "kopf": kopf})
    if not tabellen:
        raise RuntimeError("In diesem Artefakt ist keine Tabelle – Excel/CSV geht nur mit Tabellen. Nimm PDF.")
    return tabellen


_ZAHL_DE = re.compile(r"^-?(\d{1,3}(\.\d{3})+|\d+)(,\d+)?$")
_ZAHL_EN = re.compile(r"^-?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?$")


_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_DE_DATUM = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})$")


def datum(text):
    t = str(text).strip()
    m = _ISO.match(t)
    try:
        if m:
            return datetime.date(int(m[1]), int(m[2]), int(m[3]))
        m = _DE_DATUM.match(t)
        if m:
            return datetime.date(int(m[3]), int(m[2]), int(m[1]))
    except ValueError:
        pass
    return None


def zahl(text):
    """'1.234,56 €' → (1234.56, '#,##0.00 "€"'); '12 %' → (0.12, '0%'); sonst (text, None)."""
    t = str(text).replace("\u00a0", " ").replace("\u2212", "-").strip()
    if not t:
        return "", None
    einheit = None
    for zeichen, fmt in (("€", '#,##0.00 "€"'), ("EUR", '#,##0.00 "€"'), ("$", '"$"#,##0.00'), ("%", "%")):
        if zeichen in t:
            einheit = fmt
            t = t.replace(zeichen, "").strip()
            break
    t = t.replace(" ", "").lstrip("+")
    if _ZAHL_DE.match(t) and ("," in t or re.search(r"\.\d{3}$", t)):
        wert = float(t.replace(".", "").replace(",", "."))
    elif _ZAHL_EN.match(t):
        wert = float(t.replace(",", ""))
    else:
        return text, None
    if einheit == "%":
        return wert / 100, "0.0%" if wert % 1 else "0%"
    if not einheit and re.search(r"[.,]\d{2}$", t):
        einheit = "#,##0.00"          # Beträge wie 150,00 mit zwei Nachkommastellen lassen
    if wert.is_integer() and not einheit:
        wert = int(wert)
    return wert, einheit


def _blattname(name, vergeben):
    n = re.sub(r"[\[\]:*?/\\]", " ", name).strip()[:31] or "Tabelle"
    basis, i = n, 2
    while n.lower() in vergeben:
        n = f"{basis[:28]} {i}"
        i += 1
    vergeben.add(n.lower())
    return n


def als_xlsx(tabellen, ziel: Path, titel=""):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    wb.remove(wb.active)
    namen = set()
    for t in tabellen:
        ws = wb.create_sheet(_blattname(t["name"], namen))
        for r, zeile in enumerate(t["zeilen"], 1):
            for c, text in enumerate(zeile, 1):
                kopfzeile = r == 1 and t.get("kopf")
                d = None if kopfzeile else datum(text)
                wert, fmt = (text, None) if kopfzeile else (d, "DD.MM.YYYY") if d else zahl(text)
                zelle = ws.cell(row=r, column=c, value=wert if wert != "" else None)
                if fmt:
                    zelle.number_format = fmt
                if kopfzeile:
                    zelle.font = Font(bold=True)
                    zelle.fill = PatternFill("solid", fgColor="EEF0F6")
                    zelle.alignment = Alignment(vertical="center")
        # Summen-/Ergebniszeilen fett
        for r, zeile in enumerate(t["zeilen"], 1):
            if zeile and re.match(r"^(summe|gesamt|total|durchschnitt|mittelwert|ø)", (zeile[0] or "").strip(), re.I):
                for c in range(1, len(zeile) + 1):
                    ws.cell(row=r, column=c).font = Font(bold=True)
        for c in range(1, max(len(z) for z in t["zeilen"]) + 1):
            laenge = max((len(str(z[c - 1])) for z in t["zeilen"] if c <= len(z)), default=8)
            ws.column_dimensions[get_column_letter(c)].width = min(60, max(9, laenge + 2))
        if t.get("kopf"):
            ws.freeze_panes = "A2"
    wb.properties.title = titel or tabellen[0]["name"]
    wb.properties.creator = "Nova"
    wb.save(ziel)
    return ziel


def als_csv(tabellen, ziel: Path):
    """CSV kann nur eine Tabelle – genommen wird die größte. Semikolon + BOM, damit deutsches Excel sie richtig öffnet."""
    import csv
    t = max(tabellen, key=lambda x: len(x["zeilen"]) * max(len(z) for z in x["zeilen"]))
    with open(ziel, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f, delimiter=";").writerows(t["zeilen"])
    return ziel


def als_json(tabellen, ziel: Path, titel=""):
    aus = []
    for t in tabellen:
        if t.get("kopf"):
            kopf, daten_z = [k or f"Spalte {i}" for i, k in enumerate(t["zeilen"][0], 1)], t["zeilen"][1:]
        else:
            from openpyxl.utils import get_column_letter
            kopf, daten_z = [get_column_letter(i) for i in range(1, len(t["zeilen"][0]) + 1)], t["zeilen"]
        zeilen = [{k: (datum(v).isoformat() if datum(v) else zahl(v)[0]) for k, v in zip(kopf, z)} for z in daten_z]
        aus.append({"name": t["name"], "spalten": kopf, "zeilen": zeilen})
    daten = {"titel": titel, "exportiert": datetime.datetime.now().isoformat(timespec="seconds"), "tabellen": aus}
    ziel.write_text(json.dumps(daten, ensure_ascii=False, indent=2), encoding="utf-8")
    return ziel


# ------------------------------------------------------------------ Folien
FOLIEN_JS = r"""(() => {
  const s = [...document.querySelectorAll("section.slide")];
  const alle = s.length ? s : [...document.querySelectorAll(".slide")];
  const sichtbar = alle.map((e, i) => {
    const st = getComputedStyle(e), r = e.getBoundingClientRect();
    const an = st.display !== "none" && st.visibility !== "hidden" && parseFloat(st.opacity || "1") > 0.5
      && r.width > 50 && r.height > 50 && r.right > 0 && r.bottom > 0 && r.left < innerWidth && r.top < innerHeight;
    if (!an) return null;
    // Hintergrundfarbe der Folie (für Ränder, wenn sie nicht genau 16:9 ist)
    let farbe = "FFFFFF";
    for (let p = e; p; p = p.parentElement) {
      const m = getComputedStyle(p).backgroundColor.match(/rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?/);
      if (m && (m[4] === undefined || parseFloat(m[4]) > 0.5)) { farbe = [m[1], m[2], m[3]].map((v) => (+v | 0).toString(16).padStart(2, "0")).join("").toUpperCase(); break; }
    }
    return { i, x: r.left, y: r.top, w: r.width, h: r.height, farbe, text: e.innerText.replace(/\s+\n/g, "\n").trim() };
  }).filter(Boolean);
  return { anzahl: alle.length, sichtbar };
})()"""

STEUERUNG_AUS_JS = r"""(() => {
  for (const e of document.querySelectorAll("button, nav, [id*=counter], [class*=counter], [class*=controls], [class*=progress], [class*=hint]")) {
    if (!e.closest(".slide")) e.style.setProperty("visibility", "hidden", "important");
  }
  for (const e of document.querySelectorAll(".slide *")) {
    const st = getComputedStyle(e);
    if (st.transitionDuration && st.transitionDuration !== "0s") e.style.setProperty("transition", "none", "important");
  }
  return true;
})()"""

WEITER_KLICK_JS = r"""(() => {
  const k = document.querySelector("#next, .next, [data-next], [aria-label*=Weiter i], [aria-label*=next i], [title*=Weiter i]")
    || [...document.querySelectorAll("button")].find((b) => /^(›|»|→|>|weiter|next)$/i.test(b.innerText.trim()));
  if (k) { k.click(); return true; } return false;
})()"""

FOLIE_BREITE = 1920


def folien_bilder(index: Path, programm):
    """Fotografiert jede Folie einzeln (16:9, 1920 px breit). Gibt [(jpeg_bytes, breite, hoehe, text)] zurück."""
    bilder = []
    with Browser(programm, 1600, 1000) as b:
        b.oeffnen(index)
        b.js(STEUERUNG_AUS_JS)
        info = b.js(FOLIEN_JS) or {}
        anzahl = int(info.get("anzahl") or 0)
        if not anzahl:
            raise RuntimeError("In diesem Artefakt wurden keine Folien gefunden (<section class=\"slide\">).")
        gesehen = set()
        for _ in range(anzahl):
            sicht = (info.get("sichtbar") or [])
            if not sicht:
                break
            f = max(sicht, key=lambda x: x["w"] * x["h"])
            if f["i"] in gesehen:
                break
            gesehen.add(f["i"])
            skala = FOLIE_BREITE / f["w"]
            clip = {"x": max(0, f["x"]), "y": max(0, f["y"]), "width": f["w"], "height": f["h"], "scale": skala}
            bilder.append((b.bild(clip=clip, format_="jpeg", qualitaet=92), round(f["w"] * skala), round(f["h"] * skala),
                           f.get("text", ""), f.get("farbe") or "FFFFFF"))
            if len(gesehen) >= anzahl:
                break
            # weiter: erst Pfeiltaste, sonst den Weiter-Knopf der Seite
            b.taste("ArrowRight", "ArrowRight", 39)
            time.sleep(0.6)
            neu = b.js(FOLIEN_JS) or {}
            if not neu.get("sichtbar") or max(neu["sichtbar"], key=lambda x: x["w"] * x["h"])["i"] in gesehen:
                b.js(WEITER_KLICK_JS)
                time.sleep(0.6)
                neu = b.js(FOLIEN_JS) or {}
            info = neu
    if not bilder:
        raise RuntimeError("Die Folien ließen sich nicht abfotografieren.")
    return bilder


def als_folien_pdf(bilder, ziel: Path, titel=""):
    """PDF mit einer Folie pro Seite (Seitengröße 16:9), aus den JPEG-Bildern zusammengesetzt."""
    objekte = []

    def obj(inhalt: bytes):
        objekte.append(inhalt)
        return len(objekte)

    seiten_ids = []
    katalog = obj(b"")          # Platzhalter, wird unten gefüllt
    seiten = obj(b"")
    for nr, (jpg, w, h, _text, farbe) in enumerate(bilder, 1):
        pw, ph = 960.0, 540.0                # jede Seite 16:9, Bild eingepasst, Rand in der Folienfarbe
        bw, bh = pw, pw * h / w
        if bh > ph:
            bw, bh = ph * w / h, ph
        bx, by = (pw - bw) / 2, (ph - bh) / 2
        r_, g_, b_ = (int(farbe[i:i + 2], 16) / 255 for i in (0, 2, 4))
        bild = obj(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceRGB "
                   b"/BitsPerComponent 8 /Filter /DCTDecode /Length %d >>\nstream\n" % (w, h, len(jpg)) + jpg + b"\nendstream")
        strom = (b"%.3f %.3f %.3f rg 0 0 %.2f %.2f re f " % (r_, g_, b_, pw, ph) +
                 b"q %.2f 0 0 %.2f %.2f %.2f cm /Im%d Do Q" % (bw, bh, bx, by, nr))
        inhalt = obj(b"<< /Length %d >>\nstream\n" % len(strom) + strom + b"\nendstream")
        seiten_ids.append(obj(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %.2f %.2f] /Contents %d 0 R "
                              b"/Resources << /XObject << /Im%d %d 0 R >> >> >>" % (seiten, pw, ph, inhalt, nr, bild)))
    objekte[katalog - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % seiten
    objekte[seiten - 1] = (b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % i for i in seiten_ids) +
                           b"] /Count %d >>" % len(seiten_ids))
    t = (titel or "Folien").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    info = obj(b"<< /Title <FEFF" + t.encode("utf-16-be").hex().upper().encode() + b"> /Creator (Nova) >>")
    aus = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    stellen = []
    for i, o in enumerate(objekte, 1):
        stellen.append(len(aus))
        aus += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(aus)
    aus += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objekte) + 1)
    aus += b"".join(b"%010d 00000 n \n" % s for s in stellen)
    aus += b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objekte) + 1, katalog, info, xref)
    ziel.write_bytes(bytes(aus))
    return ziel


# PowerPoint: kleinste gültige Datei, jede Folie = ein Bild über die ganze Fläche (sieht exakt aus wie in Nova).
# Der Folientext steckt als Alternativtext im Bild (Barrierefreiheit, Suche).
_EMU_B, _EMU_H = 12192000, 6858000
_NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
       'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_LEER_BAUM = ('<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
              '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
              '</p:spTree></p:cSld>')


def _theme():
    farben = "".join(f'<a:{n}><a:srgbClr val="{v}"/></a:{n}>' for n, v in (
        ("dk1", "000000"), ("lt1", "FFFFFF"), ("dk2", "1F2937"), ("lt2", "F3F4F6"), ("accent1", "4F5BD5"), ("accent2", "2BB59A"),
        ("accent3", "F59E0B"), ("accent4", "EF4444"), ("accent5", "8B5CF6"), ("accent6", "06B6D4"), ("hlink", "4F5BD5"), ("folHlink", "8B5CF6")))
    fuell = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    linie = '<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
    return (_XML + '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Nova">'
            f'<a:themeElements><a:clrScheme name="Nova">{farben}</a:clrScheme>'
            '<a:fontScheme name="Nova"><a:majorFont><a:latin typeface="Segoe UI"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'
            '<a:minorFont><a:latin typeface="Segoe UI"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme>'
            f'<a:fmtScheme name="Nova"><a:fillStyleLst>{fuell * 3}</a:fillStyleLst><a:lnStyleLst>{linie * 3}</a:lnStyleLst>'
            '<a:effectStyleLst>' + '<a:effectStyle><a:effectLst/></a:effectStyle>' * 3 + '</a:effectStyleLst>'
            f'<a:bgFillStyleLst>{fuell * 3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements>'
            '<a:objectDefaults/><a:extraClrSchemeLst/></a:theme>')


def als_pptx(bilder, ziel: Path, titel=""):
    n = len(bilder)
    jetzt = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    dateien = {}
    dateien["[Content_Types].xml"] = (
        _XML + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/><Default Extension="jpeg" ContentType="image/jpeg"/>'
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>'
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
        + "".join(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
                  for i in range(1, n + 1)) +
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/></Types>')
    dateien["_rels/.rels"] = (
        _XML + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{_REL}/officeDocument" Target="ppt/presentation.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        f'<Relationship Id="rId3" Type="{_REL}/extended-properties" Target="docProps/app.xml"/></Relationships>')
    dateien["docProps/core.xml"] = (
        _XML + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f'<dc:title>{escape(titel or "Folien")}</dc:title><dc:creator>Nova</dc:creator>'
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{jetzt}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{jetzt}</dcterms:modified></cp:coreProperties>')
    dateien["docProps/app.xml"] = (
        _XML + '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        f'<Application>Nova</Application><Slides>{n}</Slides></Properties>')
    dateien["ppt/presentation.xml"] = (
        _XML + f'<p:presentation {_NS} saveSubsetFonts="1">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        '<p:sldIdLst>' + "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 2}"/>' for i in range(1, n + 1)) + '</p:sldIdLst>'
        f'<p:sldSz cx="{_EMU_B}" cy="{_EMU_H}"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
    dateien["ppt/_rels/presentation.xml.rels"] = (
        _XML + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{_REL}/slideMaster" Target="slideMasters/slideMaster1.xml"/>'
        f'<Relationship Id="rId2" Type="{_REL}/theme" Target="theme/theme1.xml"/>'
        + "".join(f'<Relationship Id="rId{i + 2}" Type="{_REL}/slide" Target="slides/slide{i}.xml"/>' for i in range(1, n + 1))
        + '</Relationships>')
    dateien["ppt/slideMasters/slideMaster1.xml"] = (
        _XML + f'<p:sldMaster {_NS}>{_LEER_BAUM}'
        '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" '
        'accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>')
    dateien["ppt/slideMasters/_rels/slideMaster1.xml.rels"] = (
        _XML + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{_REL}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
        f'<Relationship Id="rId2" Type="{_REL}/theme" Target="../theme/theme1.xml"/></Relationships>')
    dateien["ppt/slideLayouts/slideLayout1.xml"] = (
        _XML + f'<p:sldLayout {_NS} type="blank" preserve="1">'
        + _LEER_BAUM.replace("<p:cSld>", '<p:cSld name="Leer">') + '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')
    dateien["ppt/slideLayouts/_rels/slideLayout1.xml.rels"] = (
        _XML + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{_REL}/slideMaster" Target="../slideMasters/slideMaster1.xml"/></Relationships>')
    dateien["ppt/theme/theme1.xml"] = _theme()
    for i, (jpg, w, h, text, farbe) in enumerate(bilder, 1):
        # Bild so groß wie möglich, mittig (falls eine Folie nicht genau 16:9 ist)
        cx, cy = _EMU_B, round(_EMU_B * h / w)
        if cy > _EMU_H:
            cx, cy = round(_EMU_H * w / h), _EMU_H
        x, y = (_EMU_B - cx) // 2, (_EMU_H - cy) // 2
        beschr = escape(re.sub(r"\s+", " ", text or "")[:1500], quote=True)
        dateien[f"ppt/media/folie{i}.jpeg"] = jpg
        dateien[f"ppt/slides/slide{i}.xml"] = (
            _XML + f'<p:sld {_NS}><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="{farbe}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            f'<p:pic><p:nvPicPr><p:cNvPr id="2" name="Folie {i}" descr="{beschr}"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
            '<p:blipFill><a:blip r:embed="rId2"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>'
            '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')
        dateien[f"ppt/slides/_rels/slide{i}.xml.rels"] = (
            _XML + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{_REL}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            f'<Relationship Id="rId2" Type="{_REL}/image" Target="../media/folie{i}.jpeg"/></Relationships>')
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", dateien.pop("[Content_Types].xml"))
        for name, inhalt in dateien.items():
            z.writestr(name, inhalt, compress_type=zipfile.ZIP_STORED if name.endswith(".jpeg") else zipfile.ZIP_DEFLATED)
    return ziel


# ------------------------------------------------------------------ Design
GROESSE_JS = r"""(() => {
  const d = document.documentElement, b = document.body;
  return { w: Math.max(d.scrollWidth, b ? b.scrollWidth : 0, innerWidth), h: Math.max(d.scrollHeight, b ? b.scrollHeight : 0, innerHeight) };
})()"""


# Liegt der Entwurf als einzelnes Element (Karte, Poster, Leinwand) mitten auf der Seite, wird nur er
# (mit etwas Rand) abfotografiert – nicht die leere Fläche drumherum.
MOTIV_JS = r"""(() => {
  const W = Math.max(document.documentElement.scrollWidth, innerWidth), H = Math.max(document.documentElement.scrollHeight, innerHeight);
  const sichtbar = (c) => { const st = getComputedStyle(c), r = c.getBoundingClientRect();
    return !["SCRIPT", "STYLE", "LINK", "META", "NOSCRIPT", "TEMPLATE"].includes(c.tagName) && st.display !== "none"
      && st.visibility !== "hidden" && st.position !== "fixed" && r.width > 20 && r.height > 20; };
  let e = document.body;
  for (let tiefe = 0; tiefe < 6 && e; tiefe++) {
    const k = [...e.children].filter(sichtbar);
    if (k.length !== 1) return null;
    e = k[0];
    const r = e.getBoundingClientRect();
    if (r.width * r.height < 0.8 * W * H) {
      const rand = 48, x = Math.max(0, r.left + scrollX - rand), y = Math.max(0, r.top + scrollY - rand);
      return { x, y, w: Math.min(W - x, r.width + 2 * rand), h: Math.min(H - y, r.height + 2 * rand) };
    }
  }
  return null;
})()"""


def als_png(index: Path, ziel: Path, programm):
    """Der Entwurf als scharfes Bild (doppelte Auflösung, bei sehr großen Seiten weniger)."""
    with Browser(programm, 1440, 900) as b:
        b.oeffnen(index, pause=1.5)
        g = b.js(GROESSE_JS) or {"w": 1440, "h": 900}
        m = b.js(MOTIV_JS)
        if m:
            x, y, w, h = m["x"], m["y"], min(m["w"], 4000), min(m["h"], 12000)
        else:
            x, y, w, h = 0, 0, min(int(g["w"]), 4000), min(int(g["h"]), 12000)
        skala = 2 if w * h <= 8_000_000 else 1
        daten = b.bild(clip={"x": x, "y": y, "width": w, "height": h, "scale": skala}, ganze_seite=True)
    ziel.write_bytes(daten)
    return ziel


# ------------------------------------------------------------------ Einstieg für app.py
FORMATE = {   # Art des Artefakts → zusätzliche Formate
    "tabelle": ("xlsx", "csv", "json"),
    "daten": ("xlsx", "csv", "json"),
    "folien": ("pptx", "folien_pdf"),
    "design": ("png",),
}
ENDUNG = {"folien_pdf": "pdf"}


def exportieren(art, index: Path, ziel: Path, programm, titel=""):
    if art in ("xlsx", "csv", "json"):
        tabellen = tabellen_lesen(index, programm)
        return {"xlsx": als_xlsx, "csv": lambda t, z, _t="": als_csv(t, z), "json": als_json}[art](tabellen, ziel, titel)
    if art in ("pptx", "folien_pdf"):
        bilder = folien_bilder(index, programm)
        return (als_pptx if art == "pptx" else als_folien_pdf)(bilder, ziel, titel)
    if art == "png":
        return als_png(index, ziel, programm)
    raise ValueError(f"Unbekanntes Format: {art}")
