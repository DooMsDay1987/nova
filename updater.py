"""Updates für Nova über GitHub.

Nova lädt den neuesten Stand eines GitHub-Repositorys (Zweig, z. B. „main“) als ZIP und ersetzt damit nur ihre
Programmdateien. Was dem Nutzer gehört, bleibt unangetastet: Einstellungen, API-Schlüssel, Chats, Entwürfe, Bilder,
Gelerntes, Modelle, die .venv usw. (siehe NIE / NUR_WENN_FEHLT). Vor jedem Update wird alles, was ersetzt wird, nach
.update/sicherung/<Zeit>/ kopiert – „Letztes Update rückgängig“ spielt diese Sicherung wieder ein.

Einstellungen (config.json):  update.repo  = "besitzer/name" (leer = STANDARD_REPO)   update.branch = "main"
                              update.auto = true  → beim Start und alle 12 Stunden prüfen UND ohne Nachfrage installieren
Zugangsschlüssel nur für private Repos: github.json {"token": "..."} (trägt der Nutzer selbst ein, bleibt auf dem PC)
"""
import asyncio
import datetime
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath

import httpx

API = "https://api.github.com"
# Von hier holen sich alle Nova-Installationen ihre Updates (falls in config.json nichts anderes steht)
STANDARD_REPO = "DooMsDay1987/nova"
MAX_ZIP = 300 * 1024 * 1024
# Diese Ordner/Dateien fasst ein Update nie an
NIE_ORDNER = {".venv", ".git", ".update", "__pycache__", "node_modules", ".ui_versionen"}
NIE_DATEIEN = {"claude.json", "gemini.json", "groq.json", "github.json", "daikin.json", "tinytuya.json",
               "tuya-raw.json", "anker.json", "devices.json", "geraete.json", "szenen.json", "snapshot.json", "verbrauch.json",
               "config.json", "stimme.json", "tarif.json", "plugins.json", "ui_layout.json", ".env"}
# Nutzerdaten: werden nur angelegt, wenn sie noch fehlen – nie überschrieben
NUR_WENN_FEHLT_ORDNER = {"anhaenge", "berichte", "bilder", "entwuerfe", "verlauf", "models", "vendor"}
NUR_WENN_FEHLT_PFADE = ("tests/ergebnisse/", "wissen/gelernt", "wissen/cache/")
DATEN_ENDUNGEN = {".json", ".jsonl", ".db", ".log", ".sqlite"}
DATEN_NAMEN = {"notizen.txt", "update_log.txt", "gpu_test_log.txt", "install.log", "installation.json"}
SICHERUNGEN_BEHALTEN = 5


class UpdateFehler(RuntimeError):
    pass


VERSION_MUSTER = re.compile(r"^\d+\.\d+\.\d+$")


def version_aus(text):
    """Inhalt einer VERSION-Datei → "1.0.2" (oder None, wenn es keine gültige Versionsnummer ist)."""
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    t = (text or "").strip().lstrip("\ufeff").strip()
    return t if VERSION_MUSTER.match(t) else None


