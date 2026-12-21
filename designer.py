"""UI-Design: FiveM-NUIs im Narco-Nation-Look oder eigenständige Web-Apps.

Zwei Arten:
  - "fivem": Menü fürs Spiel aus dem UI-Kit (wissen/ui), mit fxmanifest.lua und client.lua zum Testen.
  - "web":   eigenständige Web-App/Seite (freies Design, keine FiveM-Dateien, kein narco_-Präfix).
Mit Vorlage (Bild des Nutzers): das Bildmodell schreibt einen genauen Bauplan, das Coding-Modell baut danach,
und der Screenshot wird mit der Vorlage verglichen (Note für die Ähnlichkeit, bis zu 2 Nachbesserungen).

Ablauf beim Entwerfen:
  1. Das Coding-Modell baut die NUI nur aus den Bausteinen des UI-Kits (wissen/ui).
  2. Jarvis legt die Dateien in den Entwurf (html/), kopiert das Kit dazu und
     trägt ui_page/files in die fxmanifest.lua ein.
  3. Bild-Check (optional): Edge/Chrome macht im Hintergrund einen Screenshot der
     Vorschau, das Bildmodell sucht sichtbare Fehler, und das Coding-Modell bessert
     einmal nach. JavaScript-Fehler werden dabei ebenfalls erkannt.
Jede Änderung legt vorher eine Sicherung unter <entwurf>/.ui_versionen/ an.
"""
import asyncio
import base64
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

from coder import parse_files, safe_name, THINK_RE

UI_DATEIEN = ("html/index.html", "html/style.css", "html/script.js")
KIT_DATEIEN = ("narco_ui.css", "narco_ui.js")
ART_DATEI = ".nova_art"          # "web" oder "fivem" – welche Art von Entwurf im Ordner liegt

# Welche Art von Oberfläche gemeint ist – aus den Worten des Nutzers
WEB_NEIN_FIVEM_RE = re.compile(r"\b(kein|keine|keinen|nicht|ohne)\s+(\w+\s+){0,2}(fivem|spiel|ingame|nui|script|resource|lua)\b", re.I)
FIVEM_HIN_RE = re.compile(r"\b(fivem|nui|ingame|im spiel|fürs spiel|für das spiel|in game|esx|qb-?core|resource|lua|"
                          r"narco_\w+|mein(em|en)? server|spieler)\b", re.I)
WEB_HIN_RE = re.compile(r"\b(app|apps|web-?app|webseite|website|homepage|landing-?page|dashboard|widget|html-?seite|"
                        r"browser|internetseite|startseite)\b", re.I)
# Bezug auf ein Bild als Vorlage ("soll so aussehen", "wie auf dem Bild", "nachbauen")
BILD_BEZUG_RE = re.compile(r"\b(bild|foto|screenshot|vorlage|so aus(sehen)?|wie (auf|im|in) (dem|der|meinem|meiner)|"
                           r"nachbau\w*|nachmachen|genau so|so wie|"
                           r"(bau|mach|bild|bastel)\w*\b[^.?!]{0,40}\bnach)\b", re.I)   # „bau mir die UI nach“


def ui_art(texte, vorschlag="", standard="fivem"):
    """'web' oder 'fivem' – die jüngste eindeutige Aussage des Nutzers zählt (sonst vorschlag, sonst standard)."""
    for t in reversed([x for x in (texte or []) if x]):
        if WEB_NEIN_FIVEM_RE.search(t):
            return "web"
        if FIVEM_HIN_RE.search(t):
            return "fivem"
        if WEB_HIN_RE.search(t):
            return "web"
    return vorschlag if vorschlag in ("web", "fivem") else standard


