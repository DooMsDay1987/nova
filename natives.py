"""FiveM-Natives nachschlagen – findet erfundene oder auf der falschen Seite benutzte Funktionen.

Lädt die offizielle Natives-Liste (runtime.fivem.net) einmal herunter und speichert eine kompakte
Fassung in wissen/cache/natives.json (alle 14 Tage aktualisiert). Ohne Internet: Prüfung entfällt.
"""
import difflib
import json
import re
import time
import urllib.request
from pathlib import Path

QUELLEN = {"gta": "https://runtime.fivem.net/doc/natives.json",
           "cfx": "https://runtime.fivem.net/doc/natives_cfx.json"}

# Funktionen der Lua-Laufzeit, die nicht in der Natives-Liste stehen
LAUFZEIT = {
    "CreateThread", "Wait", "SetTimeout", "ClearTimeout", "RegisterNetEvent", "RegisterServerEvent", "AddEventHandler",
    "RemoveEventHandler", "TriggerEvent", "TriggerServerEvent", "TriggerClientEvent", "TriggerLatentServerEvent",
    "TriggerLatentClientEvent", "RegisterNUICallback", "PerformHttpRequest", "Player", "Entity", "LocalPlayer",
    "GlobalState", "AddStateBagChangeHandler", "RemoveStateBagChangeHandler", "SetInterval", "ClearInterval",
    "Await", "IsDuplicityVersion", "NewPromise", "Citizen", "MumbleSetVolumeOverrideByServerId",
}
CALL_RE = re.compile(r"(?<![\w.:])([A-Z][A-Za-z0-9_]*)\s*\(")
DEF_RE = re.compile(r"(?:function\s+([A-Za-z_][\w]*)\s*\(|(?:local\s+)?([A-Za-z_][\w]*)\s*=\s*function\b|local\s+function\s+([A-Za-z_]\w*))")


def lua_name(native):
    """GET_ENTITY_COORDS -> GetEntityCoords"""
    return "".join(t.capitalize() for t in native.strip("_").lower().split("_") if t)


def _strip(c):
    c = re.sub(r"--\[\[.*?\]\]", "", c, flags=re.S)
    c = re.sub(r"--[^\n]*", "", c)
    c = re.sub(r"\[\[.*?\]\]", "''", c, flags=re.S)
    return re.sub(r"\"(\\.|[^\"\\\n])*\"|'(\\.|[^'\\\n])*'", "''", c)


def _seite(pfad):
    p = pfad.lower()
    if p.startswith("client") or "/client" in p or p.startswith("cl_") or "/cl_" in p:
        return "client"
    if p.startswith("server") or "/server" in p or p.startswith("sv_") or "/sv_" in p:
        return "server"
    return None


