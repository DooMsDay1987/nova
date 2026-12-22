"""Mikrofon, Wake Word („Hey Nova“), Spracherkennung (Whisper) und Sprachausgabe (Piper)."""
import io
import os
import re
import sys
import threading
import time
import wave
from pathlib import Path

import numpy as np

RATE = 16000
FRAME = 1280  # 80 ms – Blockgröße, die openWakeWord erwartet
RUFWORT_ORDNER = Path(__file__).resolve().parent / "rufwort"   # eigene Modelle, z. B. hey_nova.onnx


class AudioEngine(threading.Thread):
    """Besitzt das Mikrofon. Modi: idle (wartet auf Wake Word), record, paused."""

    def __init__(self, cfg, on_wake, on_recorded, on_nospeech, on_level, log):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.acfg = cfg.get("audio", {})
        self.wcfg = cfg.get("wakeword", {})
        self.on_wake, self.on_recorded = on_wake, on_recorded
        self.on_nospeech, self.on_level, self.log = on_nospeech, on_level, log
        self.mode = "idle"
        self.wake_on = True
        self.lock = threading.Lock()
        self.noise = 200.0
        self.oww = None
        self.ok = False
        self.wake_cooldown = 0.0
        self.wake_folge, self.wake_noetig = 0, 1   # Blöcke in Folge über der Schwelle / so viele braucht es
        self.buf, self.started, self.t0, self.last_voice = [], False, 0.0, 0.0
        self._stop = False
        self._neu_oeffnen = False
        self.diktat = False       # Mikro-Knopf im Chat: aufnehmen, live mitschreiben, bis „Stopp“
        self.on_partial = None    # Teilaufnahme für die Live-Anzeige (Thread des Mikrofons!)
        self.on_diktat_ende = None
        self._teil_t = 0.0
        self.pegel = 0.0          # aktuelle Lautstärke 0..1 (für den Mikrofontest in den Einstellungen)
        self.geraet_name = ""

    def mikrofon_wechseln(self):
        """Nach Änderung von audio.input_device: Stream im Hintergrund neu öffnen."""
        self._neu_oeffnen = True

    def load_wakeword(self):
        if not self.wcfg.get("enabled", True):
            self.oww = None
            return "aus"
        try:
            import openwakeword
            from openwakeword.model import Model
            name = self.wcfg.get("model", "hey_nova")
            eigen = RUFWORT_ORDNER / f"{name}.onnx"
            try:
                # lädt auch die beiden Grundmodelle (Mel/Embedding), die jedes Rufwort braucht
                openwakeword.utils.download_models(["hey_jarvis" if eigen.exists() else name])
            except Exception:  # noqa: BLE001
                pass
            self.oww = Model(wakeword_models=[str(eigen) if eigen.exists() else name], inference_framework="onnx")
            # eigenes Modell: erst bei 3 Blöcken (0,24 s) in Folge auslösen – halbiert Verwechslungen wie „Hey Nora“
            self.wake_folge, self.wake_noetig = 0, 3 if eigen.exists() else 1
            return "ok"
        except Exception as e:  # noqa: BLE001
            self.log(f"Wake Word nicht verfügbar: {e}")
            return "fehler"

    # ------------------------------------------------------------- Steuerung
    def start_record(self, diktat=False):
        with self.lock:
            self.buf, self.started = [], False
            self.t0 = self.last_voice = time.time()
            self.diktat = diktat
            self._teil_t = self.t0
            self.mode = "record"

    def stop_diktat(self):
        """Beendet die Diktat-Aufnahme und gibt alles Aufgenommene zurück."""
        with self.lock:
            self.mode = "paused"
            self.diktat = False
            buf, self.buf = self.buf, []
        return np.concatenate(buf) if buf else np.zeros(0, dtype=np.int16)

    def pause(self):
        with self.lock:
            self.mode = "paused"

    def resume(self):
        with self.lock:
            self.mode = "idle"
            self.wake_cooldown = time.time() + 1.0
            self.wake_folge = 0
            if self.oww:
                try:
                    self.oww.reset()
                except Exception:  # noqa: BLE001
                    pass

    def stop(self):
        self._stop = True

    # ------------------------------------------------------------- Schleife
    def run(self):
        import sounddevice as sd
        while not self._stop:
            self._neu_oeffnen = False
            geraet = self.acfg.get("input_device")
            try:
                stream = sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=FRAME, device=geraet)
            except Exception as e:  # noqa: BLE001
                if geraet is not None:
                    # gewähltes Mikrofon gibt es nicht (mehr) – Windows-Standard nehmen
                    self.log(f"Mikrofon {geraet} nicht verfügbar ({e}) – nutze das Windows-Standardmikrofon.")
                    self.acfg["input_device"] = None
                    continue
                self.log(f"Mikrofon konnte nicht geöffnet werden: {e}")
                self.ok = False
                return
            try:
                self.geraet_name = sd.query_devices(stream.device)["name"]
            except Exception:  # noqa: BLE001
                self.geraet_name = ""
            self.ok = True
            with stream:
                while not self._stop and not self._neu_oeffnen:
                    try:
                        data, _ = stream.read(FRAME)
                    except Exception as e:  # noqa: BLE001
                        self.log(f"Mikrofonfehler: {e}")
                        time.sleep(0.5)
                        continue
                    self._process(data[:, 0].copy())

    def _process(self, frame):
        rms = float(np.sqrt(np.mean(frame.astype(np.float32) ** 2)))
        self.pegel = min(1.0, rms / 3000)
        now = time.time()
        mode = self.mode
        if mode == "idle":
            self.noise = 0.97 * self.noise + 0.03 * min(rms, 3000)
            if self.oww and self.wake_on and now > self.wake_cooldown:
                try:
                    pred = self.oww.predict(frame)
                    laut = pred and max(pred.values()) >= float(self.wcfg.get("threshold", 0.5))
                    self.wake_folge = self.wake_folge + 1 if laut else 0
                    if self.wake_folge >= self.wake_noetig:
                        self.wake_folge = 0
                        self.start_record()
                        self.on_wake()
                except Exception as e:  # noqa: BLE001
                    self.log(f"Wake-Word-Fehler: {e}")
                    self.oww = None
        elif mode == "record" and self.diktat:
            self.buf.append(frame)
            self.on_level(min(1.0, rms / 3000))
            if now - self._teil_t > 1.4 and self.on_partial and len(self.buf) > 4:
                self._teil_t = now
                self.on_partial(np.concatenate(self.buf))
            if now - self.t0 > 300 and self.on_diktat_ende:      # nach 5 Minuten von selbst beenden
                self.on_diktat_ende()
        elif mode == "record":
            self.buf.append(frame)
            self.on_level(min(1.0, rms / 3000))
            thr = max(float(self.acfg.get("min_threshold", 350)), self.noise * 2.5)
            if rms > thr:
                self.started, self.last_voice = True, now
            silence = float(self.acfg.get("silence_seconds", 1.0))
            maxlen = float(self.acfg.get("max_record_seconds", 15))
            if self.started and (now - self.last_voice > silence or now - self.t0 > maxlen):
                audio = np.concatenate(self.buf)
                with self.lock:
                    self.mode = "paused"
                self.on_level(0)
                self.on_recorded(audio)
            elif not self.started and now - self.t0 > 6:
                with self.lock:
                    self.mode = "idle"
                self.on_level(0)
                self.on_nospeech()


