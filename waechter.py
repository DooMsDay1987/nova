"""Hinweise von selbst: Nova schaut alle paar Minuten nach und meldet sich, wenn etwas auffällt.

- Festplatte fast voll (Schwelle einstellbar, Standard 90 %)
- Ein Gerät verbraucht heute deutlich mehr als an einem normalen Tag (Vergleich mit den letzten 7 Tagen)
- Ein Smart-Home-Gerät ist seit über 30 Minuten nicht erreichbar

Jeder Hinweis kommt höchstens einmal am Tag (bzw. erst wieder, wenn er sich deutlich verschlimmert).
Hinweise landen in wissen/cache/hinweise.json (letzte 60) – Nova kann sie mit hinweise_lesen abfragen.
"""
import datetime as dt
import json
import sys
import threading
import time
from pathlib import Path

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None

IS_WIN = sys.platform == "win32"


class Waechter:
    def __init__(self, base: Path, cfg, log=print):
        self.base = Path(base)
        self.cfg = cfg
        self.log = log
        self.datei = self.base / "wissen" / "cache" / "hinweise.json"
        self.lock = threading.Lock()
        self.liste = self._laden()
        self.gemeldet = {}        # schlüssel -> (datum, wert)
        self.weg_seit = {}        # geräte-key -> zeitpunkt, seit dem es nicht erreichbar ist
        self.war_da = set()       # geräte, die in dieser Sitzung schon einmal erreichbar waren
        self.zuletzt_an = {}      # geräte-key -> letzter bekannter Schaltzustand
        self.on_hinweis = None    # async/sync Rückruf(hinweis) – app.py setzt ihn
        self.energie = None

    # ------------------------------------------------------------ Einstellungen
    def e(self, key, std):
        return (self.cfg.get("hinweise") or {}).get(key, std)

    @property
    def an(self):
        return bool(self.e("an", True))

    # ------------------------------------------------------------ Speichern
    def _laden(self):
        try:
            d = json.loads(self.datei.read_text(encoding="utf-8"))
            return [h for h in d if isinstance(h, dict) and h.get("text")][-60:]
        except (OSError, ValueError):
            return []

    def _speichern(self):
        try:
            self.datei.parent.mkdir(parents=True, exist_ok=True)
            self.datei.write_text(json.dumps(self.liste[-60:], ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass

    def _neu(self, schluessel, text, art, wert=None, schlimmer=None, **extra):
        """Meldet einmal am Tag – oder erneut, wenn der Wert um 'schlimmer' gestiegen ist."""
        heute = dt.date.today().isoformat()
        alt = self.gemeldet.get(schluessel)
        if alt and alt[0] == heute and (schlimmer is None or wert is None or alt[1] is None or wert < alt[1] + schlimmer):
            return None
        if not alt:   # nach einem Neustart: schon heute gemeldet?
            for h in reversed(self.liste):
                if h.get("schluessel") == schluessel and h.get("zeit", "")[:10] == heute:
                    self.gemeldet[schluessel] = (heute, h.get("wert"))
                    if schlimmer is None or wert is None or h.get("wert") is None or wert < h["wert"] + schlimmer:
                        return None
        self.gemeldet[schluessel] = (heute, wert)
        h = {"zeit": dt.datetime.now().isoformat(timespec="seconds"), "art": art, "text": text,
             "schluessel": schluessel, "wert": wert, **extra}
        with self.lock:
            self.liste.append(h)
            self.liste = self.liste[-60:]
            self._speichern()
        self.log(f"Hinweis: {text}")
        return h

    # ------------------------------------------------------------ Prüfungen
    def festplatten(self):
        if psutil is None:
            return []
        grenze = float(self.e("festplatte_prozent", 90))
        out = []
        try:
            teile = psutil.disk_partitions(all=False)
        except Exception:  # noqa: BLE001
            return []
        for p in teile:
            if "cdrom" in (p.opts or "") or not p.fstype or (not IS_WIN and not p.mountpoint.startswith(("/", "/home"))):
                continue
            try:
                u = psutil.disk_usage(p.mountpoint)
            except (OSError, PermissionError):
                continue
            if u.total < 8 * 1024 ** 3 or u.percent < grenze:
                continue
            name = p.device.rstrip("\\/") if IS_WIN else p.mountpoint
            frei = u.free / 1024 ** 3
            h = self._neu(f"platte:{name}", f"Festplatte {name} ist zu {round(u.percent)} % voll – nur noch "
                          f"{str(round(frei, 1)).replace('.', ',')} GB frei.", "festplatte", round(u.percent), 3)
            if h:
                out.append(h)
        return out

    def geraete(self, eintraege):
        """Wird von der Energie-Schleife jede Minute mit der Geräteliste aufgerufen."""
        if not self.an:
            return []
        jetzt, out = time.time(), []
        for e in eintraege or []:
            key = e.get("key")
            if not key:
                continue
            h = self._ausgegangen(e, jetzt)
            if h:
                out.append(h)
            if e.get("erreichbar"):
                self.war_da.add(key)
                self.weg_seit.pop(key, None)
                continue
            if key not in self.war_da or not self.e("offline", True):
                continue          # war nie erreichbar (z.B. ausgesteckt) – kein Alarm
            seit = self.weg_seit.setdefault(key, jetzt)
            if jetzt - seit >= 30 * 60:
                h = self._neu(f"offline:{key}", f"{e.get('name') or key} ist seit {round((jetzt - seit) / 60)} Minuten "
                              "nicht erreichbar (Strom weg oder WLAN-Problem?).", "offline")
                if h:
                    out.append(h)
        return out

    GRUND = {"init": "die Steckdose ist neu gestartet (Absturz, WLAN-Problem oder kurzer Stromausfall) und danach "
                     "aus geblieben",
             "HTTP_in": "ein Befehl über das Netzwerk – nicht von Nova (andere App, Skript oder Hausautomation)",
             "WS_in": "eine andere App über das Netzwerk", "cloud": "die Shelly-App/Cloud",
             "button": "die Taste am Gerät", "schedule": "ein Zeitplan in der Steckdose", "timer": "ein Timer (Auto-Aus)",
             "matter": "Matter (z.B. Alexa, Google Home, Apple Home)", "MQTT": "MQTT (Hausautomation)",
             "limit_switch": "der Überlastschutz", "overpower": "der Überlastschutz (zu viel Leistung)",
             "overtemp": "der Überhitzungsschutz", "overvoltage": "der Überspannungsschutz"}

    def _ausgegangen(self, e, jetzt):
        """Ging ein Gerät aus, ohne dass Nova es geschaltet hat? → Protokoll + Hinweis mit Grund."""
        key, an = e.get("key"), e.get("an")
        if not e.get("erreichbar") or an is None:
            return None
        vorher = self.zuletzt_an.get(key)
        self.zuletzt_an[key] = an
        if vorher is not True or an is not False:
            return None
        if jetzt - float(e.get("nova_zeit") or 0) < 300:
            return None             # hat Nova selbst geschaltet (steht schon im Protokoll)
        q = e.get("quelle") or ""
        grund = self.GRUND.get(q) or (f"Auslöser laut Gerät: {q}" if q else "unbekannt")
        self.log(f"Smart Home: {e.get('name')} ist von selbst ausgegangen – Grund: {grund} (Quelle „{q or '?'}“)")
        if not self.an or not self.e("ausgegangen", True):
            return None
        return self._neu(f"aus:{key}:{int(jetzt // 600)}", f"{e.get('name')} ist ausgegangen – nicht durch Nova. "
                         f"Grund: {grund}.", "offline")

    def verbrauch(self):
        """Gerät verbraucht heute deutlich mehr als sonst an einem ganzen Tag."""
        if not self.energie or not self.e("verbrauch", True):
            return []
        faktor = float(self.e("verbrauch_faktor", 1.5))
        try:
            tage, namen = self.energie.geraete_tage(8)
        except Exception as e:  # noqa: BLE001
            self.log(f"Hinweise/Verbrauch: {e}")
            return []
        heute = dt.date.today().isoformat()
        out = []
        for key, werte in tage.items():
            frueher = [wh for tag, wh in werte.items() if tag != heute]
            if len(frueher) < 3:
                continue        # zu wenig Vergleichstage
            schnitt = sum(frueher) / len(frueher)
            h_wh = werte.get(heute, 0.0)
            if schnitt < 200 or h_wh < schnitt * faktor or h_wh - schnitt < 800:
                continue
            text = (f"{namen.get(key, key)} hat heute schon {str(round(h_wh / 1000, 1)).replace('.', ',')} kWh "
                    f"verbraucht – sonst sind es im Schnitt {str(round(schnitt / 1000, 1)).replace('.', ',')} kWh "
                    "am ganzen Tag.")
            h = self._neu(f"verbrauch:{key}", text, "verbrauch", round(h_wh / 1000, 1), 1.0)
            if h:
                out.append(h)
        return out

    def bericht(self, monat, text):
        """Der monatliche Energiebericht liegt bereit (app.bericht_loop)."""
        return self._neu(f"bericht:{monat}", text, "bericht", monat=monat) if self.an else None

    def pruefen(self):
        if not self.an:
            return []
        out = []
        if self.e("festplatte", True):
            out += self.festplatten()
        out += self.verbrauch()
        return out

    # ------------------------------------------------------------ Abfragen
    def letzte(self, stunden=48):
        grenze = (dt.datetime.now() - dt.timedelta(hours=stunden)).isoformat(timespec="seconds")
        return [h for h in self.liste if h.get("zeit", "") >= grenze]

    def als_text(self, stunden=48):
        hs = self.letzte(stunden)
        if not hs:
            return "Es gibt keine neuen Hinweise – alles im grünen Bereich."
        z = []
        for h in hs[-8:]:
            t = dt.datetime.fromisoformat(h["zeit"])
            tag = "heute" if t.date() == dt.date.today() else "gestern" if t.date() == dt.date.today() - dt.timedelta(days=1) \
                else t.strftime("%d.%m.")
            z.append(f"- {tag} {t:%H:%M}: {h['text']}")
        return "Hinweise der letzten Zeit:\n" + "\n".join(z)

    def zustand(self):
        return {"an": self.an, "festplatte": bool(self.e("festplatte", True)),
                "festplatte_prozent": self.e("festplatte_prozent", 90), "verbrauch": bool(self.e("verbrauch", True)),
                "verbrauch_faktor": self.e("verbrauch_faktor", 1.5), "offline": bool(self.e("offline", True)),
                "vorlesen": bool(self.e("vorlesen", False)), "ausgegangen": bool(self.e("ausgegangen", True)),
                "liste": list(reversed(self.liste[-15:]))}
