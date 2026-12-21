"""Smart-Home-Szenen und Zeitpläne.

Eine Szene merkt sich für mehrere Geräte, ob sie an oder aus sein sollen (bei Lampen auch die Helligkeit) –
„Filmabend“, „Gute Nacht“. Ein Zeitplan startet zu einer Uhrzeit (oder bei Sonnenauf-/-untergang) an
bestimmten Wochentagen eine Szene oder schaltet ein einzelnes Gerät.

Gespeichert in szenen.json im Programmordner (persönlich, nie auf GitHub, wird von Updates nicht angefasst).
Geräte werden über ihren Schlüssel (Typ|Adresse|Kanal) gefunden – Umbenennen in der App schadet nicht.
"""
import datetime
import json
import math
import re
import uuid
from pathlib import Path

TAGE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
SYMBOLE = ("film", "mond", "sonne", "haus", "licht", "kaffee", "party", "buch")
ZEIT_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
SONNE = {"sonnenaufgang": "Sonnenaufgang", "sonnenuntergang": "Sonnenuntergang"}


def _norm(t):
    return re.sub(r"[^a-z0-9äöüß]+", " ", str(t or "").lower()).strip()


def sonnenzeiten(lat, lon, tag: datetime.date):
    """Sonnenauf- und -untergang (lokale Zeit) nach der NOAA-Näherung – ohne Internet. (aufgang, untergang) als datetime."""
    n = tag.timetuple().tm_yday
    g = 2 * math.pi / 365 * (n - 1)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                    - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    dekl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    phi = math.radians(lat)
    cos_h = (math.cos(math.radians(90.833)) / (math.cos(phi) * math.cos(dekl))) - math.tan(phi) * math.tan(dekl)
    cos_h = max(-1.0, min(1.0, cos_h))
    h = math.degrees(math.acos(cos_h))
    mitte = datetime.datetime.combine(tag, datetime.time(0), tzinfo=datetime.timezone.utc)
    auf = mitte + datetime.timedelta(minutes=720 - 4 * (lon + h) - eqt)
    unter = mitte + datetime.timedelta(minutes=720 - 4 * (lon - h) - eqt)
    return auf.astimezone().replace(tzinfo=None), unter.astimezone().replace(tzinfo=None)


