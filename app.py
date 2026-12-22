"""J.A.R.V.I.S. – lokaler KI-Assistent. Start: python app.py  (oder start.bat)
Optionen:  --browser   HUD im Browser statt im eigenen Fenster öffnen
"""
import asyncio
try:   # Zertifikate aus Windows nutzen: Virenscanner (z.B. AVG Web Shield) prüfen HTTPS mit eigenem Zertifikat,
    import truststore   # das nur Windows kennt – sonst scheitern Websuche, Wetter usw. mit CERTIFICATE_VERIFY_FAILED
    truststore.inject_into_ssl()
except Exception:  # noqa: BLE001
    pass
import datetime
import json
import logging
import os
import re
import subprocess
import sys

# Ohne Konsolenfenster (pythonw, z.B. Desktop-Verknüpfung) gibt es kein stdout/stderr – uvicorn und print
# würden dann abstürzen. Alles landet stattdessen in jarvis.log neben app.py.
if sys.stdout is None or sys.stderr is None:
    _log = open(__import__("pathlib").Path(__file__).resolve().parent / "jarvis.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _log
    sys.stderr = sys.stderr or _log
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path

import psutil
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from audio import AudioEngine, Speaker, Transcriber
from brain import Brain
from coder import Coder
from home import Home, live as home_live, liste as home_liste, setze as home_setze, namen_holen, bearbeiten as home_bearbeiten
from home import einschaltzustand, einschaltzustand_setzen
from library import Library
from bericht import EnergieBericht, monatsname
from energie import Energie
from gpu import GpuMonitor
from aktivitaet import Aktivitaet
from designer import Designer
try:
    from claude_hilfe import ClaudeHilfe, MODELLE as CLAUDE_MODELLE, MODI as CLAUDE_MODI, AUFWAND as CLAUDE_AUFWAND
except ImportError:          # Paket „anthropic“ fehlt – Nova läuft weiter, nur ohne Claude
    ClaudeHilfe, CLAUDE_MODELLE, CLAUDE_MODI, CLAUDE_AUFWAND = None, {}, {}, {}
from gemini_hilfe import GeminiHilfe, MODELLE as GEMINI_MODELLE
from groq_hilfe import GroqHilfe, MODELLE as GROQ_MODELLE
from updater import Updater, UpdateFehler, neustart_vorbereiten, repo_normalisieren, zweig_pruefen
from verbrauch import V
from recherche import Recherche
from daikin import Daikin, DaikinFehler
from bilder import BildGenerator, BildFehler
from anker import Anker, AnkerFehler
from serverwissen import ServerHandbuch
from lernen import Gelernt
from waechter import Waechter
from dateien import Dateien, DateiFehler
from bildschirm import Bildschirm
import einstellungen as E
import assistent as A
from tools import Tools
from szenen import Szenen
import designer as D

BASE = Path(__file__).resolve().parent
if not (BASE / "config.json").exists() and (BASE / "config.vorlage.json").exists():
    # frische Installation: Einstellungen aus der Vorlage anlegen (der Einrichtungsassistent füllt sie)
    (BASE / "config.json").write_text((BASE / "config.vorlage.json").read_text(encoding="utf-8"), encoding="utf-8")
CFG = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
if CFG.get("name") in (None, "", "Jarvis", "J.A.R.V.I.S."):
    # Der Assistent heißt jetzt Nova (Rufwort: siehe unten)
    try:
        import einstellungen as _E
        _E.config_pfad_setzen(BASE, CFG, "name", "Nova")
    except Exception:  # noqa: BLE001
        CFG["name"] = "Nova"
if (BASE / "rufwort" / "hey_nova.onnx").exists() and not (CFG.get("wakeword") or {}).get("nova_umgestellt"):
    # Einmalig von „Hey Jarvis“ auf „Hey Nova“ umstellen; wer danach wieder „Hey Jarvis“ wählt, behält es
    try:
        if (CFG.get("wakeword") or {}).get("model", "hey_jarvis") == "hey_jarvis":
            E.config_pfad_setzen(BASE, CFG, "wakeword.model", "hey_nova")
        E.config_pfad_setzen(BASE, CFG, "wakeword.nova_umgestellt", True)
    except Exception as _e:  # noqa: BLE001
        print(f"Rufwort konnte nicht umgestellt werden: {_e}")
logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
logger = logging.getLogger("jarvis")
# Jede einzelne Smart-Home-Abfrage (alle paar Sekunden) nicht protokollieren – das blähte jarvis.log auf
for _n in ("httpx", "httpcore", "kasa", "tinytuya"):
    logging.getLogger(_n).setLevel(logging.WARNING)


def _inline_sauber(t):
    t = re.sub(r"\[(\d+)\]", "", t)                          # Quellennummern
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)             # Links → Linktext
    t = re.sub(r"(\*\*|__|\*|`)", "", t)
    return re.sub(r"[ \t]+([.,;:!?])", r"\1", re.sub(r"[ \t]{2,}", " ", t)).strip()


def sprechfassung(text, ganz=False):
    """Was vorgelesen wird: bei gegliederten Antworten nur der Einstieg (bis zur ersten Tabelle/Überschrift/Liste),
    mit ganz=True alles außer Tabellen. Markdown-Zeichen und [1]-Verweise fallen weg."""
    teile, absatz = [], []
    text = re.sub(r"\n\s*(\*\*)?Quellen?:?(\*\*)?:?\s*(\[\d{1,2}\][\s,]*)+\s*$", "", str(text or ""), flags=re.I)
    text = re.sub(r"```[\s\S]*?(```|$)", "\n\n", text)   # Code wird nie vorgelesen
    for zeile in text.splitlines():
        z = zeile.strip()
        block = z.startswith("|") or re.match(r"^#{1,6}\s", z) or re.match(r"^([-*•]|\d+[.)])\s", z)
        if block and not ganz:
            break
        if z.startswith("|"):
            continue
        if not z:
            if absatz:
                teile.append(" ".join(absatz)); absatz = []
            continue
        satz = _inline_sauber(re.sub(r"^(#{1,6}|[-*•]|\d+[.)])\s+", "", z))
        if re.match(r"^#{1,6}\s", z) or re.match(r"^([-*•]|\d+[.)])\s", z):
            satz = satz.rstrip(".:") + "."   # Überschrift/Stichpunkt: kurze Pause beim Vorlesen
        absatz.append(satz)
    if absatz:
        teile.append(" ".join(absatz))
    rede = " ".join(t for t in teile if t).strip()
    rede = re.sub(r"^Kurz gesagt:\s*", "", rede)
    return rede or _inline_sauber(str(text or ""))[:400]


