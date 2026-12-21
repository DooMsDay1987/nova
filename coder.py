"""FiveM-Coding-Modul: schreibt Resource-Entwürfe mit dem lokalen Coding-Modell
und orientiert sich an deinen eigenen Scripts und an der Referenz im Ordner 'wissen'."""
import datetime
import re
import time
from pathlib import Path

import httpx

CODE_EXT = {".lua", ".js", ".html", ".css", ".json", ".sql", ".cfg", ".md"}
SKIP_PARTS = {"node_modules", ".git", "stream", "dist", "build", "__pycache__", "cache", ".vscode"}
STOP = {
    "der", "die", "das", "und", "oder", "ein", "eine", "einen", "einem", "einer", "mit", "für", "von",
    "auf", "aus", "bei", "dem", "den", "des", "ist", "sind", "soll", "sollen", "wenn", "dann", "mach",
    "mache", "mir", "bitte", "script", "skript", "resource", "fivem", "lua", "wird", "werden", "kann",
    "auch", "nicht", "noch", "nur", "wie", "was", "the", "and", "for", "end", "local", "function",
    "then", "return", "true", "false", "nil", "einfach", "neues", "neue", "neuen", "schreib", "schreibe",
}

SUMMARY_RE = re.compile(r"ZUSAMMENFASSUNG:\s*(.+)", re.S)
THINK_RE = re.compile(r"<think>.*?</think>", re.S)


NAME_PAT = r"([A-Za-z0-9_][\w./-]*\.(?:lua|js|html|css|sql|json|cfg))"
BLOCK_RE = re.compile(r"```[\w+-]*[ \t]*\n(.*?)```", re.S)
FIRST_LINE_NAME = re.compile(r"^\s*(?:--|//|#|<!--)\s*(?:DATEI:\s*)?" + NAME_PAT + r"\s*(?:-->)?\s*$")


def parse_files(answer):
    """Erkennt Dateien in der Modellantwort – egal ob als 'DATEI: x', Überschrift oder Kommentar in Zeile 1."""
    files = {}
    for m in BLOCK_RE.finditer(answer):
        code = m.group(1)
        name = None
        before = [ln for ln in answer[max(0, m.start() - 300):m.start()].splitlines() if ln.strip()]
        if before and "```" not in before[-1] and len(before[-1]) < 140:
            mm = re.search(NAME_PAT, before[-1])
            if mm:
                name = mm.group(1)
        first, _, rest = code.partition("\n")
        fm = FIRST_LINE_NAME.match(first)
        if fm:
            name = name or fm.group(1)
            code = rest
        if not name:
            continue
        name = name.strip().lstrip("./")
        if ".." in name or name.startswith("/") or ":" in name:
            continue
        files[name] = code.rstrip() + "\n"
    return files


def words(text):
    return {w for w in re.findall(r"[a-zäöüß][a-zäöüß0-9_]{2,}", text.lower()) if w not in STOP}


