"""Energie-Historie: schreibt Verbrauch und Erzeugung stündlich in energie.db (SQLite).

Shelly Gen2/Gen3 haben eingebaute Zähler (aenergy = bezogen, ret_aenergy = zurückgespeist). Jarvis merkt sich den
letzten Zählerstand und bucht die Differenz. War der PC aus, wird die Lücke beim nächsten Start gleichmäßig auf die
fehlenden Stunden verteilt. Geräte ohne Zähler werden über die Leistung × Zeit hochgerechnet (nur solange Jarvis läuft).
"""
import calendar
import datetime as dt
import json
import re
import sqlite3
import threading
import time
from pathlib import Path

PV_RE = re.compile(r"^(pv|solar|bkw|balkonkraftwerk)\b", re.I)
MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
TAGE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
SOLARBANK_KEY = "anker_solarbank"      # Ersatz-Zähler aus der Anker-Cloud (app._solarbank_eintrag)


def ist_pv(e):
    return e.get("art") in ("pv", "erzeugung") or bool(PV_RE.match(e.get("name") or "")) \
        or (e.get("leistung") is not None and e["leistung"] < -0.5)


class Energie:
    def __init__(self, base: Path, cfg):
        self.cfg = cfg.get("energie", {})
        self.tarif_datei = base / "tarif.json"
        self.tarif_cfg = self._tarif_laden()
        self.lock = threading.Lock()
        self.db = sqlite3.connect(str(base / "energie.db"), check_same_thread=False)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS stunden (
                stunde TEXT NOT NULL, geraet TEXT NOT NULL,
                verbrauch_wh REAL NOT NULL DEFAULT 0, erzeugung_wh REAL NOT NULL DEFAULT 0,
                PRIMARY KEY (stunde, geraet));
            CREATE TABLE IF NOT EXISTS zaehler (
                geraet TEXT PRIMARY KEY, name TEXT, raum TEXT, pv INTEGER,
                aenergy REAL, ret REAL, ts REAL);
            -- Die Solarbank ist nur der Ersatz, wenn es kein eigenes PV-Messgerät gibt. An Tagen, an denen ein eigenes
            -- PV-Messgerät gezählt hat, steckt ihr Strom dort schon drin und darf nicht doppelt in die Auswertung.
            CREATE TEMP VIEW stunden_echt AS SELECT s.* FROM stunden s WHERE s.geraet <> 'anker_solarbank'
                OR NOT EXISTS (SELECT 1 FROM stunden p JOIN zaehler z ON z.geraet = p.geraet
                    WHERE z.pv = 1 AND p.geraet <> 'anker_solarbank' AND p.erzeugung_wh > 0
                    AND p.stunde BETWEEN substr(s.stunde, 1, 10) || ' 00' AND substr(s.stunde, 1, 10) || ' 23');
        """)
        self.db.commit()

    # ------------------------------------------------------------ Erfassen
    def _buchen(self, key, von, bis, v_wh, e_wh):
        """Verteilt eine Menge gleichmäßig auf alle Stunden zwischen von und bis (Unix-Zeit)."""
        if v_wh <= 0 and e_wh <= 0:
            return
        von = max(von, bis - 31 * 86400)  # höchstens einen Monat nachholen
        stunden = []
        t = von
        while t < bis:
            ende = min(bis, (int(t // 3600) + 1) * 3600)
            stunden.append((dt.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H"), ende - t))
            t = ende
        gesamt = sum(s for _, s in stunden) or 1
        for st, sek in stunden:
            f = sek / gesamt
            self.db.execute("""INSERT INTO stunden (stunde, geraet, verbrauch_wh, erzeugung_wh) VALUES (?, ?, ?, ?)
                ON CONFLICT(stunde, geraet) DO UPDATE SET verbrauch_wh = verbrauch_wh + excluded.verbrauch_wh,
                erzeugung_wh = erzeugung_wh + excluded.erzeugung_wh""", (st, key, v_wh * f, e_wh * f))

    def erfasse(self, eintraege):
        jetzt = time.time()
        with self.lock:
            for e in eintraege:
                if not e.get("erreichbar"):
                    continue
                key = e["key"]
                pv = ist_pv(e)
                alt = self.db.execute("SELECT aenergy, ret, ts FROM zaehler WHERE geraet = ?", (key,)).fetchone()
                a, r = e.get("energie_wh"), e.get("ret_wh")
                v_wh = e_wh = 0.0
                if alt:
                    a0, r0, t0 = alt
                    if a is not None and a0 is not None:
                        da = a - a0 if a >= a0 else 0.0           # Zähler zurückgesetzt → nichts buchen
                        dr = (r - r0) if (r is not None and r0 is not None and r >= r0) else 0.0
                        if pv:
                            e_wh = max(da, dr)
                        else:
                            v_wh, e_wh = da, dr
                    elif e.get("leistung") is not None and t0:
                        dt_s = min(jetzt - t0, 300)               # ohne Zähler: nur kurze Lücken hochrechnen
                        w = abs(e["leistung"]) if pv else max(0.0, e["leistung"])
                        if pv:
                            e_wh = w * dt_s / 3600
                        else:
                            v_wh = w * dt_s / 3600
                    if 0 <= v_wh < 200000 and 0 <= e_wh < 200000:
                        self._buchen(key, t0 or jetzt, jetzt, v_wh, e_wh)
                self.db.execute("""INSERT INTO zaehler (geraet, name, raum, pv, aenergy, ret, ts) VALUES (?,?,?,?,?,?,?)
                    ON CONFLICT(geraet) DO UPDATE SET name=excluded.name, raum=excluded.raum, pv=excluded.pv,
                    aenergy=excluded.aenergy, ret=excluded.ret, ts=excluded.ts""",
                                (key, e["name"], e.get("raum", ""), int(pv), a, r, jetzt))
            self.db.commit()

    # ------------------------------------------------------------ Auswerten
    def verlauf(self, zeitraum="tag", offset=0):
        heute = dt.date.today()
        offset = max(0, int(offset or 0))
        if zeitraum == "woche":
            start = heute - dt.timedelta(days=heute.weekday() + 7 * offset)
            ende = start + dt.timedelta(days=7)
            schluessel = [(start + dt.timedelta(days=i)).isoformat() for i in range(7)]
            labels = [f"{TAGE[i]} {(start + dt.timedelta(days=i)).day}." for i in range(7)]
            gruppe = lambda st: st[:10]  # noqa: E731
            titel = f"{start.day}.{start.month}. – {(ende - dt.timedelta(days=1)).day}.{(ende - dt.timedelta(days=1)).month}.{ende.year}"
        elif zeitraum == "monat":
            y, m = heute.year, heute.month - offset
            while m < 1:
                m += 12
                y -= 1
            start = dt.date(y, m, 1)
            n = calendar.monthrange(y, m)[1]
            ende = start + dt.timedelta(days=n)
            schluessel = [(start + dt.timedelta(days=i)).isoformat() for i in range(n)]
            labels = [str(i + 1) for i in range(n)]
            gruppe = lambda st: st[:10]  # noqa: E731
            titel = f"{['Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember'][m - 1]} {y}"
        elif zeitraum == "jahr":
            y = heute.year - offset
            start, ende = dt.date(y, 1, 1), dt.date(y + 1, 1, 1)
            schluessel = [f"{y}-{i:02d}" for i in range(1, 13)]
            labels = MONATE
            gruppe = lambda st: st[:7]  # noqa: E731
            titel = str(y)
        else:
            zeitraum = "tag"
            start = heute - dt.timedelta(days=offset)
            ende = start + dt.timedelta(days=1)
            schluessel = [f"{start.isoformat()} {h:02d}" for h in range(24)]
            labels = [f"{h}" for h in range(24)]
            gruppe = lambda st: st  # noqa: E731
            titel = "Heute" if offset == 0 else "Gestern" if offset == 1 else f"{TAGE[start.weekday()]}, {start.day}.{start.month}.{start.year}"

        with self.lock:
            rows = self.db.execute("""SELECT s.stunde, s.geraet, s.verbrauch_wh, s.erzeugung_wh,
                    COALESCE(z.name, s.geraet), COALESCE(z.raum, '')
                FROM stunden_echt s LEFT JOIN zaehler z ON z.geraet = s.geraet
                WHERE s.stunde >= ? AND s.stunde < ?""", (f"{start.isoformat()} 00", f"{ende.isoformat()} 00")).fetchall()

        balken = {k: [0.0, 0.0] for k in schluessel}
        pro_stunde, geraete = {}, {}
        for st, key, v, e, name, raum in rows:
            g = gruppe(st)
            if g in balken:
                balken[g][0] += v
                balken[g][1] += e
            ps = pro_stunde.setdefault(st, [0.0, 0.0])
            ps[0] += v
            ps[1] += e
            ge = geraete.setdefault(key, {"name": name, "raum": raum or "Ohne Raum", "verbrauch": 0.0, "erzeugung": 0.0})
            ge["verbrauch"] += v
            ge["erzeugung"] += e
        verbrauch = sum(x[0] for x in pro_stunde.values())
        erzeugung = sum(x[1] for x in pro_stunde.values())
        eigen = sum(min(v, e) for v, e in pro_stunde.values())   # selbst genutzter Solarstrom (stündlich gerechnet)
        preis = self.tarif_cfg.get("arbeitspreis") or self.cfg.get("preis_kwh")
        verguetung = self.tarif_cfg.get("einspeiseverguetung") or self.cfg.get("einspeiseverguetung_kwh")
        kwh = lambda wh: round(wh / 1000, 3)  # noqa: E731
        res = {
            "type": "energie", "zeitraum": zeitraum, "offset": offset, "titel": titel,
            "balken": [{"label": l, "verbrauch": kwh(balken[k][0]), "erzeugung": kwh(balken[k][1])}
                       for k, l in zip(schluessel, labels)],
            "verbrauch": kwh(verbrauch), "erzeugung": kwh(erzeugung), "eigen": kwh(eigen),
            "netz": kwh(max(0.0, verbrauch - eigen)), "einspeisung": kwh(max(0.0, erzeugung - eigen)),
            "geraete": sorted(({**g, "verbrauch": kwh(g["verbrauch"]), "erzeugung": kwh(g["erzeugung"])}
                               for g in geraete.values()), key=lambda g: -(g["verbrauch"] + g["erzeugung"])),
            "seit": self.erster_tag(),
        }
        if preis:
            res["kosten"] = round(res["netz"] * float(preis), 2)
            res["ersparnis"] = round(res["eigen"] * float(preis), 2)
        if verguetung:
            res["verguetung"] = round(res["einspeisung"] * float(verguetung), 2)
        return res

    def geraete_tage(self, n=8):
        """Verbrauch je Gerät und Tag (Wh) für die letzten n Tage inkl. heute – für Hinweise."""
        start = (dt.date.today() - dt.timedelta(days=n - 1)).isoformat()
        with self.lock:
            rows = self.db.execute("""SELECT substr(s.stunde, 1, 10), s.geraet, SUM(s.verbrauch_wh), COALESCE(z.name, s.geraet)
                FROM stunden s LEFT JOIN zaehler z ON z.geraet = s.geraet
                WHERE s.stunde >= ? AND COALESCE(z.pv, 0) = 0 GROUP BY 1, 2""", (f"{start} 00",)).fetchall()
        tage, namen = {}, {}
        for tag, key, wh, name in rows:
            tage.setdefault(key, {})[tag] = wh or 0.0
            namen[key] = name
        return tage, namen

    def als_text(self, zeitraum="tag", offset=0, geraet=""):
        """Kurze Auswertung für Nova (Sprachmodell) – Verbrauch, Erzeugung, Kosten, größte Verbraucher."""
        v = self.verlauf(zeitraum, offset)
        komma = lambda x, s=2: str(round(x, s)).replace(".", ",")  # noqa: E731
        namen = {"tag": "Tag", "woche": "Woche", "monat": "Monat", "jahr": "Jahr"}
        if not v["verbrauch"] and not v["erzeugung"]:
            return (f"Für {v['titel']} sind keine Energiedaten aufgezeichnet"
                    + (f" (Aufzeichnung seit {v['seit']})." if v.get("seit") else "."))
        if geraet:
            g = geraet.lower()
            treffer = [x for x in v["geraete"] if g in x["name"].lower() or g in (x.get("raum") or "").lower()]
            if not treffer:
                return (f"Zu „{geraet}“ gibt es für {v['titel']} keine Werte. Gemessene Geräte: "
                        + ", ".join(x["name"] for x in v["geraete"][:12]) + ".")
            z = [f"{v['titel']} ({namen[v['zeitraum']]}):"]
            for x in treffer[:5]:
                if x["erzeugung"]:
                    z.append(f"- {x['name']}: {komma(x['erzeugung'])} kWh erzeugt")
                else:
                    teil = f"- {x['name']}: {komma(x['verbrauch'])} kWh verbraucht"
                    preis = self.tarif_cfg.get("arbeitspreis") or self.cfg.get("preis_kwh")
                    if preis:
                        teil += f" (rund {komma(x['verbrauch'] * float(preis))} € zum Arbeitspreis)"
                    z.append(teil)
            return "\n".join(z)
        z = [f"{v['titel']} ({namen[v['zeitraum']]}): Verbrauch {komma(v['verbrauch'])} kWh, davon "
             f"{komma(v['netz'])} kWh aus dem Netz."]
        if v["erzeugung"]:
            z.append(f"Solar erzeugt: {komma(v['erzeugung'])} kWh, selbst genutzt {komma(v['eigen'])} kWh, "
                     f"eingespeist {komma(v['einspeisung'])} kWh.")
        if v.get("kosten") is not None:
            z.append(f"Kosten für Netzstrom: {komma(v['kosten'])} €" +
                     (f", durch Solar gespart: {komma(v['ersparnis'])} €." if v.get("ersparnis") else "."))
        top = [x for x in v["geraete"] if x["verbrauch"] > 0][:5]
        if top:
            z.append("Größte Verbraucher: " + ", ".join(f"{x['name']} {komma(x['verbrauch'])} kWh" for x in top) + ".")
        if v.get("seit"):
            seit = v["seit"]
            try:
                seit = dt.date.fromisoformat(str(seit)[:10]).strftime("%d.%m.%Y")
            except ValueError:
                pass
            z.append(f"(Aufzeichnung seit {seit}; Geräte ohne Messung fehlen.)")
        return "\n".join(z)

    # ------------------------------------------------------------ Rohdaten für den Energiebericht (bericht.py)
    def zeilen(self, von: dt.date, bis: dt.date):
        """Alle Stundenwerte von 'von' bis vor 'bis': (stunde, key, verbrauch_wh, erzeugung_wh, name, raum, pv)."""
        with self.lock:
            return self.db.execute("""SELECT s.stunde, s.geraet, s.verbrauch_wh, s.erzeugung_wh,
                    COALESCE(z.name, s.geraet), COALESCE(NULLIF(z.raum, ''), 'Ohne Raum'), COALESCE(z.pv, 0)
                FROM stunden_echt s LEFT JOIN zaehler z ON z.geraet = s.geraet
                WHERE s.stunde >= ? AND s.stunde < ? ORDER BY s.stunde""",
                                   (f"{von.isoformat()} 00", f"{bis.isoformat()} 00")).fetchall()

    def monatssummen(self):
        """{"2026-12": (verbrauch_wh, erzeugung_wh)} für alle Monate mit Messwerten."""
        with self.lock:
            rows = self.db.execute("""SELECT substr(stunde, 1, 7), SUM(verbrauch_wh), SUM(erzeugung_wh)
                FROM stunden_echt GROUP BY 1 HAVING SUM(verbrauch_wh) + SUM(erzeugung_wh) > 0 ORDER BY 1""").fetchall()
        return {m: (v or 0.0, e or 0.0) for m, v, e in rows}

    def erste_stunde(self):
        with self.lock:
            r = self.db.execute("SELECT MIN(stunde) FROM stunden").fetchone()
        return dt.datetime.strptime(r[0], "%Y-%m-%d %H") if r and r[0] else None

    def letzte_ablesung(self):
        """Unix-Zeit, zu der zuletzt irgendein Gerät abgelesen wurde (oder 0)."""
        with self.lock:
            r = self.db.execute("SELECT MAX(ts) FROM zaehler").fetchone()
        return float(r[0] or 0) if r else 0.0

    def geraete_ohne_zaehler(self):
        """Namen der Geräte, deren Verbrauch aus Leistung × Zeit hochgerechnet wird."""
        with self.lock:
            return [r[0] for r in self.db.execute("SELECT name FROM zaehler WHERE aenergy IS NULL ORDER BY name")]

    def eigenes_pv(self, keys):
        """Ist eins dieser (eingerichteten) Geräte als PV-Messgerät bekannt – auch wenn es gerade nicht antwortet?"""
        with self.lock:
            pv = {r[0] for r in self.db.execute("SELECT geraet FROM zaehler WHERE pv = 1 AND geraet <> ?", (SOLARBANK_KEY,))}
        return bool(pv & set(keys))

    def erster_tag(self):
        with self.lock:
            r = self.db.execute("SELECT MIN(stunde) FROM stunden").fetchone()
        return r[0][:10] if r and r[0] else None

    # ------------------------------------------------------------ Tarifkosten
    def _tarif_laden(self):
        d = {"arbeitspreis": self.cfg.get("preis_kwh"), "grundpreis_monat": None,
             "einspeiseverguetung": self.cfg.get("einspeiseverguetung_kwh"), "abrechnung_start": None}
        try:
            if self.tarif_datei.exists():
                d.update(json.loads(self.tarif_datei.read_text(encoding="utf-8")))
        except Exception:  # noqa: BLE001
            pass
        return d

    def tarif_setzen(self, werte):
        """Speichert Preise/Abrechnungsbeginn aus der Oberfläche (tarif.json)."""
        neu = dict(self.tarif_cfg)

        def zahl(key, max_wert):
            if key not in werte:
                return
            v = werte[key]
            if v in (None, ""):
                neu[key] = None          # bewusst geleert
                return
            try:
                v = float(str(v).replace(",", "."))
            except ValueError:
                return                   # ungültig -> alten Wert behalten
            if 0 <= v <= max_wert:
                neu[key] = round(v, 5)
        zahl("arbeitspreis", 5)
        zahl("grundpreis_monat", 500)
        zahl("einspeiseverguetung", 5)
        if "abrechnung_start" in werte:
            a = str(werte.get("abrechnung_start") or "")
            if not a:
                neu["abrechnung_start"] = None
            elif re.match(r"^\d{4}-\d{2}-\d{2}$", a):
                neu["abrechnung_start"] = a
        self.tarif_cfg = neu
        self.tarif_datei.write_text(json.dumps(neu, indent=2), encoding="utf-8")
        return self.tarif()

    def _stunden_summen(self, von, bis):
        """Netzbezug/Verbrauch/Erzeugung in Wh von 'von' bis 'bis' (datetime), Randstunde anteilig."""
        if bis <= von:
            return 0.0, 0.0, 0.0
        a, b = von.strftime("%Y-%m-%d %H"), bis.strftime("%Y-%m-%d %H")
        with self.lock:
            rows = self.db.execute("""SELECT stunde, SUM(verbrauch_wh), SUM(erzeugung_wh) FROM stunden_echt
                WHERE stunde >= ? AND stunde <= ? GROUP BY stunde""", (a, b)).fetchall()
        netz = verbr = erz = 0.0
        jetzt_stunde = dt.datetime.now().strftime("%Y-%m-%d %H")
        for st, v, e in rows:
            f = 1.0
            if st == b and st != jetzt_stunde:      # letzte Stunde nur anteilig (Vergleichszeitraum)
                f = (bis - bis.replace(minute=0, second=0, microsecond=0)).total_seconds() / 3600
            elif st == b and bis.minute == 0 and bis.second == 0:
                f = 0.0
            netz += max(0.0, v - e) * f
            verbr += v * f
            erz += e * f
        return netz, verbr, erz

    def _abrechnung_start(self, heute):
        s = self.tarif_cfg.get("abrechnung_start")
        try:
            basis = dt.date.fromisoformat(s) if s else dt.date(heute.year, 1, 1)
        except ValueError:
            basis = dt.date(heute.year, 1, 1)
        # letzter Jahrestag des Abrechnungsbeginns, der nicht in der Zukunft liegt
        def jahrestag(y):
            return dt.date(y, basis.month, min(basis.day, calendar.monthrange(y, basis.month)[1]))
        start = jahrestag(heute.year)
        if start > heute:
            start = jahrestag(heute.year - 1)
        return start, jahrestag(start.year - 1)

    def tarif(self):
        jetzt = dt.datetime.now()
        heute = jetzt.date()
        t0 = lambda d: dt.datetime.combine(d, dt.time())  # noqa: E731
        erster = self.erster_tag()
        erster_dt = t0(dt.date.fromisoformat(erster)) if erster else None
        preis = self.tarif_cfg.get("arbeitspreis")
        grund = self.tarif_cfg.get("grundpreis_monat")

        # Zeiträume: (id, label, start, vergleich_start)
        mo = heute - dt.timedelta(days=heute.weekday())
        m1 = heute.replace(day=1)
        vm = (m1 - dt.timedelta(days=1)).replace(day=1)
        ab, ab_vor = self._abrechnung_start(heute)
        zeitraeume = [
            ("abrechnung", "Abrechnungszeitraum", t0(ab), t0(ab_vor)),
            ("heute", "Heute", t0(heute), t0(heute - dt.timedelta(days=1))),
            ("woche", "Diese Woche", t0(mo), t0(mo - dt.timedelta(days=7))),
            ("monat", "Diesen Monat", t0(m1), t0(vm)),
        ]
        karten = []
        for zid, label, start, v_start in zeitraeume:
            netz, verbr, erz = self._stunden_summen(start, jetzt)
            dauer = jetzt - start
            v_ende = v_start + dauer
            if zid == "monat":   # Vormonat höchstens bis zu seinem Ende
                v_ende = min(v_ende, t0(m1))
            v_netz, _, _ = self._stunden_summen(v_start, v_ende)
            vergleich_voll = bool(erster_dt and erster_dt <= v_start)
            prozent = None
            if vergleich_voll and v_netz > 50:      # mindestens 0,05 kWh im Vergleich
                prozent = round((netz - v_netz) / v_netz * 100)
            kosten = None
            if preis:
                kosten = netz / 1000 * float(preis)
                if grund:
                    tage = dauer.total_seconds() / 86400      # Monat: genau der Monatspreis, sonst Jahresschnitt pro Tag
                    kosten += float(grund) * (tage / calendar.monthrange(heute.year, heute.month)[1] if zid == "monat"
                                              else tage * 12 / 365)
                kosten = round(kosten, 2)
            karten.append({
                "id": zid, "label": label, "kwh": round(netz / 1000, 2), "kosten": kosten,
                "verbrauch_kwh": round(verbr / 1000, 2), "erzeugung_kwh": round(erz / 1000, 2),
                "prozent": prozent, "vergleich_kwh": round(v_netz / 1000, 2) if vergleich_voll else None,
                "teilweise": bool(not erster_dt or erster_dt > start),
                "seit": start.strftime("%d.%m.%Y"),
            })
        return {"type": "tarif", "karten": karten, "einstellungen": self.tarif_cfg, "seit": erster}
