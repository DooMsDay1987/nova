"""Einstellungen: alles, was das Einstellungsfenster (Zahnrad unten links) anzeigt und ändert.

- Werte werden in config.json geschrieben (vorher einmalig Sicherung config.json.bak) und – wo möglich – sofort
  übernommen, ohne Jarvis neu zu starten.
- KI-Modelle: installierte Ollama-Modelle (Größe, Fähigkeiten, GPU-Anteil), Installieren mit Fortschritt, Löschen.
- Grafikkarte: Erkennung über Windows (alle Hersteller) und nvidia-smi, plus was gerade auf der GPU läuft.
"""
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx

IS_WIN = sys.platform == "win32"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Empfehlungen zum Installieren. Größen sind Download-Größen laut Ollama-Bibliothek (Q4, gerundet) –
# sobald ein Modell installiert ist, zeigt Jarvis die echte Größe von Ollama an.
KATALOG = [
    {"name": "qwen3:14b", "rolle": "chat", "gb": 9.3, "text": "Bestes Allround-Modell für 16 GB – gute Antworten, Werkzeuge, Denkmodus."},
    {"name": "qwen3:8b", "rolle": "chat", "gb": 5.2, "text": "Schnell und sparsam – lässt Platz für Spracherkennung und Bilder."},
    {"name": "gemma4:12b", "rolle": "chat", "gb": 8.0, "text": "Google Gemma 4 – stark bei Sprache und kann Bilder verstehen."},
    {"name": "gpt-oss:20b", "rolle": "chat", "gb": 14.0, "text": "Sehr schnell (MoE), belegt aber fast den ganzen Grafikspeicher."},
    {"name": "qwen2.5-coder:14b", "rolle": "code", "gb": 9.0, "text": "Schreibt deine FiveM-Skripte (Lua, JS, HTML)."},
    {"name": "qwen2.5-coder:7b", "rolle": "code", "gb": 4.7, "text": "Kleinere Code-Variante, schneller."},
    {"name": "qwen3-vl:8b", "rolle": "bild", "gb": 6.1, "text": "Prüft deine UI-Entwürfe anhand eines Screenshots."},
]
ROLLEN = {"chat": "Gespräch", "code": "Code", "bild": "Bildprüfung"}

WAKEWORDS = {"hey_nova": "Hey Nova", "hey_jarvis": "Hey Jarvis", "alexa": "Alexa", "hey_mycroft": "Hey Mycroft", "hey_rhasspy": "Hey Rhasspy"}
STT_GPU = {"large-v3-turbo": "Sehr genau (large-v3-turbo)", "medium": "Genau (medium)", "small": "Schnell (small)"}
STT_CPU = {"small": "Ausgewogen (small)", "base": "Sehr schnell (base)", "medium": "Genau, aber langsam (medium)"}

# Was das Einstellungsfenster ändern darf – mit Prüfung. Alles andere wird abgelehnt.
def _bool(v):
    if isinstance(v, bool):
        return v
    raise ValueError("Ja/Nein erwartet")


def _zahl(lo, hi, ganz=False):
    def p(v):
        x = float(v)
        if not (lo <= x <= hi):
            raise ValueError(f"Wert muss zwischen {lo} und {hi} liegen")
        return int(round(x)) if ganz else round(x, 2)
    return p


def _wahl(*erlaubt):
    def p(v):
        if v not in erlaubt:
            raise ValueError("Ungültige Auswahl")
        return v
    return p


def _text(maxlen):
    def p(v):
        v = str(v or "").strip()
        if not v or len(v) > maxlen:
            raise ValueError(f"Bitte 1–{maxlen} Zeichen")
        return v
    return p


def _text_leer(maxlen):
    def p(v):
        v = str(v or "").strip()
        if len(v) > maxlen:
            raise ValueError(f"Höchstens {maxlen} Zeichen")
        return v
    return p


def _geraet(v):
    if v is None or v == "":
        return None
    return int(v)


