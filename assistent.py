"""Einrichtungsassistent beim ersten Start: alles, was früher Konsole und Batch-Dateien brauchte.

- Ollama erkennen, bei Bedarf herunterladen und still installieren (ohne Admin-Rechte) und starten
- passendes KI-Modell zur Grafikkarte empfehlen
- Smart-Home-Geräte im Heimnetz suchen (Shelly, Tasmota, Tapo) und mit Name/Raum speichern
- Ordner-Auswahl für die FiveM-Skripte
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

IS_WIN = sys.platform == "win32"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
OLLAMA_SETUP = "https://ollama.com/download/OllamaSetup.exe"


# ------------------------------------------------------------------ Empfehlung
def empfehlung(vram_gb):
    """Modelle passend zum Grafikspeicher (Q4-Größen + Platz für Kontext und Spracherkennung)."""
    v = vram_gb or 0
    if v >= 11:
        return {"chat": "qwen3:14b", "chat_gb": 9.3, "code": "qwen2.5-coder:14b", "code_gb": 9.0, "bild": "qwen3-vl:8b", "bild_gb": 6.1,
                "text": "Deine Grafikkarte schafft das große Allround-Modell – beste Antworten."}
    if v >= 7:
        return {"chat": "qwen3:8b", "chat_gb": 5.2, "code": "qwen2.5-coder:7b", "code_gb": 4.7, "bild": "qwen3-vl:8b", "bild_gb": 6.1,
                "text": "Das mittlere Modell passt gut in deinen Grafikspeicher."}
    if v >= 4:
        return {"chat": "qwen3:4b", "chat_gb": 2.5, "code": "qwen2.5-coder:3b", "code_gb": 1.9, "bild": "qwen3-vl:4b", "bild_gb": 3.3,
                "text": "Ein kleines, schnelles Modell passt in deinen Grafikspeicher."}
    return {"chat": "qwen3:4b", "chat_gb": 2.5, "code": "qwen2.5-coder:3b", "code_gb": 1.9, "bild": "qwen3-vl:4b", "bild_gb": 3.3,
            "text": "Keine passende Grafikkarte gefunden – Nova läuft dann auf dem Prozessor (langsamer). "
                    "Ein kleines Modell ist hier am besten."}


# ------------------------------------------------------------------ Ollama
def ollama_pfad():
    if IS_WIN:
        p = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
        if p.exists():
            return p
    w = shutil.which("ollama")
    return Path(w) if w else None


# Novas Anweisungen + Werkzeuge sind ~9.300 Token lang. Ollama nimmt die Kontextlänge über /v1 nur aus der
# Umgebungsvariable OLLAMA_CONTEXT_LENGTH – ist sie kleiner, kürzt Ollama den Prompt still (Datum/Werkzeuge fehlen).
KONTEXT_VAR = "OLLAMA_CONTEXT_LENGTH"
KONTEXT_MIN = 16384


def _zahl(text):
    try:
        return int(str(text).strip())
    except (TypeError, ValueError):
        return 0


def _env_lesen(wurzel, pfad, name):
    import winreg
    try:
        with winreg.OpenKey(wurzel, pfad) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def ollama_kontext():
    """Kontextlänge, mit der neu gestartete Programme Ollama starten (Benutzer- vor Systemvariable)."""
    if not IS_WIN:
        return _zahl(os.environ.get(KONTEXT_VAR))
    import winreg
    wert = _env_lesen(winreg.HKEY_CURRENT_USER, "Environment", KONTEXT_VAR)
    if wert in (None, ""):
        wert = _env_lesen(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment", KONTEXT_VAR)
    return _zahl(wert)


def ollama_kontext_sichern(mindest=KONTEXT_MIN):
    """Sorgt dafür, dass OLLAMA_CONTEXT_LENGTH mindestens `mindest` ist (Benutzervariable, keine Admin-Rechte).
    Größere Werte des Nutzers bleiben. Gibt True zurück, wenn die Variable geändert wurde."""
    geaendert = False
    if IS_WIN and ollama_kontext() < mindest:
        import ctypes
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            winreg.SetValueEx(k, KONTEXT_VAR, 0, winreg.REG_SZ, str(mindest))
        try:   # Explorer & Co. Bescheid sagen, damit später gestartete Programme den Wert sehen
            ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Environment", 0x0002, 3000, ctypes.byref(ctypes.c_ulong()))
        except Exception:  # noqa: BLE001
            pass
        geaendert = True
    # Ollama, das Nova selbst startet, erbt Novas Umgebung
    if _zahl(os.environ.get(KONTEXT_VAR)) < mindest:
        os.environ[KONTEXT_VAR] = str(max(mindest, ollama_kontext()))
    return geaendert


def _ollama_prozesse():
    import psutil
    for p in psutil.process_iter(["name"]):
        if (p.info.get("name") or "").lower() in ("ollama.exe", "ollama app.exe", "ollama"):
            yield p


def ollama_kontext_laufend():
    """Kontextlänge des laufenden Ollama-Servers aus seiner Umgebung (0 = nicht gesetzt, None = unbekannt)."""
    import psutil
    werte = []
    for p in _ollama_prozesse():
        try:
            if (p.info.get("name") or "").lower() == "ollama app.exe":
                continue
            werte.append(_zahl(p.environ().get(KONTEXT_VAR)))
        except (psutil.Error, OSError):
            continue
    return min(werte) if werte else None


async def ollama_neu_starten(url):
    """Beendet das lokale Ollama und startet es mit Novas Umgebung neu."""
    import psutil
    for p in list(_ollama_prozesse()):
        try:
            p.terminate()
        except psutil.Error:
            pass
    for _ in range(20):
        if not list(_ollama_prozesse()):
            break
        await asyncio.sleep(0.5)
    for p in list(_ollama_prozesse()):
        try:
            p.kill()
        except psutil.Error:
            pass
    await asyncio.sleep(1)
    return ollama_starten() and await ollama_warten(url, 45)


def ollama_starten():
    """Startet die Ollama-App (Taskleiste) bzw. den Server, falls er nicht läuft."""
    exe = ollama_pfad()
    if not exe:
        return False
    try:
        ollama_kontext_sichern()
    except Exception:  # noqa: BLE001
        pass
    app = exe.parent / "ollama app.exe"
    try:
        if app.exists():
            subprocess.Popen([str(app)], cwd=str(exe.parent), creationflags=NOWIN)
        else:
            subprocess.Popen([str(exe), "serve"], cwd=str(exe.parent), creationflags=NOWIN,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


async def ollama_warten(url, sekunden=60):
    ende = time.time() + sekunden
    while time.time() < ende:
        try:
            async with httpx.AsyncClient(timeout=2) as c:
                if (await c.get(url + "/api/version")).status_code == 200:
                    return True
        except Exception:  # noqa: BLE001
            pass
        await asyncio.sleep(1.5)
    return False


async def ollama_installieren(url, melden):
    """Lädt OllamaSetup.exe und installiert still ins Benutzerverzeichnis (keine Admin-Rechte nötig)."""
    if not IS_WIN:
        raise RuntimeError("Die automatische Ollama-Installation gibt es nur unter Windows – siehe ollama.com.")
    ziel = Path(tempfile.gettempdir()) / "OllamaSetup.exe"
    try:   # vor der Installation setzen: das Setup startet Ollama selbst und gibt Novas Umgebung weiter
        ollama_kontext_sichern()
    except Exception:  # noqa: BLE001
        pass
    await melden({"phase": "laden", "prozent": 0, "text": "Lade Ollama herunter …"})
    letzte = 0.0
    async with httpx.AsyncClient(timeout=httpx.Timeout(30, read=120), follow_redirects=True) as c:
        async with c.stream("GET", OLLAMA_SETUP) as r:
            r.raise_for_status()
            gesamt = int(r.headers.get("content-length") or 0)
            n = 0
            with open(ziel, "wb") as f:
                async for teil in r.aiter_bytes(1 << 20):
                    f.write(teil)
                    n += len(teil)
                    if time.time() - letzte > 0.4:
                        letzte = time.time()
                        await melden({"phase": "laden", "prozent": int(100 * n / gesamt) if gesamt else 0,
                                      "text": f"Lade Ollama herunter … {n / 1e6:.0f}" + (f" von {gesamt / 1e6:.0f} MB" if gesamt else " MB")})
    await melden({"phase": "installieren", "prozent": 100, "text": "Installiere Ollama (ca. 1 Minute) …"})
    proc = await asyncio.to_thread(subprocess.run, [str(ziel), "/SP-", "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                                   capture_output=True, timeout=900)
    try:
        ziel.unlink()
    except OSError:
        pass
    if proc.returncode != 0 or not ollama_pfad():
        raise RuntimeError(f"Die Ollama-Installation hat nicht geklappt (Code {proc.returncode}).")
    await melden({"phase": "starten", "prozent": 100, "text": "Starte Ollama …"})
    ollama_starten()
    if not await ollama_warten(url, 90):
        raise RuntimeError("Ollama ist installiert, startet aber nicht. Bitte den PC neu starten.")
    await melden({"phase": "fertig", "prozent": 100, "text": "Ollama läuft."})


# ------------------------------------------------------------------ Smart Home
def _geraete_datei(base: Path):
    return base / "geraete.json"


def geraete_laden(base: Path):
    p = _geraete_datei(base)
    daten = {"tapo_email": "", "tapo_passwort": "", "geraete": []}
    if p.exists():
        try:
            daten.update(json.loads(p.read_text(encoding="utf-8")))
        except ValueError:
            pass
    return daten


async def geraete_suchen(base: Path, tapo_email="", tapo_passwort="", melden=None):
    """Sucht Shelly/Tasmota (HTTP im /24-Netz) und – mit Anmeldedaten – Tapo. Markiert bekannte Geräte."""
    sys.path.insert(0, str(base))
    import setup_geraete as sg
    netz, ip = sg.eigenes_netz()
    if melden:
        await melden({"text": f"Durchsuche dein Heimnetz {netz} (ca. 20 Sekunden) …"})
    gefunden = await sg.scan_http(netz, ip)
    if tapo_email:
        if melden:
            await melden({"text": "Suche Tapo-Geräte …"})
        gefunden += await sg.scan_tapo(tapo_email, tapo_passwort)
    daten = geraete_laden(base)
    bekannt = {(g.get("typ"), g.get("host"), g.get("id")): g for g in daten["geraete"]}
    out = []
    for g in gefunden:
        b = bekannt.get((g["typ"], g["host"], g.get("id")))
        g.setdefault("art", "licht" if g.get("dimmbar") else "steckdose")
        out.append({**g, "raum": (b or {}).get("raum", ""), "name": (b or {}).get("name", g["name"]), "bekannt": bool(b)})
    return {"netz": str(netz), "geraete": out, "anzahl_bekannt": len(daten["geraete"])}


def geraete_speichern(base: Path, auswahl, tapo_email="", tapo_passwort=""):
    """Übernimmt die ausgewählten Geräte (neue anhängen, bekannte aktualisieren)."""
    daten = geraete_laden(base)
    if tapo_email:
        daten["tapo_email"], daten["tapo_passwort"] = tapo_email, tapo_passwort
    index = {(g.get("typ"), g.get("host"), g.get("id")): g for g in daten["geraete"]}
    neu = 0
    for a in auswahl:
        if not isinstance(a, dict) or not a.get("typ") or not a.get("host"):
            continue
        name = str(a.get("name") or "").strip()[:60] or a["host"]
        raum = str(a.get("raum") or "").strip()[:40]
        art = a.get("art") if a.get("art") in ("licht", "steckdose", "schalter", "messgeraet") else "steckdose"
        schl = (a["typ"], a["host"], a.get("id"))
        if schl in index:
            g = index[schl]
            if g.get("name") != name:
                g.setdefault("aliases", [])
                if g.get("name") and g["name"] not in g["aliases"]:
                    g["aliases"].append(g["name"])
            g.update(name=name, raum=raum, art=art)
        else:
            erlaubt = {k: a[k] for k in ("typ", "host", "id", "key", "version", "modell", "dimmbar") if k in a}
            daten["geraete"].append({**erlaubt, "name": name, "raum": raum, "art": art, "aliases": []})
            neu += 1
    p = _geraete_datei(base)
    if p.exists():
        shutil.copyfile(p, p.with_suffix(".json.bak"))
    p.write_text(json.dumps(daten, indent=2, ensure_ascii=False), encoding="utf-8")
    return neu, len(daten["geraete"])


# ------------------------------------------------------------------ Ordnerwahl
def ordner_waehlen(webview_modul, start=""):
    """Windows-Ordnerdialog über pywebview (nur im Jarvis-Fenster, nicht im Browser)."""
    if webview_modul is None or not getattr(webview_modul, "windows", None):
        return None
    art = getattr(getattr(webview_modul, "FileDialog", None), "FOLDER", None)
    if art is None:
        art = getattr(webview_modul, "FOLDER_DIALOG", 20)
    res = webview_modul.windows[0].create_file_dialog(art, directory=start or "")
    if not res:
        return None
    return res[0] if isinstance(res, (list, tuple)) else str(res)
