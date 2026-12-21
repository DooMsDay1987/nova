"""Stimmen für Jarvis: lokale Piper-Stimmen und Microsoft-Neuralstimmen (Edge-TTS, online).

Auswahl liegt in stimme.json:  {"engine": "piper"|"edge", "piper": "<id>", "edge": "<ShortName>", "tempo": 1.0}
Piper-Stimmen werden bei Bedarf von Hugging Face (rhasspy/piper-voices) geladen.
Edge-Stimmen brauchen Internet – jeder gesprochene Satz geht dabei an Microsoft. Ohne Internet spricht
Jarvis automatisch mit der lokalen Piper-Stimme weiter.
"""
import asyncio
import json
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

HF = "https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/{name}/{q}/de_DE-{name}-{q}.{ext}"

# Deutsche Piper-Stimmen (Name, Qualität, Geschlecht, ungefähre Größe in MB)
PIPER = [
    {"id": "de_DE-thorsten-high", "name": "Thorsten", "q": "high", "g": "m", "mb": 114, "info": "Standard, sehr klar"},
    {"id": "de_DE-kerstin-low", "name": "Kerstin", "q": "low", "g": "w", "mb": 63, "info": "ruhig, etwas blechern"},
    {"id": "de_DE-ramona-low", "name": "Ramona", "q": "low", "g": "w", "mb": 63, "info": "freundlich, etwas blechern"},
    {"id": "de_DE-eva_k-x_low", "name": "Eva", "q": "x_low", "g": "w", "mb": 21, "info": "einfache Qualität"},
    {"id": "de_DE-karlsson-low", "name": "Karlsson", "q": "low", "g": "m", "mb": 63, "info": "tiefer, etwas blechern"},
    {"id": "de_DE-pavoque-low", "name": "Pavoque", "q": "low", "g": "m", "mb": 63, "info": "etwas blechern"},
]

# Microsoft-Neuralstimmen – werden, wenn möglich, live von Microsoft abgefragt; das hier ist die Reserve
EDGE_RESERVE = [
    {"id": "de-DE-KatjaNeural", "name": "Katja", "g": "w", "region": "Deutschland"},
    {"id": "de-DE-AmalaNeural", "name": "Amala", "g": "w", "region": "Deutschland"},
    {"id": "de-DE-SeraphinaMultilingualNeural", "name": "Seraphina", "g": "w", "region": "Deutschland"},
    {"id": "de-AT-IngridNeural", "name": "Ingrid", "g": "w", "region": "Österreich"},
    {"id": "de-CH-LeniNeural", "name": "Leni", "g": "w", "region": "Schweiz"},
    {"id": "de-DE-ConradNeural", "name": "Conrad", "g": "m", "region": "Deutschland"},
    {"id": "de-DE-KillianNeural", "name": "Killian", "g": "m", "region": "Deutschland"},
    {"id": "de-DE-FlorianMultilingualNeural", "name": "Florian", "g": "m", "region": "Deutschland"},
]
REGION = {"DE": "Deutschland", "AT": "Österreich", "CH": "Schweiz"}


def edge_verfuegbar():
    try:
        import edge_tts  # noqa: F401
        import miniaudio  # noqa: F401
        return True
    except ImportError:
        return False