FELDER = {
    "anrede": _text(40), "du": _bool, "begruessung": _bool, "name": _text(30),
    "ui.theme": _wahl("system", "hell", "dunkel"),
    "window.fullscreen": _bool,
    "llm.model": _text(120), "llm.temperature": _zahl(0, 1.5), "llm.max_history": _zahl(4, 60, True),
    "coding.model": _text(120), "coding.num_ctx": _zahl(4096, 65536, True),
    "design.vision_model": _text(120), "design.pruefen": _bool,
    "design.claude": _bool, "design.claude_modus": _wahl("aus", "fragen", "auto", "gemini", "groq", "immer"), "design.claude_model": _wahl("claude-opus-5-5", "claude-sonnet-5-5"),
    "design.claude_aufwand": _wahl("auto", "low", "medium", "high", "xhigh", "max"),
    "llm.think_model": _text_leer(120), "llm.tool_model": _text_leer(120),
    "design.limit_claude": _zahl(0, 10**10, True), "design.limit_gemini": _zahl(0, 10**10, True), "design.limit_groq": _zahl(0, 10**10, True),
    "design.groq_model": _wahl("openai/gpt-oss-120b", "llama-3.3-70b-versatile", "openai/gpt-oss-20b", "llama-3.1-8b-instant"),
    "design.gemini": _bool, "design.gemini_model": _wahl("gemini-3-flash-preview", "gemini-flash-lite-latest", "gemini-flash-latest", "gemini-pro-latest"),
    "stt.device": _wahl("auto", "cuda", "cpu"), "stt.model_gpu": _wahl(*STT_GPU), "stt.model": _wahl(*STT_CPU),
    "wakeword.enabled": _bool, "wakeword.model": _wahl(*WAKEWORDS), "wakeword.threshold": _zahl(0.2, 0.9),
    "audio.input_device": _geraet, "audio.output_device": _geraet,
    "audio.silence_seconds": _zahl(0.4, 3), "audio.max_record_seconds": _zahl(5, 60, True),
    "audio.min_threshold": _zahl(100, 2000, True),
    "tts.enabled": _bool,
    "wissen.wikipedia": _bool, "coding.resources_dir": lambda v: _ordner(v),
    "wissen.wikipedia_kontakt": lambda v: _kontakt(v),
    "dateien.ordner": lambda v: _ordnerliste(v),
    "hinweise.an": _bool, "hinweise.festplatte": _bool, "hinweise.festplatte_prozent": _zahl(70, 99, True),
    "hinweise.verbrauch": _bool, "hinweise.verbrauch_faktor": _zahl(1.2, 4), "hinweise.offline": _bool,
    "hinweise.vorlesen": _bool, "hinweise.ausgegangen": _bool,
    "energie.bericht_auto": _bool,
}


def _ordnerliste(v):
    if not isinstance(v, list) or len(v) > 30:
        raise ValueError("Liste von Ordnern erwartet")
    out = []
    for o in v:
        o = str(o or "").strip().strip('"')
        if not o:
            continue
        p = Path(o).expanduser()
        if not p.is_dir():
            raise ValueError(f"Den Ordner „{o}“ gibt es nicht.")
        r = p.resolve()
        if len(r.parts) <= 1 or r == Path.home().resolve():
            raise ValueError("Bitte nicht ein ganzes Laufwerk oder den ganzen Benutzerordner freigeben – nur einzelne Ordner.")
        if str(r) not in out:
            out.append(str(r))
    return out


def _kontakt(v):
    v = str(v or "").strip()
    if v and (len(v) > 120 or not re.fullmatch(r"[^\s@()<>;]+@[^\s@()<>;]+\.[a-zA-Z]{2,}|https?://[^\s()<>;]+", v)):
        raise ValueError("Bitte eine E-Mail-Adresse oder eine Webadresse (https://…) eintragen")
    return v