class Szenen:
    def __init__(self, base: Path, home, log, ort=None):
        self.file = Path(base) / "szenen.json"
        self.home = home
        self.log = log
        self.ort = ort or (lambda: (52.52, 13.405))     # () -> (lat, lon)
        self.daten = {"szenen": [], "zeitplaene": []}
        self.laden()

    # ------------------------------------------------------------ Datei
    def laden(self):
        try:
            d = json.loads(self.file.read_text(encoding="utf-8"))
            self.daten = {"szenen": list(d.get("szenen") or []), "zeitplaene": list(d.get("zeitplaene") or [])}
        except (OSError, ValueError):
            pass

    def speichern(self):
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.daten, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.file)

    # ------------------------------------------------------------ Geräte
    @staticmethod
    def _key(d):
        return f"{d.typ}|{d.host}|{d.kanal}"

    def _geraet(self, aktion):
        """Index des Geräts zu einer Aktion – erst über den Schlüssel, dann über den Namen."""
        for i, d in enumerate(self.home.devices):
            if aktion.get("key") and self._key(d) == aktion["key"]:
                return i
        for i, d in enumerate(self.home.devices):
            if aktion.get("name") and _norm(d.name) == _norm(aktion["name"]):
                return i
        return None

    def _aktion(self, a):
        """Prüft eine Aktion aus der Oberfläche: {key|name, an, helligkeit}."""
        i = self._geraet(a if isinstance(a, dict) else {})
        if i is None:
            return None
        d = self.home.devices[i]
        h = a.get("helligkeit")
        h = max(1, min(100, int(h))) if isinstance(h, (int, float)) and a.get("an") else None
        return {"key": self._key(d), "name": d.name, "an": bool(a.get("an")), "helligkeit": h}

    # ------------------------------------------------------------ Szenen
    def finden(self, wer):
        """Szene über ID oder Namen („filmabend“, „Gute Nacht“)."""
        for s in self.daten["szenen"]:
            if s["id"] == wer:
                return s
        q = _norm(wer)
        if not q:
            return None
        for s in self.daten["szenen"]:
            if _norm(s["name"]) == q:
                return s
        treffer = [s for s in self.daten["szenen"] if q in _norm(s["name"]) or _norm(s["name"]) in q]
        return treffer[0] if len(treffer) == 1 else None

    def szene_setzen(self, name, aktionen, symbol="licht", sid=None):
        name = str(name or "").strip()[:40]
        if not name:
            raise ValueError("Die Szene braucht einen Namen.")
        akt = [x for x in (self._aktion(a) for a in (aktionen or [])[:40]) if x]
        if not akt:
            raise ValueError("Wähle mindestens ein Gerät für die Szene.")
        andere = [s for s in self.daten["szenen"] if s["id"] != sid and _norm(s["name"]) == _norm(name)]
        if andere:
            raise ValueError(f"Es gibt schon eine Szene „{name}“.")
        s = next((s for s in self.daten["szenen"] if s["id"] == sid), None) if sid else None
        if s is None:
            s = {"id": uuid.uuid4().hex[:10]}
            self.daten["szenen"].append(s)
        s.update(name=name, symbol=symbol if symbol in SYMBOLE else "licht", aktionen=akt)
        self.speichern()
        return s

    def szene_loeschen(self, sid):
        vorher = len(self.daten["szenen"])
        self.daten["szenen"] = [s for s in self.daten["szenen"] if s["id"] != sid]
        # Zeitpläne, die diese Szene starten, gehen mit
        self.daten["zeitplaene"] = [z for z in self.daten["zeitplaene"] if (z.get("ziel") or {}).get("szene") != sid]
        self.speichern()
        return len(self.daten["szenen"]) < vorher

    async def starten(self, wer):
        """Startet eine Szene. Gibt einen Satz für Chat/Protokoll zurück."""
        from home import setze
        s = self.finden(wer)
        if not s:
            namen = ", ".join(x["name"] for x in self.daten["szenen"]) or "noch keine"
            return f"Keine Szene „{wer}“ gefunden. Vorhandene Szenen: {namen}."
        fehler = []
        for a in s["aktionen"]:
            i = self._geraet(a)
            if i is None:
                fehler.append(f"{a.get('name')}: Gerät nicht mehr vorhanden")
                continue
            e = await setze(self.home, i, an=a["an"], helligkeit=a.get("helligkeit") if a["an"] else None)
            if e and not e.get("erreichbar"):
                fehler.append(f"{e['name']}: {e.get('fehler') or 'nicht erreichbar'}")
        s["zuletzt"] = datetime.datetime.now().isoformat(timespec="seconds")
        self.speichern()
        return f"Szene „{s['name']}“ gestartet" + (" – " + "; ".join(fehler) if fehler else ".")

    # ------------------------------------------------------------ Zeitpläne
    def zeitplan_setzen(self, z):
        zeit = str(z.get("zeit") or "").strip().lower()
        if zeit not in SONNE:
            m = ZEIT_RE.match(zeit)
            if not m:
                raise ValueError("Uhrzeit bitte als HH:MM, z. B. 07:00.")
            zeit = f"{int(m.group(1)):02d}:{m.group(2)}"
        tage = sorted({int(t) for t in (z.get("tage") or range(7)) if str(t).isdigit() and 0 <= int(t) <= 6})
        if not tage:
            raise ValueError("Wähle mindestens einen Wochentag.")
        ziel = z.get("ziel") or {}
        if ziel.get("szene"):
            s = self.finden(ziel["szene"])
            if not s:
                raise ValueError("Diese Szene gibt es nicht.")
            ziel = {"szene": s["id"]}
        else:
            ziel = self._aktion(ziel)
            if not ziel:
                raise ValueError("Wähle eine Szene oder ein Gerät.")
        versatz = z.get("versatz") if zeit in SONNE else 0
        versatz = max(-180, min(180, int(versatz))) if isinstance(versatz, (int, float)) else 0
        alt = next((x for x in self.daten["zeitplaene"] if x["id"] == z.get("id")), None) if z.get("id") else None
        if alt is None:
            alt = {"id": uuid.uuid4().hex[:10], "aktiv": True}
            self.daten["zeitplaene"].append(alt)
        alt.update(zeit=zeit, tage=tage, ziel=ziel, versatz=versatz)
        if "aktiv" in z:
            alt["aktiv"] = bool(z["aktiv"])
        alt["zuletzt"] = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M")   # nicht sofort nachholen
        self.speichern()
        return alt

    def zeitplan_aktiv(self, zid, an):
        for z in self.daten["zeitplaene"]:
            if z["id"] == zid:
                z["aktiv"] = bool(an)
                z["zuletzt"] = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M")
                self.speichern()
                return True
        return False

    def zeitplan_loeschen(self, zid):
        vorher = len(self.daten["zeitplaene"])
        self.daten["zeitplaene"] = [z for z in self.daten["zeitplaene"] if z["id"] != zid]
        self.speichern()
        return len(self.daten["zeitplaene"]) < vorher

    def _zeitpunkt(self, z, tag: datetime.date):
        if z["zeit"] in SONNE:
            lat, lon = self.ort()
            auf, unter = sonnenzeiten(lat, lon, tag)
            t = auf if z["zeit"] == "sonnenaufgang" else unter
            return (t + datetime.timedelta(minutes=z.get("versatz") or 0)).replace(second=0, microsecond=0)
        h, m = map(int, z["zeit"].split(":"))
        return datetime.datetime.combine(tag, datetime.time(h, m))

    def naechster(self, z, jetzt=None):
        jetzt = jetzt or datetime.datetime.now()
        for i in range(8):
            tag = jetzt.date() + datetime.timedelta(days=i)
            if tag.weekday() in z["tage"]:
                t = self._zeitpunkt(z, tag)
                if t > jetzt:
                    return t
        return None

    def faellig(self, jetzt=None):
        """Zeitpläne, die jetzt dran sind (höchstens 10 Minuten verspätet – z. B. nach dem Aufwachen des PCs)."""
        jetzt = jetzt or datetime.datetime.now()
        dran = []
        for z in self.daten["zeitplaene"]:
            if not z.get("aktiv", True) or jetzt.weekday() not in z["tage"]:
                continue
            t = self._zeitpunkt(z, jetzt.date())
            stempel = t.strftime("%Y-%m-%dT%H:%M")
            if t <= jetzt < t + datetime.timedelta(minutes=10) and z.get("zuletzt", "") < stempel:
                z["zuletzt"] = stempel
                dran.append(z)
        if dran:
            self.speichern()
        return dran

    async def ausfuehren(self, z):
        from home import setze
        ziel = z.get("ziel") or {}
        if ziel.get("szene"):
            return await self.starten(ziel["szene"])
        i = self._geraet(ziel)
        if i is None:
            return f"Zeitplan: {ziel.get('name')} ist nicht mehr vorhanden."
        e = await setze(self.home, i, an=ziel["an"], helligkeit=ziel.get("helligkeit") if ziel["an"] else None)
        zustand = "an" if ziel["an"] else "aus"
        if e and not e.get("erreichbar"):
            return f"Zeitplan: {e['name']} – {e.get('fehler') or 'nicht erreichbar'}"
        return f"Zeitplan: {ziel.get('name')} {zustand}"

    # ------------------------------------------------------------ Texte
    def beschreibung(self, z):
        ziel = z.get("ziel") or {}
        if ziel.get("szene"):
            s = self.finden(ziel["szene"])
            was = f"Szene „{s['name']}“" if s else "Szene (gelöscht)"
        else:
            was = f"{ziel.get('name')} {'an' if ziel.get('an') else 'aus'}"
            if ziel.get("an") and ziel.get("helligkeit"):
                was += f" ({ziel['helligkeit']} %)"
        return was

    @staticmethod
    def tage_text(tage):
        tage = sorted(tage)
        if tage == list(range(7)):
            return "täglich"
        if tage == list(range(5)):
            return "Mo–Fr"
        if tage == [5, 6]:
            return "Sa und So"
        return ", ".join(TAGE[t] for t in tage)

    def payload(self):
        jetzt = datetime.datetime.now()
        zp = []
        for z in self.daten["zeitplaene"]:
            n = self.naechster(z, jetzt) if z.get("aktiv", True) else None
            zeit_t = z["zeit"]
            if zeit_t in SONNE:
                v = z.get("versatz") or 0
                zeit_t = SONNE[zeit_t] + (f" {'+' if v > 0 else '−'}{abs(v)} min" if v else "")
            zp.append({**z, "text": self.beschreibung(z), "tage_text": self.tage_text(z["tage"]), "zeit_text": zeit_t,
                       "naechster": n.isoformat(timespec="minutes") if n else None})
        zp.sort(key=lambda x: (x["naechster"] or "9999", x["zeit"]))
        return {"type": "szenen", "szenen": self.daten["szenen"], "zeitplaene": zp, "symbole": list(SYMBOLE)}

    def kurz(self):
        """Für die Werkzeugbeschreibung des Sprachmodells."""
        s = ", ".join(x["name"] for x in self.daten["szenen"])
        return s or "noch keine"