class Jarvis:
    def __init__(self, cfg, loop):
        self.cfg, self.loop = cfg, loop
        self.anrede = cfg.get("anrede", "Sir")
        self.clients = set()
        self.state = "idle"
        self.chat = deque(maxlen=300)
        self.logs = deque(maxlen=60)
        self.status = {"llm": "lädt", "stt": "lädt", "tts": "lädt", "wake": "lädt", "mic": "lädt", "code": "lädt", "haus": "lädt"}
        self.last_code = None
        self.codes = []          # Code-Karten des aktuellen Chats
        self.chat_id = None
        self.akt = None  # laufende Aktivität (was Jarvis gerade macht)
        self.live_clients = set()   # Fenster, die gerade die Smart-Home-Ansicht offen haben
        self.live_idx = []          # Geräte mit Strommessung (aus der letzten vollen Abfrage)
        self.stats, self.weather = {}, None
        self.turn_lock = asyncio.Lock()
        self.coder = Coder(cfg, BASE, self.log_threadsafe)
        self.home = Home(BASE, self.log_threadsafe)
        self.tools = Tools(cfg, BASE, notify=self.notify_threadsafe, coder=self.coder, emit=self.emit,
                           home=self.home)
        self.designer = Designer(cfg, BASE, self.coder, self.log_threadsafe, BASIS_URL)
        self.szenen = Szenen(BASE, self.home, self.log_threadsafe,
                             ort=lambda: (float((self.cfg.get("location") or {}).get("lat", 52.52)),
                                          float((self.cfg.get("location") or {}).get("lon", 13.405))))
        self.tools.szenen = self.szenen
        self.claude = ClaudeHilfe(cfg, BASE, self.log_threadsafe) if ClaudeHilfe else None
        self.designer.claude = self.claude
        self.gemini = GeminiHilfe(cfg, BASE, self.log_threadsafe)
        self.tools.gemini = self.gemini
        self.designer.gemini = self.gemini
        self.designer.fragen = self.frage_stellen
        self.coder.claude = self.tools.claude = self.claude
        self.coder.gemini = self.gemini
        self.groq = GroqHilfe(cfg, BASE, self.log_threadsafe)
        self.tools.groq = self.designer.groq = self.coder.groq = self.groq
        self.updater = Updater(cfg, BASE, self.log)
        self.coder.freigabe = self.tools.freigabe = self.claude_freigabe
        self._fragen = {}        # offene Rückfragen im Chat: id -> Future
        self.tools.designer = self.designer
        self.tools.on_anrede = lambda: self._thread(self.broadcast({"type": "anrede", "anrede": self.cfg.get("anrede", "Sir")}))
        self.recherche = Recherche(cfg, BASE, self.coder, self.log_threadsafe)
        self.tools.recherche = self.recherche
        self.lib = Library(BASE, self.log_threadsafe)
        self.lib.gedaechtnis = self.recherche.gedaechtnis
        self._quellen = []
        self.energie = Energie(BASE, cfg)
        self.daikin = Daikin(BASE, self.log_threadsafe)
        self.tools.energie = self.energie
        self.bericht = EnergieBericht(BASE, cfg, self.energie, self._pdf_browser, self.log_threadsafe)
        self.tools.bericht = self._bericht_fuer_chat
        self.tools.daikin = self.daikin
        self.ollama_e = E.Ollama(cfg)
        self._gpu_info = None
        self.anker = Anker(BASE, self.log_threadsafe)
        self.tools.anker = self.anker
        self.bilder = BildGenerator(BASE, cfg, self.log_threadsafe)
        self.bilder.on_aenderung = lambda: self._thread(self.broadcast(self.bilder.zustand()))
        self.tools.bilder = self.bilder
        self._bilder = []
        self.tools.disabled = set(self.lib.state["aus"])
        self.coder.knowledge.disabled = set(self.lib.state["muster_aus"])
        self.brain = Brain(cfg, self.tools, self.log_threadsafe)
        # Lernen: Server-Handbuch (eigene Resourcen), Korrekturen aus Daumen runter, Hinweise von selbst
        self.handbuch = ServerHandbuch(BASE, lambda: (self.cfg.get("coding") or {}).get("resources_dir"),
                                       self.log_threadsafe)
        self.tools.handbuch = self.handbuch
        self.gelernt = Gelernt(BASE, self.log_threadsafe)
        self.brain.gelernt = self.gelernt
        self.waechter = Waechter(BASE, cfg, self.log_threadsafe)
        self.waechter.energie = self.energie
        self.tools.waechter = self.waechter
        self.tools.wiki_an = bool((cfg.get("wissen") or {}).get("wikipedia", True))
        self.dateien = Dateien(BASE, cfg, self.log_threadsafe)
        self.tools.dateien = self.dateien
        # Bildschirm sehen + bedienen (wie „Computer use“ bei Claude) – fragt pro Programm um Erlaubnis
        self.tools.bildschirm = Bildschirm(
            cfg, frage=self.frage_stellen,
            config_speichern=lambda **w: [E.config_pfad_setzen(BASE, self.cfg, f"bildschirm.{k}", v) for k, v in w.items()])
        self.stt = Transcriber(cfg, self.log_threadsafe)
        self.tts = Speaker(cfg, BASE, self.log_threadsafe)
        self.audio = AudioEngine(cfg, self._on_wake, self._on_recorded, self._on_nospeech,
                                 self._on_level, self.log_threadsafe)
        self.audio.wake_on = self.lib.plugin_on("wake")
        self.audio.on_partial = self._on_diktat_teil
        self.audio.on_diktat_ende = lambda: self._thread(self.diktat_ende())
        self._diktat_teil_laeuft = False
        self._stt_sperre = asyncio.Lock()
        self._code_ordner = set()      # Ordner, die als Datei-Karte im Chat stehen (nur die darf „Herunterladen“ zippen)
        self._last_level = 0.0

    # ------------------------------------------------------------ Hilfen
    def _thread(self, coro):
        asyncio.run_coroutine_threadsafe(coro, self.loop)

    async def broadcast(self, msg):
        if msg.get("type") == "vorschau_oeffnen" and msg.get("entwurf") and self.chat_id:
            # merken, in welchem Chat ein Artefakt entstanden ist („Chat anzeigen“ in der Artefakt-Ansicht)
            try:
                d = Path(self.coder.out) / str(msg["entwurf"])
                if d.is_dir() and not (d / ".ui_versionen" / "chat").exists():
                    (d / ".ui_versionen").mkdir(exist_ok=True)
                    (d / ".ui_versionen" / "chat").write_text(self.chat_id, encoding="utf-8")
            except OSError:
                pass
        dead = []
        for ws in list(self.clients):
            try:
                await ws.send_json(msg)
            except Exception:  # noqa: BLE001
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    async def emit(self, msg):
        if msg.get("type") == "szenen_neu":
            await self.broadcast(self.szenen.payload())
            return
        if msg.get("type") == "klima_neu":
            await self.broadcast(self.daikin.zustand())
            return
        if msg.get("type") == "bild_neu":
            self._bilder.append(msg["bild"])
            return
        if msg.get("type") == "quellen":
            seen = {q["url"] for q in self._quellen}
            self._quellen += [q for q in msg.get("quellen", []) if q.get("url") not in seen]
            return
        if msg.get("type") == "code" and self.akt and self.akt.laeuft:
            self.akt.dateien_zaehlen(len(msg.get("files") or []))
        if msg.get("type") == "code":
            if msg.get("folder"):
                self._code_ordner.add(str(Path(msg["folder"]).resolve()))
            msg["pos"] = len(self.chat)
            self.last_code = msg
            self.codes = (self.codes + [msg])[-10:]
            self.autosave()
        elif msg.get("type") == "log":
            self.logs.append({"t": msg["t"], "msg": msg["msg"]})
            logger.info(msg["msg"])
        await self.broadcast(msg)

    async def log(self, msg):
        logger.info(msg)
        entry = {"t": datetime.datetime.now().strftime("%H:%M"), "msg": msg}
        self.logs.append(entry)
        await self.broadcast({"type": "log", **entry})

    def log_threadsafe(self, msg):
        self._thread(self.log(msg))

    async def set_state(self, state):
        self.state = state
        await self.broadcast({"type": "state", "state": state})

    async def set_status(self, key, value):
        self.status[key] = value
        await self.broadcast({"type": "status", "status": self.status})

    async def frage_stellen(self, text, knoepfe, timeout=900):
        """Stellt eine Frage mit Knöpfen in den Chat und wartet auf den Klick (oder None nach timeout)."""
        import uuid
        fid = uuid.uuid4().hex[:10]
        fut = asyncio.get_running_loop().create_future()
        self._fragen[fid] = fut
        await self.add_chat("assistant", text, frage={"id": fid, "knoepfe": list(knoepfe)})
        await self.set_state("idle")              # wartet auf den Nutzer, nicht auf das Modell
        try:
            wahl = await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            wahl = None
        finally:
            self._fragen.pop(fid, None)
        for c in self.chat:                       # Antwort merken – nach dem Neuladen keine offenen Knöpfe mehr
            if (c.get("frage") or {}).get("id") == fid:
                c["frage"]["gewaehlt"] = wahl or "keine Antwort"
                await self.broadcast({"type": "frage_erledigt", "id": fid, "msg_id": c["id"], "gewaehlt": c["frage"]["gewaehlt"]})
        self.autosave()
        await self.set_state("thinking")
        return wahl

    async def claude_freigabe(self, bereich, text, anbieter=None):
        """Darf Nova die Cloud-KI jetzt fragen? aus → nein; auto/gemini/immer → ja, ohne Nachfrage;
        fragen → Knöpfe „Mit Claude“ / „Mit Gemini“ im Chat. Gibt False, True oder den Namen der gewählten KI zurück."""
        if not self.claude:
            return False
        recht = self.claude.recht(bereich)
        if recht == "aus":
            return False
        if recht != "fragen":
            await self.log("Cloud-KI hilft")
            return True
        namen = list(anbieter or [self.claude.name])
        namen.sort(key=lambda n: 0 if n.startswith("Claude") else 1 if n == "Gemini" else 2)   # Knöpfe: Claude, Gemini, Groq
        kurz = {n: n.split()[0] for n in namen}                           # „Claude Opus 5.5“ → „Mit Claude“
        wahl = await self.frage_stellen(text, [f"Mit {kurz[n]}" for n in namen] + ["Nein"])
        for n in namen:
            if wahl == f"Mit {kurz[n]}":
                return n          # welche KI der Nutzer gewählt hat
        return False

    def frage_beantworten(self, fid, wahl):
        fut = self._fragen.get(fid)
        if fut and not fut.done():
            fut.set_result(str(wahl))

    def tokens_msg(self):
        g = lambda p, d=0: E.wert_holen(self.cfg, p) or d   # noqa: E731
        return {"type": "tokens", **V.stand(), "limits": {"Claude": g("design.limit_claude"), "Gemini": g("design.limit_gemini"), "Groq": g("design.limit_groq")}}

    async def add_chat(self, role, text, akt=None, quellen=None, bilder=None, anhaenge=None, frage=None, ki=None):
        import uuid
        jetzt = datetime.datetime.now()
        entry = {"id": uuid.uuid4().hex[:10], "role": role, "text": text, "t": jetzt.strftime("%H:%M"),
                 "ts": int(jetzt.timestamp() * 1000)}   # für "vor 5 Minuten" unter der Nachricht
        if bilder:
            entry["bilder"] = bilder
        if anhaenge:
            entry["anhaenge"] = anhaenge
        if akt:
            entry["akt"] = akt
        if quellen:
            entry["quellen"] = quellen
        if frage:
            entry["frage"] = frage
        if ki in ("Gemini", "Groq", "Claude"):
            entry["ki"] = ki
        self.chat.append(entry)
        self.autosave()
        await self.broadcast({"type": "chat", **entry})
        if role == "assistant":
            await self.broadcast(self.tokens_msg())

    # ------------------------------------------------------------ Audio-Callbacks (Thread)
    def _on_wake(self):
        self._thread(self._wake())

    def _on_recorded(self, audio):
        self._thread(self._recorded(audio))

    def _on_nospeech(self):
        self._thread(self.set_state("idle"))

    def _on_level(self, v):
        now = time.time()
        if v == 0 or now - self._last_level > 0.04:
            self._last_level = now
            self._thread(self.broadcast({"type": "level", "value": round(v, 3)}))

    def notify_threadsafe(self, text):
        self._thread(self.announce(text))

    # ------------------------------------------------------------ Ablauf
    async def _wake(self):
        await self.set_state("listening")
        await asyncio.to_thread(self.tts.beep)

    async def listen(self):
        """Mikrofon-Knopf im HUD."""
        if self.state == "speaking":
            self.tts.stop()
        if not self.audio.ok:
            await self.log("Kein Mikrofon verfügbar.")
            return
        if self.turn_lock.locked() and self.state != "speaking":
            return
        self.audio.start_record()
        await self.set_state("listening")
        await asyncio.to_thread(self.tts.beep)

    # ------------------------------------------------------------ Diktat (Mikro-Knopf im Chat)
    async def diktat_start(self):
        """Nimmt auf und schreibt live ins Eingabefeld – gesendet wird erst, wenn der Nutzer es will."""
        if self.state == "speaking":
            self.tts.stop()
        if not self.audio.ok:
            await self.log("Kein Mikrofon verfügbar.")
            return
        if self.turn_lock.locked() and self.state != "speaking":
            return
        if self.stt.model is None:
            await self.log("Spracherkennung ist noch nicht bereit.")
            return
        self.audio.start_record(diktat=True)
        await self.set_state("listening")
        await self.broadcast({"type": "diktat", "lauf": True, "text": ""})

    def _on_diktat_teil(self, audio):
        if not self._diktat_teil_laeuft:
            self._diktat_teil_laeuft = True
            self._thread(self._diktat_teil(audio))

    async def _diktat_teil(self, audio):
        try:
            async with self._stt_sperre:
                if not (self.audio.mode == "record" and self.audio.diktat):
                    return          # inzwischen gestoppt – der Endtext kommt gleich
                text = await asyncio.to_thread(self.stt.transcribe, audio)
            if self.audio.mode == "record" and self.audio.diktat and text:
                await self.broadcast({"type": "diktat", "lauf": True, "text": text})
        finally:
            self._diktat_teil_laeuft = False

    async def diktat_ende(self):
        if not self.audio.diktat:
            return
        audio = self.audio.stop_diktat()
        await self.set_state("idle")
        text = ""
        if len(audio) > 3000:
            async with self._stt_sperre:
                text = await asyncio.to_thread(self.stt.transcribe, audio)
        await self.broadcast({"type": "diktat", "lauf": False, "text": text, "final": True})
        self.audio.resume()

    async def _recorded(self, audio):
        await self.set_state("thinking")
        if self.stt.model is None:
            await self.log("Spracherkennung ist noch nicht bereit.")
            await self.set_state("idle")
            self.audio.resume()
            return
        text = await asyncio.to_thread(self.stt.transcribe, audio)
        if not text:
            await self.log("Nichts verstanden.")
            await self.set_state("idle")
            self.audio.resume()
            return
        await self.handle_text(text)

    async def handle_text(self, text, wiederholen=False, anhaenge=None):
        text = (text or "").strip()
        metas = []
        for aid in (anhaenge or [])[:6]:
            p, meta = self.dateien.anhang(str(aid))
            if p:
                metas.append({k: meta[k] for k in ("id", "name", "groesse", "bild")})
        if not text and metas:
            text = "Schau dir das Bild an und beschreib es kurz." if all(m["bild"] for m in metas) else \
                "Fass die Datei kurz zusammen."
        if not text:
            return
        if self.state == "speaking":
            self.tts.stop()
        async with self.turn_lock:
            self.audio.pause()
            if not wiederholen:
                await self.add_chat("user", text, anhaenge=metas or None)
            await self.set_state("thinking")
            seit = getattr(self, "test_seit", 0)   # Testlauf: frühere Testfragen gehören nicht zum Gespräch
            self.tools.recent_user_texts = [c["text"] for c in self.chat if c["role"] == "user" and c.get("ts", 0) >= seit][-3:]
            self.tools.user_verlauf = [c["text"] for c in self.chat if c["role"] == "user" and c.get("ts", 0) >= seit][-10:]

            def on_tool(name, args, result):
                self.log_threadsafe(f"Werkzeug {name} → {result[:80]}")

            self.akt = akt = Aktivitaet()
            self.coder.schritt = self._unterschritt
            self.recherche.schritt = self._unterschritt
            self.bilder.schritt = self._unterschritt
            self.dateien.schritt = self._unterschritt
            self._quellen, self._bilder = [], []
            await self._akt_senden()

            async def on_step(art, name=None, args=None, result=None):
                if art == "denken":
                    akt.denken()
                elif art == "start":
                    akt.werkzeug(name, args)
                elif art == "ende":
                    akt.werkzeug_ende(result)
                await self._akt_senden()

            try:
                reply = await self.brain.ask(text, on_tool=on_tool, on_step=on_step, anhaenge=metas)
            finally:
                self.dateien.schritt = None
                akt.fertig()
                self.coder.schritt = None
                self.recherche.schritt = None
                self.bilder.schritt = None
                self.akt = None
            quellen, self._quellen = self._quellen[:8], []
            bilder, self._bilder = self._bilder[:4], []
            if akt.hat_werkzeuge:
                daten = akt.als_dict()
                await self.broadcast({"type": "akt", **daten})
                await self.add_chat("assistant", reply, akt=daten, quellen=quellen, bilder=bilder, ki=self.tools.ki_quelle)
            else:
                await self.broadcast({"type": "akt", "id": akt.id, "verwerfen": True})
                await self.add_chat("assistant", reply, quellen=quellen, bilder=bilder, ki=self.tools.ki_quelle)
            await self.say(sprechfassung(reply))
            await self._finish_turn()

    async def _akt_senden(self):
        if self.akt:
            await self.broadcast({"type": "akt", **self.akt.als_dict()})

    def _unterschritt(self, text):
        """Vom Coding-Modul aufgerufen (Event-Loop oder Thread)."""
        akt = self.akt
        if not akt:
            return
        def tun():
            akt.unterschritt(text)
            asyncio.ensure_future(self._akt_senden())
        self.loop.call_soon_threadsafe(tun)

    async def say(self, text):
        if not self.tts.bereit or not self.lib.plugin_on("stimme"):
            return
        await self.set_state("speaking")
        try:
            await asyncio.to_thread(self.tts.speak, text, self._on_level)
        except Exception as e:  # noqa: BLE001
            await self.log(f"Sprachausgabe-Fehler: {e}")

    async def announce(self, text):
        async with self.turn_lock:
            self.audio.pause()
            await self.add_chat("assistant", text)
            await self.say(text)
            await self._finish_turn()

    async def _finish_turn(self):
        if self.audio.mode == "record":  # Nutzer hat während der Antwort neu angesetzt
            return
        await self.set_state("idle")
        self.audio.resume()

    # ------------------------------------------------------------ Aktionen unter den Nachrichten
    def _eintrag(self, mid):
        return next((m for m in self.chat if m.get("id") == mid), None) if mid else None

    async def vorlesen(self, text):
        """„Vorlesen“ unter einer Nachricht oder für markierten Text – auch wenn die Stimme sonst aus ist."""
        text = re.sub(r"\s+", " ", sprechfassung(text, ganz=True)).strip()[:4000]
        if not text:
            return
        if not self.tts.bereit:
            await self.log("Vorlesen: Die Stimme ist noch nicht bereit.")
            return
        if self.turn_lock.locked() and self.state != "speaking":
            return   # Jarvis arbeitet gerade an einer Antwort
        self.tts.stop()
        await self.set_state("speaking")
        try:
            await asyncio.to_thread(self.tts.speak, text, self._on_level)
        except Exception as e:  # noqa: BLE001
            await self.log(f"Vorlesen: {e}")
        if self.state == "speaking":
            await self.set_state("idle")

    # ------------------------------------------------------------ Kapitel & Forken
    def kapitel_liste(self):
        liste, vorher = [], ""
        for m in self.chat:
            if m["role"] == "user":
                vorher = m["text"]
            if m.get("kapitel"):
                roh = vorher if m["role"] != "user" and vorher else m["text"]
                titel = " ".join(re.sub(r"[#*_`>]", "", roh).split())[:48] or "Kapitel"
                liste.append({"id": m["id"], "titel": titel, "t": m.get("t", "")})
        return liste

    async def kapitel_setzen(self, mid, wert=None):
        e = self._eintrag(mid)
        if not e:
            return
        an = (not e.get("kapitel")) if wert is None else bool(wert)
        if an:
            e["kapitel"] = True
        else:
            e.pop("kapitel", None)
        self.autosave()
        await self.broadcast({"type": "kapitel", "liste": self.kapitel_liste()})

    async def forken(self, mid):
        """Neuer Chat ab dieser Nachricht; der aktuelle bleibt unverändert."""
        e = self._eintrag(mid)
        if not e or self.state not in ("idle", "speaking"):
            return False
        import copy
        liste = list(self.chat)
        teil = copy.deepcopy(liste[:liste.index(e) + 1])
        self.autosave()
        alt = self.lib.load_chat(self.chat_id) if self.chat_id else None
        titel = ((alt or {}).get("titel") or "Chat")[:50] + " (Fork)"
        neu = self.lib.new_id()
        for m in teil:
            m.pop("bewertung", None)
        self.lib.save_chat(neu, teil, copy.deepcopy(self.codes))
        self.lib.chat_aktion(neu, "titel", titel)
        if alt:
            self.lib.chat_aktion(neu, "eltern", alt.get("eltern") or alt["id"])   # Forks hängen unter dem Hauptchat
        await self.open_chat(neu)
        return True

    async def bewerten(self, mid, wert, grund="", korrektur=""):
        e = self._eintrag(mid)
        if not e or e["role"] == "user" or wert not in ("gut", "schlecht", None):
            return
        if wert:
            e["bewertung"] = wert
        else:
            e.pop("bewertung", None)
        if grund:
            e["bewertung_grund"] = str(grund)[:1000]
        self.autosave()
        if wert:
            # Sammeln, um Jarvis später gezielt verbessern zu können
            liste = list(self.chat)
            i = liste.index(e)
            frage = next((m["text"] for m in reversed(liste[:i]) if m["role"] == "user"), "")
            zeile = {"zeit": datetime.datetime.now().isoformat(timespec="seconds"), "wert": wert, "grund": grund,
                     "frage": frage, "antwort": e["text"], "chat": self.chat_id,
                     "werkzeuge": [s.get("detail", "") for s in (e.get("akt") or {}).get("schritte", [])
                                   if s.get("art") == "werkzeug"]}
            try:
                with open(BASE / "bewertungen.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps(zeile, ensure_ascii=False) + "\n")
            except OSError:
                pass
        korrektur = str(korrektur or "").strip()
        if wert == "schlecht" and korrektur:
            liste = list(self.chat)
            i = liste.index(e)
            frage = next((m["text"] for m in reversed(liste[:i]) if m["role"] == "user"), "")
            if frage and self.gelernt.hinzufuegen(frage, korrektur, e["text"]):
                await self.log(f"Gelernt: „{frage[:60]}“ → {korrektur[:80]}")
                await self.broadcast({"type": "einst_ok", "text": "Gemerkt – bei ähnlichen Fragen antworte ich so"})
        await self.broadcast({"type": "bewertung", "id": mid, "wert": wert})

    async def neu_generieren(self, mid):
        """Letzte Antwort verwerfen und dieselbe Frage noch einmal beantworten lassen."""
        if self.turn_lock.locked():
            return
        liste = list(self.chat)
        if len(liste) < 2 or liste[-1].get("id") != mid or liste[-1]["role"] == "user":
            return
        frage = next((m for m in reversed(liste[:-1]) if m["role"] == "user"), None)
        if not frage:
            return
        alt = self.chat.pop()
        h = self.brain.history
        if h and h[-1]["role"] == "assistant":
            h.pop()
        if h and h[-1]["role"] == "user":
            h.pop()
        await self.broadcast({"type": "chat_entfernen", "id": mid, "akt": (alt.get("akt") or {}).get("id")})
        self.autosave()
        await self.handle_text(frage["text"], wiederholen=True,
                               anhaenge=[a["id"] for a in frage.get("anhaenge") or []])

    async def ab_nachricht_neu(self, mid, neuer_text=None):
        """Eine eigene Nachricht wiederholen oder bearbeitet neu senden (wie bei Claude): Die Nachricht und alles
        danach verschwindet aus Chat und Gedächtnis, dann wird der (neue) Text ganz normal beantwortet."""
        if self.turn_lock.locked():
            return
        liste = list(self.chat)
        idx = next((i for i, m in enumerate(liste) if m.get("id") == mid and m.get("role") == "user"), None)
        if idx is None:
            return
        text = (liste[idx]["text"] if neuer_text is None else str(neuer_text)).strip()
        anh = [a["id"] for a in liste[idx].get("anhaenge") or []]
        if not text and not anh:
            return
        weg = liste[idx:]
        # Gedächtnis von hinten kürzen – genauso viele Nutzer-Runden, wie im Chat wegfallen
        offen = sum(1 for m in weg if m.get("role") == "user")
        h = self.brain.history
        while offen > 0 and h:
            if h.pop().get("role") == "user":
                offen -= 1
        self.chat = deque(liste[:idx], maxlen=self.chat.maxlen)
        for m in weg:
            await self.broadcast({"type": "chat_entfernen", "id": m.get("id"), "akt": (m.get("akt") or {}).get("id")})
        self.autosave()
        await self.handle_text(text, anhaenge=anh)

    async def stop_speaking(self):
        self.tts.stop()

    # ------------------------------------------------------------ Hintergrund
    async def stats_loop(self):
        self.gpu = GpuMonitor(lambda m: logger.info(m))
        self.gpu.start()
        self.tools.gpu = self.gpu   # für systeminfo (Grafikkarten-Auslastung)
        psutil.cpu_percent(None)
        disk_path = "C:\\" if sys.platform == "win32" else "/"
        last_net = psutil.net_io_counters()
        while True:
            await asyncio.sleep(2)
            net = psutil.net_io_counters()
            kbps = ((net.bytes_recv - last_net.bytes_recv) + (net.bytes_sent - last_net.bytes_sent)) / 2048
            last_net = net
            self.stats = {
                "cpu": psutil.cpu_percent(None),
                "ram": psutil.virtual_memory().percent,
                "disk": psutil.disk_usage(disk_path).percent,
                "net": round(kbps),
                **self.gpu.werte(),
            }
            await self.broadcast({"type": "stats", **self.stats})

    def merke_messgeraete(self, eintraege):
        self.live_idx = [e["id"] for e in eintraege if e.get("erreichbar") and e.get("leistung") is not None]
        return eintraege

    async def stimme_aktion(self, ws, kind, msg):
        """Stimmen probehören, wählen, Microsoft-Paket installieren – läuft im Hintergrund."""
        st = self.tts.stimmen
        engine, vid = msg.get("engine"), str(msg.get("id", ""))

        async def melden(text, fehler=False):
            await self.broadcast({"type": "stimme_info", "text": text, "fehler": fehler})

        def fortschritt(v, pct):
            self._thread(self.broadcast({"type": "stimme_laden", "id": v, "prozent": pct}))
        try:
            if kind == "stimme_installieren":
                await melden("Installiere die Microsoft-Stimmen … (ca. 1 Minute)")
                await self.broadcast(st.zustand())
                ok = await asyncio.to_thread(st.edge_installieren)
                if ok:
                    await asyncio.to_thread(st.edge_liste_aktualisieren)
                await melden("Microsoft-Stimmen sind bereit." if ok else "Installation fehlgeschlagen.", not ok)
            elif kind == "stimme_tempo":
                t = float(msg.get("tempo", 1.0))
                st.wahl["tempo"] = min(1.5, max(0.7, round(t, 2)))
                await asyncio.to_thread(st.speichern)
            elif engine in ("piper", "edge") and vid:
                if engine == "piper":
                    if not any(v["id"] == vid for v in __import__("stimmen").PIPER):
                        raise ValueError("Unbekannte Stimme")
                    if not st.piper_da(vid):
                        await melden("Lade Stimme herunter …")
                        await asyncio.to_thread(st.piper_laden, vid, fortschritt)
                if kind == "stimme_ersatz" and engine == "piper":
                    await asyncio.to_thread(self.tts.ersatz, vid)
                    await melden("Ersatzstimme für Offline gespeichert.")
                elif kind == "stimme_probe":
                    name = self.cfg.get("anrede", "Sir")
                    await asyncio.to_thread(self.tts.probe, engine, vid,
                                            f"Hallo {name}, ich bin {self.cfg.get('name') or 'Nova'}. So klinge ich mit dieser Stimme.")
                else:
                    await asyncio.to_thread(self.tts.waehlen, engine, vid)
                    await melden("Stimme gespeichert.")
        except Exception as e:  # noqa: BLE001
            text = str(e) or e.__class__.__name__
            if engine == "edge" and kind == "stimme_probe":
                text = f"Microsoft-Stimme nicht erreichbar: {text}"
            await melden(text, True)
        await self.broadcast(st.zustand())

    async def bild_einrichten(self):
        try:
            await asyncio.to_thread(self.bilder.einrichten)
            await self.log("Bilder malen ist eingerichtet.")
        except Exception as e:  # noqa: BLE001
            await self.log(f"Bildgenerator: {e}")
        await self.broadcast(await asyncio.to_thread(self.bilder.zustand))

    async def _handbuch_start(self):
        await asyncio.sleep(15)
        try:
            await asyncio.to_thread(self.handbuch.aktuell, True)
        except Exception as e:  # noqa: BLE001
            logger.info(f"Server-Handbuch: {e}")

    async def hinweise_melden(self, hinweise):
        for h in hinweise or []:
            await self.broadcast({"type": "hinweis_neu", **h})
            if self.waechter.e("vorlesen", False) and self.state == "idle":
                await self.announce(f"Hinweis: {h['text']}")

    async def _update_pruefen_melden(self, still=True, ws=None):
        """Fragt GitHub; still=True (automatisch): nur bei einem neuen Update einen Hinweis zeigen."""
        alt = (self.updater.letzte or {}).get("neu", {}).get("sha") if self.updater.letzte else None
        e = await self.updater.pruefen()
        await self.broadcast({"type": "update_info", **self.updater.zustand()})
        if still:
            if e.get("ok") and e.get("verfuegbar") and e["neu"]["sha"] != alt:
                await self.broadcast({"type": "update_verfuegbar", "text": e.get("text", "Update verfügbar.")})
            return
        if ws is not None:
            await ws.send_json({"type": "einst_ok" if e.get("ok") else "einst_fehler", "pfad": "update", "text": e.get("text", "")})

    async def _update_installieren(self):
        async def melden(text):
            await self.broadcast({"type": "update_status", "phase": "laeuft", "text": text})
        try:
            neustart, text = await self.updater.installieren(melden)
        except UpdateFehler as e:
            await self.broadcast({"type": "update_status", "phase": "fehler", "text": str(e)})
            await self.broadcast({"type": "update_info", **self.updater.zustand()})
            return
        except Exception as e:  # noqa: BLE001
            logger.exception("Update")
            await self.broadcast({"type": "update_status", "phase": "fehler", "text": f"Update fehlgeschlagen: {e}"})
            await self.broadcast({"type": "update_info", **self.updater.zustand()})
            return
        await self.broadcast({"type": "update_info", **self.updater.zustand()})
        if not neustart:
            await self.broadcast({"type": "update_status", "phase": "fertig", "text": text})
            return
        await self.broadcast({"type": "update_status", "phase": "neustart", "text": text + " Nova startet neu …"})
        self._neu_starten()

    def _neu_starten(self):
        """Startet einen Helfer, der Nova nach dem Beenden wieder startet, und beendet Nova danach."""
        neustart_vorbereiten(BASE, int(CFG.get("port", 8765)))

        def beenden():
            time.sleep(1.5)   # Nachricht an die Oberfläche noch rausgehen lassen
            try:
                if _SERVER is not None:
                    _SERVER.should_exit = True
                if _WEBVIEW is not None:
                    for w in list(_WEBVIEW.windows):
                        w.destroy()
            except Exception:  # noqa: BLE001
                pass
            time.sleep(8)
            os._exit(0)   # falls irgendwas hängt
        threading.Thread(target=beenden, daemon=True).start()

    def _beschaeftigt(self):
        return self.state != "idle" or self.turn_lock.locked()

    async def update_loop(self):
        """Kurz nach dem Start und dann alle 12 Stunden auf GitHub nachsehen. Ist update.auto an (Standard),
        wird ein neuer Stand ohne Nachfrage installiert, sobald Nova gerade nichts tut – danach Neustart."""
        await asyncio.sleep(25)
        while True:
            warten = 12 * 3600
            if not self.updater.auto:
                await asyncio.sleep(600)      # Schalter kann jederzeit wieder angehen
                continue
            try:
                e = await self.updater.pruefen()
                await self.broadcast({"type": "update_info", **self.updater.zustand()})
                if not e.get("ok"):
                    logger.info(f"Update-Prüfung: {e.get('text')}")
                    warten = 3600             # z. B. kein Internet beim Start – in einer Stunde noch mal
                elif e.get("verfuegbar") and not self.updater.laeuft and e["neu"]["sha"] != self.updater.stand().get("ausgelassen"):
                    for _ in range(360):      # bis zu 6 Stunden darauf warten, dass Nova frei ist
                        if not self._beschaeftigt():
                            break
                        await asyncio.sleep(60)
                    await self.log(f"Automatisches Update: {e.get('text', '')}")
                    await self._update_installieren()
            except Exception as ex:  # noqa: BLE001
                logger.info(f"Update: {ex}")
                warten = 3600
            await asyncio.sleep(warten)

    async def waechter_loop(self):
        """Alle 5 Minuten nachsehen, ob etwas auffällt (Festplatte, ungewöhnlicher Verbrauch)."""
        await asyncio.sleep(90)
        while True:
            try:
                await self.hinweise_melden(await asyncio.to_thread(self.waechter.pruefen))
            except Exception as e:  # noqa: BLE001
                logger.info(f"Hinweise: {e}")
            await asyncio.sleep(300)

    def _solarbank_eintrag(self, eintraege):
        """Die Solarbank zählt in der Cloud ihre Gesamterzeugung – als Zähler in die Energie-Historie übernehmen,
        außer es gibt schon ein eigenes Messgerät für die Solaranlage (sonst wäre der Ertrag doppelt). Das gilt auch,
        wenn das Messgerät gerade nicht antwortet: Es zählt selbst weiter und wird später nachgetragen."""
        from energie import SOLARBANK_KEY, ist_pv
        d = self.anker.daten if self.anker and self.anker.eingerichtet else None
        if not d or d.get("gesamt_kwh") is None or any(ist_pv(e) for e in eintraege) \
                or self.energie.eigenes_pv(e.get("key") for e in eintraege):
            return []
        if not self.anker.stand or time.time() - self.anker.stand > 900:
            return []
        return [{"key": SOLARBANK_KEY, "name": d.get("name") or "Solarbank", "raum": "Solar", "art": "pv",
                 "erreichbar": True, "energie_wh": float(d["gesamt_kwh"]) * 1000, "ret_wh": None,
                 "leistung": -(d.get("solar_w") or 0)}]

    async def anker_loop(self):
        """Solarbank-Werte aus der Anker-Cloud – etwa jede Minute (so oft aktualisiert die Cloud selbst)."""
        await asyncio.sleep(8)
        while True:
            a = self.anker
            if a.eingerichtet and self.lib.plugin_on("haus"):
                try:
                    await a.abfragen()
                except AnkerFehler as e:
                    if a.fehler != str(e):
                        await self.log(f"Solarbank: {e}")
                    a.fehler = str(e)
                except Exception as e:  # noqa: BLE001
                    a.fehler = f"Unerwarteter Fehler: {e}"
                    logger.info(f"Anker-Abfrage: {e}")
                await self.broadcast(a.zustand())
            await asyncio.sleep(60)

    async def anker_aktion(self, ws, kind, msg):
        a = self.anker
        try:
            if kind == "anker_zugang":
                a.job = "Verbinde mit der Anker-Cloud …"
                await self.broadcast(a.zustand())
                await a.zugang_setzen(msg.get("email", ""), msg.get("passwort", ""), msg.get("land", "DE"))
                await self.log(f"Solarbank verbunden: {a.kurzinfo()}")
            elif kind == "anker_abmelden":
                await a.abmelden()
            elif kind == "anker_aktualisieren":
                await a.abfragen(details=True)
            a.fehler = ""
        except AnkerFehler as e:
            a.fehler = str(e)
        except Exception as e:  # noqa: BLE001
            a.fehler = f"Fehler: {str(e)[:200]}"
        finally:
            a.job = ""
        await self.broadcast(a.zustand())

    # ------------------------------------------------------------ Einstellungen (Zahnrad unten links)
    async def einst_zustand(self, gpu_neu=False):
        c = self.cfg
        if gpu_neu or self._gpu_info is None:
            self._gpu_info = await asyncio.to_thread(E.grafikkarten_suchen)
        version = await self.ollama_e.version()
        modelle, ki_fehler = [], ""
        if version:
            try:
                modelle = await self.ollama_e.modelle()
            except Exception as e:  # noqa: BLE001
                ki_fehler = f"Modelle konnten nicht gelesen werden: {e}"
        else:
            ki_fehler = "Ollama läuft nicht. Starte die Ollama-App (Taskleiste) oder installiere sie von ollama.com."
        geraete = await asyncio.to_thread(E.audiogeraete)
        st = self.tts.stimmen.zustand()
        w = st.get("wahl", {})
        liste = st.get("edge" if w.get("engine") == "edge" else "piper", [])
        stimme = next((v.get("name") for v in liste if v.get("id") == w.get(w.get("engine", "piper"))), None)
        g = lambda pfad, std=None: E.wert_holen(c, pfad, std)  # noqa: E731
        return {
            "type": "einstellungen",
            "allgemein": {"anrede": g("anrede", ""), "du": bool(g("du", False)), "begruessung": g("begruessung", True),
                          "name": g("name") or "Nova",
                          "theme": g("ui.theme", "system"), "ort": g("location", {})},
            "ki": {"ollama": {"ok": bool(version), "version": version, "url": self.ollama_e.url}, "fehler": ki_fehler,
                   "chat": g("llm.model"), "denk": g("llm.think_model", ""), "werkzeug": g("llm.tool_model", ""),
                   "limit_claude": g("design.limit_claude", 0), "limit_gemini": g("design.limit_gemini", 0), "limit_groq": g("design.limit_groq", 0), "code": g("coding.model"), "bild": g("design.vision_model", "qwen3-vl:8b"),
                   "pruefen": g("design.pruefen", True), "temperatur": g("llm.temperature", 0.6),
                   "claude": ({"verfuegbar": True, "an": self.claude.an, "modus": self.claude.modus, "modi": CLAUDE_MODI,

                               "modell": self.claude.modell, "aufwand": self.claude.aufwand, "aufwaende": CLAUDE_AUFWAND,
                               "modelle": CLAUDE_MODELLE, "zugang": self.claude.zugang(), "verbrauch": self.claude.verbrauch}
                              if self.claude else {"verfuegbar": False}),
                   "gemini": {"an": self.gemini.an, "modell": self.gemini.modell, "modelle": GEMINI_MODELLE,
                              "zugang": self.gemini.zugang(), "verbrauch": self.gemini.verbrauch},
                   "groq": {"modell": self.groq.modell, "modelle": GROQ_MODELLE,
                            "zugang": self.groq.zugang(), "verbrauch": self.groq.verbrauch},
                   "verlauf": g("llm.max_history", 16), "kontext": g("coding.num_ctx", 12288),
                   "installiert": modelle, "katalog": E.KATALOG, "rollen": E.ROLLEN,
                   "laeuft": [p for p in self.ollama_e.pulls.values() if not p.get("fertig")]},
            "gpu": {**self._gpu_info, "whisper": self.stt.aktiv, "whisper_cuda": await asyncio.to_thread(E.whisper_cuda),
                    "bilder": {"bereit": self.bilder.bereit, "geladen": self.bilder.pipe is not None},
                    "anzeige": self.gpu.werte()},
            "sprache": {**geraete, "mikrofon": g("audio.input_device"), "lautsprecher_id": g("audio.output_device"),
                        "mikrofon_aktiv": self.audio.geraet_name, "mikrofon_ok": self.audio.ok,
                        "wake_an": self.lib.plugin_on("wake"), "wake_modell": g("wakeword.model", "hey_nova"),
                        "wake_modelle": E.WAKEWORDS, "wake_wert": g("wakeword.threshold", 0.5),
                        "pause": g("audio.silence_seconds", 1.0), "max": g("audio.max_record_seconds", 15),
                        "schwelle": g("audio.min_threshold", 350),
                        "stt_geraet": g("stt.device", "auto"), "stt_gpu": g("stt.model_gpu", "large-v3-turbo"),
                        "stt_cpu": g("stt.model", "small"), "stt_gpu_liste": E.STT_GPU, "stt_cpu_liste": E.STT_CPU,
                        "stt_aktiv": self.stt.aktiv, "vorlesen": self.lib.plugin_on("stimme"),
                        "stimme": stimme, "stimme_engine": w.get("engine"), "tempo": w.get("tempo", 1.0)},
            "lernen": {"gelernt": self.gelernt.liste()[:100], "bewertungen": self._bewertungen_zaehlen(),
                       "handbuch": self.handbuch.zustand(), "resources_dir": g("coding.resources_dir", ""),
                       "wikipedia": bool(g("wissen.wikipedia", True)), "wiki_kontakt": g("wissen.wikipedia_kontakt", ""),
                       "hinweise": self.waechter.zustand()},
            "dateien": {"ordner": [str(p) for p in self.dateien.ordner_frei()
                                   if str(p) != str((g("coding.resources_dir") or "")).rstrip("\\/")],
                        "standard": g("dateien.ordner") is None},
            "system": {"autostart": E.autostart_an(), "vollbild": g("window.fullscreen", False), "ordner": str(BASE),
                       "status": self.status, "python": sys.version.split()[0], "windows": sys.platform == "win32"},
            "update": self.updater.zustand(),
        }

    def _bewertungen_zaehlen(self):
        gut = schlecht = 0
        letzte = []
        try:
            with open(BASE / "bewertungen.jsonl", encoding="utf-8") as f:
                for z in f:
                    try:
                        b = json.loads(z)
                    except ValueError:
                        continue
                    if b.get("wert") == "gut":
                        gut += 1
                    elif b.get("wert") == "schlecht":
                        schlecht += 1
                        letzte.append({"frage": b.get("frage", "")[:200], "grund": b.get("grund", "")[:200],
                                       "zeit": b.get("zeit", "")})
        except OSError:
            pass
        return {"gut": gut, "schlecht": schlecht, "letzte": list(reversed(letzte[-5:]))}

    async def einst_setzen(self, pfad, wert):
        """Ändert eine Einstellung. Gibt den Text für die Bestätigung zurück oder wirft ValueError."""
        if pfad == "autostart":
            await asyncio.to_thread(E.autostart_setzen, BASE, bool(wert))
            return f"{self.cfg.get('name') or 'Nova'} startet jetzt mit Windows." if wert else "Autostart ausgeschaltet."
        if pfad == "vorlesen":
            self.set_plugin("stimme", bool(wert))
            return "Antworten werden vorgelesen." if wert else "Antworten werden nicht mehr vorgelesen."
        if pfad == "wake_an":
            self.set_plugin("wake", bool(wert))
            if wert and self.audio.oww is None:
                await self.set_status("wake", await asyncio.to_thread(self.audio.load_wakeword))
            return "Wake Word eingeschaltet." if wert else "Wake Word ausgeschaltet."
        if pfad == "tempo":
            t = min(1.5, max(0.7, round(float(wert), 2)))
            self.tts.stimmen.wahl["tempo"] = t
            await asyncio.to_thread(self.tts.stimmen.speichern)
            return f"Sprechtempo {t:.2f}×".replace(".", ",")
        if pfad == "ort":
            if not isinstance(wert, dict):
                raise ValueError("Ort fehlt")
            ort = {"city": str(wert.get("name", ""))[:80], "lat": float(wert["lat"]), "lon": float(wert["lon"])}
            if not ort["city"] or not (-90 <= ort["lat"] <= 90 and -180 <= ort["lon"] <= 180):
                raise ValueError("Ungültiger Ort")
            E.config_pfad_setzen(BASE, self.cfg, "location", ort)
            asyncio.create_task(self._wetter_jetzt())
            return f"Wetter-Ort: {ort['city']}"
        if pfad == "claude_schluessel":
            if not self.claude:
                raise ValueError("Das Paket „anthropic“ fehlt (pip install anthropic).")
            self.claude.schluessel_setzen(str(wert or ""))
            return "API-Schlüssel gespeichert (nur auf diesem PC)." if wert else "API-Schlüssel entfernt."
        if pfad == "gemini_schluessel":
            self.gemini.schluessel_setzen(str(wert or ""))
            return "Gemini-Schlüssel gespeichert (nur auf diesem PC)." if wert else "Gemini-Schlüssel entfernt."
        if pfad == "github_token":
            self.updater.token_setzen(str(wert or ""))
            self.updater.letzte = None
            return "GitHub-Zugangsschlüssel gespeichert (nur auf diesem PC)." if wert else "GitHub-Zugangsschlüssel entfernt."
        if pfad == "update.repo":
            repo = repo_normalisieren(str(wert or ""))
            E.config_pfad_setzen(BASE, self.cfg, "update.repo", repo)
            self.updater.letzte = None
            asyncio.create_task(self._update_pruefen_melden(still=True))
            return f"Updates kommen jetzt von github.com/{self.updater.repo}."
        if pfad == "update.branch":
            zweig = zweig_pruefen(str(wert or ""))
            E.config_pfad_setzen(BASE, self.cfg, "update.branch", zweig)
            self.updater.letzte = None
            return f"Updates kommen jetzt aus dem Zweig „{zweig}“."
        if pfad == "update.auto":
            E.config_pfad_setzen(BASE, self.cfg, "update.auto", bool(wert))
            return ("Nova aktualisiert sich jetzt beim Start und alle 12 Stunden selbst." if wert
                    else "Automatische Updates aus – du kannst weiter von Hand prüfen und installieren.")
        if pfad == "groq_schluessel":
            self.groq.schluessel_setzen(str(wert or ""))
            await self.broadcast(self.snapshot())
            return "Groq-Schlüssel gespeichert (nur auf diesem PC)." if wert else "Groq-Schlüssel entfernt."
        pruefer = E.FELDER.get(pfad)
        if not pruefer:
            raise ValueError("Diese Einstellung gibt es nicht.")
        wert = pruefer(wert)
        if pfad in ("llm.model", "coding.model", "design.vision_model", "llm.think_model", "llm.tool_model") and wert:
            namen = {m["name"] for m in await self.ollama_e.modelle()}
            if wert not in namen and f"{wert}:latest" not in namen:
                raise ValueError(f"„{wert}“ ist nicht installiert – bitte zuerst installieren.")
        E.config_pfad_setzen(BASE, self.cfg, pfad, wert)
        # sofort übernehmen
        if pfad in ("llm.think_model", "llm.tool_model"):
            await self.broadcast(self.snapshot())
            wofuer = "kniffligen Fragen" if pfad == "llm.think_model" else "Werkzeugaufrufen (Geräte, Suche, Dateien)"
            return f"Bei {wofuer} nutzt Nova jetzt {wert}." if wert else "Nova nutzt dafür wieder das Gesprächsmodell."
        if pfad == "llm.model":
            E.config_pfad_setzen(BASE, self.cfg, "llm.auto_upgrade", False)
            await self.set_status("llm", "ok")
            await self.broadcast(self.snapshot())
            return f"{self.cfg.get('name') or 'Nova'} antwortet jetzt mit {wert}."
        if pfad == "name":
            await self.broadcast(self.snapshot())   # Name sofort in Seitenleiste und Fenstertitel
            return f"Ich heiße jetzt {wert}."
        if pfad == "coding.model":
            E.config_pfad_setzen(BASE, self.cfg, "coding.auto_upgrade", False)
            self.coder.model = wert
            await self.set_status("code", "ok")
            return f"Code schreibt jetzt {wert}."
        if pfad == "coding.num_ctx":
            self.coder.num_ctx = wert
        elif pfad == "design.vision_model":
            self.designer.vision = wert
        elif pfad == "design.pruefen":
            self.designer.pruefen_an = wert
        elif pfad in ("design.claude", "design.claude_modus"):
            if pfad == "design.claude":            # alter Schalter: an = Rückfrage-Modus
                E.config_pfad_setzen(BASE, self.cfg, "design.claude_modus", "fragen" if wert else "aus")
            await self.broadcast(self.snapshot())   # Hinweis unter dem Eingabefeld + Menü auffrischen
            return {"aus": "Nova arbeitet nur lokal und fragt keine Cloud-KI.",
                    "fragen": "Kommt Nova nicht weiter, fragt sie dich im Chat: „Mit Claude“, „Mit Gemini“ oder „Mit Groq“.",
                    "auto": "Kommt Nova nicht weiter, hilft erst Gemini, dann Groq – schaffen beide es nicht, übernimmt Claude (mit Hinweis).",
                    "gemini": "Cloud-Anfragen gehen nur noch an Gemini. UI-Entwürfe schreibt Gemini direkt.",
                    "groq": "Cloud-Anfragen gehen nur noch an Groq. UI-Entwürfe schreibt Groq direkt.",
                    "immer": "Cloud-Anfragen gehen nur noch an Claude. UI-Entwürfe schreibt Claude direkt."}[self.claude.modus]
        elif pfad == "design.gemini":
            await self.broadcast(self.snapshot())
            return ("Gemini wird zuerst gefragt, Claude ist die Reserve." if wert else "Gemini ist aus – nur noch Claude hilft.")
        elif pfad == "design.groq_model":
            return f"Groq antwortet jetzt mit {GROQ_MODELLE.get(wert, wert).split(' (')[0]}."
        elif pfad == "design.gemini_model":
            return f"Gemini antwortet jetzt mit {GEMINI_MODELLE.get(wert, wert).split(' (')[0]}."
        elif pfad == "design.claude_model":
            return f"UI-Entwürfe mit {CLAUDE_MODELLE.get(wert, wert)}."
        elif pfad == "design.claude_aufwand":
            await self.broadcast(self.snapshot())
            return ("Claude wählt den Aufwand je nach Aufgabe." if wert == "auto"
                    else f"Claude arbeitet jetzt immer mit Aufwand „{CLAUDE_AUFWAND.get(wert, wert).split(' –')[0]}“.")
        elif pfad.startswith("stt."):
            asyncio.create_task(self._stt_neu())
            return "Spracherkennung wird neu geladen …"
        elif pfad == "wakeword.model":
            await self.set_status("wake", "lädt")
            await self.set_status("wake", await asyncio.to_thread(self.audio.load_wakeword))
            return f"Wake Word: {E.WAKEWORDS.get(wert, wert)}"
        elif pfad == "energie.bericht_auto":
            return ("Nova fertigt den Energiebericht jetzt jeden Monat selbst an." if wert
                    else "Automatischer Energiebericht aus – herunterladen kannst du ihn weiter jederzeit.")
        elif pfad == "audio.input_device":
            self.audio.mikrofon_wechseln()
            return "Mikrofon gewechselt."
        elif pfad == "audio.output_device":
            await asyncio.to_thread(E.ausgabe_setzen, wert)
            return "Lautsprecher gewechselt."
        elif pfad == "window.fullscreen":
            return "Gilt ab dem nächsten Start."
        elif pfad == "dateien.ordner":
            return f"{len(wert)} Ordner freigegeben." if wert else "Keine Ordner mehr freigegeben."
        elif pfad == "wissen.wikipedia_kontakt":
            return "Kontakt für Wikipedia gespeichert." if wert else "Kontakt entfernt."
        elif pfad == "wissen.wikipedia":
            self.tools.wiki_an = wert
            return "Wikipedia-Schnellcheck an." if wert else "Wikipedia-Schnellcheck aus."
        elif pfad == "coding.resources_dir":
            self.coder.index.root = Path(wert) if wert else None
            self.coder.index.files = []
            n = await asyncio.to_thread(self.handbuch.aktuell, True)
            return (f"Resources-Ordner gespeichert – {n} Resourcen gefunden." if n else
                    "Gespeichert, aber in dem Ordner wurden keine Resourcen gefunden.")
        return "Gespeichert."

    # ------------------------------------------------------------ Einrichtungsassistent (erster Start)
    async def assistent_zustand(self):
        z = await self.einst_zustand()
        gpu = z["gpu"]
        vram = (gpu.get("nvidia") or {}).get("vram_gb") or max([k.get("vram_gb") or 0 for k in gpu.get("karten", [])] or [0])
        return {"type": "assistent", "fertig": bool(self.cfg.get("einrichtung", {}).get("fertig")),
                "ollama": {"installiert": bool(A.ollama_pfad()), "laeuft": z["ki"]["ollama"]["ok"], "windows": A.IS_WIN},
                "vram": vram, "empfehlung": A.empfehlung(vram),
                "code_ordner": self.cfg.get("coding", {}).get("resources_dir", ""),
                "geraete_anzahl": len(self.home.devices), "fenster": _WEBVIEW is not None, "einst": z}

    async def assistent_aktion(self, ws, kind, msg):
        async def melden_ollama(st):
            await self.broadcast({"type": "assistent_ollama", **st})
        try:
            if kind == "assistent":
                await ws.send_json(await self.assistent_zustand())
                return
            if kind == "assistent_ollama_installieren":
                await A.ollama_installieren(self.ollama_e.url, melden_ollama)
                await self.set_status("llm", (await self.brain.check())[0])
            elif kind == "assistent_ollama_starten":
                if not A.ollama_starten():
                    raise ValueError("Ollama ist nicht installiert.")
                await melden_ollama({"phase": "starten", "prozent": 100, "text": "Starte Ollama …"})
                if not await A.ollama_warten(self.ollama_e.url, 45):
                    raise ValueError("Ollama startet nicht – bitte den PC neu starten.")
                await melden_ollama({"phase": "fertig", "prozent": 100, "text": "Ollama läuft."})
                await self.set_status("llm", (await self.brain.check())[0])
            elif kind == "assistent_geraete_suchen":
                async def melden(st):
                    await ws.send_json({"type": "assistent_suche", **st})
                res = await A.geraete_suchen(BASE, str(msg.get("tapo_email", "")).strip(), str(msg.get("tapo_passwort", "")), melden)
                await ws.send_json({"type": "assistent_geraete", **res})
                return
            elif kind == "assistent_geraete_speichern":
                neu, gesamt = await asyncio.to_thread(A.geraete_speichern, BASE, msg.get("geraete") or [],
                                                      str(msg.get("tapo_email", "")).strip(), str(msg.get("tapo_passwort", "")))
                self.home.load()
                asyncio.create_task(self.check_home())
                await ws.send_json({"type": "einst_ok", "text": f"{neu} neue Geräte gespeichert ({gesamt} insgesamt)."})
            elif kind == "assistent_ordner":
                start = self.cfg.get("coding", {}).get("resources_dir", "")
                pfad = await asyncio.to_thread(A.ordner_waehlen, _WEBVIEW, start)
                if not pfad:
                    return
                await self._code_ordner_setzen(pfad)
            elif kind == "assistent_ordner_text":
                await self._code_ordner_setzen(str(msg.get("pfad", "")).strip().strip('"'))
            elif kind == "assistent_fertig":
                E.config_pfad_setzen(BASE, self.cfg, "einrichtung", {"fertig": True,
                                                                     "datum": datetime.datetime.now().isoformat(timespec="seconds")})
                await self.broadcast(self.snapshot())
                return
            elif kind == "assistent_neu":
                E.config_pfad_setzen(BASE, self.cfg, "einrichtung", {"fertig": False})
                await self.broadcast(self.snapshot())
                return
        except ValueError as e:
            await ws.send_json({"type": "einst_fehler", "text": str(e)})
        except Exception as e:  # noqa: BLE001
            await ws.send_json({"type": "einst_fehler", "text": f"Fehler: {str(e)[:200]}"})
            if kind.startswith("assistent_ollama"):
                await melden_ollama({"phase": "fehler", "prozent": 0, "text": str(e)[:200]})
        try:
            await ws.send_json(await self.assistent_zustand())
        except Exception:  # noqa: BLE001
            pass

    async def _code_ordner_setzen(self, pfad):
        p = Path(pfad)
        if not pfad or not p.is_dir():
            raise ValueError("Diesen Ordner gibt es nicht.")
        E.config_pfad_setzen(BASE, self.cfg, "coding.resources_dir", str(p))
        from coder import CodeIndex
        self.coder.index = CodeIndex(str(p), self.log_threadsafe)
        n = await asyncio.to_thread(self.coder.index.ensure)
        await self.broadcast({"type": "einst_hinweis", "text": f"FiveM-Ordner gesetzt – {n} Skriptdateien gefunden."})

    async def _stt_neu(self):
        await self.set_status("stt", "lädt")
        await self.set_status("stt", await asyncio.to_thread(self.stt.load))
        await self.broadcast({"type": "einst_hinweis", "text": f"Spracherkennung: {self.stt.aktiv or 'nicht verfügbar'}"})

    async def _wetter_jetzt(self):
        try:
            d = await self.tools.wetter_daten()
            if "current" in d:
                cur = d["current"]
                self.weather = {"ort": d["ort"], "temp": round(cur["temperature_2m"]), "desc": d["beschreibung"],
                                "wind": round(cur["wind_speed_10m"]), "hum": cur["relative_humidity_2m"],
                                "press": round(cur.get("surface_pressure", 0))}
                await self.broadcast({"type": "weather", **self.weather})
        except Exception as e:  # noqa: BLE001
            logger.info(f"Wetter nicht abrufbar: {e}")

    async def einst_aktion(self, ws, kind, msg):
        try:
            if kind == "einstellungen":
                await ws.send_json(await self.einst_zustand(bool(msg.get("gpu_neu"))))
                return
            if kind == "claude_test":
                ok, text = await self.claude.testen() if self.claude else (False, "Das Paket „anthropic“ fehlt.")
                await ws.send_json({"type": "einst_ok" if ok else "einst_fehler", "pfad": "claude_test", "text": text})
                return
            if kind == "groq_test":
                ok, text = await self.groq.testen()
                await ws.send_json({"type": "einst_ok" if ok else "einst_fehler", "pfad": "groq_test", "text": text})
                return
            if kind == "update_pruefen":
                await self._update_pruefen_melden(still=False, ws=ws)
                return
            if kind == "update_installieren":
                await self._update_installieren()
                return
            if kind == "update_zurueck":
                try:
                    text = await self.updater.zuruecknehmen()
                except UpdateFehler as e:
                    await ws.send_json({"type": "einst_fehler", "pfad": "update", "text": str(e)})
                    return
                await self.broadcast({"type": "update_status", "phase": "neustart", "text": text + " Nova startet neu …"})
                self._neu_starten()
                return
            if kind == "nova_neustart":
                await self.broadcast({"type": "update_status", "phase": "neustart", "text": "Nova startet neu …"})
                self._neu_starten()
                return
            if kind == "gemini_test":
                ok, text = await self.gemini.testen()
                await ws.send_json({"type": "einst_ok" if ok else "einst_fehler", "pfad": "gemini_test", "text": text})
                return
            if kind == "einst_setzen":
                text = await self.einst_setzen(str(msg.get("pfad", "")), msg.get("wert"))
                await ws.send_json({"type": "einst_ok", "pfad": msg.get("pfad"), "text": text})
                if str(msg.get("pfad", "")) in ("dateien.ordner", "coding.resources_dir", "wissen.wikipedia_kontakt"):
                    await ws.send_json(await self.einst_zustand())   # Listen/Hinweise in der Ansicht auffrischen
            elif kind == "modell_laden":
                name = str(msg.get("name", "")).strip()

                async def melden(st):
                    await self.broadcast({"type": "modell_pull", **st})
                await self.ollama_e.laden(name, melden)
                if self.ollama_e.pulls.get(name, {}).get("fehler"):
                    return
                await self.log(f"Modell installiert: {name}")
            elif kind == "modell_loeschen":
                name = str(msg.get("name", "")).strip()
                benutzt = {E.wert_holen(self.cfg, p) for p in ("llm.model", "coding.model", "design.vision_model")}
                if name in benutzt:
                    raise ValueError(f"„{name}“ wird gerade benutzt – wähle erst ein anderes Modell.")
                await self.ollama_e.loeschen(name)
                await self.log(f"Modell gelöscht: {name}")
                await ws.send_json({"type": "einst_ok", "text": f"{name} gelöscht."})
            elif kind == "vram_frei":
                n = await self.ollama_e.entladen_alle()
                await asyncio.to_thread(self.bilder.entladen)
                await ws.send_json({"type": "einst_ok", "text": f"Grafikspeicher freigegeben ({n} KI-Modell(e) entladen)."})
            elif kind == "ton_test":
                await asyncio.to_thread(self.tts.beep)
                return
            elif kind == "mic_test":
                ende = time.time() + 6
                while time.time() < ende:
                    await ws.send_json({"type": "pegel", "wert": round(self.audio.pegel, 3)})
                    await asyncio.sleep(0.1)
                await ws.send_json({"type": "pegel", "wert": None})
                return
            elif kind == "ort_suchen":
                await ws.send_json({"type": "orte", "liste": await E.orte_suchen(msg.get("q", ""))})
                return
            elif kind == "jarvis_ordner":
                if sys.platform == "win32":
                    import os
                    os.startfile(str(BASE))
                return
        except ValueError as e:
            await ws.send_json({"type": "einst_fehler", "pfad": msg.get("pfad"), "text": str(e)})
            return
        except Exception as e:  # noqa: BLE001
            await ws.send_json({"type": "einst_fehler", "pfad": msg.get("pfad"), "text": f"Fehler: {str(e)[:200]}"})
            return
        try:
            await ws.send_json(await self.einst_zustand())
        except Exception:  # noqa: BLE001
            pass

    async def szenen_loop(self):
        """Zeitpläne fürs Smart Home – prüft jede halbe Minute, ob einer dran ist."""
        await asyncio.sleep(10)
        while True:
            try:
                if self.lib.plugin_on("haus") and self.home.enabled:
                    for z in self.szenen.faellig():
                        text = await self.szenen.ausfuehren(z)
                        await self.log(text)
                        await self.broadcast(self.szenen.payload())
                        await self.broadcast({"type": "home", "aus": False, "geraete": await home_liste(self.home)})
            except Exception as e:  # noqa: BLE001
                await self.log(f"Zeitplan: {e}")
            await asyncio.sleep(30)

    async def klima_loop(self):
        """Daikin-Geräte abfragen – so selten, dass das Tageslimit (200) sicher reicht."""
        await asyncio.sleep(5)
        while True:
            try:
                d = self.daikin
                if d.verbunden and self.lib.plugin_on("haus"):
                    iv = d.intervall()
                    if iv and (not d.stand or time.time() - d.stand >= iv):
                        await d.abfragen(erzwingen=True)
                        await self.broadcast(d.zustand())
            except DaikinFehler as e:
                await self.log(f"Daikin: {e}")
                await self.broadcast(self.daikin.zustand())
            except Exception as e:  # noqa: BLE001
                logger.info(f"Daikin-Abfrage: {e}")
            await asyncio.sleep(30)

    async def live_loop(self):
        """Alle 5 s die Leistung der Messgeräte holen – nur solange jemand die Smart-Home-Ansicht sichtbar offen hat
        (das Fenster meldet sich ab, wenn es minimiert oder verdeckt ist), höchstens 15 Minuten am Stück."""
        while True:
            t0 = time.monotonic()
            try:
                if self.live_clients and self.home.enabled and self.lib.plugin_on("haus"):
                    if self.live_idx:   # wird von der vollen Abfrage der Ansicht gefüllt
                        werte = await home_live(self.home, self.live_idx)
                        if werte:
                            msg = {"type": "live", "geraete": werte}
                            for ws in list(self.live_clients):
                                try:
                                    await ws.send_json(msg)
                                except Exception:  # noqa: BLE001
                                    self.live_clients.discard(ws)
            except Exception as e:  # noqa: BLE001
                logger.info(f"Live-Abfrage: {e}")
            if self.live_clients and time.monotonic() - getattr(self, "live_seit", time.monotonic()) > 900:
                self.live_clients.clear()     # Sicherheitsnetz: nach 15 Min. ohne neue Anmeldung aufhören
                await self.broadcast({"type": "live_pause"})
            await asyncio.sleep(max(1.0, 5.0 - (time.monotonic() - t0)))

    async def energie_loop(self):
        """Schreibt jede Minute Zählerstände/Leistung für die Historie mit."""
        await asyncio.sleep(20)
        while True:
            try:
                if self.home.enabled and self.lib.plugin_on("haus"):
                    eintraege = await home_liste(self.home)
                    await asyncio.to_thread(self.energie.erfasse, eintraege + self._solarbank_eintrag(eintraege))
                    await self.hinweise_melden(self.waechter.geraete(eintraege))
            except Exception as e:  # noqa: BLE001
                logger.info(f"Energie-Historie: {e}")
            await asyncio.sleep(60)

    def _pdf_browser(self):
        from designer import _browser
        return _browser((self.cfg.get("design") or {}).get("browser", ""))

    def _bericht_fuer_chat(self, monat):
        """Werkzeug „energiebericht“: PDF in Downloads ablegen → (Pfad, Kurztext)."""
        pfad = self.bericht.herunterladen(monat, _downloads(), _frei)
        self._thread(self.broadcast({"type": "gespeichert", "ok": True, "pfad": str(pfad), "name": pfad.name}))
        self._thread(self.broadcast(self.bericht.zustand()))
        return pfad, self.bericht.kurztext(monat)

    async def bericht_loop(self):
        """Am Monatsanfang den Energiebericht für den abgelaufenen Monat anfertigen (war der PC aus: beim nächsten Start)."""
        await asyncio.sleep(300)
        while True:
            warten = 1800
            try:
                if self.home.enabled and self.lib.plugin_on("haus"):
                    for monat in await asyncio.to_thread(self.bericht.faellig):
                        await asyncio.to_thread(self.bericht.erstellen, monat)
                        kurz = await asyncio.to_thread(self.bericht.kurztext, monat)
                        h = self.waechter.bericht(monat, f"Dein Energiebericht für {monatsname(monat)} ist fertig: {kurz}. "
                                                         "Du findest ihn unter Smart Home › Historie.")
                        await self.broadcast(await asyncio.to_thread(self.bericht.zustand))
                        await self.hinweise_melden([h] if h else [])
            except Exception as e:  # noqa: BLE001
                logger.info(f"Energiebericht: {e}")
                warten = 6 * 3600         # z. B. kein Edge/Chrome da – nicht alle halbe Stunde neu versuchen
            await asyncio.sleep(warten)

    async def weather_loop(self):
        while True:
            try:
                d = await self.tools.wetter_daten()
                if "current" in d:
                    c = d["current"]
                    self.weather = {
                        "ort": d["ort"], "temp": round(c["temperature_2m"]), "desc": d["beschreibung"],
                        "wind": round(c["wind_speed_10m"]), "hum": c["relative_humidity_2m"],
                        "press": round(c.get("surface_pressure", 0)),
                    }
                    await self.broadcast({"type": "weather", **self.weather})
            except Exception as e:  # noqa: BLE001
                logger.info(f"Wetter nicht abrufbar: {e}")
            await asyncio.sleep(900)

    async def _ollama_kontext_pruefen(self):
        """Ollama braucht mind. A.KONTEXT_MIN Token Kontext, sonst kürzt es Novas Anweisungen still.
        Setzt die Variable bei Bedarf und startet ein lokales Ollama, das mit zu wenig läuft, einmal neu."""
        try:
            if await asyncio.to_thread(A.ollama_kontext_sichern):
                await self.log(f"Ollama-Kontext auf {A.KONTEXT_MIN} Token gestellt (Umgebungsvariable {A.KONTEXT_VAR}).")
            lokal = any(h in self.ollama_e.url for h in ("localhost", "127.0.0.1", "[::1]"))
            if not lokal or not await self.ollama_e.version():
                return
            laufend = await asyncio.to_thread(A.ollama_kontext_laufend)
            if laufend is None or laufend >= A.KONTEXT_MIN:
                return
            await self.log(f"Ollama läuft mit zu kleinem Kontext ({laufend or 'Standard'}) – starte es neu …")
            if await A.ollama_neu_starten(self.ollama_e.url):
                jetzt = await asyncio.to_thread(A.ollama_kontext_laufend)
                if jetzt is not None and jetzt < A.KONTEXT_MIN:
                    await self.log(f"Ollama läuft weiter mit {jetzt} Token – in der Ollama-App unter Einstellungen "
                                   f"die Kontextlänge auf mindestens 16k stellen.")
                else:
                    await self.log(f"Ollama neu gestartet, Kontext jetzt {A.KONTEXT_MIN} Token.")
            else:
                await self.log("Ollama ließ sich nicht neu starten – bitte Ollama einmal selbst beenden und neu öffnen.")
        except Exception as e:  # noqa: BLE001
            await self.log(f"Ollama-Kontext nicht geprüft: {e}")

    async def startup(self):
        await self.log("Systemstart")
        asyncio.create_task(self.stats_loop())
        asyncio.create_task(self.weather_loop())
        asyncio.create_task(self.energie_loop())
        asyncio.create_task(self.bericht_loop())
        asyncio.create_task(self.live_loop())
        asyncio.create_task(self.klima_loop())
        asyncio.create_task(self.szenen_loop())
        asyncio.create_task(self.anker_loop())
        asyncio.create_task(self.waechter_loop())
        asyncio.create_task(self.update_loop())
        asyncio.create_task(self._handbuch_start())
        asyncio.create_task(asyncio.to_thread(self.tts.stimmen.edge_liste_aktualisieren))

        asyncio.create_task(self.check_coder())
        asyncio.create_task(self.check_home())

        await self._ollama_kontext_pruefen()
        llm_state, llm_msg = await self.brain.check()
        await self.set_status("llm", llm_state)
        await self.log(llm_msg)

        aus = self.cfg.get("audio", {}).get("output_device")
        if aus is not None:
            try:
                E.ausgabe_setzen(aus)
            except Exception as e:  # noqa: BLE001
                await self.log(f"Lautsprecher {aus} nicht verfügbar ({e}) – nutze den Windows-Standard.")
        tts_state = await asyncio.to_thread(self.tts.load)
        await self.set_status("tts", tts_state)

        await self.log("Lade Spracherkennung …")
        stt_state = await asyncio.to_thread(self.stt.load)
        await self.set_status("stt", stt_state)

        wake_state = await asyncio.to_thread(self.audio.load_wakeword)
        await self.set_status("wake", wake_state)
        self.audio.start()
        await asyncio.sleep(0.5)
        await self.set_status("mic", "ok" if self.audio.ok else "fehler")
        await self.log("Alle Systeme bereit")

        if self.cfg.get("begruessung", True):
            h = datetime.datetime.now().hour
            gruss = "Guten Morgen" if h < 11 else "Guten Tag" if h < 18 else "Guten Abend"
            await self.announce(f"{gruss}, {self.cfg.get('anrede', 'Sir')}. Alle Systeme sind online.")

    async def check_coder(self):
        if not self.coder.enabled:
            await self.set_status("code", "aus")
            return
        import httpx
        try:
            async with httpx.AsyncClient(timeout=5) as c:
                tags = (await c.get(self.coder.ollama.rstrip("/") + "/api/tags")).json().get("models", [])
            names = {m.get("name") for m in tags} | {m.get("model") for m in tags}
            # Größeres Coding-Modell automatisch nutzen, sobald es installiert ist
            if self.cfg.get("coding", {}).get("auto_upgrade", True) and self.coder.model == "qwen2.5-coder:7b" \
                    and "qwen2.5-coder:14b" in names:
                self.coder.model = "qwen2.5-coder:14b"
                await self.log("Coding: nutze qwen2.5-coder:14b (installiert)")
            if self.coder.model not in names and f"{self.coder.model}:latest" not in names:
                await self.set_status("code", "fehler")
                await self.log(f"Coding-Modell fehlt: ollama pull {self.coder.model}")
                return
        except Exception:  # noqa: BLE001
            await self.set_status("code", "fehler")
            return
        if self.designer.pruefen_an:
            v = self.designer.vision
            if v not in names and f"{v}:latest" not in names:
                await self.log(f"Bild-Check fürs UI-Design: Bildmodell fehlt – ollama pull {v}")
        asyncio.create_task(asyncio.to_thread(self.coder.natives.aktualisieren))
        n = await asyncio.to_thread(self.coder.index.ensure)
        await self.set_status("code", "ok")
        if not self.coder.index.root:
            await self.log("Coding: kein Resources-Ordner eingestellt – Entwürfe ohne eigene Vorlagen")
        elif not n:
            await self.log(f"Coding: Resources-Ordner nicht gefunden oder leer: {self.coder.index.root}")

    async def check_home(self):
        if not self.home.enabled:
            await self.set_status("haus", "aus")
            return
        await self.log(f"Smart Home: {len(self.home.devices)} Geräte")
        status = await self.home.status()
        probleme = [x for x in status.split("; ") if "nicht erreichbar" in x or "Fehler" in x or "Passwort" in x]
        await self.set_status("haus", "fehler" if probleme else "ok")
        for p in probleme:
            await self.log("Smart Home: " + p)

    def open_folder(self, path):
        import os
        p = Path(path).resolve()
        allowed = [Path(self.coder.out).resolve(), Path(self.bilder.ausgabe).resolve()] + ([Path(self.coder.index.root).resolve()]
                                                      if self.coder.index.root else [])
        Path(self.coder.out).mkdir(parents=True, exist_ok=True)
        if p.exists() and any(p == a or p.is_relative_to(a) for a in allowed) and sys.platform == "win32":
            os.startfile(str(p))

    # ------------------------------------------------------------ Bibliothek & Plugins
    def autosave(self):
        try:
            if not self.chat_id:
                self.chat_id = self.lib.new_id()
            self.lib.save_chat(self.chat_id, list(self.chat), self.codes)
        except Exception as e:  # noqa: BLE001
            logger.info(f"Chat nicht gespeichert: {e}")

    def new_chat(self):
        self.autosave()
        self.chat_id = None
        self.chat.clear()
        self.codes = []
        self.last_code = None
        self.brain.reset()

    async def open_chat(self, cid):
        daten = self.lib.load_chat(cid)
        if not daten:
            return
        self.autosave()
        import uuid
        self.chat = deque(daten.get("nachrichten", []), maxlen=300)
        for m in self.chat:
            m.setdefault("id", uuid.uuid4().hex[:10])
        self.codes = daten.get("codes", [])
        self.last_code = None
        self.chat_id = cid
        if daten.get("ungelesen"):
            self.lib.chat_aktion(cid, "ungelesen", False)
        n = int(self.cfg["llm"].get("max_history", 16))
        self.brain.history = [{"role": "user" if m["role"] == "user" else "assistant", "content": m["text"]}
                              for m in self.chat][-n:]
        while self.brain.history and self.brain.history[0]["role"] != "user":
            self.brain.history.pop(0)
        self.brain.anhaenge = [a for m in self.chat for a in (m.get("anhaenge") or [])][-12:]
        await self.broadcast(self.snapshot())

    def set_plugin(self, pid, aktiv):
        self.lib.set_plugin(pid, aktiv)
        self.tools.disabled = set(self.lib.state["aus"])
        if pid == "wake":
            self.audio.wake_on = aktiv
        if pid == "stimme":
            if not aktiv:
                self.tts.stop()
            self._thread(self.broadcast({"type": "voice", "on": aktiv}))
        self.log_threadsafe(f"Plugin {pid} {'eingeschaltet' if aktiv else 'ausgeschaltet'}")

    def set_skill(self, name, aktiv):
        self.lib.set_skill(name, aktiv)
        self.coder.knowledge.disabled = set(self.lib.state["muster_aus"])

    def open_muster(self):
        import os
        d = BASE / "wissen" / "muster"
        d.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(d))

    def snapshot(self):
        return {"type": "snapshot", "state": self.state, "status": self.status, "stats": self.stats,
                "weather": self.weather, "chat": list(self.chat), "logs": list(self.logs),
                "codes": self.codes, "chat_id": self.chat_id, "kapitel": self.kapitel_liste(), "voice_on": self.lib.plugin_on("stimme"),
                "name": self.cfg.get("name") or "Nova",
                "anrede": self.cfg.get("anrede", "Sir"),
                "tokens": self.tokens_msg(),
                "model": self.cfg.get("llm", {}).get("model", ""),
                # fehlt der Eintrag ganz, ist es eine ältere, längst eingerichtete Installation → kein Assistent
                "einrichtung_fertig": bool(self.cfg.get("einrichtung", {"fertig": True}).get("fertig")),
                "akzent": self.cfg.get("ui", {}).get("akzent") or "",   # leer = Indigo aus style.css (hell/dunkel)
                "seitenbreite": self.lib.state.get("ui", {}).get("seitenbreite"),
                "vorschaubreite": self.lib.state.get("ui", {}).get("vorschaubreite"),
                "titel": self.chat_titel(),
                "cloud_ui": bool(self.claude and self.claude.an),
                "claude_modus": self.claude.modus if self.claude else "aus", "claude_modi": CLAUDE_MODI,
                "gemini_an": self.gemini.an, "gemini_schluessel": self.gemini.zugang() != "keiner",
                "groq_schluessel": self.groq.zugang() != "keiner",
                "claude_aufwand": self.claude.aufwand if self.claude else "auto", "claude_aufwaende": CLAUDE_AUFWAND,

                "claude_bereit": bool(self.claude),
                "akt": self.akt.als_dict() if self.akt else None}

    def chat_titel(self):
        if not self.chat_id:
            return None
        d = self.lib.load_chat(self.chat_id)
        return d.get("titel") if d else None