def _ordner(v):
    v = str(v or "").strip().strip('"')
    if v and (len(v) > 400 or not Path(v).is_dir()):
        # "[mein-ordner]" vs "mein-ordner" – beides akzeptieren, wenn eins davon existiert
        p = Path(v)
        alt = p.parent / (p.name.strip("[]") if p.name.startswith("[") else f"[{p.name}]")
        if alt.is_dir():
            return str(alt)
        raise ValueError("Diesen Ordner gibt es nicht.")
    return v


# ------------------------------------------------------------------ config.json
def config_pfad_setzen(base: Path, cfg: dict, pfad: str, wert):
    """Setzt einen (verschachtelten) Wert in config.json und im laufenden cfg. Rest der Datei bleibt erhalten."""
    datei = base / "config.json"
    daten = json.loads(datei.read_text(encoding="utf-8"))
    sicherung = base / "config.json.bak"
    if not sicherung.exists():
        shutil.copyfile(datei, sicherung)
    teile = pfad.split(".")
    for ziel in (daten, cfg):
        d = ziel
        for t in teile[:-1]:
            if not isinstance(d.get(t), dict):
                d[t] = {}
            d = d[t]
        d[teile[-1]] = wert
    neu = json.dumps(daten, ensure_ascii=False, indent=2)
    json.loads(neu)
    tmp = datei.with_suffix(".json.tmp")
    tmp.write_text(neu + "\n", encoding="utf-8")
    os.replace(tmp, datei)


def wert_holen(cfg, pfad, standard=None):
    d = cfg
    for t in pfad.split("."):
        if not isinstance(d, dict) or t not in d:
            return standard
        d = d[t]
    return d


