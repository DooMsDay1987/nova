"""Server-Handbuch: liest die eigenen Resourcen (resources_dir) und merkt sich pro Resource,
was sie anbietet – Events, Exports, Befehle, Callbacks, Config-Werte, SQL-Tabellen, Items, Jobs.

Nur lesen, nichts ausführen. Das Ergebnis liegt zusätzlich lesbar in wissen/cache/server_handbuch.md.
Neu aufgebaut wird automatisch, sobald sich eine .lua/.sql-Datei ändert (Prüfung höchstens alle 2 Minuten).
"""
import re
import threading
import time
from pathlib import Path

SKIP_TEILE = {"node_modules", ".git", "stream", "html", "web", "ui", "nui", "dist", "build", "locales_backup"}
MAX_DATEI = 400_000
GENERISCHE_EVENTS = {"playerdropped", "onresourcestart", "onresourcestop", "onclientresourcestart", "playerconnecting",
                     "chat:addsuggestion", "chat:removesuggestion", "baseevents:onplayerdied", "gameeventtriggered"}

_q = r"""['"]([^'"\n]{2,80})['"]"""
RE = {
    "events": re.compile(r"\b(?:RegisterNetEvent|RegisterServerEvent|AddEventHandler)\s*\(\s*" + _q),
    "sendet": re.compile(r"\b(TriggerServerEvent|TriggerClientEvent|TriggerEvent|TriggerLatentClientEvent)\s*\(\s*" + _q),
    "exports": re.compile(r"\bexports\s*\(\s*" + _q),
    "nutzt": re.compile(r"\bexports\s*(?:\[\s*['\"]([\w\-.]+)['\"]\s*\]|\.([\w\-]+))\s*:\s*(\w+)"),
    "callbacks": re.compile(r"\b(?:ESX\.RegisterServerCallback|lib\.callback\.register)\s*\(\s*" + _q),
    "befehle": re.compile(r"\b(?:RegisterCommand|ESX\.RegisterCommand|lib\.addCommand)\s*\(\s*(?:\{\s*)?" + _q +
                          r"(?:\s*,\s*(?:\{[^}]*?)?['\"](\w+)['\"])?"),
    "tasten": re.compile(r"\bRegisterKeyMapping\s*\(\s*" + _q + r"\s*,\s*" + _q +
                         r"\s*,\s*['\"]\w+['\"]\s*,\s*(['\"][^'\"\n]*['\"]|Config\.\w+)"),
    "nui": re.compile(r"\bRegisterNUICallback\s*\(\s*" + _q),
    "items": re.compile(r"\b(?:addInventoryItem|removeInventoryItem|getInventoryItem|canCarryItem|RegisterUsableItem|"
                        r"AddItem|RemoveItem|GetItemTotalAmount)\s*\(\s*(?:[\w.]+\s*,\s*)?['\"]([\w\-]{2,40})['\"]"),
    "jobs": re.compile(r"\bjob\.name\s*[=~]=\s*['\"](\w+)['\"]|\b(?:Job|JobName|job)\s*=\s*['\"](\w{3,30})['\"]"),
    "config": re.compile(r"^\s*Config\.(\w+)\s*=\s*(.{0,70})", re.M),
    "tabellen_neu": re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?`?(\w+)`?\s*\(([\s\S]*?)\)\s*(?:ENGINE|;|$)", re.I),
    "tabellen": re.compile(r"(?:\bFROM|\bINTO|\bJOIN|(?<!KEY )\bUPDATE|\bALTER\s+TABLE)\s+`?([a-z][\w]{2,40})`?", re.I),
    "texte": re.compile(r"(?:showNotification|ShowNotification|lib\.notify|title|description|label|help|text)\s*[=(:]\s*"
                        r"\(?\s*['\"]([^'\"\n]{12,90})['\"]"),
}
SQL_WOERTER = {"select", "where", "values", "set", "the", "dual", "table", "information_schema", "and", "with"}
STOPP = {"wie", "was", "wer", "wo", "welche", "welcher", "welches", "ich", "mit", "der", "die", "das", "den", "dem",
         "ein", "eine", "einen", "und", "oder", "gibt", "ist", "sind", "von", "für", "auf", "mir", "meine", "meinem",
         "meinen", "mein", "script", "scripts", "resource", "resourcen", "ressource", "server", "hat", "haben", "wird",
         "werden", "kann", "nutzt", "benutzt", "verwendet", "steht", "dort", "darin", "drin", "es", "im", "in", "zu",
         "narco", "nova", "bitte", "mal", "alle", "eigentlich", "genau", "gespeichert", "speichert"}