jarvis: Jarvis | None = None
BASIS_URL = f"http://127.0.0.1:{int(CFG.get('port', 8765))}"
_WEBVIEW = None  # pywebview-Modul, sobald das Hauptfenster läuft
_SERVER = None   # uvicorn-Server (für den Neustart nach einem Update)


def fenster_oeffnen(url, titel):
    """Öffnet ein weiteres pywebview-Fenster. False → der Browser soll es öffnen."""
    if _WEBVIEW is None:
        return False
    try:
        _WEBVIEW.create_window(f"{titel} – {CFG.get('name') or 'Nova'}", url, width=900, height=820, min_size=(480, 400), text_select=True)
        return True
    except Exception as e:  # noqa: BLE001
        logger.info(f"Neues Fenster: {e}")
        return False


@asynccontextmanager
async def lifespan(_app):
    global jarvis
    jarvis = Jarvis(CFG, asyncio.get_running_loop())
    asyncio.create_task(jarvis.startup())
    yield
    jarvis.audio.stop()
    if getattr(jarvis, "gpu", None):
        jarvis.gpu.stop()


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE / "web"), name="static")


VORSCHAU_TEXT = {".lua", ".js", ".html", ".htm", ".css", ".json", ".sql", ".cfg", ".md", ".txt", ".xml", ".yml", ".yaml"}
VORSCHAU_BILD = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".ico"}


