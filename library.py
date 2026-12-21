"""Bibliothek (gespeicherte Chats, FiveM-Entwürfe, Notizen) und Plugin-Verwaltung für Jarvis."""
import datetime
import json
import os
import re
import uuid
from pathlib import Path

PLUGINS = [
    {"id": "pc", "name": "PC-Steuerung", "icon": "pc",
     "beschreibung": "Programme starten und schließen, Lautstärke, Medien, Ordner, Webseiten, PC sperren und herunterfahren."},
    {"id": "haus", "name": "Smart Home", "icon": "haus", "status": "haus",
     "beschreibung": "Shelly-, Tasmota-, Tapo- und Tuya-Geräte im Heimnetz schalten und den Verbrauch abfragen."},
    {"id": "coding", "name": "FiveM-Coding", "icon": "code", "status": "code",
     "beschreibung": "Schreibt und prüft FiveM-Resources mit dem lokalen Coding-Modell und deinen Mustern."},
    {"id": "internet", "name": "Internet-Recherche", "icon": "suche",
     "beschreibung": "Sucht im Netz, liest Seiten, antwortet mit Quellen und merkt sich das Wichtigste (Bibliothek › Gelernt)."},
    {"id": "bilder", "name": "Bilder malen", "icon": "bild",
     "beschreibung": "Malt Bilder lokal auf deiner Grafikkarte (Z-Image-Turbo). Einrichten unter Plugins › Bilder."},
    {"id": "wetter", "name": "Wetter", "icon": "wetter",
     "beschreibung": "Aktuelles Wetter und Vorhersage über Open-Meteo, ohne API-Schlüssel."},
    {"id": "alltag", "name": "Timer & Notizen", "icon": "notiz",
     "beschreibung": "Timer, Erinnerungen und Notizen (gespeichert in notizen.txt)."},
    {"id": "stimme", "name": "Stimme", "icon": "stimme", "status": "tts",
     "beschreibung": "Nova liest die Antworten laut vor. Aus = er antwortet nur im Chat."},
    {"id": "wake", "name": "Wake Word", "icon": "mic", "status": "wake",
     "beschreibung": "Hört auf „Hey Jarvis“, ohne dass du klicken musst."},
]

ID_RE = re.compile(r"^[\w-]{1,80}$")
TEXT_EXT = {".lua", ".js", ".html", ".css", ".json", ".sql", ".cfg", ".md", ".txt"}


def jetzt():
    return datetime.datetime.now().isoformat(timespec="seconds")


