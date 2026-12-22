"""Smart-Home: steuert Geräte im lokalen Netzwerk (Shelly, Tasmota, Tapo, Tuya/Smart Life).
Die Geräte stehen in geraete.json (wird von geraete_einrichten.bat angelegt)."""
import asyncio
import time
import contextvars
import json
import re
from pathlib import Path

import httpx

ARTEN = {"licht", "steckdose", "schalter", "sonstiges"}
MEHRZAHL = {"lichter", "lampen", "leuchten", "steckdosen", "geraete"}
LICHT_WORTE = {"licht", "lichter", "lampe", "lampen", "leuchte", "beleuchtung", "led", "birne"}


def _norm(text):
    text = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    woerter = set(re.findall(r"[a-z0-9]+", text))
    for w in list(woerter):   # „Wohnzimmerlicht“, „Deckenlampe“ → auch „wohnzimmer“ + „licht“
        for teil in ("beleuchtung", "lichter", "leuchten", "leuchte", "lampen", "lampe", "licht"):
            if w.endswith(teil) and len(w) - len(teil) >= 3:
                woerter |= {w[:-len(teil)], teil}
                break
    return woerter


class NurMessung(Exception):
    """Gerät misst nur (z.B. Shelly PM Mini) und hat kein Relais zum Schalten."""


# Wartezeit pro Geräte-Anfrage; die Live-Abfrage setzt sie kurz (1,5 s), damit ein Gerät nicht alles bremst
ZEITLIMIT = contextvars.ContextVar("zeitlimit", default=4.0)


