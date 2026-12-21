"""Daikin-Klimageräte über die Onecta-Cloud (für WLAN-Adapter BRP069C4x ohne lokale Schnittstelle).

Einrichtung (einmalig, in Jarvis unter Smart Home › Geräte › Klima):
  1. developer.cloud.daikineurope.com – mit dem Onecta-App-Konto anmelden, App anlegen,
     Name klein schreiben (z. B. „jarvis“), Beschreibung ausfüllen,
     Redirect-URI:  https://my.home-assistant.io/redirect/oauth  (in Jarvis änderbar)
  2. Client-ID und Client-Secret in Jarvis eintragen, „Bei Daikin anmelden“
  3. Nach der Anmeldung landet der Browser auf der Redirect-Seite – deren komplette Adresse (…?code=…) in Jarvis einfügen.

Daikin erlaubt nur 200 Anfragen pro Tag (20 pro Minute). Jarvis teilt sich das ein:
  * eine Abfrage liefert alle Geräte auf einmal, Standard alle 15 Minuten (~96/Tag)
  * Befehle kosten je 1 Anfrage, der Zustand wird danach lokal übernommen (keine Extra-Abfrage)
  * wird das Budget knapp, fragt Jarvis seltener ab; bei Sperre (429) wartet er die genannte Zeit
Zugangsdaten und Tokens liegen nur lokal in daikin.json.
"""
import asyncio
import datetime as dt
import json
import secrets
import threading
import time
import urllib.parse
from pathlib import Path

import httpx

IDP = "https://idp.onecta.daikineurope.com/v1/oidc"
API = "https://api.onecta.daikineurope.com/v1"
# Diese Adresse akzeptiert das Daikin-Portal erprobt (lokale Adressen wie https://localhost werden oft abgelehnt).
# Jarvis braucht von dort nur den Code aus der Adresszeile – was die Seite anzeigt, ist egal.
REDIRECT = "https://my.home-assistant.io/redirect/oauth"
SCOPE = "openid onecta:basic.integration"
TAGESLIMIT = 200

MODI = {"heating": "Heizen", "cooling": "Kühlen", "auto": "Auto", "dry": "Trocknen", "fanOnly": "Lüften"}
MODI_REV = {v.lower(): k for k, v in MODI.items()} | {"heizen": "heating", "kühlen": "cooling", "kuehlen": "cooling",
                                                       "trocknen": "dry", "lüften": "fanOnly", "lueften": "fanOnly",
                                                       "ventilator": "fanOnly", "automatisch": "auto"}
STANDARD_RAEUME = {}   # IP-Adresse -> Raumname; wird beim Einrichten in daikin.json gespeichert


class DaikinFehler(Exception):
    pass


def _wert(c, *pfad, default=None):
    """Sicher in verschachtelten Onecta-Daten lesen: _wert(mp, 'sensoryData', 'value', 'roomTemperature', 'value')"""
    for p in pfad:
        if not isinstance(c, dict) or p not in c:
            return default
        c = c[p]
    return c


