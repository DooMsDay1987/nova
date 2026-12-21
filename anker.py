"""Anker SOLIX Solarbank (z.B. Solarbank 2 E1600 Plus) über die Anker-Cloud.

Nutzt die inoffizielle Bibliothek „anker-solix-api“ von thomluther (dieselbe wie die Home-Assistant-Integration).
Sie ist kein pip-Paket; Jarvis lädt sie beim Einrichten von GitHub nach vendor/anker-solix-api und installiert
ihre Abhängigkeiten. Anmeldung mit dem normalen Anker-App-Konto (ab App 3.10 parallel zur App möglich).
Zugangsdaten bleiben lokal in anker.json.
"""
import asyncio
import datetime as dt
import importlib
import importlib.util
import io
import json
import logging
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import httpx

ZIP_URL = "https://codeload.github.com/thomluther/anker-solix-api/zip/refs/heads/main"
ABHAENGIG = ["cryptography", "aiohttp", "aiofiles", "paho-mqtt"]
INTERVALL = 60          # Sekunden zwischen Cloud-Abfragen (die Cloud selbst aktualisiert etwa minütlich)
DETAILS_ALLE = 600      # Gerätedetails seltener holen


def _gesamtwerte(site):
    """Gesamtstatistik der Anlage (type 1 = Energie kWh, 2 = CO₂ kg, 3 = Ersparnis €)."""
    out = {}
    for st in (site or {}).get("statistics") or []:
        try:
            wert = float(str(st.get("total", "")).replace(",", "."))
        except ValueError:
            continue
        schluessel = {"1": "gesamt_kwh", "2": "co2_kg", "3": "gespart_eur"}.get(str(st.get("type")))
        if schluessel:
            out[schluessel] = wert
    return out


class AnkerFehler(Exception):
    pass


def _zahl(v):
    try:
        if v in (None, "", "--"):
            return None
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _erste(d, *schluessel):
    for k in schluessel:
        if isinstance(d, dict) and _zahl(d.get(k)) is not None:
            return _zahl(d.get(k))
    return None