class Device:
    def __init__(self, d, creds):
        self.name = d["name"]
        self.typ = d["typ"]
        self.host = d.get("host", "")
        self.raum = d.get("raum", "")
        self.art = d.get("art", "licht")
        self.aliases = d.get("aliases", [])
        self.kanal = int(d.get("kanal", 0))
        self.user = d.get("user") or ""
        self.passwort = d.get("passwort") or ""
        self.d = d
        self.creds = creds
        self.words = _norm(" ".join([self.name, self.raum] + self.aliases))
        self.comp = None        # Shelly Gen2+: Switch / Light / PM1
        self.leistung = None    # letzte gemessene Leistung in Watt
        self.quelle = None      # Shelly: wer zuletzt geschaltet hat (init, HTTP_in, cloud, button, schedule …)
        self.nova_zeit = 0.0    # wann Nova dieses Gerät zuletzt geschaltet hat
        self.helligkeit = None  # letzte bekannte Helligkeit (1-100), falls dimmbar
        self.energie = None     # Zählerstand bezogen (Wh), Shelly Gen2+
        self.ret_energie = None # Zählerstand zurückgespeist (Wh)
        # Schonend abfragen: eine dauerhafte Verbindung pro Gerät, nie zwei Anfragen gleichzeitig.
        # (Vorher: für jede Abfrage eine neue Verbindung, alle 2 s, Abbruch nach 1,5 s – das kann kleine
        #  WLAN-Steckdosen mit schwachem Empfang zum Absturz bringen.)
        self._client = None
        self._client_loop = None
        self._lock = None
        self.zuletzt_gelesen = 0.0  # wann der Zustand zuletzt erfolgreich abgefragt wurde
        self.letzter_stand = None   # zuletzt gelesener Schaltzustand

    # ------------------------------------------------------------ HTTP-Geräte
    async def _get(self, path, params=None):
        auth = None
        if self.passwort:
            user = self.user or "admin"
            auth = httpx.DigestAuth(user, self.passwort) if self.typ == "shelly2" else (user, self.passwort)
        loop = asyncio.get_running_loop()
        if self._client is None or self._client_loop is not loop:
            self._client = httpx.AsyncClient(limits=httpx.Limits(max_connections=1, max_keepalive_connections=1,
                                                                  keepalive_expiry=20))
            self._client_loop = loop
            self._lock = asyncio.Lock()
        async with self._lock:
            for versuch in (1, 2):
                try:
                    r = await self._client.get(f"http://{self.host}{path}", params=params, auth=auth,
                                               timeout=max(3.0, ZEITLIMIT.get()))
                    break
                except (httpx.RemoteProtocolError, httpx.ReadError, httpx.WriteError) as ex:
                    # Gerät hat die gehaltene Verbindung geschlossen → einmal mit frischer Verbindung versuchen
                    await self._neu_verbinden()
                    if versuch == 2:
                        raise ex
                except httpx.TransportError:
                    await self._neu_verbinden()
                    raise
            r.raise_for_status()
            return r.json()

    async def _neu_verbinden(self):
        try:
            await self._client.aclose()
        except Exception:  # noqa: BLE001
            pass
        self._client = httpx.AsyncClient(limits=httpx.Limits(max_connections=1, max_keepalive_connections=1,
                                                              keepalive_expiry=20))

    @property
    def beschaeftigt(self):
        return bool(self._lock and self._lock.locked())

    async def set(self, an=None, helligkeit=None, umschalten=False):
        """an: True/False/None, helligkeit: 1-100. Gibt den neuen Zustand zurück (True/False/None)."""
        t = self.typ
        if an is not None or umschalten or helligkeit is not None:
            self.nova_zeit = time.time()
        if t == "tasmota":
            if helligkeit is not None:
                await self._get("/cm", {"cmnd": f"Dimmer {helligkeit}"})
            cmd = "Power" + (str(self.kanal + 1) if self.kanal else "")
            if umschalten:
                r = await self._get("/cm", {"cmnd": f"{cmd} TOGGLE"})
            elif an is not None:
                r = await self._get("/cm", {"cmnd": f"{cmd} {'ON' if an else 'OFF'}"})
            else:
                r = await self._get("/cm", {"cmnd": cmd})
            val = next((v for k, v in r.items() if k.upper().startswith("POWER")), None)
            return None if val is None else str(val).upper() == "ON"

        if t == "shelly1":  # Shelly Generation 1
            kind = "light" if self.art == "licht" and self.d.get("dimmbar") else "relay"
            params = {}
            if umschalten:
                params["turn"] = "toggle"
            elif an is not None:
                params["turn"] = "on" if an else "off"
            if helligkeit is not None and kind == "light":
                params["brightness"] = helligkeit
                params.setdefault("turn", "on")
            r = await self._get(f"/{kind}/{self.kanal}", params)
            if "brightness" in r:
                self.helligkeit = r.get("brightness")
            return r.get("ison")

        if t == "shelly2":  # Shelly Plus / Pro / Gen2+ / Gen3
            comp = await self._shelly2_comp()
            if comp == "PM1":
                r = await self._get("/rpc/PM1.GetStatus", {"id": self.kanal})
                self.leistung = r.get("apower")
                self._zaehler(r)
                if an is not None or umschalten or helligkeit is not None:
                    raise NurMessung()
                return None
            if umschalten:
                await self._get(f"/rpc/{comp}.Toggle", {"id": self.kanal})
            elif an is not None or helligkeit is not None:
                params = {"id": self.kanal, "on": "true" if an is not False else "false"}
                if helligkeit is not None and comp == "Light":
                    params["brightness"] = helligkeit
                await self._get(f"/rpc/{comp}.Set", params)
            r = await self._get(f"/rpc/{comp}.GetStatus", {"id": self.kanal})
            self.zuletzt_gelesen = time.time()
            self.letzter_stand = r.get("output")
            self.quelle = r.get("source", self.quelle)
            self.leistung = r.get("apower", self.leistung)
            self._zaehler(r)
            if "brightness" in r:
                self.helligkeit = r.get("brightness")
            return r.get("output")

        if t == "tapo":
            from kasa import Discover
            dev = await Discover.discover_single(self.host, username=self.creds.get("tapo_email"),
                                                 password=self.creds.get("tapo_passwort"))
            try:
                await dev.update()
                if umschalten:
                    an = not dev.is_on
                if helligkeit is not None:
                    try:
                        from kasa import Module
                        light = dev.modules.get(Module.Light)
                        if light:
                            await light.set_brightness(int(helligkeit))
                            an = True if an is None else an
                    except Exception:  # noqa: BLE001
                        pass
                if an is True:
                    await dev.turn_on()
                elif an is False:
                    await dev.turn_off()
                await dev.update()
                return dev.is_on
            finally:
                try:
                    await dev.disconnect()
                except Exception:  # noqa: BLE001
                    pass

        if t == "tuya":
            return await asyncio.to_thread(self._tuya, an, helligkeit, umschalten)

        raise ValueError(f"Unbekannter Gerätetyp '{t}'")

    def _zaehler(self, r):
        a, ra = r.get("aenergy"), r.get("ret_aenergy")
        if isinstance(a, dict) and a.get("total") is not None:
            self.energie = float(a["total"])
        if isinstance(ra, dict) and ra.get("total") is not None:
            self.ret_energie = float(ra["total"])

    async def _shelly2_comp(self):
        """Erkennt, was das Shelly-Gerät kann: schalten (Switch), dimmen (Light) oder nur messen (PM1)."""
        if self.comp:
            return self.comp
        keys = set((await self._get("/rpc/Shelly.GetStatus")).keys())
        k = self.kanal
        if f"light:{k}" in keys:
            self.comp = "Light"
        elif f"switch:{k}" in keys:
            self.comp = "Switch"
        elif f"pm1:{k}" in keys:
            self.comp = "PM1"
        else:
            self.comp = "Light" if self.d.get("dimmbar") else "Switch"
        return self.comp

    def _tuya(self, an, helligkeit, umschalten):
        import tinytuya
        bulb = self.art == "licht" and bool(self.d.get("dimmbar"))
        cls = tinytuya.BulbDevice if bulb else tinytuya.OutletDevice
        dev = cls(self.d["id"], self.host, self.d["key"])
        dev.set_version(float(self.d.get("version", 3.3)))
        dev.set_socketTimeout(4)
        schalter = int(self.d.get("dps", 1))

        def ist_an():
            dps = (dev.status() or {}).get("dps", {})
            v = dps.get(str(self.d["dps"])) if "dps" in self.d else dps.get("20", dps.get("1"))
            return None if v is None else bool(v)

        ist = ist_an()
        if umschalten:
            an = not ist
        if helligkeit is not None and bulb:
            dev.set_brightness_percentage(int(helligkeit))
            an = True if an is None else an
        if an is True:
            dev.turn_on() if bulb else dev.turn_on(switch=schalter)
        elif an is False:
            dev.turn_off() if bulb else dev.turn_off(switch=schalter)
        else:
            return ist
        neu = ist_an()
        return an if neu is None else neu