class Daikin:
    def __init__(self, base: Path, log=print):
        self.datei = base / "daikin.json"
        self.log = log
        self.lock = threading.Lock()
        self.d = {"client_id": "", "client_secret": "", "redirect": REDIRECT, "token": {}, "raeume": dict(STANDARD_RAEUME),
                  "zaehler": {"tag": "", "anzahl": 0}, "intervall_min": 15}
        if self.datei.exists():
            try:
                self.d.update(json.loads(self.datei.read_text(encoding="utf-8")))
            except Exception as e:  # noqa: BLE001
                self.log(f"daikin.json defekt: {e}")
        self.geraete = []          # aufbereitete Geräte für Oberfläche/Sprache
        self.roh = []              # letzte Rohdaten (für Befehle)
        self.stand = None          # Zeitpunkt der letzten Abfrage
        self.rest_tag = None       # von Daikin gemeldetes Restbudget (Header), falls vorhanden
        self.gesperrt_bis = 0.0    # nach 429
        self.fehler = ""
        self._state = None
        self._abfrage_lock = asyncio.Lock()

    # ------------------------------------------------------------ Speicher
    def _speichern(self):
        with self.lock:
            self.datei.write_text(json.dumps(self.d, indent=2, ensure_ascii=False), encoding="utf-8")

    @property
    def verbunden(self):
        return bool(self.d.get("token", {}).get("refresh_token"))

    @property
    def eingerichtet(self):
        return bool(self.d.get("client_id") and self.d.get("client_secret"))

    def _zaehlen(self):
        heute = dt.date.today().isoformat()
        z = self.d.setdefault("zaehler", {"tag": heute, "anzahl": 0})
        if z.get("tag") != heute:
            z["tag"], z["anzahl"] = heute, 0
        z["anzahl"] += 1

    @property
    def heute_benutzt(self):
        z = self.d.get("zaehler", {})
        return z.get("anzahl", 0) if z.get("tag") == dt.date.today().isoformat() else 0

    @property
    def rest(self):
        """Verbleibende Anfragen heute – Daikins Angabe, sonst eigene Zählung."""
        return self.rest_tag if self.rest_tag is not None else max(0, TAGESLIMIT - self.heute_benutzt)

    def intervall(self):
        """Abfrage-Abstand in Sekunden, passend zum Restbudget bis Mitternacht."""
        basis = max(10, int(self.d.get("intervall_min", 15))) * 60
        jetzt = dt.datetime.now()
        bis_mitternacht = (dt.datetime.combine(jetzt.date() + dt.timedelta(days=1), dt.time()) - jetzt).total_seconds()
        reserve = 30   # für Befehle freihalten
        frei = self.rest - reserve
        if frei <= 0:
            return None    # nur noch Befehle
        return max(basis, int(bis_mitternacht / frei) + 1)

    # ------------------------------------------------------------ Anmeldung
    @property
    def redirect(self):
        return self.d.get("redirect") or REDIRECT

    def zugang_setzen(self, client_id, client_secret, redirect=None):
        client_id, client_secret = (client_id or "").strip(), (client_secret or "").strip()
        if not client_secret and client_id == self.d.get("client_id") and self.d.get("client_secret"):
            client_secret = self.d["client_secret"]      # Feld leer gelassen -> gespeichertes Secret weiter nutzen
        if not client_id or not client_secret:
            raise DaikinFehler("Client-ID und Client-Secret werden beide gebraucht.")
        if redirect is not None:
            redirect = redirect.strip()
            if not redirect.startswith("https://") or " " in redirect:
                raise DaikinFehler("Die Redirect URI muss mit https:// beginnen – genau so wie im Daikin-Portal eingetragen.")
            self.d["redirect"] = redirect
        if client_id != self.d.get("client_id"):
            self.d["token"] = {}
        self.d["client_id"], self.d["client_secret"] = client_id, client_secret
        self._speichern()

    def anmelde_url(self):
        if not self.eingerichtet:
            raise DaikinFehler("Erst Client-ID und Client-Secret eintragen.")
        self._state = secrets.token_urlsafe(24)
        return IDP + "/authorize?" + urllib.parse.urlencode({
            "response_type": "code", "client_id": self.d["client_id"], "redirect_uri": self.redirect,
            "scope": SCOPE, "state": self._state})

    async def code_einloesen(self, eingabe):
        """Nimmt die komplette Adresse (…?code=…&state=…) oder nur den Code."""
        eingabe = (eingabe or "").strip()
        # my.home-assistant.io leitet weiter auf …/_change/?redirect=oauth%2F%3Fcode%3D…  -> auspacken
        for _ in range(3):
            q0 = urllib.parse.parse_qs(eingabe.split("?", 1)[-1]) if "?" in eingabe else {}
            innen = (q0.get("redirect") or [""])[0]
            if "code=" not in eingabe.split("?", 1)[-1].split("redirect=", 1)[0] and "code=" in innen:
                eingabe = "https://x/" + innen
            else:
                break
        code, state = eingabe, None
        if "?" in eingabe or "=" in eingabe:
            q = urllib.parse.parse_qs(eingabe.split("?", 1)[-1])
            if q.get("error"):
                raise DaikinFehler(f"Daikin meldet: {q.get('error_description', q['error'])[0]} – bitte noch einmal anmelden.")
            code = (q.get("code") or [""])[0]
            state = (q.get("state") or [None])[0]
        if not code:
            raise DaikinFehler("In der eingefügten Adresse steht kein Code (…?code=…).")
        if state and self._state and state != self._state:
            raise DaikinFehler("Die Adresse gehört zu einer älteren Anmeldung – bitte noch einmal „Bei Daikin anmelden“.")
        await self._token({"grant_type": "authorization_code", "code": code, "redirect_uri": self.redirect})
        self._state = None
        await self.abfragen(erzwingen=True)

    async def _token(self, daten):
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(IDP + "/token", data={**daten, "client_id": self.d["client_id"],
                                                   "client_secret": self.d["client_secret"]},
                             headers={"Content-Type": "application/x-www-form-urlencoded"})
        if r.status_code >= 400:
            try:
                j = r.json()
                msg = j.get("error_description") or j.get("error") or r.text[:200]
            except ValueError:
                msg = r.text[:200]
            if daten.get("grant_type") == "refresh_token":
                self.d["token"] = {}
                self._speichern()
                raise DaikinFehler("Die Daikin-Anmeldung ist abgelaufen – bitte unter Smart Home › Klima neu anmelden.")
            raise DaikinFehler(f"Anmeldung abgelehnt: {msg}")
        t = r.json()
        alt = self.d.get("token", {})
        self.d["token"] = {"access_token": t["access_token"],
                           "refresh_token": t.get("refresh_token") or alt.get("refresh_token"),
                           "ablauf": time.time() + int(t.get("expires_in", 3600)) - 60}
        self._speichern()

    async def _zugriff(self):
        t = self.d.get("token", {})
        if not t.get("refresh_token"):
            raise DaikinFehler("Daikin ist noch nicht verbunden.")
        if not t.get("access_token") or time.time() > t.get("ablauf", 0):
            await self._token({"grant_type": "refresh_token", "refresh_token": t["refresh_token"]})
        return self.d["token"]["access_token"]

    def abmelden(self):
        self.d["token"] = {}
        self.geraete, self.roh, self.stand = [], [], None
        self._speichern()

    # ------------------------------------------------------------ API
    async def _anfrage(self, methode, pfad, body=None):
        if time.time() < self.gesperrt_bis:
            rest = int(self.gesperrt_bis - time.time())
            raise DaikinFehler(f"Daikin hat das Tageslimit erreicht – wieder möglich in etwa {rest // 3600} h {rest % 3600 // 60} min.")
        token = await self._zugriff()
        self._zaehlen()
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.request(methode, API + pfad, json=body,
                                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
        self._speichern()
        h = {k.lower(): v for k, v in r.headers.items()}
        if "x-ratelimit-remaining-day" in h:
            try:
                self.rest_tag = int(h["x-ratelimit-remaining-day"])
            except ValueError:
                pass
        if r.status_code == 429:
            warte = int(h.get("retry-after", "3600") or 3600)
            self.gesperrt_bis = time.time() + warte
            raise DaikinFehler(f"Daikin-Limit erreicht – Pause für {warte // 60} Minuten.")
        if r.status_code == 401:
            self.d["token"]["access_token"] = ""
            raise DaikinFehler("Daikin hat die Anmeldung abgelehnt – bitte erneut versuchen.")
        if r.status_code >= 400:
            raise DaikinFehler(f"Daikin-Fehler {r.status_code}: {r.text[:160]}")
        return r.json() if r.content and "json" in h.get("content-type", "") else None

    async def abfragen(self, erzwingen=False):
        """Alle Geräte mit einer einzigen Anfrage holen."""
        async with self._abfrage_lock:
            if not erzwingen and self.stand and time.time() - self.stand < 60:
                return self.geraete
            try:
                self.roh = await self._anfrage("GET", "/gateway-devices") or []
                self.geraete = [g for g in (self._aufbereiten(x) for x in self.roh) if g]
                self.stand = time.time()
                self.fehler = ""
            except DaikinFehler as e:
                self.fehler = str(e)
                raise
            return self.geraete

    def _aufbereiten(self, gd):
        mps = gd.get("managementPoints", [])
        cc = next((m for m in mps if m.get("managementPointType") == "climateControl"), None)
        if not cc:
            return None
        gw = next((m for m in mps if m.get("managementPointType") == "gateway"), {})
        ip = _wert(gw, "ipAddress", "value", default="")
        name = self.d.get("raeume", {}).get(ip) or _wert(cc, "name", "value") or _wert(gw, "name", "value") or "Klimagerät"
        modus = _wert(cc, "operationMode", "value", default="")
        tc = _wert(cc, "temperatureControl", "value", "operationModes", default={}) or {}
        sp = _wert(tc, modus, "setpoints", "roomTemperature", default={}) or {}
        fan = _wert(cc, "fanControl", "value", "operationModes", modus, "fanSpeed", default={}) or {}
        fan_modus = _wert(fan, "currentMode", "value")
        fan_stufe = _wert(fan, "modes", "fixed", "value")
        return {
            "id": gd.get("_id") or gd.get("id"), "mp": cc.get("embeddedId", "climateControl"), "name": name, "ip": ip,
            "an": _wert(cc, "onOffMode", "value") == "on",
            "modus": modus, "modus_name": MODI.get(modus, modus),
            "modi": [m for m in (_wert(cc, "operationMode", "values", default=[]) or list(MODI)) if m in MODI],
            "raum_temp": _wert(cc, "sensoryData", "value", "roomTemperature", "value"),
            "aussen_temp": _wert(cc, "sensoryData", "value", "outdoorTemperature", "value"),
            "soll": sp.get("value"), "soll_min": sp.get("minValue", 10), "soll_max": sp.get("maxValue", 32),
            "soll_schritt": sp.get("stepValue", 0.5), "soll_einstellbar": bool(sp) and modus not in ("fanOnly", "dry"),
            "luefter": "auto" if fan_modus == "auto" else ("leise" if fan_modus == "quiet" else (f"Stufe {fan_stufe}" if fan_stufe else fan_modus)),
            "luefter_stufen": _wert(fan, "modes", "fixed", "maxValue", default=5),
            "online": _wert(gd, "isCloudConnectionUp", "value", default=True) is not False,
            "powerful": _wert(cc, "powerfulMode", "value") == "on",
        }

    def finden(self, wer):
        wer = (wer or "").strip().lower()
        if not wer or wer in ("alle", "alles", "überall", "ueberall"):
            return list(self.geraete)
        treffer = [g for g in self.geraete if wer in g["name"].lower() or g["name"].lower() in wer or wer == g["ip"]]
        return treffer

    async def _patch(self, g, merkmal, wert, pfad=None):
        body = {"value": wert}
        if pfad:
            body["path"] = pfad
        await self._anfrage("PATCH", f"/gateway-devices/{g['id']}/management-points/{g['mp']}/characteristics/{merkmal}", body)

    async def steuern(self, g, an=None, modus=None, temperatur=None, luefter=None):
        """Führt nur die nötigen Befehle aus (je 1 Anfrage) und übernimmt den Zustand lokal."""
        meldungen = []
        if modus:
            m = MODI_REV.get(str(modus).lower(), modus)
            if m not in MODI:
                raise DaikinFehler(f"Unbekannter Modus '{modus}'. Möglich: {', '.join(MODI.values())}.")
            if m != g["modus"]:
                await self._patch(g, "operationMode", m)
                g["modus"], g["modus_name"] = m, MODI[m]
                meldungen.append(f"Modus {MODI[m]}")
        if temperatur is not None:
            if g["modus"] in ("fanOnly", "dry"):
                raise DaikinFehler(f"Im Modus {g['modus_name']} lässt sich keine Temperatur einstellen.")
            schritt = g.get("soll_schritt") or 0.5
            t = round(round(float(temperatur) / schritt) * schritt, 1)
            t = min(g.get("soll_max", 32), max(g.get("soll_min", 10), t))
            if t != g.get("soll"):
                await self._patch(g, "temperatureControl", t, f"/operationModes/{g['modus']}/setpoints/roomTemperature")
                g["soll"] = t
            meldungen.append(f"{str(t).replace('.', ',')} °C")
        if luefter:
            lf = str(luefter).lower()
            if lf in ("auto", "automatisch"):
                await self._patch(g, "fanControl", "auto", f"/operationModes/{g['modus']}/fanSpeed/currentMode")
                g["luefter"] = "auto"
            elif lf in ("leise", "quiet", "flüster", "fluester"):
                await self._patch(g, "fanControl", "quiet", f"/operationModes/{g['modus']}/fanSpeed/currentMode")
                g["luefter"] = "leise"
            else:
                stufe = int("".join(ch for ch in lf if ch.isdigit()) or 0)
                if not 1 <= stufe <= int(g.get("luefter_stufen") or 5):
                    raise DaikinFehler(f"Lüfterstufe 1 bis {g.get('luefter_stufen') or 5}, 'auto' oder 'leise'.")
                await self._patch(g, "fanControl", "fixed", f"/operationModes/{g['modus']}/fanSpeed/currentMode")
                await self._patch(g, "fanControl", stufe, f"/operationModes/{g['modus']}/fanSpeed/modes/fixed")
                g["luefter"] = f"Stufe {stufe}"
            meldungen.append(f"Lüfter {g['luefter']}")
        if an is not None and bool(an) != g["an"]:
            await self._patch(g, "onOffMode", "on" if an else "off")
            g["an"] = bool(an)
            meldungen.append("eingeschaltet" if an else "ausgeschaltet")
        elif an and not meldungen:
            meldungen.append("war schon an")
        elif an is False and not meldungen:
            meldungen.append("war schon aus")
        return meldungen

    def zustand(self):
        intervall = self.intervall() if self.verbunden else None
        return {"type": "klima", "eingerichtet": self.eingerichtet, "verbunden": self.verbunden,
                "geraete": self.geraete, "fehler": self.fehler, "redirect": self.redirect,
                "stand": dt.datetime.fromtimestamp(self.stand).strftime("%H:%M") if self.stand else None,
                "benutzt": self.heute_benutzt, "rest": self.rest, "limit": TAGESLIMIT,
                "intervall_min": round(intervall / 60) if intervall else None,
                "client_id": self.d.get("client_id", ""), "secret_gespeichert": bool(self.d.get("client_secret"))}