SYNONYME = {"befehl": "befehle", "befehle": "befehle", "command": "befehle", "commands": "befehle",
            "event": "events", "events": "events", "export": "exports", "exports": "exports",
            "tabelle": "tabellen", "tabellen": "tabellen", "datenbank": "tabellen", "sql": "tabellen",
            "callback": "callbacks", "callbacks": "callbacks", "taste": "tasten", "tasten": "tasten",
            "item": "items", "items": "items", "config": "config", "einstellung": "config", "job": "jobs"}


def _norm(t):
    return (t or "").lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")


def _side(rel):
    r = rel.lower()
    if "server" in r or r.startswith("sv_") or "/sv_" in r:
        return "server"
    if "client" in r or r.startswith("cl_") or "/cl_" in r:
        return "client"
    return "shared"


def _uniq(seq, n=None):
    out, seen = [], set()
    for x in seq:
        if x and x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out[:n] if n else out


class ServerHandbuch:
    def __init__(self, base: Path, root_fn, log=print):
        self.base = Path(base)
        self.root_fn = root_fn          # liefert den aktuellen resources_dir (Einstellung kann sich ändern)
        self.log = log
        self.res = {}                   # name -> Daten
        self.signatur = None
        self.geprueft = 0.0
        self.stand = None
        self.lock = threading.Lock()

    # ------------------------------------------------------------------ Ordner finden
    def wurzel(self):
        r = self.root_fn() if callable(self.root_fn) else self.root_fn
        if not r:
            return None
        p = Path(r)
        if p.exists():
            return p
        # Häufiger Stolperstein: Ordner heißt "[mein-ordner]", eingetragen ist "mein-ordner" (oder umgekehrt)
        alt = p.parent / (p.name.strip("[]") if p.name.startswith("[") else f"[{p.name}]")
        return alt if alt.exists() else None

    def _dateien(self, root):
        out = []
        for p in root.rglob("*"):
            if p.suffix.lower() not in (".lua", ".sql") or not p.is_file():
                continue
            rel = p.relative_to(root)
            if any(t.lower() in SKIP_TEILE for t in rel.parts[1:-1]):
                continue
            out.append((p, rel))
            if len(out) >= 4000:
                break
        return out

    # ------------------------------------------------------------------ Aufbauen
    def aktuell(self, erzwingen=False):
        """Baut neu, wenn sich etwas geändert hat. Liefert die Anzahl Resourcen."""
        with self.lock:
            if not erzwingen and self.res and time.time() - self.geprueft < 120:
                return len(self.res)
            root = self.wurzel()
            self.geprueft = time.time()
            if not root:
                self.res = {}
                return 0
            dateien = self._dateien(root)
            sig = (str(root), len(dateien), round(sum(p.stat().st_mtime for p, _ in dateien)))
            if not erzwingen and sig == self.signatur and self.res:
                return len(self.res)
            t0 = time.time()
            self.res = self._scannen(root, dateien)
            self.signatur, self.stand = sig, time.strftime("%d.%m.%Y %H:%M")
            self._schreiben()
            self.log(f"Server-Handbuch: {len(self.res)} Resourcen aus {root} gelesen ({time.time() - t0:.1f} s)")
            return len(self.res)

    def _scannen(self, root, dateien):
        gruppen = {}
        for p, rel in dateien:
            if len(rel.parts) < 2:
                continue
            gruppen.setdefault(rel.parts[0], []).append((p, "/".join(rel.parts[1:])))
        # Ordner wie [jobs]/narco_x eine Ebene tiefer auflösen
        res = {}
        for name, files in gruppen.items():
            if name.startswith("[") and not any(f[1].lower() == "fxmanifest.lua" for f in files):
                unter = {}
                for p, rel in files:
                    teile = rel.split("/")
                    if len(teile) >= 2:
                        unter.setdefault(teile[0], []).append((p, "/".join(teile[1:])))
                for un, uf in unter.items():
                    res[un] = self._resource(un, uf)
            else:
                res[name] = self._resource(name, files)
        return {k: v for k, v in sorted(res.items(), key=lambda kv: kv[0].lower()) if v}

    def _resource(self, name, files):
        d = {"name": name, "beschreibung": "", "version": "", "abhaengig": [], "nui": False, "dateien": [],
             "events": {"server": [], "client": [], "shared": []}, "sendet": [], "exports": [], "nutzt": [],
             "callbacks": [], "befehle": [], "tasten": [], "nui_callbacks": [], "items": [], "jobs": [],
             "config": [], "tabellen": {}, "tabellen_genutzt": [], "texte": []}
        for p, rel in files:
            try:
                if p.stat().st_size > MAX_DATEI:
                    continue
                txt = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            d["dateien"].append(rel)
            low = rel.lower()
            if low == "fxmanifest.lua" or low == "__resource.lua":
                m = re.search(r"^\s*description\s+['\"]([^'\"]+)", txt, re.M)
                d["beschreibung"] = m.group(1).strip() if m else ""
                m = re.search(r"^\s*version\s+['\"]([^'\"]+)", txt, re.M)
                d["version"] = m.group(1) if m else ""
                d["nui"] = bool(re.search(r"^\s*ui_page\b", txt, re.M))
                m = re.search(r"dependencies\s*\{([^}]*)\}", txt)
                if m:
                    d["abhaengig"] = re.findall(r"['\"]([^'\"]+)['\"]", m.group(1))
                d["abhaengig"] += re.findall(r"^\s*dependency\s+['\"]([^'\"]+)", txt, re.M)
                continue
            if low.endswith(".sql"):
                for t, spalten in RE["tabellen_neu"].findall(txt):
                    cols = [c for c in re.findall(r"^\s*`?(\w+)`?\s+[a-zA-Z]", spalten, re.M)
                            if c.upper() not in ("PRIMARY", "KEY", "UNIQUE", "INDEX", "CONSTRAINT", "FOREIGN")]
                    d["tabellen"].setdefault(t, cols[:14])
                for t in RE["tabellen"].findall(txt):
                    if t.lower() not in SQL_WOERTER:
                        d["tabellen_genutzt"].append(t)
                continue
            seite = _side(rel)
            # Kommentare entfernen (-- … und --[[ … ]]) – sonst landen auskommentierte Events im Handbuch
            code = re.sub(r"--\[(=*)\[[\s\S]*?\]\1\]", "", txt)
            code = re.sub(r"--[^\n]*", "", code)
            d["events"][seite] += RE["events"].findall(code)
            d["sendet"] += [f"{e}" for _, e in RE["sendet"].findall(code)]
            d["exports"] += RE["exports"].findall(code)
            d["nutzt"] += [f"{a or b}:{fn}" for a, b, fn in RE["nutzt"].findall(code)]
            d["callbacks"] += RE["callbacks"].findall(code)
            d["befehle"] += [f"/{c}" + (f" (nur {g})" if g in ("admin", "superadmin", "mod", "moderator") else "")
                             for c, g in RE["befehle"].findall(code)]
            d["_cfg_befehle"] = d.get("_cfg_befehle", []) + re.findall(
                r"\b(?:RegisterCommand|ESX\.RegisterCommand|lib\.addCommand)\s*\(\s*Config\.(\w+)", code)
            d["tasten"] += RE["tasten"].findall(code)
            d["nui_callbacks"] += RE["nui"].findall(code)
            d["items"] += RE["items"].findall(code)
            d["jobs"] += [a or b for a, b in RE["jobs"].findall(code)]
            if low.startswith("config") or "/config" in low or low.startswith("shared/config"):
                d["config"] += [f"{k} = {v.strip().rstrip(',')}" if v.strip()[:1] not in ("{", "") else k
                                for k, v in RE["config"].findall(code)]
            for t in RE["tabellen"].findall(code):
                if t.lower() not in SQL_WOERTER:
                    d["tabellen_genutzt"].append(t)
            d["texte"] += RE["texte"].findall(code)
        if not d["dateien"]:
            return None
        werte = {}
        for z in d["config"]:
            k, _, v = z.partition(" = ")
            werte[k] = v.strip().strip("'\"")
        for k in d.pop("_cfg_befehle", []):
            if werte.get(k):
                d["befehle"].append(f"/{werte[k]} (aus Config.{k})")
        tasten = []
        for c, b, t in d["tasten"]:
            if t.startswith("Config."):
                t = werte.get(t[7:]) or t
            tasten.append(f"{t.strip(chr(39) + chr(34)) or 'frei wählbar'} → /{c} ({b})")
        d["tasten"] = _uniq(tasten)
        for k in ("sendet", "exports", "nutzt", "callbacks", "befehle", "nui_callbacks", "items", "jobs",
                  "config", "tabellen_genutzt", "texte", "abhaengig"):
            d[k] = _uniq(d[k])
        for s in d["events"]:
            d["events"][s] = _uniq(e for e in d["events"][s] if e.lower() not in GENERISCHE_EVENTS)
        d["tabellen_genutzt"] = [t for t in d["tabellen_genutzt"] if t not in d["tabellen"]]
        # nur Texte, die wie Sätze für Spieler aussehen
        d["texte"] = [t for t in d["texte"] if " " in t and not t.startswith(("http", "nui://", "@"))][:8]
        d["jobs"] = [j for j in d["jobs"] if j.lower() not in ("name", "label", "grade")][:10]
        return d

    # ------------------------------------------------------------------ Ausgabe
    @staticmethod
    def block(d, kurz=False):
        z = [f"### {d['name']}" + (f" (v{d['version']})" if d["version"] else "")]
        if d["beschreibung"]:
            z.append(f"Beschreibung: {d['beschreibung']}")
        z.append(f"Dateien: {', '.join(d['dateien'][:12])}" + (" …" if len(d["dateien"]) > 12 else "")
                 + (" | hat eine NUI (ui_page)" if d["nui"] else ""))
        lim = 12 if kurz else 40

        def zeile(titel, werte):
            if werte:
                z.append(f"{titel}: {', '.join(werte[:lim])}" + (f" … (+{len(werte) - lim})" if len(werte) > lim else ""))
        zeile("Abhängigkeiten", d["abhaengig"])
        zeile("Server-Events (empfängt)", d["events"]["server"])
        zeile("Client-Events (empfängt)", d["events"]["client"])
        zeile("Shared-Events (empfängt)", d["events"]["shared"])
        zeile("Löst Events aus", d["sendet"])
        zeile("Exports (bietet an)", d["exports"])
        zeile("Nutzt Exports anderer Resourcen", d["nutzt"])
        zeile("Server-Callbacks", d["callbacks"])
        zeile("Befehle", d["befehle"])
        zeile("Tasten", d["tasten"])
        zeile("NUI-Callbacks", d["nui_callbacks"])
        zeile("Items", d["items"])
        zeile("Jobs", d["jobs"])
        for t, cols in d["tabellen"].items():
            z.append(f"SQL-Tabelle {t}" + (f" (Spalten: {', '.join(cols)})" if cols else ""))
        zeile("Liest/schreibt außerdem Tabellen", d["tabellen_genutzt"])
        zeile("Config", d["config"])
        if not kurz:
            zeile("Texte im Spiel", [f"\"{t}\"" for t in d["texte"]])
        return "\n".join(z)

    def _schreiben(self):
        try:
            ziel = self.base / "wissen" / "cache"
            ziel.mkdir(parents=True, exist_ok=True)
            kopf = (f"# Server-Handbuch (automatisch aus deinen Resourcen erstellt, Stand {self.stand})\n\n"
                    "Diese Datei wird bei jeder Änderung neu geschrieben – bitte nicht von Hand bearbeiten.\n\n")
            (ziel / "server_handbuch.md").write_text(
                kopf + "\n\n".join(self.block(d) for d in self.res.values()) + "\n", encoding="utf-8")
        except OSError as e:
            self.log(f"Server-Handbuch nicht gespeichert: {e}")

    def uebersicht(self):
        return "\n".join(f"- {d['name']}" + (f": {d['beschreibung'][:110]}" if d["beschreibung"] else "")
                         for d in self.res.values())

    # ------------------------------------------------------------------ Suchen
    def namen_in(self, text):
        """Resource-Namen, die im Text vorkommen (exakt oder als Namensteil: 'weste' → narco_weste)."""
        t = (text or "").lower()
        exakt = [n for n in self.res if re.search(rf"(?<![\w-]){re.escape(n.lower())}(?![\w-])", t)]
        if exakt:
            return exakt
        woerter = {_norm(w) for w in re.findall(r"[a-zäöüß0-9]{3,}", t)} - STOPP
        treffer = []
        for n in self.res:
            teile = [x for x in re.split(r"[_.\-]", n.lower()) if len(x) >= 3 and x not in ("narco", "esx", "nn")]
            for w in woerter:
                # ganze Wortteile oder ein 7-Zeichen-Stamm – „schreib“ passte sonst über „schre“ auf narco_schreinerei
                if any(w == x or (len(w) >= 5 and len(x) >= 5 and (w.startswith(x) or x.startswith(w)
                                                                 or (len(w) >= 7 and x.startswith(w[:7]))))
                       for x in teile):
                    treffer.append(n)
                    break
        return treffer

    def suchen(self, frage, budget=7000):
        if not self.aktuell():
            if not self.wurzel():
                return ("Kein Resources-Ordner gefunden. Trage ihn unter Einstellungen › Coding (resources_dir) ein "
                        "– dann kann ich deine Scripts lesen.")
            return "Im Resources-Ordner wurden keine Lua-Dateien gefunden."
        f = (frage or "").lower()
        namen = self.namen_in(f)
        woerter = set(re.findall(r"[a-zäöüß0-9_:]{3,}", f)) - STOPP
        felder = {SYNONYME[w] for w in woerter if w in SYNONYME}
        bewertet = []
        for n, d in self.res.items():
            s = 20 if n in namen else 0
            text = self.block(d).lower()
            for w in woerter:
                if w in SYNONYME:
                    continue
                if w in text:
                    s += 3 if len(w) >= 6 else 1
            if s:
                bewertet.append((s, n))
        bewertet.sort(key=lambda x: -x[0])
        if not bewertet:
            return ("Keine Resource passt direkt zur Frage. Diese Resourcen gibt es auf dem Server:\n"
                    + self.uebersicht()[:budget])
        oben = [n for s, n in bewertet if s >= bewertet[0][0] * 0.5][:3 if not namen else max(1, min(3, len(namen)))]
        teile, rest = [], budget
        for n in oben:
            b = self.block(self.res[n], kurz=len(oben) > 1)
            if felder and len(oben) == 1:
                b = self._fokus(b, felder)
            teile.append(b[:rest])
            rest -= len(teile[-1])
            if rest < 400:
                break
        kopf = (f"Aus deinen eigenen Resourcen gelesen (Server-Handbuch, Stand {self.stand}). Nur diese Angaben "
                "verwenden, nichts dazuerfinden; fehlt etwas, sag das und schlage code_suchen vor.\n\n")
        if not namen and len(bewertet) > len(oben):
            andere = ", ".join(n for _, n in bewertet[len(oben):len(oben) + 6])
            teile.append(f"Weitere evtl. passende Resourcen: {andere}")
        return kopf + "\n\n".join(teile)

    @staticmethod
    def _fokus(block, felder):
        """Bei 'Welche Events hat …' die passenden Zeilen nach oben, den Rest danach."""
        schl = {"events": ("events", "löst events"), "exports": ("exports",), "befehle": ("befehle", "tasten"),
                "tabellen": ("sql-tabelle", "tabellen"), "callbacks": ("callbacks",), "tasten": ("tasten",),
                "items": ("items",), "config": ("config",), "jobs": ("jobs",)}
        zeilen = block.split("\n")
        kopf, rest = zeilen[:2], zeilen[2:]
        wichtig = [z for z in rest if any(k in z.lower().split(":")[0] for f in felder for k in schl.get(f, ()))]
        return "\n".join(kopf + wichtig + [z for z in rest if z not in wichtig])

    def zustand(self):
        return {"resourcen": len(self.res), "stand": self.stand, "ordner": str(self.wurzel() or "")}