# ------------------------------------------------------------------ Ollama
class Ollama:
    def __init__(self, cfg):
        self.cfg = cfg
        self._faehig = {}       # name@digest -> Fähigkeiten
        self.pulls = {}         # name -> {"prozent", "status", "fehler", "fertig"}

    @property
    def url(self):
        llm = self.cfg.get("llm", {})
        return re.sub(r"/v1/?$", "", llm.get("base_url", "http://localhost:11434/v1").rstrip("/"))

    async def version(self):
        try:
            async with httpx.AsyncClient(timeout=3) as c:
                r = await c.get(self.url + "/api/version")
                return r.json().get("version") if r.status_code == 200 else None
        except Exception:  # noqa: BLE001
            return None

    async def modelle(self):
        async with httpx.AsyncClient(timeout=6) as c:
            tags = (await c.get(self.url + "/api/tags")).json().get("models", [])
            try:
                ps = (await c.get(self.url + "/api/ps")).json().get("models", [])
            except Exception:  # noqa: BLE001
                ps = []
            geladen = {m.get("name"): m for m in ps}
            out = []
            for m in tags:
                name = m.get("name") or m.get("model")
                schl = f"{name}@{m.get('digest', '')}"
                if schl not in self._faehig:
                    try:
                        s = (await c.post(self.url + "/api/show", json={"model": name})).json()
                        self._faehig[schl] = s.get("capabilities") or []
                    except Exception:  # noqa: BLE001
                        self._faehig[schl] = None
                d = m.get("details") or {}
                g = geladen.get(name)
                gpu = None
                if g and g.get("size"):
                    gpu = round(100 * (g.get("size_vram") or 0) / g["size"])
                out.append({"name": name, "gb": round((m.get("size") or 0) / 1e9, 1),
                            "parameter": d.get("parameter_size", ""), "quant": d.get("quantization_level", ""),
                            "faehig": self._faehig[schl], "geladen": bool(g), "gpu_prozent": gpu,
                            "vram_gb": round((g.get("size_vram") or 0) / 1e9, 1) if g else None})
        out.sort(key=lambda x: x["name"])
        return out

    async def geladen(self):
        try:
            async with httpx.AsyncClient(timeout=4) as c:
                return (await c.get(self.url + "/api/ps")).json().get("models", [])
        except Exception:  # noqa: BLE001
            return []

    async def entladen_alle(self):
        n = 0
        async with httpx.AsyncClient(timeout=10) as c:
            for m in (await c.get(self.url + "/api/ps")).json().get("models", []):
                await c.post(self.url + "/api/generate", json={"model": m["name"], "keep_alive": 0})
                n += 1
        return n

    async def loeschen(self, name):
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.request("DELETE", self.url + "/api/delete", json={"model": name})
            if r.status_code != 200:
                raise RuntimeError(r.text[:200] or f"Status {r.status_code}")

    async def laden(self, name, melden):
        """ollama pull mit Fortschritt. melden(dict) wird bei jeder Änderung aufgerufen."""
        if not re.fullmatch(r"[A-Za-z0-9._\-/]+(:[A-Za-z0-9._\-]+)?", name or ""):
            raise ValueError("Ungültiger Modellname – Beispiel: qwen3:14b")
        if name in self.pulls and not self.pulls[name].get("fertig"):
            return
        self.abbruch = getattr(self, "abbruch", set())
        self.abbruch.discard(name)
        st = self.pulls[name] = {"name": name, "prozent": 0, "status": "Startet …", "fehler": "", "fertig": False}
        await melden(st)
        teile, letzte = {}, 0.0
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(30, read=600)) as c:
                async with c.stream("POST", self.url + "/api/pull", json={"model": name, "stream": True}) as r:
                    async for zeile in r.aiter_lines():
                        if not zeile.strip():
                            continue
                        if name in self.abbruch:
                            raise RuntimeError("Abgebrochen")
                        d = json.loads(zeile)
                        if d.get("error"):
                            raise RuntimeError(d["error"])
                        if d.get("digest") and d.get("total"):
                            teile[d["digest"]] = (d.get("completed") or 0, d["total"])
                        gesamt = sum(t for _, t in teile.values())
                        if gesamt:
                            st["prozent"] = int(100 * sum(c_ for c_, _ in teile.values()) / gesamt)
                            st["status"] = f"{sum(c_ for c_, _ in teile.values()) / 1e9:.1f} von {gesamt / 1e9:.1f} GB"
                        if d.get("status") and not d.get("digest"):
                            st["status"] = {"pulling manifest": "Lädt Beschreibung …",
                                            "verifying sha256 digest": "Prüft Download …",
                                            "writing manifest": "Speichert …", "success": "Fertig"}.get(d["status"], st["status"])
                        if time.time() - letzte > 0.5 or d.get("status") == "success":
                            letzte = time.time()
                            await melden(st)
            st.update(prozent=100, status="Fertig", fertig=True)
        except Exception as e:  # noqa: BLE001
            text = str(e)
            if "file does not exist" in text or "not found" in text:
                text = f"Das Modell „{name}“ gibt es bei Ollama nicht – Schreibweise prüfen."
            st.update(fehler=text[:200], fertig=True, status="Fehler")
        await melden(st)

    def abbrechen(self, name):
        """Bricht einen laufenden Download ab (der Rest wird beim nächsten Versuch fortgesetzt)."""
        if name in self.pulls and not self.pulls[name].get("fertig"):
            self.abbruch = getattr(self, "abbruch", set())
            self.abbruch.add(name)
            return True
        return False


# ------------------------------------------------------------------ Grafikkarte
GPU_PS = r"""
$ErrorActionPreference = 'SilentlyContinue'
$reg = @{}
Get-ItemProperty 'HKLM:\SYSTEM\ControlSet001\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*' |
  ForEach-Object { if ($_.DriverDesc) { $reg[$_.DriverDesc] = [int64]$_.'HardwareInformation.qwMemorySize' } }
$out = @()
foreach ($v in Get-CimInstance Win32_VideoController) {
  $out += @{ name = "$($v.Name)"; treiber = "$($v.DriverVersion)"; ram = [int64]$reg["$($v.Name)"];
             ram2 = [int64]$v.AdapterRAM; hersteller = "$($v.AdapterCompatibility)"; status = "$($v.Status)" }
}
$cuda = [Environment]::GetEnvironmentVariable('CUDA_VISIBLE_DEVICES', 'User')
$vulkan = [Environment]::GetEnvironmentVariable('OLLAMA_VULKAN', 'User')
@{ karten = $out; cuda_visible = "$cuda"; ollama_vulkan = "$vulkan" } | ConvertTo-Json -Depth 4 -Compress
"""