def _screenshot_cdp(exe, url, ziel: Path, groesse="1100,900", warten=1.5):
    """Screenshot über das DevTools-Protokoll: wartet wirklich auf die Seite und sammelt JavaScript-Fehler.
    (Mit --screenshot kehrt neueres Edge sofort zurück – das Bild fehlte dann beim Check.)"""
    from websockets.sync.client import connect
    import urllib.request
    w, h = (int(x) for x in groesse.split(","))
    profil = tempfile.mkdtemp(prefix="nova_cdp_")
    cmd = [exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
           "--remote-debugging-port=0", f"--user-data-dir={profil}", f"--window-size={w},{h}", "about:blank"]
    if sys.platform != "win32" and hasattr(os, "geteuid") and os.geteuid() == 0:
        cmd.insert(1, "--no-sandbox")
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    ws = None
    try:
        port_datei = Path(profil) / "DevToolsActivePort"
        for _ in range(100):
            if port_datei.exists() and port_datei.read_text().strip():
                break
            time.sleep(0.15)
        else:
            raise RuntimeError("Browser hat keinen DevTools-Port geöffnet")
        port = int(port_datei.read_text().split()[0])
        seiten = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=5).read())
        seite = next(s for s in seiten if s.get("type") == "page")
        ws = connect(seite["webSocketDebuggerUrl"], max_size=50_000_000, open_timeout=10)
        nr = [0]
        js = []

        def sende(methode, **params):
            nr[0] += 1
            ws.send(json.dumps({"id": nr[0], "method": methode, "params": params}))
            return nr[0]

        def empfange(bis=None, id_=None, sek=20):
            ende = time.time() + sek
            while time.time() < ende:
                try:
                    m = json.loads(ws.recv(timeout=max(0.05, ende - time.time())))
                except TimeoutError:
                    break
                meth = m.get("method")
                if meth == "Runtime.exceptionThrown":
                    d = m["params"]["exceptionDetails"]
                    txt = (d.get("exception") or {}).get("description") or d.get("text", "")
                    js.append("JavaScript-Fehler: " + txt.split("\n")[0][:200])
                elif meth == "Runtime.consoleAPICalled" and m["params"].get("type") == "error":
                    a = m["params"].get("args") or [{}]
                    js.append("Konsolenfehler: " + str(a[0].get("value") or a[0].get("description") or "")[:200])
                elif meth == "Log.entryAdded" and m["params"]["entry"].get("level") == "error" \
                        and "favicon" not in m["params"]["entry"].get("url", ""):
                    js.append("Ladefehler: " + m["params"]["entry"].get("text", "")[:200])
                if (bis and meth == bis) or (id_ is not None and m.get("id") == id_):
                    return m
            return None

        for m_ in ("Page.enable", "Runtime.enable", "Log.enable"):
            empfange(id_=sende(m_), sek=5)
        empfange(id_=sende("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False), sek=5)
        sende("Page.navigate", url=url)
        empfange(bis="Page.loadEventFired", sek=20)
        empfange(sek=warten)          # Animationen/Skripte kurz laufen lassen, Fehler einsammeln
        # Lage aller sichtbaren Knöpfe – nach dem Screenshot wird geprüft, ob einer leer (einfarbig) aussieht
        pruef = ("JSON.stringify([...document.querySelectorAll('button, [role=button], input[type=button], "
                 "input[type=submit]')].map(b => { const r = b.getBoundingClientRect(); return [r.left, r.top, r.width, "
                 "r.height]; }).filter(r => r[2] >= 12 && r[3] >= 12))")
        r = empfange(id_=sende("Runtime.evaluate", expression=pruef, returnByValue=True), sek=5)
        try:
            knoepfe = json.loads(r["result"]["result"]["value"])
        except (TypeError, KeyError, ValueError):
            knoepfe = []
        bild = empfange(id_=sende("Page.captureScreenshot", format="png"), sek=20)
        if not bild or "result" not in bild:
            raise RuntimeError("kein Screenshot erhalten")
        ziel.write_bytes(base64.b64decode(bild["result"]["data"]))
        leer = _leere_knoepfe(ziel, knoepfe)
        if leer:
            js.append(f"{leer} Knopf/Knöpfe sind leer – ohne sichtbaren Text oder Symbol (Icon-Farbe gleich "
                      "Knopffarbe oder Linien-Icon ohne stroke?). Text oder passendes Icon sichtbar machen")
        try:
            sende("Browser.close")
        except Exception:  # noqa: BLE001
            pass
        return ziel, list(dict.fromkeys(js))[:5]
    finally:
        if ws:
            try:
                ws.close()
            except Exception:  # noqa: BLE001
                pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        time.sleep(0.3)
        shutil.rmtree(profil, ignore_errors=True)


def _leere_knoepfe(bild, knoepfe):
    """Zählt Knöpfe, deren Innenfläche im Screenshot praktisch einfarbig ist (also nichts Sichtbares zeigt)."""
    try:
        from PIL import Image, ImageStat
        im = Image.open(bild).convert("L")
    except Exception:  # noqa: BLE001
        return 0
    leer = 0
    for x, y, w, h in knoepfe[:60]:
        # Rand (Rahmen, Rundung) weglassen, nur das Innere ansehen
        box = (int(x + w * 0.2), int(y + h * 0.2), int(x + w * 0.8), int(y + h * 0.8))
        if box[0] < 0 or box[1] < 0 or box[2] > im.width or box[3] > im.height or box[2] - box[0] < 3:
            continue
        if ImageStat.Stat(im.crop(box)).stddev[0] < 4:
            leer += 1
    return leer


def _ui_flaeche(pfad):
    """Bild ohne Seitenhintergrund (Farbe der Ecke) → (UI-Ausschnitt, Seitenfarbe als Hex) oder (None, None)."""
    try:
        from PIL import Image, ImageChops
    except ImportError:
        return None, None
    im = Image.open(pfad).convert("RGB")
    ecke = im.getpixel((2, 2))
    diff = ImageChops.difference(im, Image.new("RGB", im.size, ecke)).convert("L").point(lambda v: 255 if v > 18 else 0)
    box = diff.getbbox()
    flaeche = im.crop(box) if box else im
    # füllt die UI fast das ganze Bild, gibt es keinen eigenen Seitenhintergrund
    seite = None if flaeche.width * flaeche.height > 0.85 * im.width * im.height else "#%02x%02x%02x" % ecke
    return flaeche, seite


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(rgb[:3])


def messwerte(vorlage):
    """Gemessene (nicht geschätzte) Werte der Vorlage für das Coding-Modell: Form, Seitenhintergrund, Farbraster."""
    flaeche, seite = _ui_flaeche(vorlage)
    if flaeche is None:
        return ""
    w, h = flaeche.size
    r = w / h
    form = "hochkant" if r < 0.9 else "quer" if r > 1.1 else "etwa quadratisch"
    zeilen = [f"- UI-Fläche: {w}×{h} px, Breite:Höhe = {r:.2f} ({form}). Genau dieses Seitenverhältnis bauen "
              f"(z.B. width: {w}px; aspect-ratio: {w} / {h}).",
              f"- Seitenhintergrund um die UI: {seite}" if seite else
              "- Die UI füllt das ganze Bild (kein Seitenhintergrund) – auf neutraler Seite mittig zeigen."]
    zeilen.append("- Farbraster (häufigste Farbe je Feld, 6 Zeilen von oben nach unten × 4 Spalten von links nach "
                  "rechts) – zeigt, wo Flächen, Verläufe und Bilder liegen:")
    zw, zh = w / 4, h / 6
    for zr in range(6):
        feld = []
        for sp in range(4):
            teil = flaeche.crop((int(sp * zw), int(zr * zh), int((sp + 1) * zw), int((zr + 1) * zh)))
            q = teil.quantize(colors=3).convert("RGB")
            farbe = max(q.getcolors(1 << 16), key=lambda c: c[0])[1]
            feld.append(_hex(farbe))
        zeilen.append(f"  Zeile {zr + 1}: " + " ".join(feld))
    return "\n".join(zeilen)


def form_abweichung(vorlage, screenshot):
    """Objektiver Formvergleich: Seitenverhältnis der UI in Vorlage und Nachbau. → Text oder None."""
    a, _ = _ui_flaeche(vorlage)
    b, _ = _ui_flaeche(screenshot)
    if a is None or b is None or not b.width or not b.height:
        return None
    ra, rb = a.width / a.height, b.width / b.height
    if min(ra, rb) / max(ra, rb) >= 0.85:
        return None
    return (f"Form (gemessen): Vorlage {a.width}×{a.height} px, Breite:Höhe {ra:.2f} / Nachbau {b.width}×{b.height} px, "
            f"Breite:Höhe {rb:.2f} – Seitenverhältnis der UI anpassen")


def _browser(eigener=""):
    """Sucht Edge oder Chrome für den Screenshot im Hintergrund."""
    if eigener and Path(eigener).exists():
        return eigener
    kandidaten = []
    if sys.platform == "win32":
        for basis in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
            if basis:
                kandidaten += [Path(basis) / "Microsoft/Edge/Application/msedge.exe",
                               Path(basis) / "Google/Chrome/Application/chrome.exe"]
    for k in kandidaten:
        if k.exists():
            return str(k)
    for n in ("msedge", "microsoft-edge", "google-chrome", "chrome", "chromium", "chromium-browser"):
        p = shutil.which(n)
        if p:
            return p
    return None


VERSION_RE = re.compile(r"^\d{8}-\d{6}(-\d+)?$")


def sichern(ordner: Path, kommende=(), grund=""):
    """Sichert die UI-Dateien als Version unter .ui_versionen/<Zeitstempel>/ (höchstens 15 Versionen).
    grund: was danach geändert wurde – steht in der Versionsliste („vor: Überschrift größer“)."""
    ordner = Path(ordner)
    vorhanden = [f for f in UI_DATEIEN if (ordner / f).exists()]
    if not vorhanden:
        return None
    stempel = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    ziel, n = ordner / ".ui_versionen" / stempel, 1
    while ziel.exists():                      # zwei Sicherungen in derselben Sekunde
        ziel, n = ordner / ".ui_versionen" / f"{stempel}-{n}", n + 1
    for f in vorhanden:
        (ziel / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ordner / f, ziel / f)
    # Dateien, die erst durch diesen Entwurf entstehen – beim Rückgängigmachen wieder entfernen
    neu = [f for f in kommende if f in UI_DATEIEN and not (ordner / f).exists()]
    if neu:
        (ziel / ".neu").write_text("\n".join(neu), encoding="utf-8")
    if grund:
        (ziel / ".grund").write_text(str(grund).strip()[:300], encoding="utf-8")
    alle = sorted(d for d in (ordner / ".ui_versionen").iterdir() if d.is_dir() and VERSION_RE.match(d.name))
    for alt in alle[:-15]:
        shutil.rmtree(alt, ignore_errors=True)
    return ziel


def versionen(ordner: Path):
    """Gesicherte Versionen, neueste zuerst: [{id, zeit, grund}]."""
    vdir = Path(ordner) / ".ui_versionen"
    if not vdir.is_dir():
        return []
    out = []
    for d in sorted((d for d in vdir.iterdir() if d.is_dir() and VERSION_RE.match(d.name)), reverse=True):
        try:
            zeit = datetime.datetime.strptime(d.name[:15], "%Y%m%d-%H%M%S").isoformat(timespec="seconds")
        except ValueError:
            continue
        g = d / ".grund"
        out.append({"id": d.name, "zeit": zeit, "grund": g.read_text(encoding="utf-8").strip() if g.is_file() else ""})
    return out


def version_holen(ordner: Path, vid: str, grund="Version wiederhergestellt"):
    """Stellt eine Version wieder her. Der aktuelle Stand wird vorher selbst als Version gesichert –
    das Wiederherstellen lässt sich also auch wieder rückgängig machen."""
    ordner = Path(ordner)
    v = ordner / ".ui_versionen" / vid
    if not VERSION_RE.match(vid or "") or not v.is_dir():
        raise RuntimeError("Diese Version gibt es nicht mehr.")
    sichern(ordner, (), f"Zurückholen des Stands von {vid[9:11]}:{vid[11:13]} Uhr ({vid[6:8]}.{vid[4:6]}.)")
    for f in UI_DATEIEN:
        if (v / f).exists():
            (ordner / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(v / f, ordner / f)      # neue Änderungszeit = jetzt
        elif (ordner / f).exists() and (v / ".neu").exists() and f in (v / ".neu").read_text(encoding="utf-8").split():
            (ordner / f).unlink()
    return True


TEIL_RE = re.compile(r"<<<ALT[ \t]*\r?\n(.*?)\r?\n===[ \t]*\r?\n(.*?)\r?\n?>>>", re.S)


def _text_ohne_tags(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


def teil_ersetzen(code, paare):
    """Setzt ALT→NEU-Paare in code um. Jedes ALT muss genau einmal vorkommen (Leerraum darf abweichen).
    Gibt den neuen Code zurück oder None, wenn ein Paar nicht eindeutig passt."""
    for alt, neu in paare:
        if not alt.strip():
            return None
        if code.count(alt) == 1:
            code = code.replace(alt, neu, 1)
            continue
        muster = r"\s+".join(re.escape(t) for t in alt.split())
        treffer = list(re.finditer(muster, code))
        if len(treffer) != 1:
            return None
        m = treffer[0]
        code = code[:m.start()] + neu + code[m.end():]
    return code


TEIL_SYSTEM = (
    "Du änderst gezielt EINE Stelle in einer Web-Datei (HTML/CSS/JS). Der Nutzer hat ein Element angeklickt und sagt, "
    "was sich dort ändern soll. Ändere nur diese Stelle (und höchstens direkt Dazugehöriges), alles andere bleibt "
    "Zeichen für Zeichen gleich. Antworte NUR mit einem oder mehreren Blöcken in genau diesem Format, ohne Erklärung:\n"
    "<<<ALT\n(exakt kopierter, zusammenhängender Text aus der Datei – genug, damit er nur einmal vorkommt)\n===\n"
    "(der neue Text an seiner Stelle)\n>>>\nSchreibe deutsche Texte mit echten Umlauten (ä, ö, ü, ß).")


class Designer:
    def __init__(self, cfg, base: Path, coder, log, basis_url):
        d = cfg.get("design", {})
        self.coder = coder
        self.log = log
        self.basis_url = basis_url.rstrip("/")
        self._model = d.get("model") or ""
        self.vision = d.get("vision_model", "qwen3-vl:8b")
        self.pruefen_an = bool(d.get("pruefen", True))
        self.browser_pfad = d.get("browser", "")
        self.kit = base / "wissen" / "ui"
        self.letzter = None          # zuletzt bearbeiteter Entwurf (für „mach die Buttons grüner“)
        self._runden_vorlage = d.get("vorlage_runden", 2)   # Nachbesserungen beim Nachbau einer Vorlage
        self._bauplaene = {}         # Bauplan je Vorlage (Hash) – das Bildmodell liest dasselbe Bild nicht jede Runde neu
        self.claude = None           # ClaudeHilfe – Modus aus/fragen/auto/immer (Einstellungen → KI-Modelle)
        self._claude_jetzt = False   # schreibt in diesem Durchgang Claude?
        self._uebergabe = False      # Claude übernimmt von Nova – bei Claude-Fehler nicht wieder lokal neu anfangen
        self.fragen = None           # async (text, knoepfe) -> gewählter Knopf oder None; von app.py gesetzt
        self.gemini = None           # GeminiHilfe – schreibt, wenn der Nutzer „mit Gemini“ sagt
        self.wunsch = ""             # „gemini“ | „claude“ | „“ – ausdrücklich gewünschte Cloud-KI für diesen Auftrag
        self._wahl = ""              # „gemini“ | „groq“ | „claude“ – welche Cloud-KI gerade laut Cloud-Hilfe schreibt
        self.groq = None             # GroqHilfe – schreibt, wenn der Nutzer „mit Groq“ sagt oder die Cloud-Hilfe es will

    @property
    def model(self):
        return self._model or self.coder.model

    @property
    def _cloud(self):
        """Die Cloud-KI, die schreibt, wenn _claude_jetzt gesetzt ist: Wunsch im Text, sonst die Cloud-Hilfe."""
        wer = self.wunsch or self._wahl
        if wer == "gemini" and self.gemini:
            return self.gemini
        if wer == "groq" and self.groq:
            return self.groq
        return self.claude

    def _ki_name(self, h):
        return "Gemini" if h is self.gemini else "Groq" if (h is self.groq and h is not None) else "Claude"

    @property
    def mit_claude(self):
        """Schreibt in diesem Durchgang eine Cloud-KI (Claude oder – auf Wunsch – Gemini)?"""
        return bool(self._cloud and self._claude_jetzt)

    @property
    def pruefer(self):
        """Wer die Screenshots prüft: die Cloud-KI prüft ihre eigene Arbeit selbst, sonst das lokale Bildmodell."""
        return f"{self._cloud.name}" if self.mit_claude else self.vision

    @property
    def wer(self):
        """Wer gerade den Code schreibt – für die Statusmeldungen (Cloud wird immer genannt)."""
        return f"{self._cloud.name} (Cloud)" if self.mit_claude else self.model

    # ------------------------------------------------------------ Hilfen
    def _melde(self, text):
        self.coder._melde(text)

    def _kit_text(self):
        kit = (self.kit / "KIT.md").read_text(encoding="utf-8")
        try:     # die echten Namen – sonst raten die Modelle (--nn-color-red statt --nn-red) und Farben fallen still weg
            namen = sorted(set(re.findall(r"(--nn-[\w-]+)\s*:", (self.kit / "narco_ui.css").read_text(encoding="utf-8"))))
        except OSError:
            namen = []
        if namen:
            kit += ("\n\nCSS-Variablen des Kits – es gibt NUR diese (andere Namen wirken nicht, das Element bleibt "
                    "unsichtbar): " + ", ".join(namen) + "\n")
        bsp = self.kit / "beispiel"
        beispiel = "\n".join(f"DATEI: html/{n}\n```{'html' if n.endswith('html') else n.split('.')[-1]}\n"
                             f"{(bsp / n).read_text(encoding='utf-8').strip()}\n```" for n in ("index.html", "style.css", "script.js"))
        return kit, beispiel

    async def _chat(self, system, user, extra=None, bilder=()):
        """Schreibt mit Claude (wenn eingeschaltet, sieht dann auch Vorlage/Screenshot) oder dem lokalen Modell.
        Fällt Claude aus, übernimmt das lokale Modell – der Entwurf scheitert nicht am Internet."""
        if self.mit_claude:
            try:
                return await self._cloud.chat(system, [{"role": "user", "content": user}] + list(extra or []), bilder=bilder,
                                              max_tokens=64000)
            except Exception as e:  # noqa: BLE001
                if self._uebergabe:
                    raise
                self.log(f"{e} – nehme das lokale Modell {self.model}")
                self._melde(f"{e} Nehme das lokale Modell {self.model}.")
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}] + (extra or [])
        body = {"model": self.model, "stream": False, "messages": msgs,
                "options": {"num_ctx": max(self.coder.num_ctx, 12288), "temperature": 0.25}}
        for versuch in (1, 2):
            try:
                async with httpx.AsyncClient(timeout=900) as client:
                    r = await client.post(self.coder.ollama.rstrip("/") + "/api/chat", json=body)
                    if r.status_code == 404:
                        raise RuntimeError(f"Modell '{self.model}' fehlt – bitte 'ollama pull {self.model}' ausführen.")
                    r.raise_for_status()
                    return THINK_RE.sub("", r.json()["message"]["content"]).strip()
            except httpx.TimeoutException:
                # meist hängt Ollama beim Umladen zwischen Bild- und Coding-Modell – einmal neu versuchen
                if versuch == 2:
                    raise RuntimeError(f"{self.model} hat 15 Minuten nicht geantwortet (Grafikspeicher voll?). "
                                       "Bitte noch einmal versuchen.")
                self._melde(f"{self.model} antwortet nicht – neuer Versuch")

    def _ordner(self, name, art="fivem"):
        name = safe_name(name)
        pre = self.coder.prefix or ""
        if art == "web":
            # Web-Apps bekommen kein FiveM-Präfix ("narco_wetter_app" → "wetter_app")
            if pre and name.startswith(pre) and len(name) > len(pre):
                name = name[len(pre):]
        elif pre and not name.startswith(pre):
            name = pre + name
        return name, Path(self.coder.out) / name

    @staticmethod
    def vorlage_von(ordner: Path):
        """Bild, nach dem dieser Entwurf gebaut wurde (Kopie in .ui_versionen), sonst None."""
        p = Path(ordner) / ".ui_versionen" / "vorlage.png"
        return p if p.exists() else None

    @staticmethod
    def _vorlage_merken(ordner: Path, vorlage: Path):
        ziel = Path(ordner) / ".ui_versionen" / "vorlage.png"
        if Path(vorlage).resolve() == ziel.resolve():
            return
        ziel.parent.mkdir(parents=True, exist_ok=True)
        try:
            from PIL import Image
            Image.open(vorlage).save(ziel, "PNG")
        except Exception:  # noqa: BLE001
            shutil.copyfile(vorlage, ziel)

    def ziel(self, name=""):
        """Welcher Entwurf gemeint ist. Der zuletzt bearbeitete gewinnt, wenn der Name bis aufs Präfix gleich ist
        ("narco_wetter_app" → die Web-App "wetter_app", an der gerade gearbeitet wird)."""
        pre = self.coder.prefix or ""
        ohne = lambda n: n[len(pre):] if pre and n.startswith(pre) else n  # noqa: E731
        if self.letzter and (not name or ohne(safe_name(name)) == ohne(self.letzter)):
            o = Path(self.coder.out) / self.letzter
            if o.is_dir():
                return self.letzter, o
        return self.finden(name) if name else None

    @staticmethod
    def art_von(ordner: Path):
        try:
            a = (ordner / ART_DATEI).read_text(encoding="utf-8").strip()
            return a if a in ("web", "fivem") else "fivem"
        except OSError:
            return "web" if not (ordner / "fxmanifest.lua").exists() and (ordner / "html/index.html").exists() \
                and not (ordner / "html/narco_ui.css").exists() else "fivem"

    @staticmethod
    def _ui_dateien(files):
        """Nimmt nur die drei UI-Dateien aus der Modellantwort (auch ohne 'html/' davor)."""
        out = {}
        for pfad, code in files.items():
            p = pfad.replace("\\", "/").lower()
            if not p.startswith("html/"):
                p = "html/" + p.split("/")[-1]
            if p in UI_DATEIEN:
                out[p] = code
        return out

    def _sichern(self, ordner: Path, kommende=(), grund=""):
        return sichern(ordner, kommende, grund)

    def _schreiben(self, ordner: Path, dateien: dict, art="fivem"):
        warn = []
        html_neu = dateien.get("html/index.html")
        if html_neu is not None and (ordner / "html" / "nova_design.css").exists() and "nova_design.css" not in html_neu:
            # Anpassungen aus der Design-Ansicht bleiben eingebunden, auch wenn das Modell index.html neu schreibt
            m = list(re.finditer(r"</head\s*>", html_neu, re.I))
            if m:
                dateien["html/index.html"] = (html_neu[:m[-1].start()] + '<link rel="stylesheet" href="nova_design.css">\n'
                                              + html_neu[m[-1].start():])
        if art == "web":
            html = dateien.get("html/index.html")
            if html is not None:
                if "style.css" not in html and "html/style.css" in dateien:
                    html = html.replace("</head>", '<link rel="stylesheet" href="style.css">\n</head>', 1)
                if "script.js" not in html and "html/script.js" in dateien:
                    html = html.replace("</body>", '<script src="script.js"></script>\n</body>', 1)
                dateien["html/index.html"] = html
            css = dateien.get("html/style.css")
            if css is not None and "font-family" not in css:
                # ohne Angabe zeigt der Browser Times – System-Schrift wie in den Regeln
                dateien["html/style.css"] = "body { font-family: system-ui, 'Segoe UI', sans-serif; }\n" + css
            for pfad, code in dateien.items():
                z = ordner / pfad
                z.parent.mkdir(parents=True, exist_ok=True)
                z.write_text(code.rstrip() + "\n", encoding="utf-8")
            return warn
        html = dateien.get("html/index.html")
        if html is not None:
            # Kit sicher einbinden, auch wenn das Modell es vergessen hat
            if "narco_ui.css" not in html:
                html = html.replace("</head>", '<link rel="stylesheet" href="narco_ui.css">\n</head>', 1)
                warn.append("Kit-CSS war nicht eingebunden – automatisch ergänzt.")
            if "narco_ui.js" not in html:
                html = html.replace("<script src=\"script.js\"></script>",
                                    '<script src="narco_ui.js"></script>\n<script src="script.js"></script>', 1)
                if "narco_ui.js" not in html:
                    html = html.replace("</body>", '<script src="narco_ui.js"></script>\n</body>', 1)
                warn.append("Kit-JS war nicht eingebunden – automatisch ergänzt.")
            if "style.css" not in html and "html/style.css" in dateien:
                html = html.replace("</head>", '<link rel="stylesheet" href="style.css">\n</head>', 1)
            if "script.js" not in html:
                html = html.replace("</body>", '<script src="script.js"></script>\n</body>', 1)
            dateien["html/index.html"] = html
        js = dateien.get("html/script.js")
        if js is not None and "nn.demo" not in js:
            warn.append("Keine Beispieldaten (nn.demo) – die Vorschau zeigt evtl. nichts.")
        for pfad, code in dateien.items():
            z = ordner / pfad
            z.parent.mkdir(parents=True, exist_ok=True)
            z.write_text(code.rstrip() + "\n", encoding="utf-8")
        for k in KIT_DATEIEN:
            shutil.copy2(self.kit / k, ordner / "html" / k)
        return warn

    def _manifest(self, ordner: Path, name: str, callbacks):
        fx = ordner / "fxmanifest.lua"
        if fx.exists():
            text = fx.read_text(encoding="utf-8", errors="ignore")
            neu = text
            if "ui_page" not in neu:
                neu = neu.rstrip() + "\n\nui_page 'html/index.html'\n"
            if not re.search(r"files\s*{[^}]*html/", neu, re.S):
                neu = neu.rstrip() + "\nfiles { 'html/*.html', 'html/*.css', 'html/*.js' }\n"
            if neu != text:
                fx.write_text(neu, encoding="utf-8")
            return False
        fx.write_text(
            "fx_version 'cerulean'\ngame 'gta5'\nlua54 'yes'\n\n"
            f"description '{name} – NUI (Entwurf von Jarvis)'\n\n"
            "client_scripts { 'client.lua' }\n\n"
            "ui_page 'html/index.html'\nfiles { 'html/*.html', 'html/*.css', 'html/*.js' }\n", encoding="utf-8")
        cl = ordner / "client.lua"
        if not cl.exists():
            cbs = [c for c in callbacks if c and c != "close"]
            zeilen = [
                "-- Grundgerüst von Jarvis: öffnet die NUI zum Testen mit /" + name,
                "local offen = false\n",
                "local function oeffnen(daten)",
                "    offen = true",
                "    SetNuiFocus(true, true)",
                "    daten = daten or {}",
                "    daten.action = 'oeffnen'",
                "    SendNUIMessage(daten)",
                "end\n",
                "local function schliessen()",
                "    offen = false",
                "    SetNuiFocus(false, false)",
                "    SendNUIMessage({ action = 'close' })",
                "end\n",
                f"RegisterCommand('{name}', function() if offen then schliessen() else oeffnen({{}}) end end, false)\n",
                "RegisterNUICallback('close', function(_, cb)",
                "    schliessen()",
                "    cb({})",
                "end)",
            ]
            for c in cbs:
                zeilen += ["", f"RegisterNUICallback('{c}', function(data, cb)",
                           f"    -- TODO: an den Server weitergeben, z.B. TriggerServerEvent('{name}:server:{c}', data)",
                           "    cb({ ok = true })", "end)"]
            cl.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
        return True

    # ------------------------------------------------------------ Bild-Check
    def _screenshot(self, name, ziel: Path, art="fivem"):
        exe = _browser(self.browser_pfad)
        if not exe:
            return None, ["(Kein Edge/Chrome gefunden – Bild-Check übersprungen)"]
        url = f"{self.basis_url}/api/roh/{name}/html/index.html"
        groesse = "1920,1080" if art == "fivem" else "1100,900"
        try:
            return _screenshot_cdp(exe, url, ziel, groesse)
        except Exception as e:  # noqa: BLE001 – ohne DevTools: alter Weg über --screenshot
            self.log(f"Screenshot über DevTools nicht möglich ({e}) – nehme --screenshot")
        if ziel.exists():
            ziel.unlink()
        profil = tempfile.mkdtemp(prefix="nova_shot_")
        try:
            cmd = [exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                   "--no-default-browser-check", f"--user-data-dir={profil}", f"--window-size={groesse}",
                   "--virtual-time-budget=5000", "--enable-logging=stderr", "--v=0",
                   f"--screenshot={ziel}", url]
            if sys.platform != "win32" and hasattr(os, "geteuid") and os.geteuid() == 0:
                cmd.insert(1, "--no-sandbox")
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=60, errors="ignore",
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                log = (p.stderr or "") + (p.stdout or "")
            except subprocess.TimeoutExpired:
                return None, ["(Screenshot dauerte zu lange – Bild-Check übersprungen)"]
            # Neuere Edge-Versionen kehren sofort zurück und schreiben das Bild erst danach
            for _ in range(60):
                if ziel.exists() and ziel.stat().st_size > 0:
                    time.sleep(0.5)
                    break
                time.sleep(0.5)
        finally:
            shutil.rmtree(profil, ignore_errors=True)
        js = []
        for ln in log.splitlines():
            if "Uncaught" in ln or ("CONSOLE" in ln and "Error" in ln):
                m = re.search(r'"(Uncaught[^"]+)"', ln) or re.search(r"(Uncaught.*)", ln)
                js.append("JavaScript-Fehler: " + (m.group(1) if m else ln.strip())[:200])
        return (ziel if ziel.exists() else None), js[:5]

    @staticmethod
    def _b64(pfad: Path, min_kante=700, max_kante=1600):
        """Bild für das Bildmodell: kleine Screenshots vergrößern (Text wird sonst schlecht erkannt)."""
        daten = Path(pfad).read_bytes()
        try:
            import io
            from PIL import Image
            im = Image.open(io.BytesIO(daten)).convert("RGB")
            k = max(im.size)
            if k < min_kante:
                f = min_kante / k
                im = im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS)
            elif k > max_kante:
                im.thumbnail((max_kante, max_kante))
            buf = io.BytesIO()
            im.save(buf, "PNG")
            daten = buf.getvalue()
        except Exception:  # noqa: BLE001 – ohne Pillow das Original schicken
            pass
        return base64.b64encode(daten).decode()

    async def _vision(self, prompt, bilder, json_format=False, timeout=300, max_token=1500):
        """Fragt das Bildmodell. think=False: sonst „denkt“ qwen3-vl minutenlang und liefert eine leere Antwort."""
        if self.mit_claude:     # Claude schreibt gerade – dann prüft es auch selbst (das lokale Bildmodell irrte oft)
            return await self._cloud.chat("Du prüfst Screenshots von Benutzeroberflächen streng, aber fair. "
                                          "Melde nur, was im Bild wirklich zu sehen ist.",
                                          [{"role": "user", "content": prompt}], bilder=list(bilder),
                                          effort="low", max_tokens=4000)
        # qwen3-vl denkt trotz think=False (Ollama 0.40): die ganze Antwort landete im Denk-Feld, bis die Länge erreicht
        # war, „content“ blieb leer (2–3 Minuten je Vergleich, ohne Ergebnis). Ein vorbelegter leerer Denkblock
        # überspringt das Denken: Antwort in Sekunden. Kein format-Zwang – das JSON wird aus dem Text gelesen.
        body = {"model": self.vision, "stream": False, "think": False,
                "messages": [{"role": "user", "content": prompt, "images": list(bilder)},
                             {"role": "assistant", "content": "<think>\n\n</think>\n\n"}],
                "options": {"temperature": 0.1, "num_ctx": 12288, "num_predict": max_token}}
        async with httpx.AsyncClient(timeout=timeout) as client:
            url = self.coder.ollama.rstrip("/") + "/api/chat"
            r = await client.post(url, json=body)
            if r.status_code == 400 and "think" in (r.text or "").lower():
                body.pop("think", None)
                r = await client.post(url, json=body)
            if r.status_code == 404:
                raise RuntimeError(f"Bildmodell fehlt: ollama pull {self.vision}")
            r.raise_for_status()
            return THINK_RE.sub("", r.json()["message"].get("content") or "").strip()

    async def bauplan(self, vorlage: Path, art="fivem"):
        """Genaue Beschreibung der Vorlage zum Nachbauen (Layout, Farben, Texte, Icons)."""
        try:
            schluessel = (hashlib.sha1(Path(vorlage).read_bytes()).hexdigest(), art)
        except OSError:
            schluessel = None
        if schluessel in self._bauplaene:
            return self._bauplaene[schluessel]
        self._melde(f"{self.vision} liest die Vorlage")
        prompt = (
            "Du bekommst den Screenshot einer Benutzeroberfläche, die GENAU nachgebaut werden soll. "
            "Schreib einen Bauplan auf Deutsch, ohne Einleitung:\n"
            "1. GESAMT: Form (z.B. Karte hochkant, Verhältnis Breite:Höhe), Ecken, Rahmen, Schatten.\n"
            "2. HINTERGRUND: Farben als Hex-Werte (geschätzt), Verlauf mit Richtung, Grafiken darauf "
            "(z.B. große Sonne oben rechts, Wolke oben links) mit Lage und Größe.\n"
            "3. ELEMENTE von oben nach unten: je Zeile Position (links/Mitte/rechts), der Text WÖRTLICH, "
            "Schriftgröße im Verhältnis (riesig/groß/normal/klein), fett oder normal, Textfarbe.\n"
            "4. ICONS: welches Symbol, wo, Größe, Farbe.\n"
            "5. AUFTEILUNG: Spalten (z.B. 5 gleich breite Spalten), Trennlinien, Abstände.\n"
            "Lass nichts weg, erfinde nichts dazu.")
        plan = await self._vision(prompt, [self._b64(vorlage)])
        if len(plan) < 40:      # leere/zu kurze Antwort: einmal schlicht nachfragen
            plan = await self._vision("Beschreibe dieses Bild einer Benutzeroberfläche sehr genau: Aufbau von oben nach "
                                      "unten, alle Texte wörtlich, Farben, Icons.", [self._b64(vorlage)])
        if len(plan) < 40:
            raise RuntimeError("Das Bildmodell konnte die Vorlage nicht lesen – bitte das Bild noch einmal schicken.")
        plan = plan[:4000]
        try:
            m = messwerte(vorlage)
            if m:
                plan += ("\n\nMESSWERTE (aus dem Bild gemessen – exakt, haben Vorrang vor den geschätzten Angaben "
                         "oben):\n" + m)
        except Exception as e:  # noqa: BLE001
            self.log(f"Messwerte der Vorlage nicht möglich: {e}")
        if schluessel:
            self._bauplaene[schluessel] = plan
        return plan

    async def _bild_pruefen(self, bild: Path, aufgabe, art="fivem", vorlage: Path = None):
        """Gibt (fehler, abweichungen, note) zurück. Mit Vorlage ist die Note die Ähnlichkeit zur Vorlage."""
        was = ("eines Spielmenüs (FiveM, 1920x1080, dunkles Design mit Gold-Akzent)" if art == "fivem"
               else "einer Web-App im Browser")
        lesbar = ("unlesbarer Kontrast (z.B. weiße oder hellgraue Schrift auf hellem/gelbem Grund), überlappende oder "
                  "abgeschnittene Texte, Elemente außerhalb des Bildschirms, leere Bereiche wo Inhalt sein müsste, "
                  "zerbrochenes Layout, leere Kästchen statt Icons")
        if vorlage:
            prompt = (
                f"Bild 1 ist die VORLAGE des Nutzers. Bild 2 ist der Screenshot des Nachbaus ({was}); der Nachbau darf "
                "größer dargestellt sein – vergleiche das Aussehen, nicht die absolute Größe.\n"
                "Vergleiche genau: Anordnung, Hintergrund und Farben, Größenverhältnisse der Schrift, Texte und Zahlen, "
                "Icons und Grafiken, Spalten, Ecken.\n"
                "Liste die wichtigsten Abweichungen konkret als 'Vorlage: … / Nachbau: …' und echte Fehler im Nachbau "
                f"({lesbar}).\n"
                'Antworte auf Deutsch und NUR als JSON: {"abweichungen": ["…"], "fehler": ["…"], "aehnlichkeit": 1-10}. '
                "aehnlichkeit 10 = kaum vom Original zu unterscheiden, 5 = gleiche Inhalte aber anderes Aussehen, "
                "1 = hat nichts damit zu tun.")
            bilder = [self._b64(vorlage), self._b64(bild)]
        else:
            folien = "ARTEFAKT: FOLIEN" in aufgabe
            prompt = (
                f"Du prüfst den Screenshot {was}. Er soll: {aufgabe[:400]}\n"
                + ("WICHTIG: Das ist eine Präsentation, der Screenshot zeigt nur die ERSTE Folie (Titelfolie). Die übrigen "
                   "Folien sind ausgeblendet – melde sie NICHT als fehlend und verlange auf der Titelfolie keine Stichpunkte. "
                   "Prüfe nur, was auf dieser einen Folie zu sehen ist.\n" if folien else "") +
                f"Liste NUR echte, sichtbare Fehler: {lesbar}, kein Inhalt sichtbar, Teile der Aufgabe, die fehlen. "
                'Keine Geschmacksfragen. Antworte auf Deutsch und NUR als JSON: {"fehler": ["kurz und konkret", ...], "note": 1-10}. '
                'Ohne Fehler: {"fehler": [], "note": 9}.')
            bilder = [self._b64(bild)]
        schema = {"type": "object", "properties": {
            "abweichungen": {"type": "array", "items": {"type": "string"}, "maxItems": 8},
            "fehler": {"type": "array", "items": {"type": "string"}, "maxItems": 8},
            ("aehnlichkeit" if vorlage else "note"): {"type": "integer", "minimum": 1, "maximum": 10}},
            "required": (["abweichungen", "fehler", "aehnlichkeit"] if vorlage else ["fehler", "note"])}
        d = None
        for versuch in (1, 2):
            # zweiter Versuch bei unlesbarer Antwort
            text = await self._vision(prompt, bilder, json_format=schema, max_token=900)
            try:
                d = json.loads(text[text.find("{"):text.rfind("}") + 1])
                break
            except ValueError:
                continue
        if not isinstance(d, dict):
            return [], [], None
        # „keine sichtbaren Fehler“ o. ä. als Listeneintrag ist kein Fehler (sonst wird grundlos nachgebessert)
        leer = re.compile(r"^\W*(keine?|ohne)\b(\s+\w+){0,2}\s+(fehler|abweichung\w*|probleme?|auff[äa]llig\w*)\b[^,;:]{0,25}$|"
                          r"^\W*(nichts\s+(gefunden|auff[äa]llig\w*)|none|n/?a|-)\W*$", re.I)
        liste = lambda k: [str(f)[:220] for f in (d.get(k) or []) if str(f).strip() and not leer.match(str(f).strip())][:8]  # noqa: E731
        note = d.get("aehnlichkeit" if vorlage else "note")
        try:
            note = max(1, min(10, int(round(float(note)))))
        except (TypeError, ValueError):
            note = None
        return liste("fehler"), liste("abweichungen") if vorlage else [], note

    @staticmethod
    def _folien_inhalt(ordner: Path):
        """Folien liegen übereinander, der Screenshot zeigt nur die erste – Inhalt der anderen im HTML zählen."""
        try:
            h = (ordner / "html" / "index.html").read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return []
        teile = re.split(r'<(?:section|div)\b[^>]*class="[^"]*\bslide\b[^"]*"', h, flags=re.I)[1:]
        if not teile:
            return []
        fehler = []
        if len(teile) < 6:
            fehler.append(f"Nur {len(teile)} Folien – es sollen 6 bis 10 sein")
        titel = re.search(r"<h[12][^>]*>\s*Titelfolie\s*<", teile[0], re.I)
        if titel:
            fehler.append("Die Titelfolie heißt wörtlich „Titelfolie“ – als Überschrift das Thema der Präsentation nehmen")
        duenn = []
        for i, t in enumerate(teile[1:-1], start=2):       # Titel- und Abschlussfolie ausgenommen
            punkte = len(re.findall(r"<li\b", t, re.I)) + len(re.findall(r"<p\b", t, re.I))
            if punkte < 3 and not re.search(r"<(svg|table|canvas)\b", t, re.I):
                duenn.append(str(i))
        if duenn:
            fehler.append(f"Folie {', '.join(duenn)} hat kaum Inhalt (weniger als 3 Stichpunkte) – je 3 bis 5 "
                          "aussagekräftige Stichpunkte zum Thema ergänzen")
        return fehler

    @staticmethod
    def _css_variablen(ordner: Path):
        """var(--x) ohne Ersatzwert, die nirgends definiert ist (z.B. --nn-color-red statt --nn-red aus dem Kit):
        die Eigenschaft fällt dann still weg – Zeiger, Rahmen oder Farben sind unsichtbar."""
        import difflib
        h = ordner / "html"
        texte = {}
        for f in h.glob("*"):
            if f.suffix.lower() in (".css", ".html", ".js") and f.is_file():
                try:
                    texte[f.name] = f.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    pass
        definiert = set()
        for t in texte.values():
            definiert |= set(re.findall(r"(--[\w-]+)\s*:", t))
            definiert |= set(re.findall(r"setProperty\(\s*['\"`](--[\w-]+)", t))
        fehlt = {}
        for n, t in texte.items():
            if n.startswith("narco_ui"):            # das Kit selbst ist geprüft
                continue
            for v in re.findall(r"var\(\s*(--[\w-]+)\s*\)", t):
                if v not in definiert:
                    fehlt.setdefault(v, n)
        out = []
        for v, n in list(fehlt.items())[:6]:
            tipp = difflib.get_close_matches(v, sorted(definiert), n=1, cutoff=0.5)
            out.append(f"CSS-Variable {v} (in {n}) gibt es nicht – die Angabe wirkt nicht und das Element bleibt unsichtbar"
                       + (f"; richtig ist wohl {tipp[0]}" if tipp else ""))
        return out

    async def _check(self, name, ordner: Path, aufgabe, art="fivem", vorlage=None):
        """Screenshot + JS-Fehler + Bildmodell. Gibt (fehler, abweichungen, note, hinweise) zurück."""
        ziel = ordner / ".ui_versionen" / "check.png"
        ziel.parent.mkdir(parents=True, exist_ok=True)
        if ziel.exists():
            ziel.unlink()
        self._melde("Macht einen Screenshot der Vorschau")
        bild, js = await asyncio.to_thread(self._screenshot, name, ziel, art)
        hinweise = [j for j in js if j.startswith("(")]
        fehler = [j for j in js if not j.startswith("(")]
        abw, note = [], None
        if not bild and not hinweise:
            hinweise.append("(Screenshot fehlgeschlagen – Bild-Check übersprungen)")
        if "ARTEFAKT: FOLIEN" in aufgabe:
            fehler += self._folien_inhalt(ordner)
        fehler += self._css_variablen(ordner)
        if bild:
            self._melde(f"{self.pruefer} vergleicht mit der Vorlage" if vorlage else f"{self.pruefer} prüft den Screenshot")
            try:
                f, abw, note = await self._bild_pruefen(bild, aufgabe, art, vorlage)
                if vorlage and note is None and not abw:
                    hinweise.append("(Vergleich mit der Vorlage lieferte kein Ergebnis)")
                fehler += f
                if vorlage:
                    fa = form_abweichung(vorlage, bild)
                    if fa:
                        abw = [fa] + list(abw)
                        note = min(note or 5, 5)
            except Exception as e:  # noqa: BLE001
                hinweise.append(f"(Bild-Check nicht möglich: {e})")
        return fehler, abw, note, hinweise

    # ------------------------------------------------------------ Entwerfen / Ändern
    AUSGABE = ("Ausgabeformat STRIKT – vor JEDEM Codeblock eine eigene Zeile 'DATEI: <pfad>':\n"
               "DATEI: html/index.html\n```html\n...\n```\nDATEI: html/style.css\n```css\n...\n```\n"
               "DATEI: html/script.js\n```js\n...\n```\n")

    # Fertige Icons für Web-Apps (24er-Raster, Linien in currentColor) – das Coding-Modell zeichnet eigene Pfade
    # sonst oft falsch (alle Icons gleich, Stern statt Pin)
    WEB_ICONS = {
        "sonne": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',
        "wolke": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M7 18h10a4 4 0 0 0 .6-8A6 6 0 0 0 6.1 11 3.5 3.5 0 0 0 7 18z"/></svg>',
        "sonne_wolke": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 3v1.5M3.5 8H5M4.8 4.8l1 1M12.2 4.8l-1 1"/><path d="M5.2 11a3.5 3.5 0 1 1 6-3.4"/><path d="M9 20h8a3.5 3.5 0 0 0 .5-7 5 5 0 0 0-9.6 1.3A2.9 2.9 0 0 0 9 20z"/></svg>',
        "regen": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 15h10a4 4 0 0 0 .6-8A6 6 0 0 0 6.1 8 3.5 3.5 0 0 0 7 15z"/><path d="M8 18l-1 3M12 18l-1 3M16 18l-1 3"/></svg>',
        "schneefall": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 15h10a4 4 0 0 0 .6-8A6 6 0 0 0 6.1 8 3.5 3.5 0 0 0 7 15z"/><path d="M8 19h.01M12 21h.01M16 19h.01"/></svg>',
        "schnee": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 2v20M4 7l16 10M20 7L4 17"/></svg>',
        "gewitter": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 15h10a4 4 0 0 0 .6-8A6 6 0 0 0 6.1 8 3.5 3.5 0 0 0 7 15z"/><path d="M12 15l-2 4h4l-2 4"/></svg>',
        "nebel": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M3 8h18M5 12h14M3 16h18M7 20h10"/></svg>',
        "standort": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M12 22s7-6.2 7-12a7 7 0 0 0-14 0c0 5.8 7 12 7 12z"/><circle cx="12" cy="10" r="2.5"/></svg>',
        "wind": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M3 8h11a3 3 0 1 0-3-3M3 12h16a3 3 0 1 1-3 3M3 16h8"/></svg>',
        "tropfen": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z"/></svg>',
        "uhr": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
        "suche": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>',
        "menue": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 6h16M4 12h16M4 18h16"/></svg>',
        "play": '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5.5v13a1 1 0 0 0 1.5.9l10-6.5a1 1 0 0 0 0-1.7l-10-6.6A1 1 0 0 0 8 5.5z"/></svg>',
        "pause": '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/></svg>',
        "zurueck_titel": '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M18 6.5v11a1 1 0 0 1-1.6.8L9 13v4a1 1 0 0 1-2 0V7a1 1 0 0 1 2 0v4l7.4-5.3a1 1 0 0 1 1.6.8z"/></svg>',
        "vor_titel": '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M6 6.5v11a1 1 0 0 0 1.6.8L15 13v4a1 1 0 0 0 2 0V7a1 1 0 0 0-2 0v4L7.6 5.7A1 1 0 0 0 6 6.5z"/></svg>',
        "plus": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 5v14M5 12h14"/></svg>',
        "minus": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14"/></svg>',
        "haken": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
        "loeschen": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/></svg>',
        "bearbeiten": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h4L19 9l-4-4L4 16v4zM14 6l4 4"/></svg>',
        "lampe": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/></svg>',
        "blitz": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M13 2L4 14h7l-1 8 9-12h-7l1-8z"/></svg>',
        "thermometer": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 14.8V5a2 2 0 0 0-4 0v9.8a4 4 0 1 0 4 0z"/></svg>',
        "einstellungen": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg>',
        "benutzer": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg>',
        "auto": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 17h14v-4l-2-5H7l-2 5v4z"/><circle cx="8" cy="17" r="2"/><circle cx="16" cy="17" r="2"/></svg>',
        "geld": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="6" width="18" height="12" rx="2"/><circle cx="12" cy="12" r="2.5"/></svg>',
        "pfeil_rechts": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
        "schliessen": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
    }

    def _system_knapp(self, art="fivem"):
        """Kurzer Systemtext fürs Nachbessern bei Groq (Gratis-Tarif: höchstens 8000 Token je Anfrage) – der aktuelle
        Stand und die Fehlerliste stehen im Fix-Text, Kit-Anleitung und Beispiel werden nicht noch einmal geschickt."""
        if art == "web":
            return ("Du bist UI-Designer und besserst eine eigenständige Web-App (HTML, CSS, JavaScript, kein FiveM, kein "
                    "nn.*-Kit) nach. Behalte Aufbau, Texte und Daten, ändere nur die genannten Punkte. Text gut lesbar "
                    "(Kontrast mindestens 4.5:1). Die App steht mittig und passt ohne Scrollen in die Seite.\n" + self.AUSGABE)
        try:
            namen = sorted(set(re.findall(r"(--nn-[\w-]+)\s*:", (self.kit / "narco_ui.css").read_text(encoding="utf-8"))))
        except OSError:
            namen = []
        return ("Du bist UI-Designer und besserst ein FiveM-NUI-Menü nach, das mit dem Narco-UI-Kit gebaut ist "
                "(narco_ui.css und narco_ui.js sind schon eingebunden – nicht ausgeben, nicht ändern; nn.* bleibt wie im "
                "aktuellen Stand). Behalte Aufbau, Texte und Daten, ändere nur die genannten Punkte.\n"
                + (f"Es gibt NUR diese CSS-Variablen des Kits: {', '.join(namen)}. Andere Namen (z.B. --nn-color-red) "
                   "wirken nicht.\n" if namen else "") + self.AUSGABE)

    def _system(self, art="fivem", vorlage=False):
        if art == "web":
            icons = "\n".join(f"{k}: {v}" for k, v in self.WEB_ICONS.items())
            return (
                "Du bist UI-Designer und baust eine EIGENSTÄNDIGE Web-App (eine Seite aus HTML, CSS und JavaScript, läuft "
                "im Browser). Das ist KEIN FiveM-Menü und hat nichts mit einem Spiel zu tun: kein fxmanifest, kein Lua, "
                "kein nn.*-Kit, keine NUI-Nachrichten.\n"
                "Regeln:\n"
                "- Modernes, sauberes Design. Text muss gut lesbar sein (Kontrast mindestens 4.5:1 – nie weiße oder "
                "hellgraue Schrift auf hellem oder gelbem Grund).\n"
                "- Icons: nimm die fertigen SVG-Icons unten (genau so einfügen, Größe per CSS width/height, Farbe per "
                "color). Name = Bedeutung: regen = Wolke mit Tropfen, schneefall = Wolke mit Flocken, gewitter = "
                "Wolke mit Blitz – nimm gewitter NUR für Gewitter. Braucht ein Knopf ein Symbol (Play/Pause/Vor/Zurück, "
                "Mülleimer zum Löschen eines Eintrags), nimm dieses Icon statt eigene Pfade oder Striche zu zeichnen. "
                "Ziffern, Rechenzeichen (+ − × ÷ = ,), Buchstaben wie C und beschriftete Knöpfe (Start, Zurücksetzen, "
                "Einzahlen) bleiben TEXT – dafür nie ein Icon. Ein Icon nur, wenn seine Bedeutung genau passt. Keine Emojis, keine Bilddateien, keine CDNs, keine Schriften aus dem Internet (System-Schrift: "
                "system-ui, 'Segoe UI', sans-serif).\n"
                "- Jedes Element, das script.js per getElementById/querySelector anspricht, muss es in index.html geben.\n"
                "- Animationen mit CSS (@keyframes, transition) oder requestAnimationFrame; bei "
                "prefers-reduced-motion abschalten.\n"
                "- Die App steht sofort sichtbar mittig auf der Seite; sie muss ohne Daten von außen funktionieren – "
                "realistische deutsche Beispieldaten direkt im Script.\n"
                + ("- Es gibt eine VORLAGE: Baue sie so genau wie möglich nach – Aufbau, Farben, Größenverhältnisse, "
                   "Texte und Icons aus dem Bauplan haben Vorrang vor eigenen Ideen. MESSWERTE gelten exakt. Felder im "
                   "Farbraster, die sich deutlich von der Kartenfarbe abheben (z.B. ein bunter Verlauf oben), sind eigene "
                   "Elemente – ein Bild/Cover/Grafik-Feld: als div mit dieser Farbe bzw. linear-gradient in genau dieser "
                   "Lage nachbauen, nicht als Seitenhintergrund.\n" if vorlage else "")
                + f"\n=== FERTIGE ICONS ===\n{icons}\n\n" + self.AUSGABE +
                "Danach eine Zeile:\nZUSAMMENFASSUNG: <1-2 Sätze auf Deutsch, was die App zeigt und kann>")
        kit, beispiel = self._kit_text()
        regel = ("Es gibt eine VORLAGE des Nutzers: Baue sie so genau wie möglich nach. Aufbau, Farben, Größen und "
                 "Texte aus dem Bauplan haben Vorrang vor den Farben des Kits; nutze die Kit-Bausteine nur, wo sie passen."
                 if vorlage else
                 "Du baust AUSSCHLIESSLICH aus dem UI-Kit unten – erfinde keine eigenen Farben, Schriften oder "
                 "Komponenten. Halte Struktur und Code-Stil des Beispiels ein.")
        return (
            "Du bist UI-Designer für den FiveM-Server 'Narco Nation' und baust NUI-Menüs (HTML/CSS/JS, läuft im "
            f"Spiel über CEF). {regel}\n\n"
            f"{kit}\n\n=== BEISPIEL (Schwarzmarkt-Shop, so sieht gute Arbeit aus) ===\n{beispiel}\n\n"
            + self.AUSGABE +
            "Danach zwei Zeilen:\n"
            "CALLBACKS: <kommagetrennte nn.post-Namen, z.B. kaufen, close>\n"
            "ZUSAMMENFASSUNG: <1-2 Sätze auf Deutsch, was das Menü zeigt und kann>")

    # ------------------------------------------------------------ Nova zuerst, Claude bei Bedarf
    def _passt(self, res):
        """(passt, grund) – passt das Ergebnis des lokalen Modells, oder soll Claude übernehmen?"""
        if not self.pruefen_an:
            return True, ""
        ab = res.get("abgleich") or {}
        if ab.get("note") is not None and ab["note"] < 7:
            return False, f"Ähnlichkeit zur Vorlage nur {ab['note']}/10"
        offen = res.get("offen") or []
        if len(offen) >= 2:
            return False, f"{len(offen)} sichtbare Fehler: " + "; ".join(offen[:2])
        return True, ""

    async def _mit_uebergabe(self, arbeit, rueckgaengig_name=None):
        """Cloud-Hilfe je nach Modus: aus → nur Nova; fragen → erst Nova, passt es nicht: Knöpfe „Mit Claude“ /
        „Mit Gemini“; auto → erst Nova, dann Gemini, schafft Gemini es nicht: Claude ohne Nachfrage (mit Hinweis);
        gemini / immer → Gemini bzw. Claude schreibt direkt."""
        modus = self.claude.modus if self.claude else "aus"
        gem = self.gemini if (self.gemini and self.gemini.bereit) else None
        grq = self.groq if (self.groq and self.groq.bereit) else None
        frei = {"gemini": gem, "groq": grq}
        if self.wunsch and self._cloud:
            # „mit Gemini“/„mit Claude“: ausdrücklicher Wunsch – genau diese KI schreibt; scheitert sie, sagen wir das
            # (kein stilles Ausweichen aufs lokale Modell)
            self._claude_jetzt = self._uebergabe = True
            try:
                ki = self._ki_name(self._cloud)
                res = await arbeit()
                res["claude"] = True
                res["ki"] = ki
                return res
            finally:
                self._claude_jetzt = self._uebergabe = False
        if modus in frei and not frei[modus]:
            nm = "Gemini" if modus == "gemini" else "Groq"
            res = await arbeit()
            res["warnings"].append(f"„Immer {nm}“ ist eingestellt, aber es ist kein {nm}-Schlüssel eingetragen – "
                                   "Nova hat es allein gemacht.")
            return res
        if modus in ("immer", "gemini", "groq"):
            self._wahl = modus if modus in frei else "claude"
            self._claude_jetzt = True
            try:
                res = await arbeit()
                res["ki"] = {"gemini": "Gemini", "groq": "Groq"}.get(modus, "Claude")
                return res
            finally:
                self._claude_jetzt = False
                self._wahl = ""
        res = await arbeit()
        if modus not in ("fragen", "auto"):
            return res
        ok, grund = self._passt(res)
        if ok:
            return res
        if modus == "fragen":
            wahl = None
            if self.fragen:
                wahl = await self.fragen(
                    f"Mein Ergebnis für **{res['title']}** passt noch nicht ({grund}). Soll eine Cloud-KI es übernehmen? "
                    + (" und ".join(n for n, h in (("Gemini", gem), ("Groq", grq)) if h) + (" sind" if gem and grq else " ist")
                       + " gratis, " if (gem or grq) else "") + f"{self.claude.name} kostet etwas Guthaben bei Anthropic.",
                    ["Mit Claude"] + (["Mit Gemini"] if gem else []) + (["Mit Groq"] if grq else []) + ["So lassen"])
            if wahl not in ("Mit Claude", "Mit Gemini", "Mit Groq"):
                res["warnings"].append(f"Passt noch nicht ({grund}) – die Cloud-KI wurde nicht gefragt." if not self.fragen
                                       else f"Passt noch nicht ({grund}) – so gelassen.")
                return res
            reihe = [{"Mit Gemini": "gemini", "Mit Groq": "groq"}.get(wahl, "claude")]
        else:                           # auto: erst Gemini, dann Groq (gratis), zuletzt Claude
            reihe = [k for k in ("gemini", "groq") if frei[k]] + ["claude"]
        lokal, bisher, hinweis = res, None, ""
        zuruecknehmen = bool(rueckgaengig_name)   # Änderung: erst den alten Versuch zurücknehmen, dann neu umsetzen
        for i, wer in enumerate(reihe):
            name = {"gemini": "Gemini", "groq": "Groq"}.get(wer) or self.claude.name
            self._melde(f"Hinweis: {hinweis} – {name} (Cloud) übernimmt ohne Nachfrage" if hinweis
                        else f"Ergebnis passt nicht ({grund}) – {name} (Cloud) übernimmt")
            self._wahl = wer
            self._claude_jetzt = self._uebergabe = True
            try:
                if zuruecknehmen:
                    self.rueckgaengig(rueckgaengig_name)
                    zuruecknehmen = False
                neu = await arbeit()
            except Exception as e:  # noqa: BLE001
                self.log(f"{name}-Übernahme fehlgeschlagen: {e}")
                hinweis = f"{name} konnte nicht übernehmen ({str(e)[:120]})"
                continue
            finally:
                self._claude_jetzt = self._uebergabe = False
                self._wahl = ""
            ok2, grund2 = self._passt(neu)
            if not ok2 and i < len(reihe) - 1:     # Gemini/Groq hat es nicht geschafft → die nächste, ohne Nachfrage
                hinweis = f"{name} hat es nicht geschafft ({grund2})"
                bisher = neu
                bisher["ki"] = {"gemini": "Gemini", "groq": "Groq"}.get(wer, "Claude")
                zuruecknehmen = bool(rueckgaengig_name)
                continue
            neu["warnings"].insert(0, f"Nova allein: {grund} – {name} hat übernommen."
                                   + (f" Hinweis: {hinweis}, deshalb {name} ohne Nachfrage." if hinweis else ""))
            neu["claude"] = True
            neu["ki"] = {"gemini": "Gemini", "groq": "Groq"}.get(wer, "Claude")
            return neu
        if bisher is not None:          # Gemini/Groq war nicht perfekt, die nächste KI ist ausgefallen – deren Stand bleibt
            bisher["warnings"].insert(0, f"Hinweis: {hinweis}. Der Stand von {bisher['ki']} bleibt.")
            bisher["claude"] = True
            return bisher
        if rueckgaengig_name:          # Novas Stand wieder herstellen, er ist besser als nichts
            ordner = Path(lokal["folder"])
            for f in lokal.get("files", []):
                (ordner / f["path"]).write_text(f["code"], encoding="utf-8")
        lokal["warnings"].append(f"Die Cloud-KI konnte nicht übernehmen: {hinweis}")
        return lokal

    async def entwerfen(self, name, beschreibung, original=None, art="fivem", vorlage: Path = None):
        return await self._mit_uebergabe(lambda: self._entwerfen(name, beschreibung, original, art, vorlage))

    async def aendern(self, aenderung, name="", vorlage: Path = None):
        ziel = {}

        async def arbeit():
            r = await self._aendern(aenderung, name, vorlage)
            ziel["name"] = r["title"]
            return r
        modus = self.claude.modus if self.claude else "aus"
        if modus in ("fragen", "auto") and not self.wunsch:
            # erst Nova; für die Übernahme muss die Änderung zurückgenommen werden → Name nach dem ersten Lauf
            self._claude_jetzt = False
            res = await arbeit()
            ok, _ = self._passt(res)
            if ok:
                return res
            erledigt = {"n": 0}

            async def nochmal():
                erledigt["n"] += 1
                return res if erledigt["n"] == 1 else await arbeit()
            return await self._mit_uebergabe(nochmal, rueckgaengig_name=ziel["name"])
        return await self._mit_uebergabe(arbeit)

    async def _entwerfen(self, name, beschreibung, original=None, art="fivem", vorlage: Path = None):
        art = art if art in ("web", "fivem") else "fivem"
        name, ordner = self._ordner(name, art)
        kontext = ""
        if art == "fivem":
            for f in ("config.lua", "client.lua"):
                p = ordner / f
                if p.exists():
                    kontext += f"\n--- {f} (vorhandene Resource – Daten und Event-Namen passend verwenden) ---\n" + \
                               p.read_text(encoding="utf-8", errors="ignore")[:3500]
        plan = await self.bauplan(vorlage, art) if vorlage else ""
        orig = "\n".join(f"- {t}" for t in (original or []) if t.strip())
        was = "Web-App" if art == "web" else "Menü"
        user = ((f"=== VORHANDENE RESOURCE ===\n{kontext}\n\n" if kontext else "") +
                (f"=== BAUPLAN DER VORLAGE (vom Bildmodell – so genau wie möglich nachbauen) ===\n{plan}\n\n" if plan else "") +
                (f"=== ORIGINALWORTE DES NUTZERS (haben Vorrang) ===\n{orig}\n\n" if orig else "") +
                f"=== AUFGABE ===\nName: {name}\n{was}: {beschreibung}\n"
                + ("Baue genau dieses Menü mit allen genannten Details. Realistische Beispieldaten in nn.demo."
                   if art == "fivem" else "Baue genau diese App mit allen genannten Details."))
        self._melde(f"{self.wer} entwirft die {was}" if art == "web" else f"{self.wer} entwirft das Menü")
        t0 = datetime.datetime.now()
        if vorlage and self.mit_claude:
            user = "Das Bild oben ist die VORLAGE – baue sie so genau wie möglich nach (Aufbau, Farben, Abstände, Texte).\n\n" + user
        antwort = await self._chat(self._system(art, bool(plan)), user, bilder=[vorlage] if vorlage else ())
        dateien = self._ui_dateien(parse_files(antwort))
        if "html/index.html" not in dateien:
            raise RuntimeError("Das Modell hat keine index.html geliefert – bitte noch einmal versuchen.")
        return await self._fertig(name, ordner, dateien, antwort, beschreibung, user, neu=True, t0=t0,
                                  art=art, vorlage=vorlage, plan=plan)

    async def _aendern(self, aenderung, name="", vorlage: Path = None):
        gef = self.ziel(name)
        if gef:
            name, ordner = gef
        elif name:
            name, ordner = self._ordner(name)
        else:
            raise RuntimeError("Welches Menü soll ich ändern? Bitte den Namen nennen.")
        if not (ordner / "html/index.html").exists():
            raise RuntimeError(f"In {name} gibt es noch keine Oberfläche (html/index.html).")
        art = self.art_von(ordner)
        plan = await self.bauplan(vorlage, art) if vorlage else ""
        jetzt = "\n".join(f"DATEI: {f}\n```{f.split('.')[-1]}\n{(ordner / f).read_text(encoding='utf-8', errors='ignore')}\n```"
                          for f in UI_DATEIEN if (ordner / f).exists())
        offen = ""
        if plan:
            try:
                ab = json.loads((ordner / ".ui_versionen" / "abgleich.json").read_text(encoding="utf-8"))
                offen = "\n".join(f"- {a}" for a in ab.get("abweichungen", []))
            except (OSError, ValueError):
                pass
        user = (f"=== AKTUELLER STAND von {name} ===\n{jetzt}\n\n" +
                (f"=== BAUPLAN DER VORLAGE (vom Bildmodell – daran angleichen) ===\n{plan}\n\n" if plan else "") +
                (f"=== NOCH OFFENE ABWEICHUNGEN VOM LETZTEN VERGLEICH (zuerst beheben) ===\n{offen}\n\n" if offen else "") +
                f"=== GEWÜNSCHTE ÄNDERUNG ===\n{aenderung}\n"
                "Setze nur diese Änderung um und lass alles andere unverändert. Gib JEDE Datei, die du änderst, "
                "vollständig aus (nicht nur Ausschnitte). Unveränderte Dateien weglassen.")
        self._melde(f"{self.wer} ändert die Oberfläche")
        t0 = datetime.datetime.now()
        bilder = [b for b in (vorlage, ordner / ".ui_versionen" / "check.png") if b and Path(b).is_file()]
        if bilder and self.mit_claude:
            user = ("Bilder oben: " + ("zuerst die VORLAGE, dann " if vorlage else "") +
                    "der letzte Screenshot des aktuellen Stands.\n\n" + user)
        antwort = await self._chat(self._system(art, bool(plan)), user, bilder=bilder)
        dateien = self._ui_dateien(parse_files(antwort))
        if not dateien:
            raise RuntimeError("Das Modell hat keine geänderte Datei geliefert – bitte die Änderung genauer beschreiben.")
        return await self._fertig(name, ordner, dateien, antwort, aenderung, user, neu=False, t0=t0,
                                  art=art, vorlage=vorlage, plan=plan)

    async def _fertig(self, name, ordner, dateien, antwort, aufgabe, user, neu, t0, art="fivem", vorlage=None, plan=""):
        ordner.mkdir(parents=True, exist_ok=True)
        gesichert = self._sichern(ordner, list(dateien), "" if neu else aufgabe)
        warn = self._schreiben(ordner, dateien, art)
        (ordner / ART_DATEI).write_text(art, encoding="utf-8")
        if vorlage:
            self._vorlage_merken(ordner, vorlage)
        if art == "fivem":
            m = re.search(r"CALLBACKS:\s*(.+)", antwort)
            callbacks = [c.strip().strip("'\"") for c in m.group(1).split(",")] if m else []
            callbacks = [c for c in callbacks if re.match(r"^[A-Za-z_]\w{0,40}$", c)]
            if self._manifest(ordner, name, callbacks):
                warn.append(f"fxmanifest.lua und client.lua (Testbefehl /{name}) wurden neu angelegt.")
        self.letzter = name

        abgleich = None          # {"note": 1-10, "abweichungen": [...]} – nur mit Vorlage
        if self.pruefen_an:
            runden = max(1, int(self._runden_vorlage)) if vorlage else 2
            verlauf = [{"role": "assistant", "content": antwort}]
            beste = None         # (punkte, runde, dateien, fehler, abgleich) – Nachbessern macht es manchmal schlechter
            for runde in range(runden + 1):
                fehler, abw, note, hinweise = await self._check(name, ordner, aufgabe, art, vorlage)
                warn += [h for h in hinweise if h not in warn]
                ab_jetzt = {"note": note, "abweichungen": abw[:5]} if vorlage and note is not None else None
                punkte_jetzt = (note if note is not None else 5) * 10 - 6 * len(fehler)
                if beste is None or punkte_jetzt > beste[0]:
                    stand = {f: (ordner / f).read_text(encoding="utf-8") for f in UI_DATEIEN if (ordner / f).exists()}
                    beste = (punkte_jetzt, runde, stand, list(fehler), ab_jetzt, antwort)
                if ab_jetzt:
                    abgleich = ab_jetzt
                gut = not fehler and (not vorlage or (note or 0) >= 8 or (note is None and not abw))
                # nur abbrechen, wenn es gar keinen Screenshot gibt – ein unklarer Vergleich ist kein Grund
                kein_bild = any(h.startswith(("(Screenshot", "(Kein Edge")) for h in hinweise)
                if gut or runde == runden or kein_bild:
                    if gut and not vorlage and not any(h.startswith("(") for h in hinweise):
                        warn.append("Bild-Check: keine sichtbaren Fehler gefunden.")
                    break
                punkte = [f"- Fehler: {f}" for f in fehler] + [f"- Abweichung von der Vorlage: {a}" for a in abw]
                self._melde(f"Bessert nach (Runde {runde + 1} von {runden})" if vorlage else f"Bessert {len(fehler)} Fehler nach")
                aktuell = "\n".join(f"DATEI: {f}\n```{f.split('.')[-1]}\n{(ordner / f).read_text(encoding='utf-8')}\n```"
                                    for f in UI_DATEIEN if (ordner / f).exists())
                fix = (("Der Vergleich mit der Vorlage" if vorlage else "Der Screenshot-Check") + " hat ergeben:\n" +
                       "\n".join(punkte) + (f"\n\nÄhnlichkeit zur Vorlage bisher: {note}/10." if vorlage and note else "") +
                       (f"\n\nZur Erinnerung der Bauplan der Vorlage:\n{plan[:2500]}" if plan else "") +
                       f"\n\nAktueller Stand:\n{aktuell}\n\nBehebe genau diese Punkte. Alles, was schon stimmt (Aufbau, Texte, "
                       "Zahlen, Icons, Farben), bleibt unverändert – nichts umbauen oder neu erfinden. Gib jede geänderte Datei vollständig aus "
                       "(DATEI: html/...), Rest weglassen. Danach wieder " +
                       ("CALLBACKS: und ZUSAMMENFASSUNG:." if art == "fivem" else "ZUSAMMENFASSUNG:."))
                try:
                    bilder = [b for b in (vorlage, ordner / ".ui_versionen" / "check.png") if b and Path(b).is_file()]
                    if bilder and self.mit_claude:
                        fix = ("Bilder: " + ("zuerst die VORLAGE, dann " if vorlage else "") +
                               "der Screenshot deines aktuellen Stands. Vergleiche selbst genau und behebe die Unterschiede.\n\n" + fix)
                    # Groq (Gratis-Tarif) hat ein kleines Limit je Anfrage: der Verlauf enthält den Code doppelt (alte
                    # Antwort + „Aktueller Stand“) – dann nur die Aufgabe und den Fix mit dem aktuellen Stand schicken
                    knapp = self.mit_claude and getattr(self, "groq", None) is not None and self._cloud is self.groq
                    if knapp:
                        antwort2 = await self._chat(self._system_knapp(art),
                                                    f"=== AUFGABE ===\nName: {name}\n{aufgabe[:1500]}\n\n{fix}", bilder=bilder)
                    else:
                        antwort2 = await self._chat(self._system(art, bool(plan)), user,
                                                    verlauf + [{"role": "user", "content": fix}], bilder=bilder)
                    d2 = self._ui_dateien(parse_files(antwort2))
                    if not d2:
                        break
                    warn += self._schreiben(ordner, d2, art)
                    verlauf += [{"role": "user", "content": fix}, {"role": "assistant", "content": antwort2}]
                    if not vorlage:
                        warn.append("Nach dem Bild-Check nachgebessert: " + "; ".join(fehler[:3]))
                    antwort = antwort2 if "ZUSAMMENFASSUNG" in antwort2 else antwort
                    # danach wird wieder geprüft (vorher: ohne Vorlage einmal nachbessern, ohne Kontrolle)
                except Exception as e:  # noqa: BLE001
                    warn.append(f"Nachbessern fehlgeschlagen: {e}")
                    break

        if self.pruefen_an and beste is not None:
            if beste[1] != runde:
                # eine frühere Runde war besser: die wiederherstellen
                for f in UI_DATEIEN:
                    if f in beste[2]:
                        (ordner / f).write_text(beste[2][f], encoding="utf-8")
                    elif (ordner / f).exists():
                        (ordner / f).unlink()
                warn.append(f"Die Nachbesserung war schlechter – Stand nach Runde {beste[1]} wiederhergestellt.")
                abgleich = beste[4] or abgleich
                antwort = beste[5]      # auch die Zusammenfassung dieser Runde (sonst beschrieb sie den verworfenen Stand)
            if beste[3]:
                warn.append("Noch sichtbar: " + "; ".join(beste[3][:3]))
        if abgleich:
            try:
                (ordner / ".ui_versionen" / "abgleich.json").write_text(
                    json.dumps(abgleich, ensure_ascii=False), encoding="utf-8")
            except OSError:
                pass
        sm = re.search(r"ZUSAMMENFASSUNG:\s*(.+)", antwort)
        summary = sm.group(1).strip().split("\n")[0] if sm else ""
        dauer = (datetime.datetime.now() - t0).total_seconds()
        self.log(f"UI {'entworfen' if neu else 'geändert'} ({art}{', nach Vorlage' if vorlage else ''}) in {dauer:.0f} s: {ordner}")
        files = [{"path": f, "code": (ordner / f).read_text(encoding="utf-8")} for f in UI_DATEIEN if (ordner / f).exists()]
        return {"title": name, "folder": str(ordner), "summary": summary, "warnings": warn,
                "used": ["UI-Kit Narco Nation"] if art == "fivem" else ["Web-App"],
                "files": files, "version": gesichert.name if gesichert else None, "art": art, "abgleich": abgleich,
                "offen": list(beste[3]) if self.pruefen_an and beste is not None else []}

    async def teil_aendern(self, ordner: Path, wunsch: str, auswahl: dict):
        """Ändert nur die angeklickte Stelle eines Artefakts (Suchen/Ersetzen statt alles neu schreiben).
        Gibt {datei, alt, neu, version} zurück oder None, wenn das Modell keine eindeutig passende Stelle liefert."""
        ordner = Path(ordner)
        text = _text_ohne_tags(auswahl.get("html") or auswahl.get("text") or "")[:400]
        stueck = " ".join(text.split()[:6])
        kandidaten = [f for f in UI_DATEIEN if (ordner / f).is_file()]
        datei = kandidaten[0] if kandidaten else None
        if stueck:      # wo steht der angeklickte Text? (Folien werden oft erst per Skript gebaut)
            for f in kandidaten:
                inhalt = (ordner / f).read_text(encoding="utf-8", errors="ignore")
                if stueck in _text_ohne_tags(inhalt) or stueck in inhalt:
                    datei = f
                    break
        if not datei:
            return None
        code = (ordner / datei).read_text(encoding="utf-8", errors="ignore")
        if len(code) > 60000:
            return None
        user = (f"DATEI: {datei}\n```\n{code}\n```\n\n"
                f"ANGEKLICKTES ELEMENT (so steht es gerade auf der Seite):\n{(auswahl.get('html') or '')[:3000]}\n"
                + (f"Ort: {auswahl.get('pfad')}\n" if auswahl.get("pfad") else "") +
                f"\nWUNSCH: {wunsch}")
        modus = self.claude.modus if self.claude else "aus"
        wahl = {"immer": "claude", "gemini": "gemini", "groq": "groq"}.get(modus, "")
        if wahl == "gemini" and not (self.gemini and self.gemini.bereit):
            wahl = ""
        if wahl == "groq" and not (self.groq and self.groq.bereit):
            wahl = ""
        self._wahl, self._claude_jetzt = wahl, bool(wahl)
        try:
            self._melde(f"{self.wer} ändert die ausgewählte Stelle")
            antwort = await self._chat(TEIL_SYSTEM, user)
        finally:
            self._wahl, self._claude_jetzt = "", False
        paare = [(a.strip("\n"), n.strip("\n")) for a, n in TEIL_RE.findall(antwort or "")]
        neu_code = teil_ersetzen(code, paare) if paare else None
        if neu_code is None or neu_code == code:
            return None
        v = sichern(ordner, (), wunsch)
        (ordner / datei).write_text(neu_code, encoding="utf-8")
        alt_t = " … ".join(_text_ohne_tags(a) for a, _ in paare if _text_ohne_tags(a))
        neu_t = " … ".join(_text_ohne_tags(n) for _, n in paare if _text_ohne_tags(n))
        self.letzter = ordner.name
        return {"datei": datei, "alt": alt_t[:400], "neu": neu_t[:400], "version": v.name if v else ""}

    def finden(self, name):
        """Sucht einen vorhandenen Entwurf (auch ohne Präfix oder nur mit Teil des Namens)."""
        roh = safe_name(name or "")
        if not roh:
            return None
        basis = Path(self.coder.out)
        for kandidat in (roh, (self.coder.prefix or "") + roh):
            if (basis / kandidat).is_dir():
                return kandidat, basis / kandidat
        if basis.is_dir():
            treffer = sorted(d for d in basis.iterdir() if d.is_dir() and roh.lower() in d.name.lower())
            if treffer:
                return treffer[0].name, treffer[0]
        return None

    def rueckgaengig(self, name=""):
        """Stellt die letzte gesicherte Version der NUI wieder her."""
        if name:
            gef = self.finden(name)
            name, ordner = gef if gef else self._ordner(name)
        elif self.letzter:
            name, ordner = self.letzter, Path(self.coder.out) / self.letzter
        else:
            raise RuntimeError("Welches Menü? Bitte den Resource-Namen nennen.")
        vdir = ordner / ".ui_versionen"
        versionen = sorted(d for d in vdir.iterdir() if d.is_dir() and VERSION_RE.match(d.name)) if vdir.exists() else []
        if not versionen:
            raise RuntimeError(f"Für {name} gibt es keine ältere Version.")
        v = versionen[-1]
        for f in UI_DATEIEN:
            if (v / f).exists():
                shutil.copy2(v / f, ordner / f)
        if (v / ".neu").exists():
            for f in (v / ".neu").read_text(encoding="utf-8").split():
                if f in UI_DATEIEN and (ordner / f).exists():
                    (ordner / f).unlink()
        shutil.rmtree(v, ignore_errors=True)
        self.letzter = name
        files = [{"path": f, "code": (ordner / f).read_text(encoding="utf-8")} for f in UI_DATEIEN if (ordner / f).exists()]
        return {"title": name, "folder": str(ordner), "summary": f"Version vom {v.name[6:8]}.{v.name[4:6]}. {v.name[9:11]}:{v.name[11:13]} Uhr wiederhergestellt.",
                "warnings": [], "used": [], "files": files, "uebrig": len(versionen) - 1}