def fehlertext(e):
    if isinstance(e, (httpx.ConnectError, httpx.TimeoutException, OSError)):
        return "nicht erreichbar (aus, oder neue IP-Adresse?)"
    msg = str(e)
    if "401" in msg:
        return "Passwort nötig oder falsch (in geraete.json 'passwort' eintragen)"
    return f"Fehler ({e.__class__.__name__}: {msg[:80]})"


class Home:
    def __init__(self, base: Path, log):
        self.file = base / "geraete.json"
        self.log = log
        self.devices = []
        self.load()

    def load(self):
        self.devices = []
        if not self.file.exists():
            return
        try:
            data = json.loads(self.file.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            self.log(f"geraete.json fehlerhaft: {e}")
            return
        creds = {"tapo_email": data.get("tapo_email", ""), "tapo_passwort": data.get("tapo_passwort", "")}
        for d in data.get("geraete", []):
            if d.get("name") and d.get("typ") and d.get("aktiv", True):
                self.devices.append(Device(d, creds))

    @property
    def enabled(self):
        return bool(self.devices)

    def find(self, query):
        """Findet Geräte zu einer Beschreibung: 'Wohnzimmer Licht', 'alle Lichter', 'Stehlampe' …"""
        q = _norm(query)
        alle = bool(q & {"alle", "alles", "ueberall", "gesamte", "komplett"})
        nur_licht = bool(q & LICHT_WORTE)
        q_ohne = q - {"alle", "alles", "ueberall", "gesamte", "komplett", "im", "in", "der", "die", "das", "den",
                      "von", "vom", "am", "an", "aus", "mach", "schalte"}
        kandidaten = self.devices
        q_rest = q_ohne - LICHT_WORTE
        if nur_licht:
            # Lichter = Geräte der Art „licht“, sonst Geräte mit „Licht/Lampe …“ im Namen oder Raum. Nie einfach alle:
            # „alle Lichter aus“ schaltete sonst auch Grow-Lampen, Heizungs-Steckdose und PV-Messer aus.
            lichter = [d for d in kandidaten if d.art == "licht"] or [d for d in kandidaten if d.words & LICHT_WORTE]
            if not q_rest:
                return lichter
            if any(q_rest & d.words for d in lichter):
                kandidaten = lichter
        if not q_rest:
            return kandidaten if alle else []
        scored = [(len(q_rest & d.words), d) for d in kandidaten]
        best = max((s for s, _ in scored), default=0)
        if best == 0:
            return []
        treffer = [d for s, d in scored if s == best]
        if alle:
            return treffer
        # exakter Name schlägt Raum-Treffer
        exakt = [d for d in treffer if _norm(d.name) <= q_ohne | LICHT_WORTE]
        return exakt or treffer

    async def schalten(self, geraet, aktion, helligkeit=None):
        ziele = self.find(geraet)
        if not ziele:
            namen = ", ".join(d.name for d in self.devices)
            return f"Kein Gerät passt zu '{geraet}'. Vorhanden: {namen}"
        q = _norm(geraet)
        raeume = {d.raum for d in ziele}
        nur_raum = len(raeume) == 1 and bool(_norm(next(iter(raeume))) & q)   # z.B. "Wohnzimmer aus" = ganzer Raum
        if len(ziele) > 1 and not nur_raum and not (q & {"alle", "alles", "ueberall"}) and not (q & MEHRZAHL):
            return "Mehrere Geräte passen: " + ", ".join(d.name for d in ziele) + ". Welches genau?"
        an = {"an": True, "ein": True, "aus": False}.get(aktion)
        umschalten = aktion == "umschalten"
        if helligkeit is not None:
            helligkeit = max(1, min(100, int(helligkeit)))

        async def eins(d):
            try:
                neu = await d.set(an=an, helligkeit=helligkeit, umschalten=umschalten)
                zustand = "an" if neu else "aus" if neu is not None else "unbekannt"
                return f"{d.name}: {zustand}" + (f" ({helligkeit} %)" if helligkeit and neu else "")
            except NurMessung:
                w = f", misst gerade {round(d.leistung)} Watt" if d.leistung is not None else ""
                return f"{d.name}: ist nur ein Strommessgerät ohne Schalter{w}"
            except Exception as e:  # noqa: BLE001
                return f"{d.name}: {fehlertext(e)}"

        ergebnisse = await asyncio.gather(*(eins(d) for d in ziele))
        return "; ".join(ergebnisse)

    async def status(self, geraet=None):
        ziele = self.find(geraet) if geraet else self.devices
        if not ziele:
            return "Keine passenden Geräte."

        async def eins(d):
            try:
                ist = await d.set()
                w = f", {round(d.leistung)} Watt" if d.leistung is not None else ""
                if d.comp == "PM1":
                    return f"{d.name} ({d.raum or '–'}): Messgerät{w}"
                return f"{d.name} ({d.raum or '–'}): {'an' if ist else 'aus' if ist is not None else 'unbekannt'}{w}"
            except Exception as e:  # noqa: BLE001
                return f"{d.name}: {fehlertext(e)}"

        zeilen = await asyncio.gather(*(eins(d) for d in ziele))
        txt = "; ".join(zeilen)
        if not geraet:
            summe = sum(d.leistung for d in ziele if d.comp != "PM1" and d.leistung is not None)
            mess = [d for d in ziele if d.comp == "PM1" and d.leistung is not None]
            txt += f".\nZusammen ziehen die geschalteten Geräte mit Strommessung gerade {round(summe)} Watt"
            if mess:
                txt += " (Messgeräte wie PV/Balkonkraftwerk extra: " + ", ".join(f"{d.name} {round(d.leistung)} W" for d in mess) + ")"
            txt += ". Geräte ohne Messung (z.B. Lampen) sind nicht eingerechnet."
        return txt


# ---------------------------------------------------------------- Ansicht im Fenster
async def _eintrag(i, d, an=None, helligkeit=None, umschalten=False):
    e = {"id": i, "name": d.name, "raum": d.raum or "Ohne Raum", "art": d.art, "typ": d.typ,
         "dimmbar": bool(d.d.get("dimmbar")), "an": None, "erreichbar": True, "fehler": "",
         "messgeraet": False, "leistung": None, "helligkeit": None,
         "key": f"{d.typ}|{d.host}|{d.kanal}", "energie_wh": None, "ret_wh": None}
    try:
        ist = await d.set(an=an, helligkeit=helligkeit, umschalten=umschalten)
        e["an"] = ist
        if helligkeit is not None:
            d.helligkeit = helligkeit
    except NurMessung:
        pass
    except Exception as ex:  # noqa: BLE001
        e["erreichbar"] = False
        e["fehler"] = fehlertext(ex)
    e["messgeraet"] = d.comp == "PM1" or d.art == "messgeraet"
    e["leistung"] = round(d.leistung, 1) if d.leistung is not None else None
    e["helligkeit"] = d.helligkeit
    e["energie_wh"], e["ret_wh"] = d.energie, d.ret_energie
    e["quelle"], e["nova_zeit"] = d.quelle, d.nova_zeit
    return e


# ---------------------------------------------------------------- Einschaltzustand nach Neustart (Shelly)
EINSCHALT_TEXT = {"restore_last": "letzter Zustand", "off": "aus", "on": "an", "match_input": "aus (wie Taste)",
                  "toggle": "umgeschaltet"}


async def einschaltzustand(home):
    """Was macht jede Shelly-Steckdose nach einem Neustart/Stromausfall? (nur lesen)"""
    async def eins(d):
        if d.typ != "shelly2":
            return None
        try:
            comp = await d._shelly2_comp()
            if comp not in ("Switch", "Light"):
                return None
            cfg = await d._get(f"/rpc/{comp}.GetConfig", {"id": d.kanal})
            st = await d._get("/rpc/Sys.GetStatus")
            return {"name": d.name, "host": d.host, "zustand": cfg.get("initial_state"),
                    "text": EINSCHALT_TEXT.get(cfg.get("initial_state"), cfg.get("initial_state")),
                    "uptime": st.get("uptime"), "update": ((st.get("available_updates") or {}).get("stable") or {}).get("version")}
        except Exception as ex:  # noqa: BLE001
            return {"name": d.name, "host": d.host, "fehler": fehlertext(ex)}
    return [x for x in await asyncio.gather(*(eins(d) for d in home.devices)) if x]


async def einschaltzustand_setzen(home, wert="restore_last"):
    """Stellt bei allen Shelly-Schaltern ein, was nach einem Neustart passiert (Standard: letzten Zustand behalten)."""
    if wert not in ("restore_last", "off", "on"):
        raise ValueError("ungültiger Wert")
    import json as _json

    async def eins(d):
        if d.typ != "shelly2":
            return None
        try:
            comp = await d._shelly2_comp()
            if comp not in ("Switch", "Light"):
                return None
            # JSON ohne Leerzeichen: httpx macht aus Leerzeichen ein "+", das die Shelly nicht versteht (Fehler 500)
            await d._get(f"/rpc/{comp}.SetConfig", {"id": d.kanal,
                                                    "config": _json.dumps({"initial_state": wert}, separators=(",", ":"))})
            return f"{d.name}: ok"
        except Exception as ex:  # noqa: BLE001
            return f"{d.name}: {fehlertext(ex)}"
    return [x for x in await asyncio.gather(*(eins(d) for d in home.devices)) if x]


async def liste(home):
    """Alle Geräte mit aktuellem Zustand – für die Smart-Home-Ansicht."""
    return list(await asyncio.gather(*(_eintrag(i, d) for i, d in enumerate(home.devices))))


async def live(home, indizes, zeitlimit=3.0):
    """Abfrage der Leistung für die Live-Anzeige (alle 5 Sekunden). Ein Gerät, das gerade noch eine Anfrage
    bearbeitet, wird übersprungen statt eine zweite zu bekommen – und Anfragen werden nicht mehr mittendrin
    abgebrochen (halb offene Verbindungen belasten die Steckdosen)."""
    idx = [i for i in indizes if 0 <= i < len(home.devices)]

    async def eins(i):
        d = home.devices[i]
        if d.beschaeftigt:
            return None
        e = await _eintrag(i, d)
        return e if e["erreichbar"] else None
    token = ZEITLIMIT.set(zeitlimit)   # gilt nur für diese Abfrage
    try:
        werte = await asyncio.gather(*(eins(i) for i in idx))
    finally:
        ZEITLIMIT.reset(token)
    return [e for e in werte if e and e["erreichbar"]]


async def setze(home, idx, an=None, helligkeit=None, umschalten=False):
    if not isinstance(idx, int) or not 0 <= idx < len(home.devices):
        return None
    if helligkeit is not None:
        helligkeit = max(1, min(100, int(helligkeit)))
    return await _eintrag(idx, home.devices[idx], an=an, helligkeit=helligkeit, umschalten=umschalten)


async def geraetename(d):
    """Liest den Namen, den das Gerät selbst gespeichert hat (Shelly-App / Tasmota-Weboberfläche)."""
    if d.typ == "shelly2":
        cfg = await d._get("/rpc/Shelly.GetConfig")
        for comp in ("switch", "light", "pm1", "em1", "cover"):
            c = cfg.get(f"{comp}:{d.kanal}")
            if isinstance(c, dict) and c.get("name"):
                return c["name"]
        return (cfg.get("sys", {}).get("device", {}) or {}).get("name")
    if d.typ == "shelly1":
        st = await d._get("/settings")
        kan = st.get("relays") or st.get("lights") or []
        if len(kan) > d.kanal and (kan[d.kanal] or {}).get("name"):
            return kan[d.kanal]["name"]
        return st.get("name")
    if d.typ == "tasmota":
        r = await d._get("/cm", {"cmnd": "FriendlyName1"})
        return r.get("FriendlyName1")
    return None


async def namen_holen(home):
    """Übernimmt die Gerätenamen in geraete.json. Der alte Name bleibt als Zweitname erhalten."""
    details = []

    async def eins(d):
        if d.typ not in ("shelly1", "shelly2", "tasmota"):
            details.append({"name": d.name, "info": "Name nur in der Hersteller-App – bitte in Jarvis bearbeiten"})
            return None
        try:
            n = await geraetename(d)
        except Exception as e:  # noqa: BLE001
            details.append({"name": d.name, "info": fehlertext(e)})
            return None
        n = (n or "").strip()
        if not n:
            details.append({"name": d.name, "info": "im Gerät ist kein Name gespeichert"})
            return None
        if n == d.name:
            details.append({"name": d.name, "info": "schon aktuell"})
            return None
        return (d, n)

    treffer = [t for t in await asyncio.gather(*(eins(d) for d in home.devices)) if t]
    if not treffer:
        return [], details
    data = json.loads(home.file.read_text(encoding="utf-8"))
    aenderungen = []
    for d, neu in treffer:
        for e in data.get("geraete", []):
            if e.get("typ") == d.typ and e.get("host") == d.host and int(e.get("kanal", 0)) == d.kanal \
                    and e.get("name") == d.name:
                alt = e["name"]
                e["name"] = neu
                e["aliases"] = list(dict.fromkeys((e.get("aliases") or []) + [alt]))
                aenderungen.append({"alt": alt, "neu": neu})
                break
    home.file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    home.load()
    return aenderungen, details


def bearbeiten(home, idx, name=None, raum=None, art=None):
    """Ändert Name, Raum oder Art eines Geräts in geraete.json. Der alte Name bleibt als Zweitname."""
    if not isinstance(idx, int) or not 0 <= idx < len(home.devices):
        return False
    d = home.devices[idx]
    data = json.loads(home.file.read_text(encoding="utf-8"))
    for e in data.get("geraete", []):
        if e.get("typ") == d.typ and e.get("host") == d.host and int(e.get("kanal", 0)) == d.kanal \
                and e.get("name") == d.name:
            name = (name or "").strip()[:60]
            if name and name != e["name"]:
                e["aliases"] = list(dict.fromkeys((e.get("aliases") or []) + [e["name"]]))
                e["name"] = name
            if raum is not None:
                e["raum"] = raum.strip()[:40]
            if art in ("licht", "steckdose", "schalter", "messgeraet", "pv"):
                e["art"] = art
            home.file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            home.load()
            return True
    return False