class Anker:
    def __init__(self, base: Path, log):
        self.base = base
        self.log = log
        self.datei = base / "anker.json"
        self.vendor = base / "vendor" / "anker-solix-api"
        self.d = self._laden()
        self.api = None
        self._session = None
        self._details = 0
        self.stand = None
        self.daten = None          # aufbereitete Werte
        self.fehler = ""
        self.job = ""              # Text während der Einrichtung
        self.lock = asyncio.Lock()

    # ------------------------------------------------------------ Speicher
    def _laden(self):
        try:
            return json.loads(self.datei.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _speichern(self):
        self.datei.write_text(json.dumps(self.d, ensure_ascii=False, indent=1), encoding="utf-8")

    @property
    def bibliothek_da(self):
        return self._paket_ordner() is not None and all(importlib.util.find_spec(m) is not None
                                                      for m in ("cryptography", "aiohttp", "aiofiles", "paho"))

    @property
    def eingerichtet(self):
        return bool(self.d.get("email") and self.d.get("passwort"))

    @property
    def verbunden(self):
        return self.eingerichtet and self.daten is not None

    # ------------------------------------------------------------ Einrichten
    def _pip(self, pakete):
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", *pakete], capture_output=True,
                           text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            zeilen = [z for z in (r.stderr or r.stdout).splitlines() if z.strip()]
            raise AnkerFehler("Installation fehlgeschlagen: " + (zeilen[-1] if zeilen else "unbekannt"))

    def bibliothek_holen(self):
        """Lädt anker-solix-api von GitHub und installiert die Abhängigkeiten (blockiert, im Thread aufrufen)."""
        self.job = "Lade die Anker-Bibliothek von GitHub …"
        with httpx.Client(timeout=60, follow_redirects=True) as c:
            r = c.get(ZIP_URL)
            r.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            ziel = self.vendor.parent
            ziel.mkdir(parents=True, exist_ok=True)
            wurzel = z.namelist()[0].split("/")[0]
            for name in z.namelist():
                teil = name[len(wurzel) + 1:]
                if not teil or ".." in Path(teil).parts:
                    continue
                pfad = self.vendor / teil
                if name.endswith("/"):
                    pfad.mkdir(parents=True, exist_ok=True)
                else:
                    pfad.parent.mkdir(parents=True, exist_ok=True)
                    pfad.write_bytes(z.read(name))
        self.job = "Installiere Abhängigkeiten …"
        self._pip(ABHAENGIG)
        importlib.invalidate_caches()
        self.job = ""

    def _paket_ordner(self):
        """Neue Versionen (ab 3.x): src/anker_solix_api – ältere: api/ direkt im Hauptordner."""
        for ordner in (self.vendor / "src", self.vendor):
            for name in ("anker_solix_api", "api"):
                if (ordner / name / "api.py").is_file():
                    return ordner, name
        return None

    # Neuere Versionen nutzen Python-3.14-Schreibweise „except A, B:“ – Jarvis läuft mit 3.12, das braucht „except (A, B):“
    _EXCEPT_OHNE_KLAMMER = re.compile(r"^(\s*except\s+)(?!\()([A-Za-z_][\w.]*(?:\s*,\s*[A-Za-z_][\w.]*)+)(\s*(?:as\s+\w+\s*)?:)", re.M)

    def _kompatibel_machen(self, paket: Path):
        geaendert = 0
        for f in paket.glob("*.py"):
            try:
                alt = f.read_text(encoding="utf-8")
            except OSError:
                continue
            neu = self._EXCEPT_OHNE_KLAMMER.sub(lambda m: f"{m.group(1)}({m.group(2)}){m.group(3)}", alt)
            neu = self._annotationen_spaet(neu)
            if neu != alt:
                f.write_text(neu, encoding="utf-8")
                geaendert += 1
        if geaendert:
            self.log(f"Anker-Bibliothek an Python {sys.version_info.major}.{sys.version_info.minor} angepasst "
                     f"({geaendert} Datei(en)).")

    @staticmethod
    def _annotationen_spaet(text):
        """Python 3.14 wertet Typ-Annotationen erst bei Bedarf aus – 3.12 sofort. Annotationen wie „-> dict | False“
        stürzen dann ab. „from __future__ import annotations“ gibt 3.12 dasselbe Verhalten wie 3.14."""
        if re.search(r"^from __future__ import annotations", text, re.M):
            return text
        import ast
        try:
            baum = ast.parse(text)
        except SyntaxError:
            return text
        zeilen = text.splitlines(keepends=True)
        pos = 0
        if baum.body and isinstance(baum.body[0], ast.Expr) and isinstance(getattr(baum.body[0], "value", None), ast.Constant) \
                and isinstance(baum.body[0].value.value, str):
            pos = baum.body[0].end_lineno           # nach dem Modul-Docstring
        else:
            while pos < len(zeilen) and (zeilen[pos].startswith("#") or not zeilen[pos].strip()):
                pos += 1                            # nach Kopfkommentaren
        return "".join(zeilen[:pos]) + "from __future__ import annotations\n" + "".join(zeilen[pos:])

    def _modul(self):
        gefunden = self._paket_ordner()
        if not gefunden:
            raise AnkerFehler("Die Anker-Bibliothek fehlt – bitte unter Smart Home neu verbinden.")
        ordner, name = gefunden
        if sys.version_info < (3, 14):
            self._kompatibel_machen(ordner / name)
        if str(ordner) not in sys.path:
            sys.path.insert(0, str(ordner))
        fehler = None
        for weg in (f"{name}.api", name):
            try:
                m = importlib.import_module(weg)
                if hasattr(m, "AnkerSolixApi"):
                    return m
                if hasattr(m, "api") and hasattr(m.api, "AnkerSolixApi"):
                    return m.api
            except (ImportError, SyntaxError) as e:
                fehler = e
                continue
        raise AnkerFehler("Die Anker-Bibliothek ließ sich nicht laden"
                          + (f" ({fehler})" if fehler else "") + " – bitte unter Smart Home neu verbinden.")

    async def zugang_setzen(self, email, passwort, land="DE"):
        email = (email or "").strip()
        if "@" not in email:
            raise AnkerFehler("Bitte die E-Mail-Adresse deines Anker-Kontos eingeben.")
        if not passwort and not (self.d.get("passwort") and self.d.get("email") == email):
            raise AnkerFehler("Bitte das Passwort deines Anker-Kontos eingeben.")
        if not self.bibliothek_da:
            await asyncio.to_thread(self.bibliothek_holen)
        alt = dict(self.d)
        self.d.update({"email": email, "land": (land or "DE").upper()[:2]})
        if passwort:
            self.d["passwort"] = passwort
        await self._abmelden_intern()
        try:
            await self.abfragen(details=True)
        except Exception:
            self.d = alt
            raise
        self._speichern()

    async def _abmelden_intern(self):
        self.api = None
        if self._session is not None:
            try:
                await self._session.close()
            except Exception:  # noqa: BLE001
                pass
        self._session = None

    async def abmelden(self):
        await self._abmelden_intern()
        self.d = {}
        self.daten = None
        self.stand = None
        try:
            self.datei.unlink()
        except OSError:
            pass
        cache = self.vendor / "authcache"
        if cache.is_dir():
            for f in cache.glob("*.json"):
                f.unlink(missing_ok=True)

    # ------------------------------------------------------------ Abfrage
    async def _client(self):
        if self.api is not None:
            return self.api
        import aiohttp
        m = self._modul()
        self._session = aiohttp.ClientSession()
        lg = logging.getLogger("anker")
        # Unter Windows meldet die Bibliothek bei jedem Abruf einen harmlosen Zeitzonenfehler (Zeitplan-Feld) samt
        # Traceback – das füllte jarvis.log. Echte Fehler kommen weiter als Ausnahme bei uns an.
        lg.setLevel(logging.CRITICAL)
        self.api = m.AnkerSolixApi(self.d["email"], self.d["passwort"], self.d.get("land", "DE"), self._session, lg)
        return self.api

    async def abfragen(self, details=False):
        if not self.eingerichtet:
            return None
        async with self.lock:
            try:
                api = await self._client()
                await api.update_sites()
                if details or time.time() - self._details > DETAILS_ALLE:
                    await api.update_device_details()
                    self._details = time.time()
                    await api.update_sites()      # danach sind die Gerätewerte vollständig
            except AnkerFehler:
                raise
            except Exception as e:  # noqa: BLE001
                await self._abmelden_intern()
                text = str(e) or e.__class__.__name__
                if any(w in text.lower() for w in ("password", "passwort", "login", "26050", "26084", "auth")):
                    raise AnkerFehler("Anmeldung bei Anker fehlgeschlagen – E-Mail/Passwort prüfen.") from e
                raise AnkerFehler(f"Anker-Cloud nicht erreichbar: {text[:150]}") from e
            self.daten = self._aufbereiten(api)
            self._tageswerte()
            self.stand = time.time()
            self.fehler = ""
            try:   # Rohdaten für die Fehlersuche (bleibt lokal)
                (self.base / "wissen" / "cache").mkdir(parents=True, exist_ok=True)
                (self.base / "wissen" / "cache" / "anker_roh.json").write_text(json.dumps(
                    {"sites": api.sites, "devices": api.devices}, ensure_ascii=False, indent=1, default=str),
                    encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass
            return self.daten

    @staticmethod
    def _aufbereiten(api):  # noqa: D401
        """Werte aus den Cloud-Daten ziehen. Die Feldnamen ändern sich mit Anker-App-Versionen – daher Ausweichnamen."""
        banken = []
        for sn, dev in (api.devices or {}).items():
            typ = str(dev.get("type") or dev.get("device_pn") or "").lower()
            if "solarbank" not in typ and not str(dev.get("device_pn", "")).upper().startswith("A17C"):
                continue
            banken.append((sn, dev))
        site = next(iter((api.sites or {}).values()), {}) if api.sites else {}
        sb = site.get("solarbank_info") or {}

        soc = None
        for _, dev in banken:
            soc = _erste(dev, "battery_soc", "battery_percentage")
            if soc is not None:
                break
        if soc is None:
            soc = _erste(sb, "total_battery_power")
            if soc is not None and soc <= 1.0:
                soc *= 100
        solar = _erste(sb, "total_photovoltaic_power")
        if solar is None:
            solar = sum(_erste(dev, "input_power", "photovoltaic_power", "solar_power") or 0 for _, dev in banken)
        ausgang = _erste(sb, "total_output_power")
        if ausgang is None:
            ausgang = sum(_erste(dev, "output_power", "ac_output_power") or 0 for _, dev in banken)
        laden = entladen = None
        for _, dev in banken:
            c, dch = _erste(dev, "bat_charge_power"), _erste(dev, "bat_discharge_power")
            if c is not None or dch is not None:
                laden, entladen = (laden or 0) + (c or 0), (entladen or 0) + (dch or 0)
        if laden is not None and (laden or entladen):
            akku = laden - entladen          # + lädt, − entlädt (Gerätewerte, wenn die Cloud sie liefert)
        elif solar is not None and ausgang is not None:
            akku = solar - ausgang           # Energiebilanz am Gerät: was nicht rausgeht, landet im Akku (und umgekehrt)
        else:
            akku = _erste(sb, "total_charging_power")
        kap = sum(_erste(dev, "battery_capacity", "capacity") or 0 for _, dev in banken) or None
        name = (banken[0][1].get("alias") or banken[0][1].get("name")) if banken else None
        aktual = sb.get("updated_time") or site.get("updated_time")
        return {"name": name or "Solarbank", "anzahl": len(banken),
                "soc": round(soc) if soc is not None else None,
                "solar_w": round(solar) if solar is not None else None,
                "ausgang_w": round(ausgang) if ausgang is not None else None,
                "akku_w": round(akku) if akku is not None else None,
                "kapazitaet_wh": round(kap) if kap else None,
                "cloud_stand": str(aktual) if aktual else None,
                **_gesamtwerte(site)}

    def _tageswerte(self):
        """Die Cloud liefert nur Gesamtwerte seit Inbetriebnahme. Wir merken uns den Zählerstand vom ersten Abruf
        des Tages (anker_tag.json) – die Differenz ist der heutige Ertrag."""
        d = self.daten or {}
        if d.get("gesamt_kwh") is None:
            return
        p = self.base / "wissen" / "cache" / "anker_tag.json"
        heute = dt.date.today().isoformat()
        try:
            tag = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        except (OSError, ValueError):
            tag = {}
        if tag.get("datum") != heute or d["gesamt_kwh"] < tag.get("start_kwh", 0):
            tag = {"datum": heute, "start_kwh": d["gesamt_kwh"], "seit": dt.datetime.now().strftime("%H:%M")}
            try:
                p.write_text(json.dumps(tag), encoding="utf-8")
            except OSError:
                pass
        d["heute_kwh"] = round(d["gesamt_kwh"] - tag["start_kwh"], 2)
        d["heute_seit"] = tag.get("seit")

    def zustand(self):
        return {"type": "anker", "eingerichtet": self.eingerichtet, "verbunden": self.verbunden,
                "email": self.d.get("email", ""), "land": self.d.get("land", "DE"),
                "passwort_gespeichert": bool(self.d.get("passwort")), "daten": self.daten,
                "stand": dt.datetime.fromtimestamp(self.stand).strftime("%H:%M") if self.stand else None,
                "fehler": self.fehler, "job": self.job}

    def kurzinfo(self):
        d = self.daten
        if not d:
            return "Die Solarbank ist nicht verbunden."
        teile = [f"{d['name']}: Akku {d['soc']} %" if d.get("soc") is not None else d["name"]]
        if d.get("solar_w") is not None:
            teile.append(f"Solar {d['solar_w']} W")
        if d.get("akku_w"):
            teile.append(("lädt mit " if d["akku_w"] > 0 else "entlädt mit ") + f"{abs(d['akku_w'])} W")
        if d.get("ausgang_w") is not None:
            teile.append(f"Ausgang ins Haus {d['ausgang_w']} W")
        if self.stand:
            teile.append(f"Stand {dt.datetime.fromtimestamp(self.stand):%H:%M}")
        txt = ", ".join(teile) + "."
        if d.get("heute_kwh") is not None:
            seit = d.get("heute_seit")
            txt += (f" Heute erzeugt: {str(d['heute_kwh']).replace('.', ',')} kWh"
                    + (f" (gezählt ab {seit} Uhr – vorher lief Nova noch nicht)" if seit and seit > "08:30" else "") + ".")
        if d.get("gesamt_kwh") is not None:
            txt += f" Seit Inbetriebnahme: {str(round(d['gesamt_kwh'], 1)).replace('.', ',')} kWh erzeugt"
            if d.get("gespart_eur") is not None:
                txt += f", {str(round(d['gespart_eur'], 2)).replace('.', ',')} € gespart"
            if d.get("co2_kg") is not None:
                txt += f", {str(round(d['co2_kg'])).replace('.', ',')} kg CO₂ vermieden"
            txt += "."
        return txt