def _cuda_dlls():
    """Windows: cuBLAS/cuDNN aus den pip-Paketen (nvidia-cublas-cu12, nvidia-cudnn-cu12) auffindbar machen."""
    if sys.platform != "win32":
        return
    import glob
    import site
    orte = list(site.getsitepackages()) + [site.getusersitepackages()]
    for sp in orte:
        for d in glob.glob(os.path.join(sp, "nvidia", "*", "bin")):
            try:
                os.add_dll_directory(d)
            except (OSError, AttributeError):
                pass
            if d not in os.environ.get("PATH", ""):
                os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")


class Transcriber:
    """Spracherkennung mit faster-whisper – auf der Grafikkarte (CUDA) oder dem Prozessor.
    stt.device: auto (Grafikkarte, sonst Prozessor) | cuda | cpu; stt.model_gpu / stt.model = Modellgröße."""

    def __init__(self, cfg, log):
        self.cfg = cfg.setdefault("stt", {}) if isinstance(cfg, dict) else {}
        self.log = log
        self.model = None
        self.aktiv = ""          # z.B. „large-v3-turbo · Grafikkarte“
        self.lock = threading.Lock()

    def _gpu_laden(self):
        from faster_whisper import WhisperModel
        name = self.cfg.get("model_gpu", "large-v3-turbo")
        m = WhisperModel(name, device="cuda", compute_type=self.cfg.get("compute_type_gpu", "float16"))
        return m, f"{name} · Grafikkarte"

    def _cpu_laden(self):
        from faster_whisper import WhisperModel
        name = self.cfg.get("model", "small")
        return WhisperModel(name, device="cpu", compute_type="int8"), f"{name} · Prozessor"

    def load(self):
        geraet = self.cfg.get("device", "auto")
        try:
            _cuda_dlls()
            import faster_whisper  # noqa: F401
        except Exception as e:  # noqa: BLE001
            self.log(f"Spracherkennung nicht verfügbar: {e}")
            return "fehler"
        neu, text = None, ""
        if geraet in ("auto", "cuda"):
            try:
                neu, text = self._gpu_laden()
            except Exception as e:  # noqa: BLE001
                if geraet == "cuda":
                    self.log(f"Spracherkennung auf der Grafikkarte nicht möglich: {e} – nutze den Prozessor.")
                else:
                    self.log(f"Spracherkennung: Grafikkarte nicht nutzbar ({str(e)[:120]}) – nutze den Prozessor.")
        if neu is None:
            try:
                neu, text = self._cpu_laden()
            except Exception as e:  # noqa: BLE001
                self.log(f"Spracherkennung nicht verfügbar: {e}")
                return "fehler"
        with self.lock:
            self.model, self.aktiv = neu, text
        self.log(f"Spracherkennung: {text}")
        return "ok"

    def transcribe(self, audio_int16):
        with self.lock:
            model = self.model
        if model is None:
            return ""
        audio = audio_int16.astype(np.float32) / 32768.0
        segments, _ = model.transcribe(audio, language=self.cfg.get("language", "de"),
                                       beam_size=1, vad_filter=True)
        return " ".join(s.text.strip() for s in segments).strip()