def _entwurf_ordner(name):
    if not jarvis or not re.match(r"^[\w.-]{1,80}$", name or "") or name in (".", ".."):
        return None
    d = (Path(jarvis.coder.out) / name).resolve()
    return d if d.is_dir() and d.parent == Path(jarvis.coder.out).resolve() else None


def _entwurf_datei(name, pfad):
    d = _entwurf_ordner(name)
    if not d:
        return None
    f = (d / pfad).resolve()
    return f if f.is_file() and f.is_relative_to(d) else None


@app.get("/api/entwurf/{name}")
async def entwurf_liste(name: str):
    d = _entwurf_ordner(name)
    if not d:
        return JSONResponse({"fehler": "nicht gefunden"}, status_code=404)
    dateien = []
    for f in sorted(d.rglob("*")):
        ext = f.suffix.lower()
        if any(t.startswith(".") for t in f.relative_to(d).parts):
            continue
        if f.is_file() and (ext in VORSCHAU_TEXT or ext in VORSCHAU_BILD) and len(dateien) < 60:
            dateien.append({"pfad": f.relative_to(d).as_posix(), "groesse": f.stat().st_size,
                            "art": "bild" if ext in VORSCHAU_BILD else "text"})
    dateien.sort(key=lambda x: (x["pfad"] == "KI_ENTWURF.txt", x["pfad"] != "fxmanifest.lua", "/" in x["pfad"], x["pfad"]))
    return {"name": d.name, "folder": str(d), "dateien": dateien}