class Library:
    def __init__(self, base: Path, log):
        self.base = base
        self.log = log
        self.dir = base / "verlauf"
        self.dir.mkdir(exist_ok=True)
        self.pfile = base / "plugins.json"
        self.state = {"aus": [], "muster_aus": []}
        if self.pfile.exists():
            try:
                self.state.update(json.loads(self.pfile.read_text(encoding="utf-8")))
            except Exception as e:  # noqa: BLE001
                log(f"plugins.json fehlerhaft: {e}")

    # ------------------------------------------------------------ Plugins
    def save_plugins(self):
        self.pfile.write_text(json.dumps(self.state, indent=2, ensure_ascii=False), encoding="utf-8")

    def plugin_on(self, pid):
        return pid not in self.state["aus"]

    def set_plugin(self, pid, aktiv):
        if pid not in {p["id"] for p in PLUGINS}:
            return
        aus = set(self.state["aus"])
        aus.discard(pid) if aktiv else aus.add(pid)
        self.state["aus"] = sorted(aus)
        self.save_plugins()

    def set_skill(self, name, aktiv):
        aus = set(self.state["muster_aus"])
        aus.discard(name) if aktiv else aus.add(name)
        self.state["muster_aus"] = sorted(aus)
        self.save_plugins()

    def plugins_info(self, status, coder):
        module = []
        for p in PLUGINS:
            st = status.get(p.get("status", ""), "ok") if p.get("status") else "ok"
            module.append({**p, "aktiv": self.plugin_on(p["id"]), "zustand": st})
        skills = []
        for pat in coder.knowledge.patterns:
            titel = next((ln[3:].strip() for ln in pat["text"].splitlines() if ln.startswith("## ")), pat["name"])
            skills.append({"name": pat["name"], "titel": titel.replace("MUSTER:", "").strip(),
                           "stichworte": ", ".join(sorted(pat["kw"])[:8]),
                           "aktiv": pat["name"] not in self.state["muster_aus"]})
        return {"type": "plugins", "module": module, "skills": skills}

    # ------------------------------------------------------------ Chats
    @staticmethod
    def new_id():
        return datetime.datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]

    def _path(self, cid):
        if not ID_RE.match(cid or ""):
            return None
        return self.dir / f"{cid}.json"

    META = ("angepinnt", "ungelesen", "archiviert", "projekt", "abschnitt", "titel_fest", "eltern")

    def save_chat(self, cid, nachrichten, codes):
        if not any(m["role"] == "user" for m in nachrichten):
            return
        p = self._path(cid)
        if not p:
            return
        alt = {}
        if p.exists():
            try:
                alt = json.loads(p.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                alt = {}
        erste = next(m["text"] for m in nachrichten if m["role"] == "user")
        titel = erste if len(erste) <= 60 else erste[:57] + " …"
        if alt.get("titel_fest") and alt.get("titel"):
            titel = alt["titel"]
        daten = {"id": cid, "titel": titel, "erstellt": alt.get("erstellt", jetzt()), "geaendert": jetzt(),
                 "nachrichten": nachrichten, "codes": codes}
        daten.update({k: alt[k] for k in self.META if k in alt})
        p.write_text(json.dumps(daten, ensure_ascii=False), encoding="utf-8")

    def chat_aktion(self, cid, aktion, wert=None):
        """Aktionen aus dem ⋯-Menü. Gibt bei „duplizieren“ die neue ID zurück."""
        d = self.load_chat(cid)
        if not d:
            return None
        p = self._path(cid)
        if aktion == "duplizieren":
            neu = self.new_id()
            d = {**d, "id": neu, "titel": (d.get("titel") or "Chat")[:60] + " (Kopie)", "titel_fest": True,
                 "angepinnt": False, "ungelesen": False, "archiviert": False, "erstellt": jetzt(), "geaendert": jetzt()}
            self._path(neu).write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            return neu
        text = lambda v: " ".join(str(v or "").split())[:60]  # noqa: E731
        if aktion == "titel":
            t = text(wert)
            if not t:
                return None
            d["titel"], d["titel_fest"] = t, True
        elif aktion in ("angepinnt", "ungelesen", "archiviert"):
            d[aktion] = bool(wert)
            if aktion == "archiviert" and wert:
                d["angepinnt"] = False
        elif aktion == "eltern":
            d["eltern"] = str(wert or "")[:40]
        elif aktion in ("projekt", "abschnitt"):
            d[aktion] = text(wert)
        else:
            return None
        # Menü-Aktionen sollen die Reihenfolge unter „Zuletzt“ nicht verändern
        mtime = p.stat().st_mtime
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        os.utime(p, (mtime, mtime))
        return cid

    def load_chat(self, cid):
        p = self._path(cid)
        if not p or not p.exists():
            return None
        return json.loads(p.read_text(encoding="utf-8"))

    def delete_chat(self, cid):
        p = self._path(cid)
        if p and p.exists():
            p.unlink()

    def list_chats(self, limit=200):
        out = []
        for p in sorted(self.dir.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)[:limit]:
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            antw = [m["text"] for m in d.get("nachrichten", []) if m["role"] != "user"]
            out.append({"id": d["id"], "titel": d.get("titel", "Chat"), "geaendert": d.get("geaendert", ""),
                        "vorschau": (antw[-1] if antw else "")[:160], "anzahl": len(d.get("nachrichten", [])),
                        "code": bool(d.get("codes")), **{k: d.get(k) for k in self.META if d.get(k)}})
        return out

    # ------------------------------------------------------------ Entwürfe
    @staticmethod
    def _draft_dirs(coder):
        out = Path(coder.out)
        if not out.exists():
            return []
        return [d for d in out.iterdir() if d.is_dir() and not d.name.startswith(".")]   # .papierkorb usw. nicht

    @staticmethod
    def _lies(p: Path, n=40):
        try:
            return p.read_text(encoding="utf-8").strip()[:n]
        except OSError:
            return ""

    ARTEFAKT_TYPEN = ("dokument", "folien", "tabelle", "design", "daten", "whiteboard", "app")

    def artefakt_aktion(self, coder, name, aktion, wert=None):
        """Aktionen aus dem ⋯-Menü der Artefakt-Ansicht. Gibt bei „duplizieren“ den neuen Namen zurück."""
        import shutil
        out = Path(coder.out).resolve()
        if not re.match(r"^[\w.-]{1,80}$", name or "") or name.startswith("."):
            return None
        d = (out / name).resolve()
        if not d.is_dir() or d.parent != out:
            return None
        meta = d / ".ui_versionen"
        meta.mkdir(exist_ok=True)
        text = lambda v, n=60: " ".join(str(v or "").split())[:n]  # noqa: E731
        if aktion == "details":
            w = wert if isinstance(wert, dict) else {}
            t = text(w.get("titel"), 80)
            if t:
                (meta / "titel").write_text(t, encoding="utf-8")
            if w.get("typ") in self.ARTEFAKT_TYPEN:
                (d / ".nova_typ").write_text(w["typ"], encoding="utf-8")
        elif aktion == "angepinnt":
            p = meta / "angepinnt"
            if wert:
                p.write_text("1", encoding="utf-8")
            elif p.exists():
                p.unlink()
        elif aktion == "projekt":
            t = text(wert)
            if t:
                (meta / "projekt").write_text(t, encoding="utf-8")
            elif (meta / "projekt").exists():
                (meta / "projekt").unlink()
        elif aktion == "duplizieren":
            basis = re.sub(r"_kopie(_\d+)?$", "", name) + "_kopie"
            neu, i = basis, 2
            while (out / neu).exists():
                neu, i = f"{basis}_{i}", i + 1
            shutil.copytree(d, out / neu)
            for f in ("angepinnt", "geoeffnet", "chat"):
                (out / neu / ".ui_versionen" / f).unlink(missing_ok=True)
            alt = self._lies(meta / "titel", 80) or self._seitentitel(d) or name
            (out / neu / ".ui_versionen" / "titel").write_text(text(alt + " (Kopie)", 80), encoding="utf-8")
            return neu
        elif aktion == "loeschen":
            # nicht endgültig: in den Papierkorb von Nova (entwuerfe/.papierkorb) – lässt sich zurückholen
            korb = out / ".papierkorb"
            korb.mkdir(exist_ok=True)
            ziel = korb / f"{name}_{datetime.datetime.now():%Y%m%d_%H%M%S}"
            shutil.move(str(d), str(ziel))
            return str(ziel)
        else:
            return None
        return name

    @staticmethod
    def _seitentitel(d: Path):
        """Titel des Artefakts: <title> oder erste Überschrift der Seite („Die Römer“ statt „dokument_roemer“)."""
        import html as _html
        try:
            t = (d / "html" / "index.html").read_text(encoding="utf-8", errors="ignore")[:200_000]
        except OSError:
            return ""
        for muster in (r"<title[^>]*>(.*?)</title>", r"<h1[^>]*>(.*?)</h1>"):
            m = re.search(muster, t, re.I | re.S)
            if m:
                s = _html.unescape(re.sub(r"<[^>]+>|\s+", " ", m.group(1))).strip()
                if 2 < len(s) <= 80 and s.lower() not in ("document", "app", "web app", "index"):
                    return s
        return ""

    @staticmethod
    def _summary(folder: Path):
        info = folder / "KI_ENTWURF.txt"
        if info.exists():
            for ln in info.read_text(encoding="utf-8", errors="ignore").splitlines():
                if ln.startswith("Zusammenfassung:"):
                    return ln.split(":", 1)[1].strip()
                if ln.startswith("Aufgabe:"):
                    aufgabe = ln.split(":", 1)[1].strip()
            return locals().get("aufgabe", "")
        return ""

    def list_drafts(self, coder):
        res = []
        for d in self._draft_dirs(coder):
            files = [f for f in d.rglob("*") if f.is_file() and f.suffix.lower() in TEXT_EXT and f.name != "KI_ENTWURF.txt"
                     and not any(t.startswith(".") for t in f.relative_to(d).parts) and f.name not in ("narco_ui.css", "narco_ui.js")]
            haupt = next((f for f in files if f.name == "server.lua"), None) or \
                next((f for f in files if f.suffix == ".lua" and f.name != "fxmanifest.lua"), None)
            vorschau = ""
            if haupt:
                vorschau = "\n".join(haupt.read_text(encoding="utf-8", errors="ignore").splitlines()[:9])
            mtime = max([f.stat().st_mtime for f in files] or [d.stat().st_mtime])
            art = self._lies(d / ".nova_art") or ("web" if (d / "html" / "index.html").exists()
                                                  and not (d / "fxmanifest.lua").exists() else "fivem")
            bild = d / ".ui_versionen" / "check.png"
            res.append({"name": d.name, "folder": str(d), "dateien": len(files), "summary": self._summary(d),
                        "vorschau": vorschau, "art": art,
                        "titel": (self._lies(d / ".ui_versionen" / "titel", 80) or self._seitentitel(d)) if art == "web" else "",
                        "angepinnt": (d / ".ui_versionen" / "angepinnt").exists(),
                        "projekt": self._lies(d / ".ui_versionen" / "projekt", 60),
                        "chat": self._lies(d / ".ui_versionen" / "chat"),
                        # Artefakt-Typ: dokument, folien, tabelle, design, daten, whiteboard – sonst „app“
                        "typ": self._lies(d / ".nova_typ") or ("app" if art == "web" else "fivem"),
                        "bild": int(bild.stat().st_mtime) if bild.is_file() else 0,
                        "geoeffnet": self._lies(d / ".ui_versionen" / "geoeffnet"),
                        "geaendert": datetime.datetime.fromtimestamp(mtime).isoformat(timespec="seconds")})
        res.sort(key=lambda x: x["geaendert"], reverse=True)
        return res

    def read_draft(self, coder, name):
        if not ID_RE.match(name or ""):
            return None
        d = Path(coder.out) / name
        if not d.is_dir():
            return None
        files = []
        for f in sorted(d.rglob("*")):
            if f.is_file() and f.suffix.lower() in TEXT_EXT and f.name != "KI_ENTWURF.txt" and len(files) < 30 \
                    and not any(t.startswith(".") for t in f.relative_to(d).parts):
                files.append({"path": f.relative_to(d).as_posix(),
                              "code": f.read_text(encoding="utf-8", errors="ignore")[:60000]})
        files.sort(key=lambda x: (x["path"] != "fxmanifest.lua", x["path"]))
        return {"type": "draft", "title": name, "folder": str(d), "summary": self._summary(d),
                "warnings": [], "files": files}

    # ------------------------------------------------------------ Notizen
    def list_notes(self):
        p = self.base / "notizen.txt"
        if not p.exists():
            return []
        out = []
        for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = re.match(r"\[(\d\d)\.(\d\d)\.(\d{4}) (\d\d):(\d\d)\]\s*(.*)", ln)
            if m:
                d, mo, y, h, mi, text = m.groups()
                out.append({"geaendert": f"{y}-{mo}-{d}T{h}:{mi}:00", "text": text})
            elif ln.strip():
                out.append({"geaendert": "", "text": ln.strip()})
        return list(reversed(out))

    gedaechtnis = None  # recherche.Gedaechtnis, wird von app.py gesetzt

    def payload(self, coder):
        return {"type": "library", "chats": self.list_chats(), "entwuerfe": self.list_drafts(coder),
                "notizen": self.list_notes(), "gelernt": self.gedaechtnis.liste() if self.gedaechtnis else []}