def grafikkarten_suchen():
    """Alle Grafikkarten mit Speicher und Treiber. Blockiert ca. 1–3 s (im Thread aufrufen)."""
    ergebnis = {"karten": [], "nvidia": None, "hinweise": [], "zeit": time.strftime("%H:%M:%S")}
    if IS_WIN:
        import base64
        try:
            enc = base64.b64encode(GPU_PS.encode("utf-16-le")).decode()
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                                "-EncodedCommand", enc], capture_output=True, text=True, timeout=25, creationflags=NOWIN)
            d = json.loads(r.stdout.strip() or "{}")
            karten = d.get("karten") or []
            if isinstance(karten, dict):
                karten = [karten]
            for k in karten:
                name = (k.get("name") or "").strip()
                if not name or re.search(r"Basic Display|Remote|Virtual|Parsec|Meta Virtual", name, re.I):
                    continue
                ram = k.get("ram") or k.get("ram2") or 0
                ergebnis["karten"].append({"name": name, "vram_gb": round(ram / 2**30, 1) if ram else None,
                                           "treiber": k.get("treiber", ""), "hersteller": k.get("hersteller", ""),
                                           "status": k.get("status", "")})
            if d.get("ollama_vulkan"):
                ergebnis["hinweise"].append("OLLAMA_VULKAN ist gesetzt (alte AMD-Einstellung). Für deine NVIDIA-Karte "
                                            "nicht nötig – entfernen lässt es sich mit gpu_update.bat.")
            if d.get("cuda_visible"):
                ergebnis["hinweise"].append(f"CUDA_VISIBLE_DEVICES={d['cuda_visible']} begrenzt, welche NVIDIA-Karte genutzt wird.")
        except Exception as e:  # noqa: BLE001
            ergebnis["hinweise"].append(f"Windows-Abfrage fehlgeschlagen: {e}")
    smi = shutil.which("nvidia-smi")
    if smi:
        try:
            r = subprocess.run([smi, "--query-gpu=name,driver_version,memory.total,memory.used,temperature.gpu,"
                                     "utilization.gpu,power.draw,power.limit", "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=8, creationflags=NOWIN)
            zeile = r.stdout.strip().splitlines()[0]
            w = [x.strip() for x in zeile.split(",")]
            f = lambda x: float(x) if re.fullmatch(r"[\d.]+", x or "") else None  # noqa: E731
            ergebnis["nvidia"] = {"name": w[0], "treiber": w[1], "vram_gb": round(f(w[2]) / 1024, 1) if f(w[2]) else None,
                                  "belegt_gb": round(f(w[3]) / 1024, 1) if f(w[3]) else None, "temp": f(w[4]),
                                  "last": f(w[5]), "watt": f(w[6]), "watt_max": f(w[7])}
            for k in ergebnis["karten"]:
                if k["name"] == w[0]:
                    k["vram_gb"] = ergebnis["nvidia"]["vram_gb"] or k["vram_gb"]
                    k["treiber_nvidia"] = w[1]
            if not any(k["name"] == w[0] for k in ergebnis["karten"]):
                ergebnis["karten"].insert(0, {"name": w[0], "vram_gb": ergebnis["nvidia"]["vram_gb"], "treiber": "",
                                              "treiber_nvidia": w[1], "hersteller": "NVIDIA", "status": "OK"})
        except Exception:  # noqa: BLE001
            pass
    elif any("nvidia" in k["name"].lower() for k in ergebnis["karten"]):
        ergebnis["hinweise"].append("NVIDIA-Karte gefunden, aber nvidia-smi fehlt – bitte den aktuellen "
                                    "NVIDIA-Treiber installieren.")
    if not ergebnis["karten"] and not ergebnis["nvidia"]:
        ergebnis["hinweise"].append("Keine Grafikkarte gefunden – KI läuft dann nur auf dem Prozessor (langsam).")
    return ergebnis


def whisper_cuda():
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count()
    except Exception:  # noqa: BLE001
        return None


# ------------------------------------------------------------------ Audiogeräte
def audiogeraete():
    """Mikrofone und Lautsprecher der Standard-Schnittstelle (unter Windows MME, wie Jarvis sie öffnet)."""
    try:
        import sounddevice as sd
        api = sd.default.hostapi
        alle = sd.query_devices()
        std_in, std_out = sd.default.device
        ein, aus = [], []
        for i, d in enumerate(alle):
            if d.get("hostapi") != api:
                continue
            name = d.get("name", f"Gerät {i}").strip()
            if re.search(r"Soundmapper|Primärer Soundtreiber|Primary Sound", name, re.I):
                continue
            if d.get("max_input_channels", 0) > 0:
                ein.append({"id": i, "name": name, "standard": i == std_in})
            if d.get("max_output_channels", 0) > 0:
                aus.append({"id": i, "name": name, "standard": i == std_out})
        return {"mikrofone": ein, "lautsprecher": aus}
    except Exception as e:  # noqa: BLE001
        return {"mikrofone": [], "lautsprecher": [], "fehler": str(e)}


def ausgabe_setzen(index):
    import sounddevice as sd
    ein = sd.default.device[0]
    sd.default.device = (ein, index if index is not None else -1)


# ------------------------------------------------------------------ Autostart
def _autostart_pfad():
    return Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Jarvis.lnk"


def autostart_an():
    return IS_WIN and _autostart_pfad().exists()


def autostart_setzen(base: Path, an: bool):
    if not IS_WIN:
        raise RuntimeError("Autostart gibt es nur unter Windows.")
    p = _autostart_pfad()
    if not an:
        p.unlink(missing_ok=True)
        return
    pyw = base / ".venv" / "Scripts" / "pythonw.exe"
    if pyw.exists():   # ohne Konsolenfenster starten
        ziel, args = pyw, f'"{base / "app.py"}"'
    else:
        ziel, args = base / "start.bat", ""
    icon = base / "web" / "jarvis.ico"
    ps = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:J_LNK); $s.TargetPath = $env:J_ZIEL; "
          "$s.Arguments = $env:J_ARGS; $s.WorkingDirectory = $env:J_ORDNER; $s.WindowStyle = 7; "
          "if ($env:J_ICON) { $s.IconLocation = $env:J_ICON }; $s.Description = 'Nova'; $s.Save()")
    env = dict(os.environ, J_LNK=str(p), J_ZIEL=str(ziel), J_ARGS=args, J_ORDNER=str(base),
               J_ICON=str(icon) if icon.exists() else "")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, text=True,
                       timeout=20, env=env, creationflags=NOWIN)
    if not p.exists():
        raise RuntimeError("Verknüpfung konnte nicht angelegt werden. " + (r.stderr or "")[:200])


# ------------------------------------------------------------------ Ortssuche (Wetter)
async def orte_suchen(q):
    q = (q or "").strip()
    if len(q) < 2:
        return []
    async with httpx.AsyncClient(timeout=8) as c:
        r = await c.get("https://geocoding-api.open-meteo.com/v1/search",
                        params={"name": q, "count": 6, "language": "de"})
    out = []
    for x in r.json().get("results") or []:
        out.append({"name": x.get("name"), "zusatz": ", ".join(v for v in (x.get("postcodes", [None])[0] if x.get("postcodes") else None,
                                                                            x.get("admin1"), x.get("country")) if v),
                    "lat": round(x["latitude"], 4), "lon": round(x["longitude"], 4)})
    return out