def repo_normalisieren(text):
    """„besitzer/name“, „https://github.com/besitzer/name(.git)“ oder „git@github.com:besitzer/name.git“ → „besitzer/name“."""
    t = (text or "").strip()
    if not t:
        return ""
    t = re.sub(r"^(https?://)?(www\.)?github\.com[/:]", "", t, flags=re.I)
    t = re.sub(r"^git@github\.com:", "", t, flags=re.I)
    t = t.split("?")[0].split("#")[0].strip("/")
    t = re.sub(r"\.git$", "", t, flags=re.I)
    teile = t.split("/")
    if len(teile) < 2 or not all(re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", x) for x in teile[:2]) or teile[1] in (".", ".."):
        raise ValueError("Bitte das Repository als „besitzer/name“ oder als GitHub-Link angeben.")
    return f"{teile[0]}/{teile[1]}"


def zweig_pruefen(text):
    t = (text or "").strip() or "main"
    if len(t) > 100 or not re.fullmatch(r"[A-Za-z0-9._/-]+", t) or ".." in t or t.startswith("/") or t.endswith("/"):
        raise ValueError("Ungültiger Zweig-Name.")
    return t


def regel(rel: str):
    """Was ein Update mit dieser Datei (Pfad relativ zum Nova-Ordner, mit /) machen darf: "nie", "fehlt" oder "ja"."""
    p = PurePosixPath(rel)
    teile = p.parts
    name = p.name.lower()
    if not teile or any(t.lower() in NIE_ORDNER for t in teile):
        return "nie"
    if (name in NIE_DATEIEN or name.endswith(".exe")) and len(teile) == 1:
        return "nie"
    if ".bak" in name or name.endswith((".pyc", ".pyo", ".tmp")):
        return "nie"
    if teile[0].lower() in NUR_WENN_FEHLT_ORDNER:
        return "fehlt"
    klein = rel.lower()
    if any(klein.startswith(x) for x in NUR_WENN_FEHLT_PFADE):
        return "fehlt"
    if name in DATEN_NAMEN:
        return "fehlt"
    if p.suffix.lower() in DATEN_ENDUNGEN and name != "config.vorlage.json":
        if len(teile) == 1 or teile[0].lower() in ("wissen", "setup"):
            return "fehlt"
    return "ja"


class Updater:
    def __init__(self, cfg, base: Path, log):
        self.cfg = cfg
        self.base = Path(base)
        self.log = log
        self.ordner = self.base / ".update"
        self.stand_datei = self.ordner / "stand.json"
        self.token_datei = self.base / "github.json"
        self.letzte = None          # Ergebnis der letzten Prüfung
        self.laeuft = False         # gerade Installation / Rücknahme
        self.phase = ""

    # ------------------------------------------------------------ Einstellungen
    def _u(self):
        u = self.cfg.get("update")
        return u if isinstance(u, dict) else {}

    @property
    def repo(self):
        try:
            return repo_normalisieren(self._u().get("repo", "")) or STANDARD_REPO
        except ValueError:
            return STANDARD_REPO

    @property
    def zweig(self):
        try:
            return zweig_pruefen(self._u().get("branch", "main"))
        except ValueError:
            return "main"

    @property
    def auto(self):
        return self._u().get("auto", True) is not False

    def _token(self):
        try:
            t = (json.loads(self.token_datei.read_text(encoding="utf-8")).get("token") or "").strip()
        except (OSError, ValueError, AttributeError):
            t = ""
        return t or os.environ.get("NOVA_GITHUB_TOKEN", "").strip()

    def hat_token(self):
        return bool(self._token())

    def token_setzen(self, token):
        token = (token or "").strip()
        if not token:
            self.token_datei.unlink(missing_ok=True)
            return
        if not re.fullmatch(r"(ghp_|github_pat_|gho_|ghs_)[A-Za-z0-9_]{20,255}", token):
            raise ValueError("Das sieht nicht wie ein GitHub-Zugangsschlüssel aus (beginnt mit ghp_ oder github_pat_).")
        self.token_datei.write_text(json.dumps({"token": token}), encoding="utf-8")

    def stand(self):
        try:
            d = json.loads(self.stand_datei.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _stand_speichern(self, d):
        self.ordner.mkdir(exist_ok=True)
        tmp = self.stand_datei.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.stand_datei)

    def version(self):
        """Installierte Nova-Version (aus der Datei VERSION im Nova-Ordner)."""
        try:
            return version_aus((self.base / "VERSION").read_text(encoding="utf-8"))
        except OSError:
            return None

    def _apps_eintrag(self):
        """Versionsnummer im Windows-Eintrag unter Einstellungen > Apps nachziehen (nur für diese Installation)."""
        v = self.version()
        if sys.platform != "win32" or not v:
            return
        try:
            import winreg
            pfad = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Nova"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, pfad, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
                ort = str(winreg.QueryValueEx(k, "InstallLocation")[0]).rstrip("\\/")
                if os.path.normcase(os.path.abspath(ort)) == os.path.normcase(str(self.base.resolve())):
                    winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, v)
        except OSError:
            pass

    def zustand(self):
        s = self.stand()
        sich = s.get("sicherung")
        return {"version": self.version(), "repo": self.repo, "standard": STANDARD_REPO, "branch": self.zweig, "auto": self.auto,
                "token": self.hat_token(), "stand": {k: s.get(k) for k in ("sha", "datum", "nachricht", "installiert", "repo")},
                "ruecknahme": bool(sich and (self.ordner / "sicherung" / sich).is_dir()),
                "letzte": self.letzte, "laeuft": self.laeuft, "phase": self.phase}

    # ------------------------------------------------------------ GitHub
    def _kopf(self):
        k = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "Nova-Updater"}
        t = self._token()
        if t:
            k["Authorization"] = f"Bearer {t}"
        return k

    @staticmethod
    def _fehler(r, repo):
        if r.status_code == 404:
            return f"Die Nova-Updates auf GitHub ({repo}) sind gerade nicht erreichbar."
        if r.status_code == 422:
            return "Diesen Zweig gibt es in dem Repository nicht – meist heißt er „main“ oder „master“."
        if r.status_code == 401:
            return "GitHub lehnt den Zugangsschlüssel ab – ist er abgelaufen?"
        if r.status_code in (403, 429):
            if r.headers.get("x-ratelimit-remaining") == "0":
                try:
                    bis = datetime.datetime.fromtimestamp(int(r.headers.get("x-ratelimit-reset", "0")))
                    return f"GitHub-Abfragelimit erreicht – wieder ab {bis:%H:%M} Uhr (mit Zugangsschlüssel gibt es mehr)."
                except ValueError:
                    pass
            return "GitHub verweigert den Zugriff (403)."
        try:
            text = r.json().get("message", "")
        except ValueError:
            text = r.text[:200]
        return f"GitHub antwortet mit Fehler {r.status_code}: {text}"

    async def _get(self, c, pfad):
        r = await c.get(API + pfad, headers=self._kopf())
        if r.status_code != 200:
            raise UpdateFehler(self._fehler(r, self.repo))
        return r.json()

    async def _version_holen(self, c, repo, sha):
        """Versionsnummer eines Stands auf GitHub (Datei VERSION) – None, wenn es sie (noch) nicht gibt."""
        try:
            r = await c.get(f"{API}/repos/{repo}/contents/VERSION", params={"ref": sha},
                            headers={**self._kopf(), "Accept": "application/vnd.github.raw"})
            return version_aus(r.text) if r.status_code == 200 else None
        except httpx.HTTPError:
            return None

    async def pruefen(self):
        """Fragt GitHub nach dem neuesten Stand. Gibt ein dict für die Anzeige zurück (auch bei Fehlern)."""
        repo, zweig = self.repo, self.zweig
        jetzt = datetime.datetime.now().isoformat(timespec="seconds")
        if not repo:
            self.letzte = {"ok": False, "zeit": jetzt, "text": "Noch kein GitHub-Repository eingetragen."}
            return self.letzte
        try:
            async with httpx.AsyncClient(timeout=20) as c:
                d = await self._get(c, f"/repos/{repo}/commits/{zweig}")
                sha = d["sha"]
                neu = {"sha": sha, "datum": d["commit"]["committer"]["date"],
                       "nachricht": (d["commit"]["message"] or "").strip().splitlines()[0][:200] if d["commit"]["message"] else ""}
                neu["version"] = await self._version_holen(c, repo, sha)
                lokal = self.version()
                was = f"Update auf Version {neu['version']}" if neu["version"] else "Update"
                s = self.stand()
                alt = s.get("sha") if s.get("repo") == repo else None
                ergebnis = {"ok": True, "zeit": jetzt, "repo": repo, "branch": zweig, "neu": neu, "aenderungen": [],
                            "dateien": None, "bekannt": bool(alt)}
                if alt == sha:
                    ergebnis.update(verfuegbar=False, text=f"Nova {lokal} ist auf dem neuesten Stand." if lokal
                                    else "Nova ist auf dem neuesten Stand.")
                elif alt:
                    try:
                        v = await self._get(c, f"/repos/{repo}/compare/{alt}...{sha}")
                        if v.get("status") == "behind":
                            ergebnis.update(verfuegbar=False, text="Dein Stand ist neuer als der auf GitHub – kein Update nötig.")
                            self.letzte = ergebnis
                            return ergebnis
                        ergebnis["aenderungen"] = [{"sha": x["sha"][:7], "text": (x["commit"]["message"] or "").strip().splitlines()[0][:200],
                                                    "datum": x["commit"]["committer"]["date"]}
                                                   for x in reversed(v.get("commits", [])[-30:])]
                        ergebnis["dateien"] = len(v.get("files", []))
                        n = v.get("ahead_by", len(ergebnis["aenderungen"]))
                        ergebnis.update(verfuegbar=True, text=f"{was} verfügbar ({n} Änderung{'en' if n != 1 else ''}).")
                    except UpdateFehler:   # alter Stand auf GitHub nicht mehr da (z. B. Force-Push)
                        ergebnis.update(verfuegbar=True, text=f"{was} verfügbar.")
                else:
                    ergebnis.update(verfuegbar=True, text=(f"Version {neu['version']}" if neu["version"] else "Neuester Stand") +
                                    " auf GitHub gefunden – dein installierter Stand ist noch unbekannt. "
                                    "Das erste Update gleicht Nova mit GitHub ab (mit Sicherung).")
        except UpdateFehler as e:
            ergebnis = {"ok": False, "zeit": jetzt, "text": str(e)}
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as e:
            ergebnis = {"ok": False, "zeit": jetzt, "text": f"GitHub nicht erreichbar ({type(e).__name__})."}
        self.letzte = ergebnis
        return ergebnis

    async def _zip_laden(self, sha):
        async with httpx.AsyncClient(timeout=httpx.Timeout(30, read=120), follow_redirects=True) as c:
            async with c.stream("GET", f"{API}/repos/{self.repo}/zipball/{sha}", headers=self._kopf()) as r:
                if r.status_code != 200:
                    await r.aread()
                    raise UpdateFehler(self._fehler(r, self.repo))
                puffer = bytearray()
                async for teil in r.aiter_bytes():
                    puffer.extend(teil)
                    if len(puffer) > MAX_ZIP:
                        raise UpdateFehler("Das Update ist größer als 300 MB – abgebrochen.")
        return bytes(puffer)

    # ------------------------------------------------------------ Installieren
    @staticmethod
    def zip_lesen(daten):
        """ZIP von GitHub → {relativer Pfad: Bytes}. Der oberste Ordner (besitzer-name-sha/) fällt weg; unsichere Pfade fliegen raus."""
        try:
            z = zipfile.ZipFile(io.BytesIO(daten))
        except zipfile.BadZipFile:
            raise UpdateFehler("Die heruntergeladene Datei ist kein gültiges ZIP.") from None
        dateien = {}
        for info in z.infolist():
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/")
            teile = [t for t in name.split("/") if t not in ("", ".")]
            if len(teile) < 2 or any(t == ".." or ":" in t for t in teile) or name.startswith("/"):
                continue
            rel = "/".join(teile[1:])
            if info.file_size > 100 * 1024 * 1024:
                continue
            inhalt = z.read(info)
            if rel.lower().endswith((".bat", ".cmd")) and b"\r\n" not in inhalt:
                inhalt = inhalt.replace(b"\n", b"\r\n")   # cmd.exe braucht Windows-Zeilenenden
            dateien[rel] = inhalt
        if not dateien:
            raise UpdateFehler("Das ZIP von GitHub ist leer.")
        return dateien

    def plan(self, dateien):
        """Welche Dateien geschrieben würden: Liste von (rel, art) mit art "neu" oder "ersetzt"."""
        aenderung = []
        for rel, inhalt in sorted(dateien.items()):
            r = regel(rel)
            if r == "nie":
                continue
            ziel = self.base / Path(*rel.split("/"))
            try:
                ziel.resolve().relative_to(self.base.resolve())
            except ValueError:
                continue
            if ziel.exists():
                if r == "fehlt" or ziel.is_dir():
                    continue
                try:
                    if ziel.read_bytes() == inhalt:
                        continue
                except OSError:
                    pass
                aenderung.append((rel, "ersetzt"))
            else:
                aenderung.append((rel, "neu"))
        return aenderung

    @staticmethod
    def syntax_pruefen(dateien, plan):
        fehler = []
        for rel, _ in plan:
            if rel.endswith(".py"):
                try:
                    compile(dateien[rel].decode("utf-8-sig"), rel, "exec", dont_inherit=True)
                except (SyntaxError, UnicodeDecodeError, ValueError) as e:
                    fehler.append(f"{rel}: {getattr(e, 'msg', None) or e} (Zeile {getattr(e, 'lineno', '?')})")
        return fehler

    def _python(self):
        exe = Path(sys.executable)
        if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").exists():
            return exe.parent / "python.exe"
        return exe

    def _pip(self):
        nowin = 0x08000000 if sys.platform == "win32" else 0
        r = subprocess.run([str(self._python()), "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt"],
                           cwd=self.base, capture_output=True, text=True, timeout=1800, creationflags=nowin)
        if r.returncode != 0:
            raus = (r.stderr or r.stdout or "").strip().splitlines()
            return False, (raus[-1] if raus else f"pip-Fehler {r.returncode}")[:300]
        return True, ""

    def _schreiben(self, dateien, plan, sha, neu_info):
        stempel = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        sich = self.ordner / "sicherung" / stempel
        sich.mkdir(parents=True, exist_ok=True)
        alt = self.stand()
        neu_angelegt, ersetzt = [], []
        try:
            for rel, art in plan:
                ziel = self.base / Path(*rel.split("/"))
                if art == "ersetzt":
                    kopie = sich / Path(*rel.split("/"))
                    kopie.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(ziel, kopie)
            for rel, art in plan:
                ziel = self.base / Path(*rel.split("/"))
                ziel.parent.mkdir(parents=True, exist_ok=True)
                tmp = ziel.with_name(ziel.name + ".update-tmp")
                tmp.write_bytes(dateien[rel])
                os.replace(tmp, ziel)
                (neu_angelegt if art == "neu" else ersetzt).append(rel)
        except OSError as e:
            # halb fertig ist schlechter als gar nicht: zurückspielen, was schon geschrieben wurde
            self._zurueckspielen(sich, ersetzt, neu_angelegt)
            shutil.rmtree(sich, ignore_errors=True)
            raise UpdateFehler(f"Konnte {getattr(e, 'filename', '') or 'eine Datei'} nicht schreiben ({e.strerror or e}) – "
                               "nichts geändert.") from None
        info = {"sha_vorher": alt.get("sha"), "repo_vorher": alt.get("repo"), "datum_vorher": alt.get("datum"),
                "nachricht_vorher": alt.get("nachricht"), "neu": neu_angelegt, "ersetzt": ersetzt, "zeit": stempel}
        (sich / "_update.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
        self._stand_speichern({"repo": self.repo, "branch": self.zweig, "sha": sha, "datum": neu_info.get("datum"),
                               "nachricht": neu_info.get("nachricht"), "installiert": datetime.datetime.now().isoformat(timespec="seconds"),
                               "sicherung": stempel})
        self._aufraeumen()
        return neu_angelegt, ersetzt

    def _zurueckspielen(self, sich, ersetzt, neu):
        for rel in ersetzt:
            kopie = sich / Path(*rel.split("/"))
            if kopie.exists():
                ziel = self.base / Path(*rel.split("/"))
                ziel.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(kopie, ziel)
        for rel in neu:
            (self.base / Path(*rel.split("/"))).unlink(missing_ok=True)

    def _aufraeumen(self):
        try:
            alle = sorted(p for p in (self.ordner / "sicherung").iterdir() if p.is_dir())
        except OSError:
            return
        for p in alle[:-SICHERUNGEN_BEHALTEN]:
            shutil.rmtree(p, ignore_errors=True)

    async def installieren(self, melden):
        """Lädt den neuesten Stand und installiert ihn. melden(text) zeigt den Fortschritt. Gibt (neustart_noetig, text) zurück."""
        if self.laeuft:
            raise UpdateFehler("Es läuft schon ein Update.")
        if not self.repo:
            raise UpdateFehler("Trag zuerst ein GitHub-Repository ein.")
        self.laeuft = True
        try:
            self.phase = "Suche neuesten Stand …"
            await melden(self.phase)
            p = await self.pruefen()
            if not p.get("ok"):
                raise UpdateFehler(p.get("text", "Prüfen fehlgeschlagen."))
            if not p.get("verfuegbar"):
                return False, p.get("text", "Kein Update nötig.")
            sha, neu = p["neu"]["sha"], p["neu"]
            self.phase = "Lade Update von GitHub …"
            await melden(self.phase)
            daten = await self._zip_laden(sha)
            self.phase = "Prüfe Dateien …"
            await melden(self.phase)
            dateien = await asyncio.to_thread(self.zip_lesen, daten)
            if "app.py" not in dateien:
                raise UpdateFehler("In diesem Repository fehlt app.py – ist das wirklich Nova? Nichts geändert.")
            plan = await asyncio.to_thread(self.plan, dateien)
            fehler = await asyncio.to_thread(self.syntax_pruefen, dateien, plan)
            if fehler:
                raise UpdateFehler("Das Update enthält fehlerhaften Code – nichts geändert. " + "; ".join(fehler[:3]))
            req_alt = (self.base / "requirements.txt").read_bytes() if (self.base / "requirements.txt").exists() else b""
            if not plan:
                self._stand_speichern({**self.stand(), "repo": self.repo, "branch": self.zweig, "sha": sha,
                                       "datum": neu.get("datum"), "nachricht": neu.get("nachricht"),
                                       "installiert": datetime.datetime.now().isoformat(timespec="seconds")})
                self.letzte = {**p, "verfuegbar": False, "text": "Deine Dateien stimmen schon mit GitHub überein."}
                return False, "Deine Dateien stimmen schon mit GitHub überein – nichts zu tun."
            self.phase = f"Installiere {len(plan)} Datei{'en' if len(plan) != 1 else ''} …"
            await melden(self.phase)
            neu_l, ers_l = await asyncio.to_thread(self._schreiben, dateien, plan, sha, neu)
            pip_text = ""
            if "requirements.txt" in ers_l + neu_l and dateien.get("requirements.txt", b"") != req_alt:
                self.phase = "Installiere neue Python-Pakete (kann ein paar Minuten dauern) …"
                await melden(self.phase)
                ok, fehl = await asyncio.to_thread(self._pip)
                pip_text = "" if ok else f" Achtung: Pakete konnten nicht installiert werden ({fehl})."
            v = self.version()
            await asyncio.to_thread(self._apps_eintrag)
            self.letzte = {**p, "verfuegbar": False, "text": f"Nova {v} ist auf dem neuesten Stand." if v else "Nova ist auf dem neuesten Stand."}
            await self.log(f"Update installiert: {f'Version {v}, ' if v else ''}{self.repo}@{sha[:7]} – {len(ers_l)} ersetzt, {len(neu_l)} neu")
            return True, (f"{f'Version {v}' if v else 'Update'} installiert ({len(ers_l)} Datei{'en' if len(ers_l) != 1 else ''} ersetzt, {len(neu_l)} neu)."
                          + pip_text)
        finally:
            self.laeuft = False
            self.phase = ""

    async def zuruecknehmen(self):
        """Spielt die Sicherung des letzten Updates wieder ein."""
        if self.laeuft:
            raise UpdateFehler("Es läuft gerade ein Update.")
        s = self.stand()
        name = s.get("sicherung")
        sich = self.ordner / "sicherung" / name if name else None
        if not sich or not (sich / "_update.json").exists():
            raise UpdateFehler("Es gibt kein Update, das sich zurücknehmen lässt.")
        self.laeuft = True
        try:
            info = json.loads((sich / "_update.json").read_text(encoding="utf-8"))
            await asyncio.to_thread(self._zurueckspielen, sich, info.get("ersetzt", []), info.get("neu", []))
            self._stand_speichern({"repo": info.get("repo_vorher"), "branch": self.zweig, "sha": info.get("sha_vorher"),
                                   "datum": info.get("datum_vorher"), "nachricht": info.get("nachricht_vorher"),
                                   "installiert": datetime.datetime.now().isoformat(timespec="seconds"), "sicherung": None,
                                   "ausgelassen": s.get("sha")})   # nicht gleich wieder automatisch installieren
            shutil.rmtree(sich, ignore_errors=True)
            self.letzte = None
            await asyncio.to_thread(self._apps_eintrag)
            v = self.version()
            await self.log(f"Update zurückgenommen ({len(info.get('ersetzt', []))} Dateien wiederhergestellt)")
            return (f"Letztes Update zurückgenommen – wieder Version {v}." if v
                    else f"Letztes Update zurückgenommen – {len(info.get('ersetzt', []))} Dateien wiederhergestellt.")
        finally:
            self.laeuft = False


# ------------------------------------------------------------ Neustart
_HELFER = r"""
import socket, subprocess, sys, time
port, exe, cwd, args = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4:]
ende = time.time() + 90
while time.time() < ende:
    with socket.socket() as s:
        s.settimeout(0.5)
        if s.connect_ex(("127.0.0.1", port)) != 0:
            break
    time.sleep(0.5)
time.sleep(1.5)
fl = 0x00000008 | 0x00000200 if sys.platform == "win32" else 0
subprocess.Popen([exe, *args], cwd=cwd, creationflags=fl, close_fds=True)
"""


def neustart_vorbereiten(base: Path, port: int):
    """Startet einen kleinen Helfer, der wartet, bis Nova beendet ist (Port frei), und sie dann neu startet."""
    exe = sys.executable
    args = [str(Path(base) / "app.py"), *[a for a in sys.argv[1:]]]
    fl = 0
    if sys.platform == "win32":
        fl = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_GROUP | NO_WINDOW
    cmd = [exe, "-c", _HELFER, str(port), exe, str(base), *args]
    try:
        subprocess.Popen(cmd, cwd=str(base), creationflags=fl | 0x01000000 if fl else 0, close_fds=True)  # + BREAKAWAY_FROM_JOB
    except OSError:
        subprocess.Popen(cmd, cwd=str(base), creationflags=fl, close_fds=True)