class Stimmen:
    def __init__(self, base: Path, cfg, log=print):
        self.base = base
        self.ordner = base / "models" / "piper"
        self.datei = base / "stimme.json"
        self.cache = base / "models" / "edge_stimmen.json"
        self.log = log
        tts = cfg.get("tts", {})
        standard = Path(tts.get("voice", "models/piper/de_DE-thorsten-high.onnx")).stem
        self.wahl = {"engine": "piper", "piper": standard, "edge": "de-DE-KatjaNeural", "tempo": float(tts.get("speed", 1.0) or 1.0)}
        if self.datei.exists():
            try:
                self.wahl.update(json.loads(self.datei.read_text(encoding="utf-8")))
            except Exception as e:  # noqa: BLE001
                self.log(f"stimme.json defekt: {e}")
        self.laden_status = {}        # id -> Prozent beim Herunterladen
        self.installiert_gerade = False
        self._lock = threading.Lock()

    # ------------------------------------------------------------ Auswahl
    def speichern(self):
        self.datei.write_text(json.dumps(self.wahl, indent=2, ensure_ascii=False), encoding="utf-8")

    def piper_pfad(self, vid):
        return self.ordner / f"{vid}.onnx"

    def piper_da(self, vid):
        p = self.piper_pfad(vid)
        return p.exists() and p.with_suffix(".onnx.json").exists()

    # ------------------------------------------------------------ Piper herunterladen
    def piper_laden(self, vid, fortschritt=None):
        eintrag = next((v for v in PIPER if v["id"] == vid), None)
        if not eintrag:
            raise ValueError(f"Unbekannte Stimme {vid}")
        if self.piper_da(vid):
            return self.piper_pfad(vid)
        name = vid.split("-")[1]
        self.ordner.mkdir(parents=True, exist_ok=True)
        for ext in ("onnx.json", "onnx"):
            url = HF.format(name=name, q=eintrag["q"], ext=ext)
            ziel = self.ordner / f"{vid}.{ext}"
            tmp = ziel.with_suffix(ziel.suffix + ".part")

            def hook(n, bs, total, ext=ext):
                if total > 0 and ext == "onnx":
                    self.laden_status[vid] = min(99, n * bs * 100 // total)
                    if fortschritt:
                        fortschritt(vid, self.laden_status[vid])
            req = urllib.request.Request(url, headers={"User-Agent": "Jarvis"})
            with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
                total, n = int(r.headers.get("Content-Length") or 0), 0
                while True:
                    block = r.read(1 << 16)
                    if not block:
                        break
                    f.write(block)
                    n += 1
                    hook(n, 1 << 16, total)
            tmp.replace(ziel)
        self.laden_status.pop(vid, None)
        return self.piper_pfad(vid)

    # ------------------------------------------------------------ Edge
    def edge_liste(self):
        if self.cache.exists():
            try:
                return json.loads(self.cache.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                pass
        return EDGE_RESERVE

    def edge_liste_aktualisieren(self):
        """Holt die aktuelle Liste deutscher Microsoft-Stimmen (im Hintergrund aufrufen)."""
        if not edge_verfuegbar():
            return False
        try:
            import edge_tts
            voices = asyncio.run(asyncio.wait_for(edge_tts.list_voices(), 20))
            liste = []
            for v in voices:
                loc = v.get("Locale", "")
                if not loc.startswith("de-"):
                    continue
                kurz = v["ShortName"]
                name = kurz.split("-")[-1].replace("MultilingualNeural", "").replace("Neural", "")
                liste.append({"id": kurz, "name": name, "g": "w" if v.get("Gender") == "Female" else "m",
                              "region": REGION.get(loc.split("-")[-1], loc)})
            if liste:
                liste.sort(key=lambda x: (x["g"] != "w", x["region"] != "Deutschland", x["name"]))
                self.cache.parent.mkdir(parents=True, exist_ok=True)
                self.cache.write_text(json.dumps(liste, ensure_ascii=False), encoding="utf-8")
                return True
        except Exception as e:  # noqa: BLE001
            self.log(f"Microsoft-Stimmenliste nicht abrufbar: {e}")
        return False

    def edge_installieren(self):
        """Installiert edge-tts und miniaudio in Jarvis' eigene Python-Umgebung."""
        self.installiert_gerade = True
        try:
            p = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "edge-tts", "miniaudio"],
                               capture_output=True, text=True, timeout=600,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if p.returncode != 0:
                raise RuntimeError((p.stderr or p.stdout)[-300:])
            import importlib
            importlib.invalidate_caches()
            return edge_verfuegbar()
        finally:
            self.installiert_gerade = False

    def edge_synth(self, text, stimme, tempo=1.0):
        """Text -> (int16-Array, Samplerate) über Microsoft. Wirft bei fehlendem Internet."""
        import edge_tts
        import miniaudio
        import numpy as np
        rate = f"{round((tempo - 1) * 100):+d}%"

        async def holen():
            com = edge_tts.Communicate(text, stimme, rate=rate)
            daten = bytearray()
            async for teil in com.stream():
                if teil.get("type") == "audio":
                    daten += teil["data"]
            return bytes(daten)
        mp3 = asyncio.run(asyncio.wait_for(holen(), 15))
        if not mp3:
            raise RuntimeError("keine Audiodaten von Microsoft")
        dec = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=24000)
        return np.frombuffer(dec.samples.tobytes(), dtype=np.int16), dec.sample_rate

    # ------------------------------------------------------------ Für die Oberfläche
    def zustand(self):
        return {"type": "stimmen", "wahl": self.wahl, "edge_ok": edge_verfuegbar(),
                "installiert_gerade": self.installiert_gerade, "laden": dict(self.laden_status),
                "piper": [{**v, "installiert": self.piper_da(v["id"])} for v in PIPER],
                "edge": self.edge_liste()}