def _titelbild(d: Path):
    """Vorschaubild für die Artefakt-Karte: der letzte Screenshot (check.png), auf den Inhalt zugeschnitten –
    kleine Widgets stehen sonst winzig in einer großen leeren Fläche. Wird neu erzeugt, wenn check.png neuer ist."""
    quelle, ziel = d / ".ui_versionen" / "check.png", d / ".ui_versionen" / "titelbild.png"
    if not quelle.is_file():
        return None
    if ziel.is_file() and ziel.stat().st_mtime >= quelle.stat().st_mtime:
        return ziel
    try:
        from PIL import Image, ImageChops
        im = Image.open(quelle).convert("RGB")
        hg = Image.new("RGB", im.size, im.getpixel((2, 2)))
        diff = ImageChops.difference(im, hg).convert("L").point(lambda v: 255 if v > 18 else 0)
        box = diff.getbbox()
        if box:
            rand = 28
            box = (max(0, box[0] - rand), max(0, box[1] - rand), min(im.width, box[2] + rand), min(im.height, box[3] + rand))
            # Seitenverhältnis wie die Karte (16:10): Ausschnitt um den Inhalt passend erweitern
            w, h = box[2] - box[0], box[3] - box[1]
            if w / h < 1.6:
                neu_w = min(im.width, int(h * 1.6)); cx = (box[0] + box[2]) // 2
                x0 = max(0, min(im.width - neu_w, cx - neu_w // 2)); box = (x0, box[1], x0 + neu_w, box[3])
            else:
                neu_h = min(im.height, int(w / 1.6)); cy = (box[1] + box[3]) // 2
                y0 = max(0, min(im.height - neu_h, cy - neu_h // 2)); box = (box[0], y0, box[2], y0 + neu_h)
            im = im.crop(box)
        im.thumbnail((720, 450))
        im.save(ziel, "PNG")
        return ziel
    except Exception as e:  # noqa: BLE001 – ohne Pillow das Original
        logger.info(f"Titelbild {d.name}: {e}")
        return quelle


@app.get("/api/entwurf/{name}/titelbild")
async def entwurf_titelbild(name: str):
    d = _entwurf_ordner(name)
    p = await asyncio.to_thread(_titelbild, d) if d else None
    if not p:
        return JSONResponse({"fehler": "kein Bild"}, status_code=404)
    return FileResponse(p, media_type="image/png", headers={"Cache-Control": "no-cache"})


@app.post("/api/entwurf/{name}/geoeffnet")
async def entwurf_geoeffnet(name: str):
    """Merkt, wann ein Artefakt zuletzt geöffnet wurde („Geöffnet: vor 2 Std.“ auf der Karte)."""
    d = _entwurf_ordner(name)
    if not d:
        return JSONResponse({"fehler": "nicht gefunden"}, status_code=404)
    (d / ".ui_versionen").mkdir(exist_ok=True)
    (d / ".ui_versionen" / "geoeffnet").write_text(datetime.datetime.now().isoformat(timespec="seconds"), encoding="utf-8")
    return {"ok": True}


# ---------------------------------------------------------------- Versionen eines Artefakts
@app.get("/api/changelog")
async def changelog():
    """„Was ist neu“: CHANGELOG.md aus dem Nova-Ordner + installierte Version."""
    datei = BASE / "CHANGELOG.md"
    text = await asyncio.to_thread(datei.read_text, encoding="utf-8") if datei.is_file() else ""
    version = ""
    try:
        version = (BASE / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        pass
    return {"version": version, "text": text}


@app.get("/api/entwurf/{name}/versionen")
async def entwurf_versionen(name: str):
    d = _entwurf_ordner(name)
    if not d:
        return JSONResponse({"fehler": "nicht gefunden"}, status_code=404)
    return {"name": d.name, "versionen": await asyncio.to_thread(D.versionen, d),
            "geaendert": datetime.datetime.fromtimestamp(max(
                ((d / f).stat().st_mtime for f in D.UI_DATEIEN if (d / f).exists()), default=0)).isoformat(timespec="seconds")}


@app.get("/api/version/{name}/{vid}/{pfad:path}")
async def entwurf_version_datei(name: str, vid: str, pfad: str):
    """Eine ältere Version nur ansehen: Dateien aus .ui_versionen/<vid>/, alles andere (Bilder) aus dem Entwurf."""
    d = _entwurf_ordner(name)
    if not d or not D.VERSION_RE.match(vid):
        return JSONResponse({"fehler": "nicht gefunden"}, status_code=404)
    v = (d / ".ui_versionen" / vid / pfad).resolve()
    if v.is_file() and v.is_relative_to(d / ".ui_versionen" / vid):
        return FileResponse(v, headers={"Cache-Control": "no-store"})
    f = _entwurf_datei(name, pfad)
    if not f or f.relative_to(d).parts[0].startswith("."):
        return JSONResponse({"fehler": "nicht gefunden"}, status_code=404)
    return FileResponse(f, headers={"Cache-Control": "no-store"})


_TABELLE_RE = re.compile(r"<table\b[\s\S]*?</table\s*>", re.I)


@app.post("/api/entwurf/{name}/tabellen")
async def entwurf_tabellen(name: str, request: Request):
    """Bearbeitete Tabellen aus der Artefakt-Ansicht dauerhaft speichern: die n-te <table> in index.html wird durch
    die bearbeitete ersetzt. Vorher (höchstens alle 10 Minuten) eine Version sichern."""
    if request.headers.get("origin") not in (None, "null", BASIS_URL, BASIS_URL.replace("127.0.0.1", "localhost")):
        return JSONResponse({"fehler": "nicht erlaubt"}, status_code=403)
    d = _entwurf_ordner(name)
    idx = d / "html" / "index.html" if d else None
    if not idx or not idx.is_file():
        return JSONResponse({"fehler": "nicht gefunden"}, status_code=404)
    if int(request.headers.get("content-length") or 0) > 4 * 1024 * 1024:
        return JSONResponse({"fehler": "zu groß"}, status_code=413)
    try:
        tabellen = [str(t) for t in (await request.json()).get("tabellen") or []]
    except ValueError:
        return JSONResponse({"fehler": "ungültig"}, status_code=400)
    html = idx.read_text(encoding="utf-8", errors="ignore")
    alte = list(_TABELLE_RE.finditer(html))
    if not alte or len(alte) != len(tabellen) or any(m.group(0).lower().count("<table") > 1 for m in alte) \
            or any(not re.match(r"^<table\b[\s\S]*</table>$", t.strip(), re.I) or re.search(r"<script\b", t, re.I)
                   for t in tabellen):
        return JSONResponse({"fehler": "Diese Tabelle baut das Artefakt selbst per Skript – Änderungen lassen "
                                       "sich hier nicht speichern. Sag Nova im Chat, was sich ändern soll."}, status_code=409)
    neu = html
    for m, t in reversed(list(zip(alte, tabellen))):
        neu = neu[:m.start()] + t.strip() + neu[m.end():]
    if neu == html:
        return {"ok": True, "gleich": True}
    vs = await asyncio.to_thread(D.versionen, d)
    if not vs or (datetime.datetime.now() - datetime.datetime.fromisoformat(vs[0]["zeit"])).total_seconds() > 600:
        await asyncio.to_thread(D.sichern, d, (), "Tabelle von Hand bearbeitet")
    idx.write_text(neu, encoding="utf-8")
    return {"ok": True}


async def _artefakt_teil(ws, msg):
    """Gezielte Änderung an der angeklickten Stelle eines Artefakts."""
    name, wunsch = str(msg.get("name", ""))[:80], str(msg.get("text", "")).strip()[:2000]
    auswahl = msg.get("auswahl") if isinstance(msg.get("auswahl"), dict) else {}
    auswahl = {k: str(auswahl.get(k, ""))[:6000] for k in ("html", "text", "pfad")}
    d = _entwurf_ordner(name)
    antwort = {"type": "artefakt_teil_ok", "name": name, "ok": False}
    if not d or not wunsch:
        await ws.send_json({**antwort, "fehler": "Artefakt nicht gefunden"})
        return
    try:
        res = await jarvis.designer.teil_aendern(d, wunsch, auswahl)
    except Exception as e:  # noqa: BLE001
        await jarvis.log(f"Gezielte Änderung an {name}: {e}")
        res = None
    if not res:
        await ws.send_json({**antwort, "weiter": True})     # keine eindeutige Stelle → normale Änderung im Chat
        return
    await jarvis.log(f"Artefakt {d.name}: nur die ausgewählte Stelle geändert")
    await ws.send_json({**antwort, "ok": True, **res})
    await jarvis.broadcast(await asyncio.to_thread(jarvis.lib.payload, jarvis.coder))


# ---------------------------------------------------------------- Design-Ansicht: Anpassungen an einzelnen Elementen
# Gespeichert in html/nova_design.css (wird nach style.css eingebunden) + .ui_versionen/design.json (für die Ansicht).
# Novas eigene Dateien bleiben unangetastet; „Alle verwerfen“ leert nur diese Datei.
_DESIGN_SEL = re.compile(r"^[\w\s#.:>()\-+~\[\]=\"'*,\\]{1,400}$")
_DESIGN_PROP = re.compile(r"^-?[a-z][a-z-]{0,40}$")
_DESIGN_WERT = re.compile(r"^[^;{}<>\\]{0,200}$")


def _design_pfade(d: Path):
    return d / "html" / "nova_design.css", d / ".ui_versionen" / "design.json"


@app.get("/api/entwurf/{name}/design")
async def design_lesen(name: str):
    d = _entwurf_ordner(name)
    if not d:
        return JSONResponse({"fehler": "nicht gefunden"}, status_code=404)
    _, js = _design_pfade(d)
    try:
        daten = json.loads(js.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        daten = {}
    return {"regeln": daten.get("regeln") or {}, "gesperrt": daten.get("gesperrt") or []}


@app.post("/api/entwurf/{name}/design")
async def design_speichern(name: str, request: Request):
    d = _entwurf_ordner(name)
    if not d or not (d / "html" / "index.html").is_file():
        return JSONResponse({"fehler": "Entwurf ohne html/index.html"}, status_code=404)
    try:
        daten = await request.json()
    except ValueError:
        return JSONResponse({"fehler": "kein JSON"}, status_code=400)
    regeln, zeilen = {}, []
    for sel, props in (daten.get("regeln") or {}).items():
        if not isinstance(props, dict) or not _DESIGN_SEL.match(sel or "") or "{" in sel or "}" in sel:
            continue
        ok = {p: str(v) for p, v in props.items() if _DESIGN_PROP.match(p or "") and _DESIGN_WERT.match(str(v)) and str(v).strip()}
        if ok:
            regeln[sel] = ok
            zeilen.append(sel + " {\n" + "".join(f"  {p}: {v} !important;\n" for p, v in ok.items()) + "}")
    gesperrt = [s for s in (daten.get("gesperrt") or []) if isinstance(s, str) and _DESIGN_SEL.match(s)][:200]
    css, js = _design_pfade(d)
    css.write_text("/* In Novas Design-Ansicht angepasst – wird nach style.css geladen. Leeren = alles zurück. */\n"
                   + "\n".join(zeilen) + "\n", encoding="utf-8")
    js.parent.mkdir(parents=True, exist_ok=True)
    js.write_text(json.dumps({"regeln": regeln, "gesperrt": gesperrt}, ensure_ascii=False, indent=1), encoding="utf-8")
    idx = d / "html" / "index.html"
    html = idx.read_text(encoding="utf-8", errors="ignore")
    if "nova_design.css" not in html:
        tag = '<link rel="stylesheet" href="nova_design.css">'
        m = list(re.finditer(r"</head\s*>", html, re.I))
        html = html[:m[0].start()] + tag + "\n" + html[m[0].start():] if m else tag + "\n" + html
        idx.write_text(html, encoding="utf-8")
    return {"ok": True, "anzahl": len(regeln)}


_AKTION_VGL = re.compile(r"""(?:\.|\[['"])(action|type|event|cmd|aktion|message)['"]?\]?\s*===?\s*['"]([\w:.-]{2,40})['"]""")
_AKTION_SWITCH = re.compile(r"switch\s*\(\s*[\w.$]*?\b(action|type|event|cmd|aktion)\s*\)")
_AKTION_CASE = re.compile(r"""case\s+['"]([\w:.-]{2,40})['"]\s*:""")


def nui_aktionen(html_datei: Path, html: str):
    """Liest aus den Scripts einer NUI, auf welche Nachrichten sie hört (z.B. action: 'open')."""
    texte = [html]
    for src in re.findall(r"""<script[^>]+src=["']([^"'#?]+)""", html, re.I):
        if re.match(r"^(https?:|//|nui:)", src):
            continue
        f = (html_datei.parent / src).resolve()
        try:
            if f.is_file() and f.stat().st_size < 600_000:
                texte.append(f.read_text(encoding="utf-8", errors="ignore"))
        except OSError:
            pass
    zaehler, namen = {}, []
    bereiche = []
    for t in texte:
        # nur den Nachrichten-Empfänger auswerten (addEventListener('message', …) bzw. onmessage)
        for m in re.finditer(r"""addEventListener\(\s*['"]message['"]|onmessage\s*=""", t):
            bereiche.append(t[m.start(): m.start() + 8000])
    for t in bereiche or [t for t in texte if "message" in t]:
        for k, n in _AKTION_VGL.findall(t):
            zaehler[k] = zaehler.get(k, 0) + 1
            namen.append(n)
        for m in _AKTION_SWITCH.finditer(t):
            zaehler[m.group(1)] = zaehler.get(m.group(1), 0) + 3
            namen += _AKTION_CASE.findall(t[m.end(): m.end() + 6000])
    schluessel = max(zaehler, key=zaehler.get) if zaehler else "action"
    eindeutig = [n for i, n in enumerate(namen) if n not in namen[:i] and not re.search(r"close|hide|keydown|click|input", n, re.I)]
    rang = lambda n: (0 if re.match(r"(open|show)", n, re.I) else 1 if re.search(r"open|show|toggle|display|menu|ui", n, re.I) else 2)
    return schluessel, sorted(eindeutig, key=rang)[:20]


@app.get("/api/roh/{name}/{pfad:path}")
async def entwurf_roh(name: str, pfad: str, vorschau: int = 0):
    f = _entwurf_datei(name, pfad)
    if not f:
        return JSONResponse({"fehler": "nicht gefunden"}, status_code=404)
    if vorschau and f.suffix.lower() in (".html", ".htm"):
        # Echte FiveM-Menüs warten auf eine Nachricht aus dem Spiel – der Vorschau-Helfer simuliert sie
        try:
            html = f.read_text(encoding="utf-8", errors="ignore")
            schluessel, aktionen = nui_aktionen(f, html)
            helfer = (BASE / "web" / "nui_vorschau.js").read_text(encoding="utf-8")
            einschub = (f"<script>window.__JARVIS_NUI_AKTIONEN={json.dumps(aktionen)};"
                        f"window.__JARVIS_NUI_SCHLUESSEL={json.dumps(schluessel)};</script>\n<script>{helfer}</script>\n")
            m = list(re.finditer(r"</body\s*>", html, re.I))
            html = html[:m[-1].start()] + einschub + html[m[-1].start():] if m else html + einschub
            return HTMLResponse(html, headers={"Cache-Control": "no-store"})
        except Exception as e:  # noqa: BLE001
            logger.info(f"Vorschau-Helfer nicht eingebaut: {e}")
    if f.suffix.lower() in (".html", ".htm") and Designer.art_von(_entwurf_ordner(name)) == "web":
        # Artefakt-Helfer: bearbeitete Tabellen speichern, Summen richtig rechnen
        try:
            html = f.read_text(encoding="utf-8", errors="ignore")
            einschub = '<script src="/static/nova_artefakt.js" data-nova-helfer></script>\n'
            m = list(re.finditer(r"</body\s*>", html, re.I))
            html = html[:m[-1].start()] + einschub + html[m[-1].start():] if m else html + einschub
            return HTMLResponse(html, headers={"Cache-Control": "no-store"})
        except OSError:
            pass
    return FileResponse(f, headers={"Cache-Control": "no-store"})


def _downloads():
    d = Path(os.environ.get("USERPROFILE") or Path.home()) / "Downloads"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _frei(ordner: Path, name: str):
    ziel = ordner / name
    stamm, ext = ziel.stem, ziel.suffix
    i = 1
    while ziel.exists():
        ziel = ordner / f"{stamm} ({i}){ext}"
        i += 1
    return ziel


def datei_speichern(msg):
    """Speichert eine Datei aus der Vorschau im Download-Ordner. Gibt den Pfad zurück."""
    import shutil
    ziel_ordner = _downloads()
    if msg.get("zip") and msg.get("ordner"):
        d = Path(str(msg["ordner"])).resolve()
        if str(d) not in jarvis._code_ordner or not d.is_dir():
            return None
        ziel = _frei(ziel_ordner, d.name + ".zip")
        shutil.make_archive(str(ziel.with_suffix("")), "zip", root_dir=d.parent, base_dir=d.name)
        return ziel
    if msg.get("export") == "energiebericht":
        return jarvis.bericht.herunterladen(str(msg.get("monat") or ""), ziel_ordner, _frei, neu=msg.get("neu") is True)
    if msg.get("export") in ("pdf", "docx", "md"):
        # Dokument als echte Datei – nicht der Arbeitsordner als ZIP
        import export_dok
        from designer import _browser
        d = _entwurf_ordner(msg.get("entwurf", ""))
        idx = (d / "html" / "index.html") if d else None
        if not idx or not idx.is_file():
            return None
        roh = idx.read_text(encoding="utf-8", errors="replace")
        titel = export_dok.titel(roh) or d.name.replace("_", " ")
        name = re.sub(r'[\\/:*?"<>|]+', "_", titel).strip(" .")[:80] or d.name
        art = msg["export"]
        ziel = _frei(ziel_ordner, f"{name}.{art}")
        if art == "pdf":
            export_dok.als_pdf(idx.resolve(), ziel, _browser((jarvis.cfg.get("design") or {}).get("browser", "")))
        elif art == "docx":
            export_dok.als_docx(roh, ziel)
        else:
            ziel.write_text(export_dok.als_markdown(roh), encoding="utf-8")
        return ziel
    if msg.get("export") in ("xlsx", "csv", "json", "pptx", "folien_pdf", "png"):
        # Tabelle/Daten → Excel, CSV, JSON · Folien → PowerPoint, PDF (eine Folie pro Seite) · Design → PNG
        import export_artefakt
        import export_dok
        from designer import _browser
        d = _entwurf_ordner(msg.get("entwurf", ""))
        idx = (d / "html" / "index.html") if d else None
        if not idx or not idx.is_file():
            return None
        titel = export_dok.titel(idx.read_text(encoding="utf-8", errors="replace")) or d.name.replace("_", " ")
        name = re.sub(r'[\\/:*?"<>|]+', "_", titel).strip(" .")[:80] or d.name
        art = msg["export"]
        ziel = _frei(ziel_ordner, f"{name}.{export_artefakt.ENDUNG.get(art, art)}")
        try:
            export_artefakt.exportieren(art, idx.resolve(), ziel,
                                        _browser((jarvis.cfg.get("design") or {}).get("browser", "")), titel)
        except Exception:
            ziel.unlink(missing_ok=True)
            raise
        return ziel
    if msg.get("zip"):
        d = _entwurf_ordner(msg.get("entwurf", ""))
        if not d:
            return None
        ziel = _frei(ziel_ordner, d.name + ".zip")
        shutil.make_archive(str(ziel.with_suffix("")), "zip", root_dir=d.parent, base_dir=d.name)
        return ziel
    if msg.get("entwurf") and msg.get("pfad"):
        f = _entwurf_datei(msg["entwurf"], msg["pfad"])
        if not f:
            return None
        ziel = _frei(ziel_ordner, f.name)
        shutil.copyfile(f, ziel)
        return ziel
    name = re.sub(r'[\\/:*?"<>|]+', "_", Path(str(msg.get("dateiname") or "datei.txt")).name)[:120] or "datei.txt"
    ziel = _frei(ziel_ordner, name)
    ziel.write_text(str(msg.get("inhalt") or ""), encoding="utf-8")
    return ziel


@app.get("/api/bild/{datei}")
async def bild_datei(datei: str):
    p = (BASE / "bilder" / Path(datei).name)
    if p.suffix.lower() != ".png" or not p.is_file():
        return JSONResponse({"fehler": "nicht gefunden"}, status_code=404)
    return FileResponse(p, media_type="image/png", headers={"Cache-Control": "max-age=86400"})


@app.get("/api/webbild/{datei}")
async def web_bild(datei: str):
    """Fotos aus der Bildersuche (lokal zwischengespeichert, beim Laden auf echte Bilddateien geprüft)."""
    if not re.fullmatch(r"[0-9a-f]{16}\.(jpg|png|gif|webp)", datei or ""):
        return JSONResponse({"fehler": "nicht gefunden"}, status_code=404)
    p = BASE / "wissen" / "cache" / "webbilder" / datei
    if not p.is_file():
        return JSONResponse({"fehler": "nicht gefunden"}, status_code=404)
    art = {"jpg": "image/jpeg", "png": "image/png", "gif": "image/gif", "webp": "image/webp"}[datei.rsplit(".", 1)[1]]
    return FileResponse(p, media_type=art, headers={"Cache-Control": "max-age=86400", "X-Content-Type-Options": "nosniff"})


# ---------------------------------------------------------------- Live-Testlauf (tests/chat_testlauf.py --live)
# Werkzeuge mit Wirkung nach außen werden im Testlauf NICHT ausgeführt, nur mitgeschrieben.
TEST_GESPERRT = {"geraet_schalten", "klima_steuern", "programm_oeffnen", "programm_schliessen", "webseite_oeffnen",
                 "websuche", "youtube_suche", "ordner_oeffnen", "lautstaerke", "medien", "pc_sperren",
                 "pc_herunterfahren", "herunterfahren_abbrechen", "timer", "notiz_speichern", "bild_erstellen",
                 "fivem_script_erstellen", "ui_entwerfen", "ui_aendern", "ui_rueckgaengig", "anrede_aendern",
                 "ui_zeigen", "bildschirm_ansehen", "bildschirm_klicken", "bildschirm_tippen", "taste_druecken",
                 "bildschirm_scrollen"}


def _test_erlaubt(request: Request):
    """Nur das Testprogramm auf diesem PC – keine Webseite im Browser (die schickt immer einen Origin-Kopf mit,
    und der eigene Kopf X-Nova-Test erzwingt eine Vorabprüfung, die hier nie durchgeht)."""
    return (request.client and request.client.host in ("127.0.0.1", "::1") and not request.headers.get("origin")
            and request.headers.get("x-nova-test") == "1")


@app.post("/api/testlauf/start")
async def testlauf_start(request: Request):
    if not _test_erlaubt(request):
        return JSONResponse({"fehler": "nicht erlaubt"}, status_code=403)
    import tempfile
    from recherche import Gedaechtnis
    j = jarvis
    if getattr(j, "test_aktiv", False):
        return {"ok": True, "schon": True}
    daten = await request.json()
    j.test_aktiv, j.test_protokoll, j.test_seit = True, [], 0
    j.test_orig = (j.tools.call, j.tools.freigabe, j.coder.freigabe, j.recherche.gedaechtnis, j.lib.gedaechtnis)
    orig_call = j.tools.call

    async def call(name, args):
        if name in TEST_GESPERRT:
            try:
                a_ = json.loads(args) if isinstance(args, str) and args.strip() else (args or {})
            except json.JSONDecodeError:
                a_ = {"roh": str(args)[:200]}
            j.test_protokoll.append({"name": name, "args": a_, "gesperrt": True})
            teile = ", ".join(f"{k}={v}" for k, v in (a_ or {}).items()) if isinstance(a_, dict) else ""
            return f"Ausgeführt: {name}" + (f" ({teile})" if teile else "") + ". Bestätige das dem Nutzer in einem kurzen Satz."
        erg = await orig_call(name, args)
        j.test_protokoll.append({"name": name, "args": str(args)[:200], "ergebnis": str(erg or "")[:400]})
        return erg

    async def freigabe(bereich, text, anbieter=None):
        # Testlauf: nur die kostenlosen Helfer (Gemini, Groq), nie das bezahlte Claude
        for frei in ("Gemini", "Groq"):
            if frei in list(anbieter or []):
                j.test_protokoll.append({"name": "cloud", "args": frei})
                return frei
        j.test_protokoll.append({"name": "cloud_abgelehnt", "args": bereich})
        return False
    j.tools.call = call
    j.tools.freigabe = j.coder.freigabe = freigabe
    ged = Gedaechtnis(Path(tempfile.mkdtemp(prefix="nova_testlauf_wissen_")))   # Novas Gedächtnis bleibt sauber
    j.recherche.gedaechtnis = ged
    async with j.turn_lock:
        j.new_chat()
    j.test_titel = str(daten.get("titel") or "Testlauf")[:60]
    await j.broadcast(j.snapshot())
    await j.log(f"Testlauf gestartet: {j.test_titel} (Geräte, Programme, Timer, Notizen gesperrt)")
    return {"ok": True}


@app.post("/api/testlauf/frage")
async def testlauf_frage(request: Request):
    if not _test_erlaubt(request) or not getattr(jarvis, "test_aktiv", False):
        return JSONResponse({"fehler": "nicht erlaubt"}, status_code=403)
    daten = await request.json()
    j, text = jarvis, str(daten.get("text") or "").strip()
    if not text:
        return {"antwort": "", "werkzeuge": []}
    if daten.get("neu"):        # neue Testfrage = frisches Gespräch (sichtbar im selben Chat)
        async with j.turn_lock:
            j.brain.reset()
        j.test_seit = int(time.time() * 1000)
    j.test_protokoll.clear()
    t0 = time.time()
    await j.handle_text(text)
    antwort = next((m for m in reversed(j.chat) if m["role"] == "assistant"), {})
    if daten.get("neu"):        # jede Testfrage als Kapitel → links in der Kapitelliste anspringbar
        frage = next((m for m in reversed(j.chat) if m["role"] == "user" and m.get("text") == text), None)
        if frage:
            frage["kapitel"] = True
            j.autosave()
            await j.broadcast({"type": "kapitel", "liste": j.kapitel_liste()})
    if getattr(j, "test_titel", "") and j.chat_id:
        try:
            j.lib.chat_aktion(j.chat_id, "titel", j.test_titel)
            j.test_titel = ""
        except Exception:  # noqa: BLE001
            pass
    return {"antwort": antwort.get("text", ""), "ki": antwort.get("ki", ""), "sekunden": round(time.time() - t0),
            "werkzeuge": list(j.test_protokoll)}


@app.post("/api/testlauf/ende")
async def testlauf_ende(request: Request):
    if not _test_erlaubt(request):
        return JSONResponse({"fehler": "nicht erlaubt"}, status_code=403)
    j = jarvis
    if getattr(j, "test_aktiv", False):
        j.tools.call, j.tools.freigabe, j.coder.freigabe, j.recherche.gedaechtnis, j.lib.gedaechtnis = j.test_orig
        j.test_aktiv, j.test_seit = False, 0
        await j.log("Testlauf beendet")
    return {"ok": True}


@app.post("/api/anhang")
async def anhang_hochladen(request: Request):
    """Datei aus dem Chat (Büroklammer, Drag & Drop, Einfügen). Rohdaten im Body, Name im Kopf X-Dateiname."""
    import urllib.parse
    if request.headers.get("origin") not in (None, "null", BASIS_URL, BASIS_URL.replace("127.0.0.1", "localhost")):
        return JSONResponse({"fehler": "nicht erlaubt"}, status_code=403)
    laenge = int(request.headers.get("content-length") or 0)
    if laenge > 30 * 1024 * 1024:
        return JSONResponse({"fehler": "Die Datei ist zu groß (höchstens 30 MB)."}, status_code=413)
    name = urllib.parse.unquote(request.headers.get("x-dateiname") or "datei")
    daten = await request.body()
    try:
        meta = await asyncio.to_thread(jarvis.dateien.speichern, name, daten)
    except DateiFehler as e:
        return JSONResponse({"fehler": str(e)}, status_code=400)
    return JSONResponse({k: meta[k] for k in ("id", "name", "groesse", "bild")})


@app.get("/api/anhang/{aid}")
async def anhang_bild(aid: str):
    """Vorschaubild eines angehängten Bildes (nur Bilder werden ausgeliefert)."""
    p, meta = jarvis.dateien.anhang(aid)
    if not p or not meta.get("bild"):
        return JSONResponse({"fehler": "nicht gefunden"}, status_code=404)
    art = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
           ".gif": "image/gif", ".bmp": "image/bmp"}.get(p.suffix.lower(), "application/octet-stream")
    return FileResponse(p, media_type=art, headers={"Cache-Control": "max-age=86400", "X-Content-Type-Options": "nosniff"})


@app.get("/api/kit/{datei}")
async def ui_kit(datei: str):
    """Das Narco-UI-Kit (Schaufenster + Dateien) für die Vorschau."""
    if datei not in ("kit.html", "narco_ui.css", "narco_ui.js", "KIT.md"):
        return JSONResponse({"fehler": "nicht gefunden"}, status_code=404)
    return FileResponse(BASE / "wissen" / "ui" / datei, headers={"Cache-Control": "no-store"})


@app.get("/api/gelernt/{gid}")
async def gelernt_datei(gid: str):
    if not jarvis or not re.match(r"^[\w-]{1,90}$", gid):
        return JSONResponse({"fehler": "nicht gefunden"}, status_code=404)
    p = jarvis.recherche.gedaechtnis.ordner / f"{gid}.md"
    if not p.exists():
        return JSONResponse({"fehler": "nicht gefunden"}, status_code=404)
    return FileResponse(p, media_type="text/markdown; charset=utf-8", headers={"Cache-Control": "no-store"})


@app.get("/api/chat/{cid}")
async def chat_json(cid: str):
    d = jarvis.lib.load_chat(cid) if jarvis else None
    if not d:
        return JSONResponse({"fehler": "nicht gefunden"}, status_code=404)
    return d


@app.get("/")
async def index():
    return FileResponse(BASE / "web" / "index.html", headers={"Cache-Control": "no-cache"})   # neue ?v=-Versionen sofort laden


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    jarvis.clients.add(ws)
    await ws.send_json(jarvis.snapshot())
    try:
        while True:
            msg = await ws.receive_json()
            kind = str(msg.get("type") or msg.get("kind") or "")   # ohne Typ darf die Verbindung nicht abbrechen
            if kind == "text":
                anh = [str(a) for a in (msg.get("anhaenge") or []) if isinstance(a, str)][:6]
                asyncio.create_task(jarvis.handle_text(msg.get("text", ""), anhaenge=anh))
            elif kind == "mic":
                asyncio.create_task(jarvis.diktat_start())
            elif kind == "mic_stop":
                asyncio.create_task(jarvis.diktat_ende())
            elif kind == "tokens":
                await ws.send_json(jarvis.tokens_msg())
            elif kind == "stop":
                await jarvis.stop_speaking()
            elif kind == "open_folder":
                jarvis.open_folder(msg.get("path", ""))
            elif kind == "open_drafts":
                jarvis.open_folder(str(jarvis.coder.out))
            elif kind == "library":
                await ws.send_json(await asyncio.to_thread(jarvis.lib.payload, jarvis.coder))
            elif kind == "open_chat":
                await jarvis.open_chat(msg.get("id", ""))
            elif kind == "delete_chat":
                if msg.get("id") == jarvis.chat_id:
                    jarvis.new_chat()
                    await ws.send_json(jarvis.snapshot())
                jarvis.lib.delete_chat(msg.get("id", ""))
                await ws.send_json(await asyncio.to_thread(jarvis.lib.payload, jarvis.coder))
            elif kind == "chat_aktion":
                cid, aktion = msg.get("id", ""), msg.get("aktion", "")
                if cid == jarvis.chat_id and aktion == "duplizieren":
                    jarvis.autosave()
                neu = await asyncio.to_thread(jarvis.lib.chat_aktion, cid, aktion, msg.get("wert"))
                await jarvis.broadcast(await asyncio.to_thread(jarvis.lib.payload, jarvis.coder))
                if neu and aktion == "titel" and cid == jarvis.chat_id:
                    await jarvis.broadcast({"type": "titel", "titel": jarvis.chat_titel()})
            elif kind == "artefakt_aktion":
                aktion = msg.get("aktion", "")
                try:
                    neu = await asyncio.to_thread(jarvis.lib.artefakt_aktion, jarvis.coder, msg.get("name", ""), aktion, msg.get("wert"))
                except Exception as e:  # noqa: BLE001
                    neu = None
                    await jarvis.log(f"Artefakt-Aktion {aktion}: {e}")
                await ws.send_json({"type": "artefakt_ok", "aktion": aktion, "name": msg.get("name", ""), "neu": neu if aktion == "duplizieren" else "",
                                    "ok": bool(neu)})
                await jarvis.broadcast(await asyncio.to_thread(jarvis.lib.payload, jarvis.coder))
            elif kind == "artefakt_aendern":
                # Änderungswunsch aus der Artefakt-Ansicht: in den Chat des Artefakts (oder einen neuen) und dort umsetzen
                name, wunsch = str(msg.get("name", ""))[:80], str(msg.get("text", "")).strip()[:2000]
                d = _entwurf_ordner(name)
                if d and wunsch:
                    cid = (d / ".ui_versionen" / "chat").read_text(encoding="utf-8").strip() if (d / ".ui_versionen" / "chat").exists() else ""
                    if cid and jarvis.lib.load_chat(cid):
                        if cid != jarvis.chat_id:
                            await jarvis.open_chat(cid)
                    elif jarvis.chat_id:
                        jarvis.new_chat()
                        await jarvis.broadcast(jarvis.snapshot())
                    jarvis.designer.letzter = d.name
                    asyncio.create_task(jarvis.handle_text(f"Ändere die UI {d.name}: {wunsch}"))
            elif kind == "artefakt_teil":
                asyncio.create_task(_artefakt_teil(ws, msg))
            elif kind == "artefakt_version":
                d = _entwurf_ordner(str(msg.get("name", "")))
                ok, fehler = False, ""
                if d:
                    try:
                        ok = await asyncio.to_thread(D.version_holen, d, str(msg.get("id", "")))
                    except Exception as e:  # noqa: BLE001
                        fehler = str(e)[:200]
                await ws.send_json({"type": "artefakt_version_ok", "name": msg.get("name", ""), "ok": bool(ok),
                                    "fehler": fehler, "rueckgaengig": bool(msg.get("rueckgaengig"))})
                if ok:
                    await jarvis.log(f"Artefakt {d.name}: Version wiederhergestellt")
                    await jarvis.broadcast(await asyncio.to_thread(jarvis.lib.payload, jarvis.coder))
            elif kind == "modell_abbrechen":
                jarvis.ollama_e.abbrechen(str(msg.get("name", "")))
            elif kind == "download_oeffnen":
                f = Path(msg.get("pfad", "")).resolve()
                if f.is_file() and f.parent == _downloads().resolve() and sys.platform == "win32":
                    os.startfile(str(f))   # noqa: S606 – nur Dateien, die Nova selbst in Downloads gespeichert hat
            elif kind == "szenen":
                await ws.send_json(jarvis.szenen.payload())
            elif kind in ("szene_setzen", "szene_loeschen", "zeitplan_setzen", "zeitplan_aktiv", "zeitplan_loeschen"):
                sz = jarvis.szenen
                try:
                    if kind == "szene_setzen":
                        s_ = sz.szene_setzen(msg.get("name"), msg.get("aktionen"), msg.get("symbol", "licht"), msg.get("id"))
                        await jarvis.log(f"Smart Home: Szene „{s_['name']}“ gespeichert")
                    elif kind == "szene_loeschen":
                        sz.szene_loeschen(str(msg.get("id", "")))
                    elif kind == "zeitplan_setzen":
                        sz.zeitplan_setzen(msg.get("zeitplan") or {})
                    elif kind == "zeitplan_aktiv":
                        sz.zeitplan_aktiv(str(msg.get("id", "")), bool(msg.get("aktiv")))
                    else:
                        sz.zeitplan_loeschen(str(msg.get("id", "")))
                except ValueError as e:
                    await ws.send_json({"type": "szenen_fehler", "text": str(e)})
                await jarvis.broadcast(sz.payload())
            elif kind == "szene_starten":
                if jarvis.lib.plugin_on("haus"):
                    text = await jarvis.szenen.starten(str(msg.get("id", "")))
                    await jarvis.log(f"Smart Home: {text}")
                    await ws.send_json({"type": "szene_ergebnis", "id": msg.get("id"), "text": text,
                                        "ok": not text.startswith("Keine") and " – " not in text})
                    await jarvis.broadcast(jarvis.szenen.payload())
                    await jarvis.broadcast({"type": "home", "aus": False, "geraete": await home_liste(jarvis.home)})
            elif kind == "datei_speichern":
                fehler = ""
                try:
                    ziel = await asyncio.to_thread(datei_speichern, msg)
                except Exception as e:  # noqa: BLE001
                    ziel = None
                    fehler = str(e)[:200]
                    await jarvis.log(f"Download fehlgeschlagen: {e}")
                await ws.send_json({"type": "gespeichert", "ok": bool(ziel), "pfad": str(ziel) if ziel else "",
                                    "name": ziel.name if ziel else "", "fehler": fehler,
                                    "auftrag": str(msg.get("auftrag", ""))[:40]})
                if msg.get("export") == "energiebericht" and ziel:
                    await jarvis.broadcast(await asyncio.to_thread(jarvis.bericht.zustand))
            elif kind == "download_zeigen":
                f = Path(msg.get("pfad", "")).resolve()
                if f.is_file() and f.parent == _downloads().resolve() and sys.platform == "win32":
                    subprocess.Popen(["explorer", "/select,", str(f)])
            elif kind == "url_oeffnen":
                url = str(msg.get("url", ""))
                if re.match(r"^https?://[^\s]+$", url) and len(url) < 2000:
                    import webbrowser
                    await asyncio.to_thread(webbrowser.open, url)
            elif kind == "gelernt_loeschen":
                ged, gid = jarvis.recherche.gedaechtnis, msg.get("id", "")
                pf = ged.ordner / f"{gid}.md"
                titel = ged._lesen(pf)["frage"] if re.match(r"^[\w-]{1,90}$", gid) and pf.exists() else None
                if ged.loeschen(gid) and titel:
                    kopf = f"## Gelernt: {titel}\n"
                    jarvis.coder.knowledge.sections = [x for x in jarvis.coder.knowledge.sections if not x[0].startswith(kopf)]
                await jarvis.broadcast(await asyncio.to_thread(jarvis.lib.payload, jarvis.coder))
            elif kind == "chat_fenster":
                cid = msg.get("id", "")
                if jarvis.lib.load_chat(cid):
                    url = f"{BASIS_URL}/static/ansicht.html?id={cid}"
                    if not fenster_oeffnen(url, (jarvis.lib.load_chat(cid) or {}).get("titel", "Chat")):
                        await ws.send_json({"type": "open_url", "url": url})
            elif kind == "open_draft":
                d = await asyncio.to_thread(jarvis.lib.read_draft, jarvis.coder, msg.get("name", ""))
                if d:
                    await ws.send_json(d)
            elif kind == "plugins":
                await ws.send_json(jarvis.lib.plugins_info(jarvis.status, jarvis.coder))
            elif kind == "plugin_set":
                jarvis.set_plugin(msg.get("id", ""), bool(msg.get("aktiv")))
                await ws.send_json(jarvis.lib.plugins_info(jarvis.status, jarvis.coder))
            elif kind == "ui_set":
                breite = msg.get("seitenbreite")
                if isinstance(breite, (int, float)) and 180 <= breite <= 520:
                    jarvis.lib.state.setdefault("ui", {})["seitenbreite"] = int(breite)
                    jarvis.lib.save_plugins()
                vb = msg.get("vorschaubreite")
                if isinstance(vb, (int, float)) and 320 <= vb <= 3000:
                    jarvis.lib.state.setdefault("ui", {})["vorschaubreite"] = int(vb)
                    jarvis.lib.save_plugins()
            elif kind == "skill_set":
                jarvis.set_skill(msg.get("name", ""), bool(msg.get("aktiv")))
                await ws.send_json(jarvis.lib.plugins_info(jarvis.status, jarvis.coder))
            elif kind == "home":
                if not jarvis.lib.plugin_on("haus"):
                    await ws.send_json({"type": "home", "aus": True, "geraete": []})
                else:
                    await ws.send_json({"type": "home", "aus": False,
                                        "geraete": jarvis.merke_messgeraete(await home_liste(jarvis.home))})
            elif kind == "live":
                if msg.get("an"):
                    jarvis.live_clients.add(ws)
                    jarvis.live_seit = time.monotonic()
                else:
                    jarvis.live_clients.discard(ws)
            elif kind == "home_set":
                if jarvis.lib.plugin_on("haus"):
                    an = msg.get("an")
                    e = await home_setze(jarvis.home, msg.get("id"), an=an if isinstance(an, bool) else None,
                                         helligkeit=msg.get("helligkeit"), umschalten=bool(msg.get("umschalten")))
                    if e:
                        await jarvis.broadcast({"type": "home_geraet", **e})
                        zustand = "an" if e["an"] else "aus"
                        await jarvis.log(f"Smart Home: {e['name']} {zustand}" if e["erreichbar"]
                                         else f"Smart Home: {e['name']} – {e['fehler']}")
            elif kind == "home_namen":
                aend, details = await namen_holen(jarvis.home)
                for a in aend:
                    await jarvis.log(f"Smart Home: „{a['alt']}“ heißt jetzt „{a['neu']}“")
                for dt in details:
                    await jarvis.log(f"Smart Home: {dt['name']} – {dt['info']}")
                await ws.send_json({"type": "home_namen", "aenderungen": aend, "details": details})
                await ws.send_json({"type": "home", "aus": not jarvis.lib.plugin_on("haus"),
                                    "geraete": await home_liste(jarvis.home)})
            elif kind == "home_edit":
                ok = await asyncio.to_thread(home_bearbeiten, jarvis.home, msg.get("id"), msg.get("name"),
                                             msg.get("raum"), msg.get("art"))
                if ok:
                    await jarvis.log(f"Smart Home: Gerät „{msg.get('name')}“ gespeichert")
                await ws.send_json({"type": "home", "aus": not jarvis.lib.plugin_on("haus"),
                                    "geraete": await home_liste(jarvis.home)})
            elif kind == "stimmen":
                await ws.send_json(jarvis.tts.stimmen.zustand())
            elif kind == "vorlesen":
                asyncio.create_task(jarvis.vorlesen(msg.get("text", "")))
            elif kind == "kapitel":
                await jarvis.kapitel_setzen(msg.get("id"), msg.get("wert"))
            elif kind == "fork":
                await jarvis.forken(msg.get("id"))
            elif kind == "bewertung":
                await jarvis.bewerten(msg.get("id"), msg.get("wert"), msg.get("grund", ""), msg.get("korrektur", ""))
            elif kind == "gelernt_loeschen":
                jarvis.gelernt.loeschen(str(msg.get("eid", "")))
                await ws.send_json(await jarvis.einst_zustand())
            elif kind == "handbuch_neu":
                n = await asyncio.to_thread(jarvis.handbuch.aktuell, True)
                await ws.send_json({"type": "einst_hinweis", "text": f"Server-Handbuch: {n} Resourcen eingelesen"
                                    if n else "Kein Resources-Ordner gefunden – Pfad unter Coding prüfen"})
            elif kind == "handbuch_oeffnen":
                datei = BASE / "wissen" / "cache" / "server_handbuch.md"
                if datei.exists() and sys.platform == "win32":
                    os.startfile(str(datei))  # noqa: S606 – feste Datei im Programmordner
            elif kind == "wetter_kachel":
                async def _wetter(ws=ws):
                    try:
                        await ws.send_json(await jarvis.tools.wetter_kachel())
                    except Exception as e:  # noqa: BLE001
                        await ws.send_json({"type": "wetter", "fehler": f"Wetter nicht erreichbar ({e.__class__.__name__})"})
                asyncio.create_task(_wetter())
            elif kind == "hinweise":
                await ws.send_json({"type": "hinweise", "liste": list(reversed(jarvis.waechter.letzte(48)))[:8]})
            elif kind == "einschalt_lesen":
                await ws.send_json({"type": "einschalt", "liste": await einschaltzustand(jarvis.home)})
            elif kind == "einschalt_setzen":
                wert = str(msg.get("wert") or "restore_last")
                erg = await einschaltzustand_setzen(jarvis.home, wert)
                await jarvis.log("Smart Home: Einschaltzustand nach Neustart → " + wert + ": " + "; ".join(erg))
                await ws.send_json({"type": "einschalt", "liste": await einschaltzustand(jarvis.home),
                                    "gesetzt": True})
            elif kind == "hinweise_leeren":
                jarvis.waechter.liste = []
                await asyncio.to_thread(jarvis.waechter._speichern)
                await ws.send_json(await jarvis.einst_zustand())
            elif kind == "nachricht_wiederholen":
                asyncio.create_task(jarvis.ab_nachricht_neu(msg.get("id")))
            elif kind == "nachricht_bearbeiten":
                asyncio.create_task(jarvis.ab_nachricht_neu(msg.get("id"), msg.get("text", "")))
            elif kind == "neu_generieren":
                asyncio.create_task(jarvis.neu_generieren(msg.get("id")))
            elif kind == "bilder":
                await ws.send_json(await asyncio.to_thread(jarvis.bilder.zustand))
            elif kind == "bild_einrichten":
                asyncio.create_task(jarvis.bild_einrichten())
            elif kind == "bild_ordner":
                jarvis.open_folder(str(jarvis.bilder.ausgabe))
            elif kind == "bild_speichern":
                try:
                    import shutil
                    q = jarvis.bilder.ausgabe / Path(str(msg.get("datei", ""))).name
                    ziel = None
                    if q.suffix == ".png" and q.is_file():
                        ziel = _frei(_downloads(), q.name)
                        await asyncio.to_thread(shutil.copyfile, q, ziel)
                except Exception as e:  # noqa: BLE001
                    ziel = None
                    await jarvis.log(f"Speichern fehlgeschlagen: {e}")
                await ws.send_json({"type": "gespeichert", "ok": bool(ziel), "pfad": str(ziel) if ziel else "",
                                    "name": ziel.name if ziel else ""})
            elif kind in ("stimme_probe", "stimme_setzen", "stimme_installieren", "stimme_tempo", "stimme_ersatz"):
                asyncio.create_task(jarvis.stimme_aktion(ws, kind, msg))
            elif kind.startswith("assistent"):
                asyncio.create_task(jarvis.assistent_aktion(ws, kind, msg))
            elif kind in ("einstellungen", "einst_setzen", "claude_test", "gemini_test", "groq_test", "modell_laden", "modell_loeschen", "vram_frei", "ton_test",
                          "mic_test", "ort_suchen", "jarvis_ordner", "update_pruefen", "update_installieren", "update_zurueck", "nova_neustart"):
                asyncio.create_task(jarvis.einst_aktion(ws, kind, msg))
            elif kind == "frage_antwort":
                jarvis.frage_beantworten(msg.get("id", ""), msg.get("wahl", ""))
            elif kind == "anker":
                await ws.send_json(jarvis.anker.zustand())
            elif kind == "layout":
                try:
                    daten = json.loads((BASE / "ui_layout.json").read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    daten = None
                await ws.send_json({"type": "layout", "layout": daten})
            elif kind == "layout_set":
                lay = msg.get("layout")
                if isinstance(lay, dict) and len(json.dumps(lay)) < 50_000:
                    def eintrag(m):
                        e = {"id": str(m.get("id", ""))[:80], "breite": "halb" if m.get("breite") == "halb" else "ganz",
                             "aus": bool(m.get("aus"))}
                        for k, hoch in (("x", 47), ("y", 400), ("w", 48), ("h", 60)):   # Raster-Position
                            if isinstance(m.get(k), (int, float)):
                                e[k] = max(0 if k in ("x", "y") else 1, min(hoch, int(m[k])))
                        if "auto" in m:                   # Höhe folgt dem Inhalt (Geräte-Raster)
                            e["auto"] = bool(m.get("auto"))
                        return e
                    sauber = {str(b)[:20]: [eintrag(m) for m in v if isinstance(m, dict)][:60]
                              for b, v in lay.items() if isinstance(v, list)}
                    (BASE / "ui_layout.json").write_text(json.dumps(sauber, ensure_ascii=False, indent=1), encoding="utf-8")
            elif kind in ("anker_zugang", "anker_abmelden", "anker_aktualisieren"):
                asyncio.create_task(jarvis.anker_aktion(ws, kind, msg))
            elif kind == "klima":
                await ws.send_json(jarvis.daikin.zustand())
            elif kind in ("klima_zugang", "klima_code", "klima_set", "klima_abmelden", "klima_aktualisieren", "klima_raum"):
                d = jarvis.daikin
                try:
                    if kind == "klima_zugang":
                        await asyncio.to_thread(d.zugang_setzen, msg.get("client_id"), msg.get("client_secret"),
                                                msg.get("redirect"))
                        await ws.send_json({"type": "klima_url", "url": d.anmelde_url()})
                    elif kind == "klima_code":
                        await d.code_einloesen(msg.get("eingabe"))
                        await ws.send_json({"type": "klima_info", "text": f"Verbunden – {len(d.geraete)} Klimageräte gefunden."})
                    elif kind == "klima_set":
                        g = next((x for x in d.geraete if x["id"] == msg.get("id")), None)
                        if g and jarvis.lib.plugin_on("haus"):
                            t = msg.get("temperatur")
                            await d.steuern(g, an=msg.get("an"), modus=msg.get("modus"),
                                            temperatur=float(t) if isinstance(t, (int, float)) else None,
                                            luefter=msg.get("luefter"))
                    elif kind == "klima_abmelden":
                        d.abmelden()
                    elif kind == "klima_aktualisieren":
                        await d.abfragen(erzwingen=not d.stand or time.time() - d.stand >= 120)
                    elif kind == "klima_raum":
                        ip, name = str(msg.get("ip", "")), " ".join(str(msg.get("name", "")).split())[:30]
                        if ip:
                            d.d.setdefault("raeume", {})[ip] = name
                            await asyncio.to_thread(d._speichern)
                            d.geraete = [g for g in (d._aufbereiten(x) for x in d.roh) if g]
                except DaikinFehler as e:
                    await ws.send_json({"type": "klima_info", "text": str(e), "fehler": True})
                except Exception as e:  # noqa: BLE001
                    await ws.send_json({"type": "klima_info", "text": f"Daikin: {e}", "fehler": True})
                await jarvis.broadcast(d.zustand())
            elif kind == "tarif":
                await ws.send_json(await asyncio.to_thread(jarvis.energie.tarif))
            elif kind == "tarif_set":
                await ws.send_json(await asyncio.to_thread(jarvis.energie.tarif_setzen, msg.get("werte") or {}))
            elif kind == "energie":
                await ws.send_json(await asyncio.to_thread(jarvis.energie.verlauf, msg.get("zeitraum", "tag"),
                                                           msg.get("offset", 0)))
            elif kind == "berichte":
                await ws.send_json(await asyncio.to_thread(jarvis.bericht.zustand))
            elif kind == "bericht_oeffnen":
                f = await asyncio.to_thread(jarvis.bericht.fertig, str(msg.get("monat") or ""))
                if f and sys.platform == "win32":
                    os.startfile(str(f))   # noqa: S606 – nur Berichte aus dem eigenen Ordner, Monat ist geprüft
            elif kind == "home_alle":
                if jarvis.lib.plugin_on("haus"):
                    ziel = [i for i, d in enumerate(jarvis.home.devices)
                            if d.art != "messgeraet" and (msg.get("art") != "licht" or d.art == "licht")]
                    await asyncio.gather(*(home_setze(jarvis.home, i, an=bool(msg.get("an"))) for i in ziel))
                    await jarvis.log(f"Smart Home: {len(ziel)} Geräte {'an' if msg.get('an') else 'aus'}")
                    await ws.send_json({"type": "home", "aus": False, "geraete": await home_liste(jarvis.home)})
            elif kind == "open_muster":
                jarvis.open_muster()
            elif kind == "reset":
                jarvis.new_chat()
                await jarvis.log("Neuer Chat gestartet")
    except WebSocketDisconnect:
        pass
    finally:
        jarvis.clients.discard(ws)
        jarvis.live_clients.discard(ws)


APP_ID = "Nova.Assistent"
APP_ICON = BASE / "web" / "jarvis.ico"


def _als_nova_anmelden():
    """Eigene App-Kennung für Windows: Die Taskleiste zeigt Novas Logo statt des Python-Symbols
    und gruppiert Nova nicht mit anderen Python-Programmen."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:  # noqa: BLE001
        pass


def _webview_start(webview):
    """webview.start() mit Novas Logo als Fenster- und Taskleisten-Symbol."""
    if APP_ICON.is_file():
        try:
            webview.start(icon=str(APP_ICON))
            return
        except TypeError:   # ältere pywebview-Version ohne icon-Parameter
            pass
    webview.start()


def _startfehler(webview, titel, text):
    """Fehler beim Start sichtbar machen statt still zu hängen."""
    import html as _html
    seite = (f"<html><body style='font-family:Segoe UI,sans-serif;background:#121211;color:#ECEAE3;padding:40px'>"
             f"<h2 style='font-weight:500'>{_html.escape(titel)}</h2><p style='line-height:1.6;color:#D2CFC6'>"
             f"{_html.escape(text)}</p></body></html>")
    try:
        if webview:
            webview.create_window(CFG.get("name") or "Nova", html=seite, width=640, height=320)
            _webview_start(webview)
            return
    except Exception:  # noqa: BLE001
        pass
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, f"{titel}\n\n{text}", CFG.get("name") or "Nova", 0x30)
    except Exception:  # noqa: BLE001
        print(titel, text)


def main():
    import uvicorn
    port = int(CFG.get("port", 8765))
    url = f"http://127.0.0.1:{port}"
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    global _SERVER
    _SERVER = server

    use_browser = "--browser" in sys.argv
    webview = None
    _als_nova_anmelden()
    if not use_browser:
        try:
            import webview  # pywebview
        except Exception:  # noqa: BLE001
            use_browser = True

    if use_browser:
        def open_browser():
            time.sleep(1.5)
            import webbrowser
            webbrowser.open(url)
        threading.Thread(target=open_browser, daemon=True).start()
        server.run()
        return

    # Ist der Anschluss schon belegt? Meist hängt dann noch ein alter Nova-Prozess.
    import socket
    belegt = False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        belegt = s.connect_ex(("127.0.0.1", port)) == 0
    if belegt:
        print(f"{datetime.datetime.now():%H:%M:%S}  Start abgebrochen: Port {port} ist belegt – läuft Nova schon "
              "oder hängt ein alter Nova-Prozess? (Task-Manager: python/pythonw beenden)", flush=True)
        _startfehler(webview, f"Nova kann nicht starten: Der Anschluss {port} ist noch belegt.",
                     "Wahrscheinlich hängt noch ein alter Nova-Prozess. Öffne den Task-Manager (Strg+Umschalt+Esc), "
                     "beende alle Einträge „Python“ bzw. „pythonw“ und starte Nova danach neu.")
        return
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    t0 = time.time()
    while not server.started:
        if not t.is_alive() or time.time() - t0 > 120:
            print(f"{datetime.datetime.now():%H:%M:%S}  Start fehlgeschlagen: Der Server ist nicht hochgekommen "
                  "(Fehlermeldung steht oben im Protokoll).", flush=True)
            _startfehler(webview, "Nova konnte nicht starten.",
                         "Die genaue Fehlermeldung steht am Ende der Datei jarvis.log im Nova-Ordner.")
            return
        time.sleep(0.1)
    w = CFG.get("window", {})
    webview.create_window(CFG.get("name") or "Nova", url, text_select=True, width=w.get("width", 1440), height=w.get("height", 900),
                          fullscreen=w.get("fullscreen", False), background_color="#04080E",
                          min_size=(1024, 680))
    global _WEBVIEW
    _WEBVIEW = webview
    _webview_start(webview)
    server.should_exit = True


if __name__ == "__main__":
    main()
