"""MCP-Server für Nova: Claude (z.B. Claude Code) kann darüber mit Nova zusammenarbeiten.

Start (macht Claude Code selbst, über stdio):  .venv\\Scripts\\python.exe nova_mcp.py
Nova muss laufen (http://127.0.0.1:<port aus config.json>), für die lokalen Modelle auch Ollama.

Werkzeuge:
  nova_status          – läuft Nova, welche Modelle, was tut sie gerade
  nova_fragen          – Nachricht in Novas Chat schicken und ihre Antwort abwarten (Nova benutzt dabei ihre Werkzeuge)
  entwuerfe_liste      – UI-/Code-Entwürfe
  entwurf_lesen        – Datei eines Entwurfs lesen
  entwurf_screenshot   – Entwurf im Browser rendern, Bild + JS-Fehler zurück
  lokal_fragen         – Text-Aufgabe an ein lokales Ollama-Modell (kostet nichts)
  bild_ansehen         – Bild vom lokalen Bildmodell beschreiben/prüfen lassen
  smart_home_geraete   – Geräte und Zustände
  smart_home_schalten  – Gerät an/aus/umschalten
  ui_test_starten / ui_test_ergebnis – Novas UI-Designer-Testlauf (tests/ui_testlauf.py)
Hinweis: Nichts hier gibt Zugangsdaten heraus (config.json-Schlüssel, claude.json bleiben unberührt).
"""
import asyncio
try:   # Zertifikate aus Windows nutzen: Virenscanner (z.B. AVG Web Shield) prüfen HTTPS mit eigenem Zertifikat,
    import truststore   # das nur Windows kennt – sonst scheitern Websuche, Wetter usw. mit CERTIFICATE_VERIFY_FAILED
    truststore.inject_into_ssl()
except Exception:  # noqa: BLE001
    pass
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from mcp.server.mcpserver import Image, MCPServer
from websockets.asyncio.client import connect

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
logging.getLogger("httpx").setLevel(logging.WARNING)
# MCP-Clients starten den Server oft mit schlanker Umgebung – Edge/Chrome-Suche braucht diese Ordner
if sys.platform == "win32":
    for _k, _v in (("ProgramFiles", r"C:\Program Files"), ("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                   ("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))):
        os.environ.setdefault(_k, _v)