def _speech_text(text):
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[*_#`>|]", "", text)
    text = text.replace("°C", " Grad").replace("°", " Grad").replace("%", " Prozent")
    text = text.replace("km/h", " Kilometer pro Stunde")
    return re.sub(r"\s+", " ", text).strip()


class Speaker:
    """Sprachausgabe: lokale Piper-Stimme oder Microsoft-Neuralstimme (mit automatischer Ausweichstimme)."""

    def __init__(self, cfg, base: Path, log):
        from stimmen import Stimmen
        self.cfg = cfg.get("tts", {})
        self.base = base
        self.log = log
        self.stimmen = Stimmen(base, cfg, log)
        self.voice = None            # lokale Piper-Stimme (auch Reserve, wenn Microsoft nicht erreichbar ist)
        self._cache = {}
        self._warnung = 0.0
        self._stop = threading.Event()

    @property
    def bereit(self):
        from stimmen import edge_verfuegbar
        return self.voice is not None or (self.stimmen.wahl.get("engine") == "edge" and edge_verfuegbar())

    def _piper(self, path):
        key = str(path)
        if key not in self._cache:
            from piper import PiperVoice
            self._cache = {key: PiperVoice.load(key)}     # nur eine Stimme im Speicher halten
        return self._cache[key]

    def load(self):
        if not self.cfg.get("enabled", True):
            return "aus"
        w = self.stimmen.wahl
        path = self.stimmen.piper_pfad(w.get("piper", ""))
        if not self.stimmen.piper_da(w.get("piper", "")):
            path = self.base / self.cfg.get("voice", "")
        try:
            if path.exists():
                self.voice = self._piper(path)
            else:
                self.log(f"Stimme fehlt: {path} – bitte install.bat erneut ausführen.")
        except Exception as e:  # noqa: BLE001
            self.log(f"Sprachausgabe nicht verfügbar: {e}")
        return "ok" if self.bereit else "fehler"

    def ersatz(self, vid):
        """Lokale Stimme festlegen, die spricht, wenn Microsoft nicht erreichbar ist (Hauptstimme bleibt)."""
        self.voice = self._piper(self.stimmen.piper_pfad(vid))
        self.stimmen.wahl["piper"] = vid
        self.stimmen.speichern()

    def waehlen(self, engine, vid):
        """Stimme dauerhaft wählen (Piper-Stimme muss schon geladen sein)."""
        w = self.stimmen.wahl
        if engine == "piper":
            self.voice = self._piper(self.stimmen.piper_pfad(vid))
            w["piper"] = vid
        else:
            w["edge"] = vid
        w["engine"] = engine
        self.stimmen.speichern()

    @staticmethod
    def _synth_piper(voice, text, speed):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            if hasattr(voice, "synthesize_wav"):  # piper-tts >= 1.3
                try:
                    from piper import SynthesisConfig
                    voice.synthesize_wav(text, wf, syn_config=SynthesisConfig(length_scale=1.0 / speed))
                except ImportError:
                    voice.synthesize_wav(text, wf)
            else:  # piper-tts 1.2
                voice.synthesize(text, wf, length_scale=1.0 / speed)
        buf.seek(0)
        with wave.open(buf, "rb") as wf:
            sr = wf.getframerate()
            audio = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
        return audio, sr

    def _synth(self, text, engine=None, vid=None, ausweichen=True):
        from stimmen import edge_verfuegbar
        w = self.stimmen.wahl
        engine = engine or w.get("engine", "piper")
        tempo = float(w.get("tempo", 1.0) or 1.0)
        if engine == "edge":
            try:
                if not edge_verfuegbar():
                    raise RuntimeError("Paket edge-tts fehlt")
                return self.stimmen.edge_synth(text, vid or w.get("edge"), tempo)
            except Exception as e:  # noqa: BLE001
                if not ausweichen:
                    raise
                if time.time() - self._warnung > 600:
                    self._warnung = time.time()
                    self.log(f"Microsoft-Stimme nicht erreichbar ({e.__class__.__name__}) – spreche mit der lokalen Stimme.")
        voice = self._piper(self.stimmen.piper_pfad(vid)) if (engine == "piper" and vid) else self.voice
        if voice is None:
            raise RuntimeError("keine lokale Stimme geladen")
        return self._synth_piper(voice, text, tempo)

    def probe(self, engine, vid, text):
        """Probehören, ohne die Auswahl zu ändern."""
        text = _speech_text(text)
        audio, sr = self._synth(text, engine, vid, ausweichen=False)
        self._play(audio, sr)

    def _play(self, audio, sr, on_level=None):
        import sounddevice as sd
        self._stop.clear()
        sd.play(audio, sr)
        hop = int(sr * 0.05)
        start = time.time()
        for i in range(0, len(audio), hop):
            if self._stop.is_set():
                sd.stop()
                break
            if on_level:
                chunk = audio[i:i + hop].astype(np.float32)
                on_level(min(1.0, float(np.sqrt(np.mean(chunk ** 2))) / 6000) if len(chunk) else 0)
            delay = start + (i + hop) / sr - time.time()
            if delay > 0:
                time.sleep(delay)
        else:
            sd.wait()
        if on_level:
            on_level(0)

    def speak(self, text, on_level=None):
        if not self.bereit:
            return
        text = _speech_text(text)
        if not text:
            return
        audio, sr = self._synth(text)
        self._play(audio, sr, on_level)

    def beep(self):
        try:
            sr = 22050
            t = np.linspace(0, 0.12, int(sr * 0.12), endpoint=False)
            tone = np.sin(2 * np.pi * 880 * t) * np.linspace(1, 0, len(t)) * 0.25
            import sounddevice as sd
            sd.play((tone * 32767).astype(np.int16), sr)
        except Exception:  # noqa: BLE001
            pass

    def stop(self):
        self._stop.set()
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:  # noqa: BLE001
            pass