def safe_name(name):
    n = (name or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        n = n.replace(a, b)
    n = re.sub(r"[^a-z0-9_]+", "_", n).strip("_")
    return n or "neue_resource"


class CodeIndex:
    """Durchsucht deine vorhandenen Resources nach passenden Beispielen."""

    def __init__(self, root, log):
        self.root = Path(root) if root else None
        self.log = log
        self.schritt = None  # optional: schritt(text) – meldet Zwischenschritte an die Aktivitätsanzeige
        self.files = []
        self.built_at = 0.0

    def ensure(self):
        if self.root is not None and not self.root.exists():
            # Ordner heißt "[mein-ordner]", eingetragen ist "mein-ordner" (oder umgekehrt)
            alt = self.root.parent / (self.root.name.strip("[]") if self.root.name.startswith("[") else f"[{self.root.name}]")
            if alt.exists():
                self.root = alt
        if self.root is None or not self.root.exists():
            return 0
        if self.files and time.time() - self.built_at < 600:
            return len(self.files)
        files = []
        for p in self.root.rglob("*"):
            if len(files) >= 6000:
                break
            if not p.is_file() or p.suffix.lower() not in CODE_EXT:
                continue
            if any(part.lower() in SKIP_PARTS for part in p.parts):
                continue
            try:
                if p.stat().st_size > 80_000:
                    continue
                text = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            rel = p.relative_to(self.root).as_posix()
            files.append({"path": p, "rel": rel, "text": text, "words": words(text + " " + rel)})
        self.files, self.built_at = files, time.time()
        self.log(f"Code-Index: {len(files)} Dateien aus {self.root}")
        return len(files)

    def examples(self, query, k=3, budget=6500):
        if not self.ensure():
            return []
        q = words(query)
        want_ui = bool(re.search(r"\b(nui|html|ui|menü|menu|oberfläche|fenster|tablet|app)\b", query.lower()))
        scored = []
        for f in self.files:
            if f["rel"].endswith(".md"):
                continue
            if not want_ui and not f["rel"].endswith(".lua"):
                continue
            s = len(q & f["words"])
            rel = f["rel"].lower()
            if "narco" in rel:
                s += 2
            if rel.endswith(("client.lua", "server.lua", "main.lua")):
                s += 1
            if s > 0:
                scored.append((s, f))
        scored.sort(key=lambda x: -x[0])
        picked, seen = [], set()
        for _, f in scored:
            folder = f["rel"].split("/")[0]
            if f["rel"] in seen:
                continue
            picked.append(f)
            seen.add(f["rel"])
            if len(picked) >= k:
                break
        manifest = next((f for f in self.files if f["rel"].lower().endswith("fxmanifest.lua")
                         and "narco" in f["rel"].lower()), None) or \
            next((f for f in self.files if f["rel"].lower().endswith("fxmanifest.lua")), None)
        if manifest and manifest not in picked:
            picked.insert(0, manifest)
        per = max(800, budget // max(1, len(picked)))
        return [(f["rel"], f["text"][:per]) for f in picked]

    def grep(self, term, limit=15):
        if not self.ensure():
            return []
        term_l = term.lower()
        hits = []
        for f in self.files:
            for i, line in enumerate(f["text"].splitlines(), 1):
                if term_l in line.lower():
                    hits.append(f"{f['rel']}:{i}: {line.strip()[:140]}")
                    if len(hits) >= limit:
                        return hits
        return hits

    def resolve(self, rel):
        if self.root is None:
            return None
        p = (self.root / rel).resolve()
        try:
            p.relative_to(self.root.resolve())
        except ValueError:
            return None
        return p if p.is_file() else None


class Knowledge:
    """Referenz-Abschnitte aus wissen/*.md – Dateien, die mit _ beginnen, werden immer komplett mitgegeben."""

    def __init__(self, folder: Path):
        self.sections = []
        self.always = ""
        self.patterns = []
        self.disabled = set()   # ausgeschaltete Muster (Plugins-Seite → Skills)
        self.gelernt = []       # aus wissen/gelernt (Internet-Recherche)
        if folder.exists():
            for md in sorted((folder / "muster").glob("*.md")) if (folder / "muster").exists() else []:
                text = md.read_text(encoding="utf-8", errors="ignore")
                first, _, rest = text.partition("\n")
                kw = words(first.split(":", 1)[1]) if first.upper().startswith("STICHWORTE:") else set()
                body = rest if kw else text
                self.patterns.append({"name": md.stem, "kw": kw, "words": words(body), "text": body.strip(),
                                      "files": parse_files(body)})
            for md in sorted((folder / "gelernt").glob("*.md")) if (folder / "gelernt").exists() else []:
                text = md.read_text(encoding="utf-8", errors="ignore")
                first, _, rest = text.partition("\n")
                body = rest if first.upper().startswith("STICHWORTE:") else text
                titel = next((ln[2:] for ln in body.splitlines() if ln.startswith("# ")), md.stem)
                kern = "\n".join(ln for ln in body.splitlines() if ln.strip() and not ln.startswith(("# ", "Gelernt am", "Quellen:", "- [")))
                self.gelernt.append((f"## Gelernt: {titel}\n{kern}", words(first + " " + body)))
            for md in sorted(folder.glob("*.md")):
                if md.name == "_komplettbeispiel.md":   # alte Version, ersetzt durch muster/sammelpunkt.md
                    continue
                text = md.read_text(encoding="utf-8", errors="ignore")
                if md.name.startswith("_"):
                    self.always += "\n\n" + text.strip()
                    continue
                for part in re.split(r"\n(?=## )", text):
                    part = part.strip()
                    if part:
                        self.sections.append((part, words(part)))
            self.sections += self.gelernt

    def pick_patterns(self, query, budget=9000):
        """Wählt das passendste Muster (bei ähnlich guter Passung zwei)."""
        pats = [p for p in self.patterns if p["name"] not in self.disabled]
        if not pats:
            return []
        q = words(query)

        def kw_hits(kws):
            # Wortanfang (verarbeitet ~ verarbeiten) oder Teil eines zusammengesetzten Worts (drogenlabor ~ labor)
            n = 0
            for kw in kws:
                stem = kw[:6] if len(kw) > 6 else kw
                if any(w.startswith(stem) or (len(kw) >= 4 and kw in w) for w in q):
                    n += 1
            return n

        scored = sorted(((kw_hits(p["kw"]) * 3 + len(q & p["words"]) * 0.3, p) for p in pats),
                        key=lambda x: -x[0])
        best_score, best = scored[0]
        if best_score < 1:
            best = next((p for p in pats if p["name"] == "sammelpunkt"), best)
            return [best]
        picked = [best]
        if len(scored) > 1:
            s2, p2 = scored[1]
            if s2 >= 0.7 * best_score and len(best["text"]) + len(p2["text"]) <= budget:
                picked.append(p2)
        return picked

    def lookup(self, query, k=4, budget=5000, always=True):
        if not self.sections:
            return self.always.strip() if always else ""
        q = words(query)
        first = self.sections[0][0]
        scored = sorted(self.sections[1:], key=lambda s: -len(q & s[1]))
        out, used = [first], len(first)
        for text, _ in scored[:k]:
            if used + len(text) > budget:
                continue
            out.append(text)
            used += len(text)
        if always and self.always:
            out.append(self.always.strip())
        return "\n\n".join(out)


def check_resource(files):
    """Einfache Plausibilitätsprüfungen – findet typische Fehler von KI-Code."""
    warn = []
    allcode = "\n".join(files.values())
    manifest = next((c for p, c in files.items() if p.lower().endswith("fxmanifest.lua")), "")
    if "esx:getSharedObject" in allcode:
        warn.append("Veralteter ESX-Import (TriggerEvent esx:getSharedObject) – in ESX Legacy entfernt.")
    if "MySQL." in allcode and "@oxmysql/lib/MySQL.lua" not in manifest:
        warn.append("MySQL wird benutzt, aber @oxmysql/lib/MySQL.lua fehlt in server_scripts.")
    if re.search(r"(query|execute|insert|update|scalar|single|prepare)[\w.]*\s*\(\s*['\"][^'\"]*['\"]\s*\.\.", allcode):
        warn.append("SQL wird mit .. zusammengebaut – Gefahr von SQL-Injection, Parameter (?) verwenden.")
    if "lib." in allcode and "@ox_lib/init.lua" not in manifest:
        warn.append("ox_lib (lib.*) wird benutzt, aber @ox_lib/init.lua fehlt im Manifest.")
    side_checks(files, manifest, warn)
    for p, c in files.items():
        if p.endswith(".lua"):
            c = re.sub(r"--\[\[.*?\]\]", "", c, flags=re.S)
            c = re.sub(r"--[^\n]*", "", c)
            c = re.sub(r"\[\[.*?\]\]", "''", c, flags=re.S)
            c = re.sub(r"\"(\\.|[^\"\\\n])*\"|'(\\.|[^'\\\n])*'", "''", c)
            opens = len(re.findall(r"\b(function|if|for|while|do)\b", c)) - len(re.findall(r"\bwhile\b[^\n]*\bdo\b", c)) \
                - len(re.findall(r"\bfor\b[^\n]*\bdo\b", c))
            ends = len(re.findall(r"\bend\b", c))
            if opens != ends:
                warn.append(f"{p}: Anzahl 'end' passt evtl. nicht ({ends} end für ~{opens} Blöcke) – prüfen.")
    return warn


SERVER_ONLY = ["ESX.GetPlayerFromId", "ESX.GetExtendedPlayers", "ESX.RegisterServerCallback", "ESX.RegisterCommand",
               "ESX.RegisterUsableItem", "TriggerClientEvent", "MySQL.", "GetPlayerPed(", "DropPlayer("]
CLIENT_ONLY = ["TriggerServerEvent", "PlayerPedId(", "DrawMarker(", "ESX.ShowNotification", "ESX.ShowHelpNotification",
               "IsControlJustReleased", "IsControlJustPressed", "SetNuiFocus", "SendNUIMessage", "ESX.TriggerServerCallback",
               "ESX.Game.", "ESX.GetPlayerData", "TaskStartScenarioInPlace", "AddBlipForCoord"]


def _strip_lua(c):
    c = re.sub(r"--\[\[.*?\]\]", "", c, flags=re.S)
    c = re.sub(r"--[^\n]*", "", c)
    return re.sub(r"\"(\\.|[^\"\\\n])*\"|'(\\.|[^'\\\n])*'", "''", c)


def side_checks(files, manifest, warn):
    """Findet vertauschte Client-/Server-Funktionen und typische Sicherheitslücken."""
    def side(p):
        pl = p.lower()
        if pl.startswith("client") or "/client" in pl or pl.startswith("cl_"):
            return "client"
        if pl.startswith("server") or "/server" in pl or pl.startswith("sv_"):
            return "server"
        return None

    commands = {"client": set(), "server": set()}
    for p, raw in files.items():
        if not p.endswith(".lua"):
            continue
        sd = side(p)
        c = _strip_lua(raw)
        if sd == "client":
            bad = [f for f in SERVER_ONLY if f in c]
            if bad:
                warn.append(f"{p}: Server-Funktionen im Client benutzt ({', '.join(b.rstrip('(') for b in bad)}) – funktioniert dort nicht.")
        if sd == "server":
            bad = [f for f in CLIENT_ONLY if f in c]
            if bad:
                warn.append(f"{p}: Client-Funktionen auf dem Server benutzt ({', '.join(b.rstrip('(') for b in bad)}) – funktioniert dort nicht.")
            if re.search(r"remove(Money|AccountMoney|InventoryItem)\(", c) and not re.search(
                    r"get(Money|Account|InventoryItem)\(", c):
                warn.append(f"{p}: Geld/Items werden abgezogen, ohne vorher zu prüfen, ob genug da ist.")
            if "addInventoryItem(" in c and "canCarryItem(" not in c:
                warn.append(f"{p}: Items werden gegeben ohne canCarryItem-Prüfung (volles Inventar).")
            gives = re.search(r"add(Money|AccountMoney|InventoryItem|Weapon)\(", c)
            if gives and "RegisterNetEvent" in c and not re.search(r"os\.time\(|GetGameTimer\(|cooldown", c, re.I):
                warn.append(f"{p}: Event gibt Geld/Items ohne Cooldown – Spieler könnten es spammen (Exploit).")
        if "ESX." in c and "@es_extended/imports.lua" not in manifest and "getSharedObject()" not in c:
            warn.append(f"{p}: ESX wird benutzt, ist in dieser Datei aber nicht geladen.")
        if sd:
            for name in re.findall(r"RegisterCommand\(\s*['\"]([\w-]+)['\"]", raw):
                commands[sd].add(name)
    # Events: wird alles, was ausgelöst wird, auch irgendwo registriert? (findet Tippfehler in Event-Namen)
    reg = {"client": set(), "server": set()}
    trig = {"client": set(), "server": set()}
    for p, raw in files.items():
        sd = side(p)
        if not p.endswith(".lua") or not sd:
            continue
        code = re.sub(r"--\[\[.*?\]\]", "", raw, flags=re.S)
        code = re.sub(r"--[^\n]*", "", code)
        reg[sd] |= set(re.findall(r"(?:RegisterNetEvent|AddEventHandler)\(\s*['\"]([^'\"]+)['\"]", code))
        if sd == "client":
            trig["server"] |= set(re.findall(r"TriggerServerEvent\(\s*['\"]([^'\"]+)['\"]", code))
            trig["server"] |= set(re.findall(r"ESX\.TriggerServerCallback\(\s*['\"]([^'\"]+)['\"]", code))
        else:
            trig["client"] |= set(re.findall(r"TriggerClientEvent\(\s*['\"]([^'\"]+)['\"]", code))
        if sd == "server":
            reg["server"] |= set(re.findall(r"ESX\.RegisterServerCallback\(\s*['\"]([^'\"]+)['\"]", code))
    for ziel in ("server", "client"):
        fehlt = sorted(e for e in trig[ziel] - reg[ziel] if not e.startswith("esx:"))
        if fehlt:
            warn.append(f"Event(s) {', '.join(fehlt)} werden ausgelöst, aber im {ziel.capitalize()} dieser Resource "
                        "nirgends registriert – Tippfehler im Namen?")

    both = commands["client"] & commands["server"]
    if both:
        warn.append(f"Befehl {', '.join('/' + b for b in both)} ist im Client UND Server registriert – nur eine Seite verwenden.")


def example_similarity(files, patterns):
    """Wie stark gleicht der Entwurf einem der verwendeten Muster? (0..1)"""
    import difflib
    ratios = []
    for pat in patterns or []:
        for p in ("server.lua", "client.lua"):
            if p in files and p in pat["files"]:
                ratios.append(difflib.SequenceMatcher(None, files[p], pat["files"][p]).ratio())
    return max(ratios) if ratios else 0.0


def default_manifest(name, files):
    client = [p for p in files if p.startswith("client") and p.endswith(".lua")]
    server = [p for p in files if p.startswith("server") and p.endswith(".lua")]
    shared = [p for p in files if p in ("config.lua", "shared.lua")]
    q = lambda xs: ", ".join(f"'{x}'" for x in xs)  # noqa: E731
    return (
        "fx_version 'cerulean'\ngame 'gta5'\nlua54 'yes'\n\n"
        f"description '{name}'\nversion '1.0.0'\n\n"
        f"shared_scripts {{ '@es_extended/imports.lua'{', ' + q(shared) if shared else ''} }}\n"
        f"client_scripts {{ {q(client)} }}\n"
        f"server_scripts {{ '@oxmysql/lib/MySQL.lua'{', ' + q(server) if server else ''} }}\n"
    )


class Coder:
    def __init__(self, cfg, base: Path, log):
        c = cfg.get("coding", {})
        self.enabled = c.get("enabled", True)
        self.model = c.get("model", "qwen2.5-coder:7b")
        self.num_ctx = int(c.get("num_ctx", 12288))
        self.ollama = c.get("ollama_url") or cfg["llm"]["base_url"].rstrip("/").removesuffix("/v1")
        out = Path(c.get("output_dir", "entwuerfe"))
        self.out = out if out.is_absolute() else base / out
        self.repair_rounds = int(c.get("repair_rounds", 1))
        self.prefix = c.get("prefix", "narco_")
        self.index = CodeIndex(c.get("resources_dir") or None, log)
        self.base = base
        self.knowledge = Knowledge(base / "wissen")
        self.log = log
        from natives import Natives
        self.natives = Natives(base / "wissen" / "cache", log)
        self.schritt = None  # optional: schritt(text) – Zwischenschritte für die Aktivitätsanzeige
        self.claude = None     # ClaudeHilfe (app.py) – nur mit Erlaubnis „FiveM-Code“ in den Einstellungen
        self.groq = None       # GroqHilfe (app.py) – dritte Cloud-KI
        self.gemini = None     # GeminiHilfe (app.py) – je nach Cloud-Hilfe vor oder statt Claude
        self.freigabe = None   # async (bereich, text) -> bool – fragt je nach Erlaubnis nach (app.py)

    def _melde(self, text):
        if self.schritt:
            try:
                self.schritt(text)
            except Exception:  # noqa: BLE001
                pass

    async def _chat(self, system, user, extra=None):
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}] + (extra or [])
        async with httpx.AsyncClient(timeout=900) as client:
            r = await client.post(self.ollama.rstrip("/") + "/api/chat", json={
                "model": self.model, "stream": False,
                "messages": msgs,
                "options": {"num_ctx": self.num_ctx, "temperature": 0.2},
            })
            if r.status_code == 404:
                raise RuntimeError(f"Coding-Modell '{self.model}' fehlt – bitte 'ollama pull {self.model}' ausführen.")
            r.raise_for_status()
            return THINK_RE.sub("", r.json()["message"]["content"]).strip()

    def _context(self, query):
        ref = self.knowledge.lookup(query, 3, 3500)
        patterns = self.knowledge.pick_patterns(query)
        self._patterns = patterns
        ex = self.index.examples(query, k=2, budget=4500)
        parts = []
        if ref:
            parts.append("=== REFERENZ (verbindlich) ===\n" + ref)
        if patterns:
            parts.append("=== MUSTER (Bauplan: Aufbau und Sicherheitsprüfungen übernehmen, Inhalt an die Aufgabe "
                         "anpassen) ===\n" + "\n\n".join(p["text"] for p in patterns))
        if ex:
            parts.append("=== BEISPIELE AUS DEN EIGENEN RESOURCES DES NUTZERS (Stil übernehmen) ===\n" +
                         "\n\n".join(f"--- {rel} ---\n{text}" for rel, text in ex))
        return "\n\n".join(parts), [rel for rel, _ in ex] + [f"Muster: {p['name']}" for p in patterns]

    async def create(self, name, beschreibung, original=None):
        name = safe_name(name)
        if self.prefix and not name.startswith(self.prefix):
            name = self.prefix + name
        self._melde("Sucht passende Vorlagen in deinen Resources")
        context, used = await _to_thread(self._context, f"{name} {beschreibung}")
        system = (
            "Du bist ein erfahrener FiveM-Entwickler (Lua 5.4, ESX Legacy, oxmysql). "
            "Schreibe eine vollständige, lauffähige Resource.\n"
            "Regeln:\n"
            "- Verwende NUR Natives und ESX-Funktionen, die in der Referenz oder den Beispielen vorkommen "
            "oder die du sicher kennst. Erfinde nichts. Wenn du unsicher bist, schreibe '-- TODO prüfen'.\n"
            "- Sicherheit: Der Server prüft alles (Job, Geld, Entfernung, Mengen). Preise und Belohnungen "
            "stehen in der Config auf dem Server, nie vom Client übernehmen.\n"
            "- client.lua läuft beim Spieler: PlayerPedId, Marker, Blips, Tasten, Animationen, ESX.ShowNotification, "
            "ESX.GetPlayerData, TriggerServerEvent. KEIN ESX.GetPlayerFromId, KEIN xPlayer, KEIN MySQL im Client.\n"
            "- server.lua: ESX.GetPlayerFromId(source), xPlayer, Geld, Items, Datenbank, TriggerClientEvent. "
            "KEIN PlayerPedId, KEIN DrawMarker, KEIN TriggerServerEvent auf dem Server.\n"
            "- Jedes Server-Event, das Geld oder Items gibt, braucht einen Cooldown pro Spieler (os.time()), "
            "eine Entfernungsprüfung und canCarryItem. Vor dem Abziehen immer prüfen, ob genug da ist.\n"
            "- Koordinaten, Preise, Mengen und Texte gehören in die Config.\n"
            "- Das MUSTER zeigt nur AUFBAU und SICHERHEITSPRÜFUNGEN. Setze die Aufgabe des Nutzers um – "
            "kopiere keine Inhalte (Job, Items, Koordinaten, Texte), die der Nutzer nicht verlangt hat. "
            "Item-Namen ohne Umlaute und klein (z.B. 'apfel'). Widersprechen sich Aufgabe und Originalworte des "
            "Nutzers, gelten die Originalworte.\n"
            "- Event-Namen mit dem Resource-Namen als Präfix, z.B. 'name:server:aktion'.\n"
            "- Einstellungen in config.lua (Config = {}). Texte für Spieler auf Deutsch.\n"
            "- Übernimm Stil, Aufbau und Gewohnheiten aus den Beispielen des Nutzers.\n"
            "Ausgabeformat STRIKT – vor JEDEM Codeblock eine eigene Zeile 'DATEI: <dateiname>':\n"
            "DATEI: fxmanifest.lua\n```lua\n...\n```\nDATEI: config.lua\n```lua\n...\n```\n"
            "Erlaubte Dateien: fxmanifest.lua, config.lua, client.lua, server.lua, optional html/index.html, "
            "html/style.css, html/script.js, sql/install.sql, install/qs_items.lua.\n"
            "Ganz am Ende eine Zeile: ZUSAMMENFASSUNG: <1-2 Sätze auf Deutsch, was die Resource macht und wie man sie testet>"
        )
        orig = "\n".join(f"- {t}" for t in (original or []) if t.strip())
        user = (f"{context}\n\n" +
                (f"=== ORIGINALWORTE DES NUTZERS (haben Vorrang) ===\n{orig}\n\n" if orig else "") +
                f"=== DEINE AUFGABE ===\nResource-Name: {name} (Event-Namen mit '{name}:' beginnen)\n"
                f"Aufgabe: {beschreibung}\n"
                "Setze genau diese Aufgabe mit allen genannten Details um. Baue nichts ein, was der Nutzer nicht "
                "verlangt hat (z.B. keine Job-Beschränkung, wenn kein Job genannt wurde).")
        self.log(f"Coding-Modell {self.model} schreibt '{name}' …")
        self._melde(f"{self.model} schreibt den Code")
        t0 = time.time()
        answer = await self._chat(system, user)
        self._melde("Prüft den Code")
        files, warnings = self._evaluate(name, answer)
        fixed = False
        for runde in range(self.repair_rounds):
            echte = [w for w in warnings if "automatisch ergänzt" not in w and not w.startswith("Hinweis:")]
            if not echte:
                break
            self.log(f"Prüfung fand {len(echte)} Probleme – Korrekturrunde {runde + 1} …")
            self._melde(f"Korrekturrunde {runde + 1}: {len(echte)} {'Problem' if len(echte) == 1 else 'Probleme'} beheben")
            fix_prompt = (f"Zur Erinnerung, die Aufgabe lautet: {beschreibung}\n"
                          "Die automatische Prüfung hat in deinem Code diese Fehler gefunden:\n" +
                          "\n".join(f"- {w}" for w in echte) +
                          "\nKorrigiere ALLE Fehler. Prüfe auch die Logik (Client = Anzeige und Eingabe, "
                          "Server = Prüfungen, Geld, Items). Gib ALLE Dateien vollständig im selben Format erneut aus "
                          "(DATEI: name, dann Codeblock) und am Ende wieder ZUSAMMENFASSUNG:.")
            answer2 = await self._chat(system, user, [{"role": "assistant", "content": answer},
                                                      {"role": "user", "content": fix_prompt}])
            files2, warnings2 = self._evaluate(name, answer2)
            if files2 and "antwort.md" not in files2 and len(warnings2) <= len(warnings):
                answer, files, warnings, fixed = answer2, files2, warnings2, True
        if fixed:
            warnings = warnings + ["(Entwurf wurde automatisch einmal nachgebessert.)"]
        geschrieben_von = self.model
        ki = ""
        echte = [w for w in warnings if "automatisch ergänzt" not in w and not w.startswith(("Hinweis:", "("))]
        modus = self.claude.recht("code") if self.claude else "aus"
        if echte and self.claude and self.freigabe and modus != "aus":
            gem = self.gemini if (self.gemini and self.gemini.bereit) else None
            grq = self.groq if (self.groq and self.groq.bereit) else None
            gratis = [h for h in (gem, grq) if h]
            reihe = {"fragen": [self.claude] + gratis, "auto": gratis + [self.claude],
                     "gemini": [gem] if gem else [], "groq": [grq] if grq else [], "immer": [self.claude]}.get(modus, [])
            wahl = False
            if reihe:
                wahl = await self.freigabe("code", f"Im Script **{name}** bleiben nach meiner Korrektur {len(echte)} Fehler "
                                                   f"({echte[0][:120]}). Soll eine Cloud-KI nachbessern? Sie sieht dafür "
                                                   "Aufgabe und Code.", [h.name for h in reihe])
            if isinstance(wahl, str):
                reihe = [h for h in reihe if h.name == wahl]
            fix_prompt = (f"Zur Erinnerung, die Aufgabe lautet: {beschreibung}\n"
                          "Die automatische Prüfung hat in diesem Code (geschrieben von einem kleineren lokalen Modell) "
                          "diese Fehler gefunden:\n" + "\n".join(f"- {w}" for w in echte) +
                          "\nKorrigiere alle Fehler und prüfe die Logik (Client = Anzeige/Eingabe, Server = Prüfungen, "
                          "Geld, Items). Gib ALLE Dateien vollständig im selben Format aus (DATEI: name, dann Codeblock) "
                          "und am Ende ZUSAMMENFASSUNG:.")
            vorher = ""
            for h in (reihe if wahl else []):
                self._melde(f"{h.name} (Cloud) bessert {len(echte)} Fehler nach" + (f" – Hinweis: {vorher}" if vorher else ""))
                try:
                    answer3 = await h.chat(system, [{"role": "user", "content": user},
                                                    {"role": "assistant", "content": answer},
                                                    {"role": "user", "content": fix_prompt}])
                except Exception as e:  # noqa: BLE001
                    vorher = f"{h.name} konnte nicht helfen ({str(e)[:100]})"
                    warnings = warnings + [f"({vorher})"]
                    continue
                files3, warnings3 = self._evaluate(name, answer3)
                if files3 and "antwort.md" not in files3 and len(warnings3) <= len(warnings):
                    answer, files, warnings = answer3, files3, warnings3
                    geschrieben_von = f"{self.model} + {h.name} (Cloud)"
                    ki = "Gemini" if h is self.gemini else "Groq" if h is self.groq else "Claude"
                    warnings = warnings + [f"({h.name} hat nachgebessert." + (f" Hinweis: {vorher}.)" if vorher else ")")]
                    break
                vorher = f"{h.name} hat es nicht geschafft"
                warnings = warnings + [f"({h.name} hat nachgebessert, war aber nicht besser – Novas Stand bleibt.)"]
        m = SUMMARY_RE.search(answer)
        summary = m.group(1).strip().split("\n")[0] if m else ""

        self._melde(f"Speichert {len(files)} {'Datei' if len(files) == 1 else 'Dateien'}")
        folder = self.out / name
        i = 2
        while folder.exists():
            folder = self.out / f"{name}_{i}"
            i += 1
        for path, code in files.items():
            dest = folder / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(code, encoding="utf-8")
        (folder / "KI_ENTWURF.txt").write_text(
            f"Ungeprüfter KI-Entwurf von Jarvis ({datetime.datetime.now():%d.%m.%Y %H:%M})\n"
            f"Modell: {geschrieben_von}\nAufgabe: {beschreibung}\n\nZusammenfassung: {summary}\n\n"
            "Hinweise:\n" + ("\n".join(f"- {w}" for w in warnings) or "- keine") +
            "\n\nVorlagen aus deinen Resources:\n" + ("\n".join(f"- {u}" for u in used) or "- keine") + "\n",
            encoding="utf-8")
        self.log(f"Entwurf fertig in {time.time() - t0:.0f} s: {folder}")
        erg = {"title": folder.name, "folder": str(folder), "summary": summary, "warnings": warnings,
               "used": used, "files": [{"path": p, "code": c} for p, c in files.items()]}
        if ki:
            erg["ki"] = ki
        return erg

    def _evaluate(self, name, answer):
        files = parse_files(answer)
        warnings = []
        if not files:
            return {"antwort.md": answer}, ["Das Modell hat kein erkennbares Dateiformat geliefert – siehe antwort.md."]
        if not any(p.lower().endswith("fxmanifest.lua") for p in files) and any(p.endswith(".lua") for p in files):
            files = {"fxmanifest.lua": default_manifest(name, files), **files}
            warnings.append("Keine fxmanifest.lua vom Modell – wurde automatisch ergänzt, bitte prüfen.")
        if any(p.endswith(".lua") for p in files):
            warnings += check_resource(files)
            warnings += self.natives.pruefen(files)
            if example_similarity(files, getattr(self, "_patterns", [])) > 0.8:
                warnings.append("Hinweis: Der Entwurf ähnelt stark dem Musterbeispiel – prüfen, ob alle deine "
                                "Wünsche umgesetzt sind.")
        return files, warnings

    def find_file(self, datei):
        datei = datei.strip().strip('"').replace("\\", "/")
        roots = [Path(r).resolve() for r in (self.out, self.index.root) if r and Path(r).exists()]
        for root in roots:
            cand = Path(datei).resolve() if Path(datei).is_absolute() else (root / datei).resolve()
            if cand.is_file() and cand.is_relative_to(root):
                return cand
        name = datei.lower().lstrip("/")
        self.index.ensure()
        for f in self.index.files:
            if f["rel"].lower().endswith(name):
                return f["path"]
        if self.out.exists():
            for p in self.out.rglob("*"):
                if p.is_file() and p.as_posix().lower().endswith(name):
                    return p
        return None

    async def review(self, datei, frage):
        path = await _to_thread(self.find_file, datei)
        if not path:
            raise FileNotFoundError(f"Datei '{datei}' nicht gefunden (nur im Resources- und Entwurfsordner).")
        code = path.read_text(encoding="utf-8", errors="ignore")[:20000]
        ref = await _to_thread(self.knowledge.lookup, code[:3000] + " " + frage, 3, 3500, False)
        nat = self.natives.pruefen({path.name if path.suffix == ".lua" else "x.txt": code})
        if nat:
            ref += "\n\n=== AUTOMATISCHER NATIVES-ABGLEICH (offizielle FiveM-Liste) ===\n" + "\n".join(f"- {w}" for w in nat)
        system = ("Du bist ein erfahrener FiveM-Entwickler (Lua 5.4, ESX Legacy, oxmysql). "
                  "Prüfe den Code gründlich und antworte auf Deutsch. Nenne konkrete Fehler mit Zeilenbezug, "
                  "Sicherheitslücken (Client-Vertrauen, SQL-Injection, fehlende Prüfungen) und Performance-Probleme "
                  "(Schleifen ohne Wait). Zeige korrigierte Code-Stellen in ```lua Blöcken. Erfinde keine Natives.")
        user = (f"Datei: {path.name}\nFrage: {frage or 'Finde Fehler und Verbesserungen.'}\n\n"
                f"```lua\n{code}\n```\n\n=== REFERENZ ===\n{ref}")
        self.log(f"Coding-Modell prüft {path.name} …")
        self._melde(f"{self.model} liest {path.name}")
        answer = await self._chat(system, user)
        return {"title": f"Prüfung: {path.name}", "folder": str(path.parent), "summary": "",
                "warnings": nat, "used": [], "files": [{"path": "antwort.md", "code": answer}]}


async def _to_thread(fn, *args):
    import asyncio
    return await asyncio.to_thread(fn, *args)