def _cfg():
    try:
        return json.loads((BASE / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _nova_url():
    return f"http://127.0.0.1:{_cfg().get('port', 8765)}"


def _ollama_url():
    c = _cfg()
    return (c.get("coding", {}).get("ollama_url") or c.get("llm", {}).get("base_url", "http://localhost:11434/v1")
            ).rstrip("/").removesuffix("/v1")


def _entwurf_ordner():
    out = Path(_cfg().get("coding", {}).get("output_dir", "entwuerfe"))
    return out if out.is_absolute() else BASE / out


_NAME = re.compile(r"^[\w.-]{1,80}$")
_THINK = re.compile(r"<think>.*?</think>", re.S)

mcp = MCPServer(
    "nova",
    instructions=(
        "Nova ist der lokale KI-Assistent des Nutzers (Smart Home, Sprache, FiveM-/Web-UI-Entwürfe) auf diesem PC. "
        "Antworten auf Deutsch. nova_fragen schreibt sichtbar in Novas aktuellen Chat – nur benutzen, wenn Nova selbst "
        "etwas tun soll (z.B. ein UI entwerfen). Für reine Textarbeit lokal_fragen nehmen, für Bildvergleiche bild_ansehen. "
        "Smart-Home-Geräte nur schalten, wenn der Nutzer das will."
    ),
)


async def _ws(nachrichten, sammeln, timeout):
    """Verbindet sich mit Novas Websocket, schickt Nachrichten und gibt Ereignisse an sammeln(), bis es True liefert."""
    url = _nova_url().replace("http", "ws", 1) + "/ws"
    async with connect(url, max_size=None, open_timeout=5) as ws:
        snapshot = json.loads(await ws.recv())
        for n in nachrichten:
            await ws.send(json.dumps(n))
        ende = time.monotonic() + timeout
        while time.monotonic() < ende:
            try:
                roh = await asyncio.wait_for(ws.recv(), timeout=max(0.1, ende - time.monotonic()))
            except asyncio.TimeoutError:
                break
            if sammeln(json.loads(roh)):
                break
        return snapshot


@mcp.tool()
async def nova_status() -> str:
    """Zeigt, ob Nova läuft, welche Modelle sie benutzt und was sie gerade tut."""
    try:
        snap = await _ws([], lambda m: True, 0.2)
    except Exception as e:  # noqa: BLE001
        return f"Nova ist nicht erreichbar ({_nova_url()}): {e}. Bitte Nova starten."
    c = _cfg()
    d = c.get("design", {})
    zeilen = [
        f"Nova läuft ({_nova_url()}), Zustand: {snap.get('state')}",
        f"Chat-Modell: {c.get('llm', {}).get('model')}, Code: {c.get('coding', {}).get('model')}, "
        f"Bildprüfung: {d.get('vision_model', 'qwen3-vl:8b')}",
        f"UI-Entwürfe mit Claude: {'an (' + d.get('claude_model', 'claude-opus-5-5') + ')' if d.get('claude') else 'aus'}",
        "Module: " + ", ".join(f"{k}={v}" for k, v in (snap.get("status") or {}).items()),
        f"Chat-Titel: {snap.get('titel') or '-'}, Nachrichten im Chat: {len(snap.get('chat') or [])}",
    ]
    return "\n".join(zeilen)


@mcp.tool()
async def nova_fragen(nachricht: str, max_sekunden: int = 600) -> str:
    """Schickt eine Nachricht in Novas aktuellen Chat (sichtbar für den Nutzer) und wartet auf ihre Antwort.
    Nova benutzt dabei ihre eigenen Werkzeuge (Smart Home, Recherche, UI-Designer …). UI-Entwürfe dauern Minuten."""
    antworten, entwuerfe = [], []
    letzte = {"t": None}

    def sammeln(m):
        if m.get("type") == "chat" and m.get("role") == "assistant":
            antworten.append(m.get("text", ""))
            letzte["t"] = time.monotonic()
        elif m.get("type") == "code":
            entwuerfe.append({k: m.get(k) for k in ("title", "folder", "summary", "warnings", "abgleich", "version")})
        elif m.get("type") == "state" and m.get("state") == "idle" and antworten:
            return True
        return bool(letzte["t"] and time.monotonic() - letzte["t"] > 3)

    try:
        await _ws([{"type": "text", "text": nachricht[:8000]}], sammeln, max(10, min(int(max_sekunden), 1800)))
    except Exception as e:  # noqa: BLE001
        return f"Nova ist nicht erreichbar: {e}"
    teile = []
    for e in entwuerfe:
        teile.append("ENTWURF: " + json.dumps(e, ensure_ascii=False))
    teile += [f"NOVA: {a}" for a in antworten]
    return "\n\n".join(teile) or f"Keine Antwort von Nova innerhalb von {max_sekunden} s."


@mcp.tool()
def entwuerfe_liste() -> str:
    """Listet Novas Entwürfe (Ordner in entwuerfe/) mit Art und letzter Änderung, neueste zuerst."""
    d = _entwurf_ordner()
    if not d.is_dir():
        return "Noch keine Entwürfe."
    zeilen = []
    for o in sorted((x for x in d.iterdir() if x.is_dir()), key=lambda x: x.stat().st_mtime, reverse=True)[:80]:
        art = (o / ".nova_art").read_text(encoding="utf-8").strip() if (o / ".nova_art").exists() else ""
        ui = "UI" if (o / "html" / "index.html").exists() else "Code"
        zeilen.append(f"{o.name}  [{ui}{', ' + art if art else ''}]  {time.strftime('%Y-%m-%d %H:%M', time.localtime(o.stat().st_mtime))}")
    return "\n".join(zeilen) or "Noch keine Entwürfe."


@mcp.tool()
async def entwurf_lesen(name: str, pfad: str = "") -> str:
    """Liest eine Datei eines Entwurfs (z.B. pfad='html/style.css'). Ohne pfad: Liste der Dateien."""
    if not _NAME.match(name):
        return "Ungültiger Name."
    async with httpx.AsyncClient(timeout=20) as c:
        if not pfad:
            r = await c.get(f"{_nova_url()}/api/entwurf/{name}")
            if r.status_code != 200:
                return f"Entwurf '{name}' nicht gefunden."
            return "\n".join(f"{f['pfad']} ({f['groesse']} B)" for f in r.json()["dateien"])
        r = await c.get(f"{_nova_url()}/api/roh/{name}/{pfad}")
        if r.status_code != 200:
            return f"Datei nicht gefunden: {name}/{pfad}"
        return r.text[:200_000]


@mcp.tool()
async def entwurf_screenshot(name: str, breite: int = 1100, hoehe: int = 900) -> list:
    """Rendert html/index.html eines Entwurfs im Browser (wie Novas Bildprüfung) und gibt Screenshot und Fehler zurück."""
    if not _NAME.match(name):
        return ["Ungültiger Name."]
    from designer import _browser, _screenshot_cdp
    exe = _browser(_cfg().get("design", {}).get("browser", ""))
    if not exe:
        return ["Kein Edge/Chrome gefunden."]
    ziel = Path(tempfile.mkdtemp(prefix="nova_mcp_")) / "shot.png"
    url = f"{_nova_url()}/api/roh/{name}/html/index.html?vorschau=1"
    try:
        _, fehler = await asyncio.to_thread(_screenshot_cdp, exe, url, ziel, f"{max(320, breite)},{max(240, hoehe)}")
    except Exception as e:  # noqa: BLE001
        return [f"Screenshot fehlgeschlagen: {e}"]
    if not ziel.exists():
        return ["Screenshot fehlgeschlagen (kein Bild entstanden)."]
    daten = ziel.read_bytes()
    try:
        ziel.unlink()
        ziel.parent.rmdir()
    except OSError:
        pass
    text = "Fehler/Hinweise: " + "; ".join(fehler) if fehler else "Keine JS-Fehler, keine leeren Knöpfe gefunden."
    return [Image(data=daten, format="png"), text]


async def _ollama(modell, nachrichten, max_token=2000, timeout=600):
    body = {"model": modell, "stream": False, "messages": nachrichten, "think": False,
            "options": {"temperature": 0.2, "num_predict": max_token, "num_ctx": 12288}}
    async with httpx.AsyncClient(timeout=timeout) as c:
        r = await c.post(_ollama_url() + "/api/chat", json=body)
        if r.status_code == 400 and "think" in r.text.lower():
            body.pop("think")
            r = await c.post(_ollama_url() + "/api/chat", json=body)
        if r.status_code == 404:
            return f"Modell '{modell}' ist nicht installiert (ollama pull {modell})."
        r.raise_for_status()
        return _THINK.sub("", r.json()["message"].get("content") or "").strip()


@mcp.tool()
async def lokal_fragen(aufgabe: str, rolle: str = "chat", modell: str = "") -> str:
    """Gibt eine Text-Aufgabe an ein lokales Modell auf diesem PC (kostenlos, privat).
    rolle: 'chat' (Novas Gesprächsmodell) oder 'code' (Novas Coding-Modell); modell überschreibt das."""
    c = _cfg()
    m = modell or (c.get("coding", {}).get("model") if rolle == "code" else c.get("llm", {}).get("model")) or "qwen3:8b"
    try:
        return await _ollama(m, [{"role": "user", "content": aufgabe}], max_token=4000)
    except Exception as e:  # noqa: BLE001
        return f"Ollama nicht erreichbar oder Fehler: {e}"


@mcp.tool()
async def bild_ansehen(pfad: str, frage: str = "Beschreibe das Bild genau.") -> str:
    """Lässt Novas lokales Bildmodell (qwen3-vl) ein Bild ansehen. pfad: absoluter Pfad zu png/jpg auf diesem PC."""
    import base64
    p = Path(pfad)
    if not p.is_file() or p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
        return "Bilddatei nicht gefunden (png/jpg/webp)."
    modell = _cfg().get("design", {}).get("vision_model", "qwen3-vl:8b")
    b64 = base64.b64encode(p.read_bytes()).decode()
    # vorbelegter leerer Denkblock: sonst denkt qwen3-vl minutenlang und liefert nichts (Ollama 0.40)
    try:
        return await _ollama(modell, [{"role": "user", "content": frage, "images": [b64]},
                                      {"role": "assistant", "content": "<think>\n\n</think>\n\n"}], max_token=1500)
    except Exception as e:  # noqa: BLE001
        return f"Bildmodell nicht erreichbar oder Fehler: {e}"


@mcp.tool()
async def smart_home_geraete() -> str:
    """Listet Novas Smart-Home-Geräte mit ID, Raum und Zustand."""
    geraete = {}

    def sammeln(m):
        if m.get("type") == "home":
            geraete["d"] = m
            return True
        return False

    try:
        await _ws([{"type": "home"}], sammeln, 20)
    except Exception as e:  # noqa: BLE001
        return f"Nova ist nicht erreichbar: {e}"
    d = geraete.get("d")
    if not d:
        return "Keine Antwort."
    if d.get("aus"):
        return "Das Smart-Home-Modul ist in Nova ausgeschaltet."
    z = []
    for g in d.get("geraete", []):
        zustand = "an" if g.get("an") else "aus"
        if not g.get("erreichbar", True):
            zustand += " (nicht erreichbar)"
        z.append(f"{g.get('id')}: {g.get('name')} [{g.get('raum') or '-'}, {g.get('art') or '-'}] {zustand}"
                 + (f", {g.get('leistung')} W" if g.get("leistung") is not None else ""))
    return "\n".join(z) or "Keine Geräte."


@mcp.tool()
async def smart_home_schalten(geraet_id: str, an: bool | None = None, helligkeit: int | None = None) -> str:
    """Schaltet ein Smart-Home-Gerät (ID aus smart_home_geraete). an=None schaltet um. Nur auf Wunsch des Nutzers."""
    ergebnis = {}

    def sammeln(m):
        if m.get("type") == "home_geraet" and str(m.get("id")) == str(geraet_id):
            ergebnis["e"] = m
            return True
        return False

    befehl = {"type": "home_set", "id": geraet_id, "an": an, "umschalten": an is None}
    if helligkeit is not None:
        befehl["helligkeit"] = max(1, min(100, int(helligkeit)))
    try:
        await _ws([befehl], sammeln, 20)
    except Exception as e:  # noqa: BLE001
        return f"Nova ist nicht erreichbar: {e}"
    e = ergebnis.get("e")
    if not e:
        return "Keine Rückmeldung – Gerät unbekannt oder Smart Home ausgeschaltet."
    return f"{e.get('name')}: {'an' if e.get('an') else 'aus'}" + ("" if e.get("erreichbar", True) else f" – {e.get('fehler')}")


@mcp.tool()
def ui_test_starten(lauf: str, faelle: str = "") -> str:
    """Startet Novas UI-Designer-Testlauf im Hintergrund (10 Fälle, ca. 30 Min; faelle z.B. '1 3 5' für einzelne).
    Ergebnis später mit ui_test_ergebnis(lauf) abholen. Legt Test-Entwürfe 'uitest_*' an."""
    if not _NAME.match(lauf):
        return "Ungültiger Laufname."
    if not (BASE / "tests" / "ui_testlauf.py").exists():
        return "Das Testprogramm (tests/ui_testlauf.py) ist hier nicht dabei – es liegt nur beim Entwickler."
    nr = [n for n in faelle.split() if n.isdigit()]
    log = BASE / "tests" / "ergebnisse" / f"{lauf}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    py = BASE / ".venv" / "Scripts" / "python.exe"
    with open(log, "w", encoding="utf-8") as f:
        subprocess.Popen([str(py if py.exists() else sys.executable), "-u", str(BASE / "tests" / "ui_testlauf.py"), lauf, *nr],
                         cwd=str(BASE), stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return f"Testlauf '{lauf}' gestartet. Fortschritt: {log}"


@mcp.tool()
def ui_test_ergebnis(lauf: str) -> str:
    """Zeigt Fortschritt bzw. Ergebnis eines UI-Testlaufs."""
    if not _NAME.match(lauf):
        return "Ungültiger Laufname."
    erg = BASE / "tests" / "ergebnisse" / lauf / "ergebnisse.json"
    log = BASE / "tests" / "ergebnisse" / f"{lauf}.log"
    teile = []
    if erg.exists():
        teile.append(erg.read_text(encoding="utf-8")[:30_000])
    if log.exists():
        teile.append("--- Log (Ende) ---\n" + "\n".join(log.read_text(encoding="utf-8", errors="ignore").splitlines()[-25:]))
    return "\n\n".join(teile) or f"Kein Lauf '{lauf}' gefunden."


if __name__ == "__main__":
    mcp.run()