class Natives:
    def __init__(self, cache_dir: Path, log=print):
        self.datei = cache_dir / "natives.json"
        self.log = log
        self.client, self.server, self.sig = set(), set(), {}
        self.laden()

    @property
    def bereit(self):
        return bool(self.client)

    def laden(self):
        if not self.datei.exists():
            return False
        try:
            d = json.loads(self.datei.read_text(encoding="utf-8"))
            self.client, self.server, self.sig = set(d["client"]), set(d["server"]), d.get("sig", {})
            return True
        except Exception as e:  # noqa: BLE001
            self.log(f"Natives-Cache defekt: {e}")
            return False

    @staticmethod
    def aufbereiten(gta: dict, cfx: dict):
        client, server, sig = set(), set(), {}

        def eintragen(nat, seiten):
            name = nat.get("name") or ""
            if not name or name.startswith("_0x") or name.startswith("0x"):
                return
            ln = lua_name(name)
            params = ", ".join(p.get("name", "") for p in nat.get("params", []))
            res = nat.get("results") or "void"
            s = f"{ln}({params}) -> {res}"
            for n in {ln} | {lua_name(a) for a in nat.get("aliases", []) or [] if isinstance(a, str)}:
                if "client" in seiten:
                    client.add(n)
                if "server" in seiten:
                    server.add(n)
                sig.setdefault(n, s)

        for ns in gta.values():
            for nat in ns.values():
                eintragen(nat, {"client"})
        for ns in cfx.values():
            for nat in ns.values():
                api = (nat.get("apiset") or "shared").lower()
                eintragen(nat, {"client", "server"} if api == "shared" else {api})
        return {"client": sorted(client), "server": sorted(server), "sig": sig, "stand": int(time.time())}

    def aktualisieren(self, max_alter_tage=14):
        """Lädt die Liste neu, wenn sie fehlt oder älter als max_alter_tage ist (im Hintergrund aufrufen)."""
        if self.datei.exists() and time.time() - self.datei.stat().st_mtime < max_alter_tage * 86400 and self.bereit:
            return False
        try:
            daten = {}
            for k, url in QUELLEN.items():
                req = urllib.request.Request(url, headers={"User-Agent": "Jarvis-FiveM-Helper"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    daten[k] = json.loads(r.read().decode("utf-8"))
            kompakt = self.aufbereiten(daten["gta"], daten["cfx"])
            self.datei.parent.mkdir(parents=True, exist_ok=True)
            self.datei.write_text(json.dumps(kompakt, separators=(",", ":")), encoding="utf-8")
            self.laden()
            self.log(f"FiveM-Natives aktualisiert: {len(self.client)} Client, {len(self.server)} Server")
            return True
        except Exception as e:  # noqa: BLE001
            self.log(f"FiveM-Natives konnten nicht geladen werden ({e.__class__.__name__}) – Prüfung entfällt")
            return False

    def vorschlaege(self, name, n=3):
        return difflib.get_close_matches(name, list(self.client | self.server), n=n, cutoff=0.72)

    def pruefen(self, files: dict):
        """Liefert Warnungen für unbekannte Natives und Natives auf der falschen Seite."""
        if not self.bereit:
            return []
        definiert = set()
        for p, c in files.items():
            if p.endswith(".lua"):
                for m in DEF_RE.finditer(c):
                    definiert.add(next(g for g in m.groups() if g))
        warn, gemeldet = [], set()
        for p, raw in files.items():
            if not p.endswith(".lua") or p.lower().endswith(("fxmanifest.lua", "__resource.lua")):
                continue
            seite = _seite(p)
            for name in dict.fromkeys(CALL_RE.findall(_strip(raw))):
                if name in LAUFZEIT or name in definiert or name.startswith("N_0x") or name in gemeldet:
                    continue
                bekannt_c, bekannt_s = name in self.client, name in self.server
                if not bekannt_c and not bekannt_s:
                    gemeldet.add(name)
                    vs = self.vorschlaege(name)
                    tipp = (" Meintest du: " + ", ".join(f"{v} – {self.sig.get(v, v)}" for v in vs)) if vs else ""
                    warn.append(f"{p}: Native '{name}' gibt es in FiveM nicht (offizielle Natives-Liste).{tipp}")
                elif seite == "server" and not bekannt_s:
                    gemeldet.add(name)
                    warn.append(f"{p}: '{name}' gibt es nur im Client, nicht auf dem Server.")
                elif seite == "client" and not bekannt_c:
                    gemeldet.add(name)
                    warn.append(f"{p}: '{name}' gibt es nur auf dem Server, nicht im Client.")
                if len(warn) >= 8:
                    return warn
        return warn

    def signatur(self, name):
        return self.sig.get(name)

    def suchen(self, begriffe, n=12, seite=None):
        """Sucht Natives nach englischen Wortteilen, z.B. 'vehicle door lock'."""
        if not self.bereit:
            return []
        teile = [t for t in re.split(r"[^a-z0-9]+", begriffe.lower()) if len(t) > 1]
        if not teile:
            return []
        pool = self.client | self.server if not seite else (self.client if seite == "client" else self.server)
        bewertet = []
        for name in pool:
            low = name.lower()
            treffer = sum(1 for t in teile if t in low)
            if treffer:
                bewertet.append((-treffer, len(name), name))
        bewertet.sort()
        out = []
        for _, _, name in bewertet[:n]:
            wo = "beide" if name in self.client and name in self.server else ("client" if name in self.client else "server")
            out.append(f"{self.sig.get(name, name)}  [{wo}]")
        return out
