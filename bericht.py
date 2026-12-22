"""Energiebericht: ausführliche Monatsauswertung aus energie.db als PDF.

Nova fertigt den Bericht für den abgelaufenen Monat am Monatsanfang selbst an (energie.bericht_auto, Standard an) und
legt ihn in berichte/ ab. Unter Smart Home › Historie lässt sich jeder Monat herunterladen – der laufende als Zwischenstand.

Alle Zahlen und Sätze werden aus den Messwerten gerechnet, nichts davon schreibt ein Sprachmodell.
"""
import calendar
import datetime as dt
import html as htmlmod
import json
import math
import re
import shutil
import statistics
import tempfile
import threading
from pathlib import Path

MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November",
          "Dezember"]
MON_KURZ = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
TAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONAT_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
# Umweltbundesamt, Climate Change 16/2026: CO₂ je kWh verbrauchtem Strom in Deutschland, 2025 (vorläufige Schätzung)
CO2_G_KWH, CO2_JAHR = 344, 2025
BLAU, GELB, HELLGELB = "#5B7FE0", "#E0A800", "#F0D68A"


class BerichtFehler(RuntimeError):
    pass


# ------------------------------------------------------------------ Zahlen und Zeiten
def z(x, stellen=1):
    """1234.5 → „1.234,5“ (mit richtigem Minuszeichen)."""
    s = f"{abs(x):,.{stellen}f}".replace(",", "\0").replace(".", ",").replace("\0", ".")
    return ("−" if x < 0 and float(f"{abs(x):.{stellen}f}") else "") + s


def kwh(wh):
    v = wh / 1000
    return z(v, 0 if abs(v) >= 1000 else 1 if abs(v) >= 100 else 2)


def euro(x):
    return z(x, 2) + "\u00a0€"


def prozent(neu, alt):
    p = round((neu - alt) / alt * 100)
    return f"{'+' if p > 0 else '−' if p < 0 else '±'}{abs(p)} %"


def monatsname(monat):
    j, m = map(int, monat.split("-"))
    return f"{MONATE[m - 1]} {j}"


def grenzen(monat):
    j, m = map(int, monat.split("-"))
    start = dt.date(j, m, 1)
    return start, start + dt.timedelta(days=calendar.monthrange(j, m)[1])


def verschoben(monat, n):
    j, m = map(int, monat.split("-"))
    i = j * 12 + m - 1 + n
    return f"{i // 12}-{i % 12 + 1:02d}"


def monat_aus_text(text, heute=None):
    """„November“, „Januar 2025“, „2026-11“, „11/2026“, „letzter Monat“, „dieser“ → „2026-11“ (oder None).
    Ein Monat ohne Jahr meint den letzten, den es schon gab. Das rechnet Nova hier, nicht das Sprachmodell."""
    t = str(text or "").strip().lower().replace("maerz", "märz")
    aktuell = (heute or dt.date.today()).strftime("%Y-%m")
    m = re.search(r"\b(\d{4})-(\d{1,2})\b", t) or re.search(r"\b(?:\d{1,2}\.)?(?P<m>\d{1,2})[./](?P<j>\d{4})\b", t)
    if m:
        j, mo = (m["j"], m["m"]) if "j" in m.groupdict() else m.groups()
        return f"{j}-{int(mo):02d}" if 1 <= int(mo) <= 12 else None
    for i, name in enumerate(MONATE, 1):
        if re.search(rf"\b{name.lower()}\b", t):
            jahr = re.search(r"\b(20\d{2})\b", t)
            if jahr:
                return f"{jahr[1]}-{i:02d}"
            j = int(aktuell[:4])
            return f"{j if f'{j}-{i:02d}' <= aktuell else j - 1}-{i:02d}"
    if "vorletzt" in t:
        return verschoben(aktuell, -2)
    if re.search(r"letzt|vorig|vergangen|vormonat", t):
        return verschoben(aktuell, -1)
    if re.search(r"dies|aktuell|laufend|heute|jetzt|bisher", t):
        return aktuell
    return None


def _null(d):
    return dt.datetime.combine(d, dt.time())


def _datum(d, jahr=False):
    return d.strftime("%d.%m.%Y" if jahr else "%d.%m.")


# ------------------------------------------------------------------ Auswerten
def _abschnitt(zeilen, start, ende):
    """Summen eines Zeitraums. Solar-Eigenverbrauch und Netzbezug werden Stunde für Stunde gerechnet."""
    std, ger = {}, {}
    for st, key, v, e, name, raum, pv in zeilen:
        s = std.setdefault(st, [0.0, 0.0])
        s[0] += v
        s[1] += e
        g = ger.setdefault(key, {"name": name, "raum": raum, "pv": bool(pv), "v": 0.0, "e": 0.0, "tage": {}, "zuletzt": st})
        g["v"] += v
        g["e"] += e
        g["tage"][st[:10]] = g["tage"].get(st[:10], 0.0) + v
        if v > 0 or e > 0:
            g["zuletzt"] = st
    v, e = sum(x[0] for x in std.values()), sum(x[1] for x in std.values())
    eigen = sum(min(a, b) for a, b in std.values())
    stunden = max(0.0, (ende - start).total_seconds() / 3600)
    return {"std": std, "ger": ger, "v": v, "e": e, "eigen": eigen, "netz": v - eigen, "ein": e - eigen,
            "stunden": stunden, "tage": stunden / 24, "start": start, "ende": ende}


def auswerten(energie, monat, tarif=None, jetzt=None):
    """Alle Zahlen für den Bericht. Wirft BerichtFehler, wenn es für den Monat keine Messwerte gibt."""
    if not MONAT_RE.match(monat or ""):
        raise BerichtFehler("Unbekannter Monat")
    jetzt = jetzt or dt.datetime.now()
    tarif = dict(tarif if tarif is not None else energie.tarif_cfg)
    preis = float(tarif["arbeitspreis"]) if tarif.get("arbeitspreis") else None
    grund = float(tarif["grundpreis_monat"]) if tarif.get("grundpreis_monat") else None
    verg = float(tarif["einspeiseverguetung"]) if tarif.get("einspeiseverguetung") else None
    erste = energie.erste_stunde()
    summen = energie.monatssummen()
    if not erste or monat not in summen:
        raise BerichtFehler(f"Für {monatsname(monat)} gibt es keine Messwerte.")

    def holen(m):
        a, b = grenzen(m)
        von, bis = max(_null(a), erste), min(_null(b), jetzt)
        return _abschnitt(energie.zeilen(a, b), von, max(von, bis))

    a, b = grenzen(monat)
    d = holen(monat)
    laufend = jetzt < _null(b)
    monatsstunden = (b - a).days * 24
    anteil = min(1.0, d["stunden"] / monatsstunden)
    d.update(monat=monat, name=monatsname(monat), laufend=laufend, stand=jetzt, preis=preis, grund=grund, verg=verg,
             tage_im_monat=(b - a).days, anteil=anteil, voll=anteil > 0.999, erste=erste)

    # Tage
    tage = []
    for i in range((b - a).days):
        t = a + dt.timedelta(days=i)
        std = [(d["std"].get(f"{t.isoformat()} {h:02d}") or [0.0, 0.0]) for h in range(24)]
        v, e, eig = sum(x[0] for x in std), sum(x[1] for x in std), sum(min(x) for x in std)
        tage.append({"tag": t, "v": v, "e": e, "eigen": eig, "netz": v - eig, "ein": e - eig,
                     "gemessen": _null(t) + dt.timedelta(days=1) > d["start"] and _null(t) < d["ende"],
                     "voll": _null(t) >= d["start"] and _null(t) + dt.timedelta(days=1) <= d["ende"]})
    d["tagesliste"] = tage
    volle = d["volle"] = [t for t in tage if t["voll"]]
    d["schnitt"] = d["v"] / d["tage"] if d["tage"] >= 1 else None
    werktage = [t["v"] for t in volle if t["tag"].weekday() < 5]
    wochenende = [t["v"] for t in volle if t["tag"].weekday() >= 5]
    d["werktag"] = statistics.fmean(werktage) if len(werktage) >= 2 else None
    d["wochenende"] = statistics.fmean(wochenende) if len(wochenende) >= 2 else None

    # Tagesprofil und Wochenraster: Mittel über alle ganzen Stunden. In der Datenbank steht keine Zeile, wenn in einer
    # Stunde nichts verbraucht wurde – das zählt hier als 0 (sonst sähe eine selten genutzte Lampe wie Dauerlast aus).
    profil, raster, voll_std = [[] for _ in range(24)], {}, []
    t = d["start"] - dt.timedelta(hours=1)
    while t + dt.timedelta(hours=2) <= d["ende"]:
        t += dt.timedelta(hours=1)
        if t <= erste or dt.datetime.fromtimestamp(t.timestamp()) != t:   # angefangene erste Stunde · Lücke der Zeitumstellung
            continue
        v, e = d["std"].get(t.strftime("%Y-%m-%d %H")) or (0.0, 0.0)
        profil[t.hour].append((v, e))
        raster.setdefault((t.weekday(), t.hour), []).append(v)
        voll_std.append(v)
    d["profil"] = [(statistics.fmean(x[0] for x in p), statistics.fmean(x[1] for x in p)) if p else None for p in profil]
    d["raster"] = {k: statistics.fmean(x) for k, x in raster.items()}
    d["grundlast"] = None
    if len(voll_std) >= 72:      # Grundlast: in 9 von 10 Stunden lag der Verbrauch mindestens so hoch
        d["grundlast"] = sorted(voll_std)[len(voll_std) // 10]

    # Kosten
    if preis is not None:
        k = {"arbeit": round(d["netz"] / 1000 * preis, 2), "grund": round(grund * anteil, 2) if grund else 0.0,
             "ersparnis": round(d["eigen"] / 1000 * preis, 2)}
        k["summe"] = round(k["arbeit"] + k["grund"], 2)
        k["verguetung"] = round(d["ein"] / 1000 * verg, 2) if verg else 0.0
        d["kosten"] = k
    else:
        d["kosten"] = None
    if d["tage"] >= 5 and not d["voll"]:       # auf den ganzen Monat hochrechnen
        f = 1 / anteil
        d["prognose"] = {"v": d["v"] * f, "netz": d["netz"] * f,
                         "kosten": round(d["netz"] * f / 1000 * preis + (grund or 0.0), 2) if preis is not None else None}
    else:
        d["prognose"] = None

    # Vergleiche: nur mit Zeiträumen, die lange genug gemessen sind – verglichen wird der Verbrauch pro Tag
    d["vergleich"] = []
    for text, m in (("Vormonat", verschoben(monat, -1)), ("Vorjahresmonat", verschoben(monat, -12))):
        if m in summen:
            x = holen(m)
            if x["tage"] >= 7 and d["tage"] >= 3 and x["v"] > 0:
                x.update(monat=m, name=monatsname(m), art=text)
                d["vergleich"].append(x)

    # Jahresübersicht: bis zu 12 Monate bis einschließlich Berichtsmonat
    d["monate"] = []
    for i in range(-11, 1):
        m = verschoben(monat, i)
        if m in summen:
            x = d if i == 0 else holen(m)
            d["monate"].append({"monat": m, "v": x["v"], "e": x["e"], "eigen": x["eigen"], "netz": x["netz"], "tage": x["tage"],
                                "schnitt": x["v"] / x["tage"] if x["tage"] >= 1 else None,
                                "voll": x["stunden"] >= (grenzen(m)[1] - grenzen(m)[0]).days * 24 - 0.5})

    # Geräte und Räume
    vor = next((x for x in d["vergleich"] if x["art"] == "Vormonat"), None)
    d["verbraucher"], d["erzeuger"], raeume = [], [], {}
    for key, g in d["ger"].items():
        if g["e"] > 0:
            d["erzeuger"].append(g)
        if g["v"] <= 0:
            continue
        g["key"] = key
        g["anteil"] = g["v"] / d["v"]
        alt = vor["ger"].get(key) if vor else None
        g["vormonat"] = (alt["v"] / vor["tage"]) if alt and alt["v"] > 0 else None
        d["verbraucher"].append(g)
        raeume[g["raum"]] = raeume.get(g["raum"], 0.0) + g["v"]
    d["verbraucher"].sort(key=lambda g: -g["v"])
    d["erzeuger"].sort(key=lambda g: -g["e"])
    d["raeume"] = sorted(raeume.items(), key=lambda x: -x[1])
    ohne = set(energie.geraete_ohne_zaehler())
    d["geschaetzt"] = [g["name"] for g in d["verbraucher"] if g["name"] in ohne]
    d["auffaellig"] = _auffaelliges(d)
    d["tipps"] = _tipps(d)
    return d


def _auffaelliges(d):
    out = []
    volle = d["volle"]
    if len(volle) >= 5:
        mitte = statistics.median(t["v"] for t in volle)
        for t in sorted(volle, key=lambda t: -t["v"])[:3]:
            if mitte > 0 and t["v"] >= mitte * 1.3 and t["v"] - mitte >= 1000:
                iso = t["tag"].isoformat()
                # Welches Gerät lag an dem Tag am weitesten über seinem eigenen üblichen Wert?
                mehr = [(g["tage"].get(iso, 0.0) - statistics.median(g["tage"].get(x["tag"].isoformat(), 0.0) for x in volle), g)
                        for g in d["verbraucher"]]
                plus, g = max(mehr, key=lambda x: x[0]) if mehr else (0, None)
                out.append(f"<b>{TAGE[t['tag'].weekday()]}, {_datum(t['tag'])}:</b> {kwh(t['v'])} kWh, "
                           f"{prozent(t['v'], mitte)} gegenüber einem üblichen Tag ({kwh(mitte)} kWh)."
                           + (f" Den größten Teil davon macht {_h(g['name'])} aus ({kwh(plus)} kWh mehr als üblich)."
                              if g and plus >= (t["v"] - mitte) * 0.5 else ""))
    for g in d["verbraucher"]:
        alt = g["vormonat"]
        neu = g["v"] / d["tage"] if d["tage"] >= 3 else None
        if neu and neu >= 300 and not alt and any(x["art"] == "Vormonat" for x in d["vergleich"]):
            out.append(f"<b>{_h(g['name'])}:</b> {kwh(neu)} kWh pro Tag, im Vormonat wurde hier nichts gemessen.")
        elif alt and neu and abs(neu - alt) >= 300 and abs(neu - alt) / alt >= 0.25:
            out.append(f"<b>{_h(g['name'])}:</b> {kwh(neu)} kWh pro Tag statt {kwh(alt)} kWh im Vormonat ({prozent(neu, alt)}).")
    for g in d["verbraucher"]:
        letzte = dt.datetime.strptime(g["zuletzt"], "%Y-%m-%d %H") + dt.timedelta(hours=1)
        # nur Geräte, die vorher fast jeden Tag liefen – eine Waschmaschine darf auch mal drei Tage Pause machen
        davor = [t["tag"].isoformat() for t in volle if _null(t["tag"]) + dt.timedelta(days=1) <= letzte]
        lief = sum(1 for iso in davor if g["tage"].get(iso, 0.0) > 0)
        if d["ende"] - letzte >= dt.timedelta(hours=24) and g["v"] >= 1000 and len(davor) >= 3 and lief >= len(davor) * 0.9:
            out.append(f"<b>{_h(g['name'])}:</b> seit {_datum(letzte)} gegen {letzte.hour} Uhr kein Verbrauch mehr gemessen "
                       "(ausgeschaltet oder nicht erreichbar).")
    return out[:8]


def _tipps(d):
    out, preis = [], d["preis"]
    if d["grundlast"] and d["grundlast"] >= 5:
        w, std = d["grundlast"], d["tage_im_monat"] * 24
        t = (f"<b>Grundlast senken:</b> {z(w, 0)} W laufen fast immer. Im ganzen Monat sind das {kwh(w * std)} kWh"
             + (f" oder {euro(w * std / 1000 * preis)}" if preis else "") + f". Je 10 W weniger sparst du {kwh(10 * std)} kWh"
             + (f" ({euro(std / 100 * preis)})" if preis else "") + " im Monat.")
        out.append(t)
    if d["verbraucher"] and len(d["verbraucher"]) > 1:
        g = d["verbraucher"][0]
        t = (f"<b>Größter Hebel:</b> {_h(g['name'])} macht {z(g['anteil'] * 100, 0)} % des gemessenen Verbrauchs aus. "
             f"10 % weniger wären hier {kwh(g['v'] * 0.1)} kWh" + (f" oder {euro(g['v'] / 10000 * preis)}" if preis else "")
             + " im Berichtszeitraum.")
        out.append(t)
    if d["e"] > 0 and d["ein"] >= 1000 and d["ein"] / d["e"] >= 0.1:
        werte = [(p[1], h) for h, p in enumerate(d["profil"]) if p]
        fenster = max(range(0, 22), key=lambda h: sum(w for w, s in werte if h <= s < h + 3)) if werte else 11
        wert = d["ein"] / 1000 * (preis - (d["verg"] or 0)) if preis else None
        out.append(f"<b>Mehr Solarstrom selbst nutzen:</b> {kwh(d['ein'])} kWh wurden rechnerisch eingespeist. Am meisten Sonne "
                   f"gab es zwischen {fenster} und {fenster + 3} Uhr – Waschmaschine oder Spülmaschine passen dorthin."
                   + (f" Selbst genutzt wäre dieser Strom {euro(wert)} mehr wert gewesen." if wert and wert >= 0.5 else ""))
    elif d["e"] > 0 and d["ein"] / d["e"] < 0.1:
        out.append(f"<b>Solarstrom gut genutzt:</b> {z(d['eigen'] / d['e'] * 100, 0)} % des erzeugten Stroms wurden rechnerisch "
                   "direkt verbraucht. Verschieben bringt hier kaum noch etwas.")
    if preis is None:
        out.append("<b>Strompreis eintragen:</b> Unter Smart Home › Übersicht › Tarifkosten. Danach „Neu erstellen“ – "
                   "dann stehen auch alle Kosten im Bericht.")
    return out


# ------------------------------------------------------------------ Diagramme (SVG, 672 Einheiten = Seitenbreite)
def _h(s):
    return htmlmod.escape(str(s))


def _skala(maxwert, ziel=4):
    roh = maxwert / ziel
    p = 10 ** math.floor(math.log10(roh))
    schritt = next(f * p for f in (1, 2, 2.5, 5, 10) if f * p >= roh * 0.999)
    n = math.ceil(maxwert / schritt - 1e-9)
    return schritt, n * schritt


def _balken(x, y, b, h, farbe, rund=True):
    if h <= 0:
        return ""
    h = max(h, 0.6)
    r = min(3, b / 2, h) if rund else 0
    return (f'<path d="M{x:.2f} {y + h:.2f}V{y + r:.2f}q0 {-r:.2f} {r:.2f} {-r:.2f}h{b - 2 * r:.2f}q{r:.2f} 0 {r:.2f} {r:.2f}'
            f'V{y + h:.2f}z" fill="{farbe}"/>')


def saeulen(werte, H=190, einheit="kWh", spitze=True, linie=None, breite=672, alle_x=True):
    """Gestapelte Säulen. werte: [(Beschriftung, [(Wert, Farbe), …] von unten nach oben, fett beschriftet?)]"""
    maxw = max([sum(v for v, _ in teile) for _, teile, *_ in werte] + ([max(linie)] if linie else []) + [0])
    if maxw <= 0:
        return ""
    links, oben, unten = 40, 18, 20
    schritt, top = _skala(maxw)
    ph, pw = H - oben - unten, breite - links - 4
    y0, f = oben + ph, ph / top
    st = 0 if schritt >= 1 else 1 if schritt >= 0.1 else 2
    if schritt in (2.5, 0.25):
        st += 1
    s = [f'<svg viewBox="0 0 {breite} {H}" width="{breite}" height="{H}" role="img">',
         f'<text x="{links - 6}" y="9" class="ax" text-anchor="end">{einheit}</text>']
    for i in range(round(top / schritt) + 1):
        y = y0 - i * schritt * f
        s.append(f'<line x1="{links}" x2="{breite - 4}" y1="{y:.1f}" y2="{y:.1f}" class="{"g0" if i == 0 else "gl"}"/>'
                 f'<text x="{links - 6}" y="{y + 3:.1f}" class="ax" text-anchor="end">{z(i * schritt, st)}</text>')
    slot = pw / len(werte)
    b = min(24, slot * 0.68)
    hoch = max(range(len(werte)), key=lambda i: sum(v for v, _ in werte[i][1]))
    for i, (label, teile, betont) in enumerate(werte):
        x, y = links + slot * i + (slot - b) / 2, y0
        teile = [(v, c) for v, c in teile if v > 0]
        for j, (v, c) in enumerate(teile):
            h = v * f
            luecke = 1.5 if j and h > 4 and teile[j - 1][0] * f > 2 else 0
            y -= h
            s.append(_balken(x, y, b, h - luecke, c, j == len(teile) - 1))
        if spitze and i == hoch:
            s.append(f'<text x="{x + b / 2:.1f}" y="{y - 5:.1f}" class="wert" text-anchor="middle">{z(sum(v for v, _ in teile), 2 if maxw < 10 else 1 if maxw < 100 else 0)}</text>')
        if label and (alle_x or i % 3 == 0):
            s.append(f'<text x="{x + b / 2:.1f}" y="{H - 6}" class="ax{" we" if betont else ""}" text-anchor="middle">{_h(label)}</text>')
    if linie:
        p = " ".join(f"{links + slot * (i + 0.5):.1f},{y0 - v * f:.1f}" for i, v in enumerate(linie))
        s.append(f'<polyline points="{p}" fill="none" stroke="#fff" stroke-width="4.5" stroke-linejoin="round"/>'
                 f'<polyline points="{p}" fill="none" stroke="{GELB}" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>')
    return "".join(s) + "</svg>"


def _mischen(anteil):
    """Von fast Weiß nach kräftigem Blau (ein Farbton, hell → dunkel)."""
    a, b = (238, 242, 252), (43, 74, 160)
    return "#" + "".join(f"{round(x + (y - x) * anteil):02x}" for x, y in zip(a, b))


def waermebild(raster):
    maxw = max(raster.values(), default=0)
    if maxw <= 0:
        return ""
    links, zb, zh = 72, 25, 19
    s = [f'<svg viewBox="0 0 672 {zh * 7 + 22}" width="672" height="{zh * 7 + 22}" role="img">']
    for t in range(7):
        s.append(f'<text x="{links - 8}" y="{t * zh + 13}" class="ax" text-anchor="end">{TAGE[t]}</text>')
        for h in range(24):
            v = raster.get((t, h))
            farbe = _mischen(v / maxw) if v is not None else "#F4F3EF"
            s.append(f'<rect x="{links + h * zb}" y="{t * zh}" width="{zb - 2}" height="{zh - 2}" rx="2.5" fill="{farbe}"/>')
    for h in range(0, 24, 3):
        s.append(f'<text x="{links + h * zb + (zb - 2) / 2}" y="{zh * 7 + 13}" class="ax" text-anchor="middle">{h} Uhr</text>')
    return "".join(s) + "</svg>"


# ------------------------------------------------------------------ Seite
CSS = """
*{box-sizing:border-box}html{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{margin:0;width:672px;font:12px/1.5 "Segoe UI",Arial,sans-serif;color:#1F1E1B;background:#fff}
header{display:flex;align-items:center;gap:10px;color:#6B6960;font-size:11.5px;padding-bottom:12px;border-bottom:1px solid #E4E1D6}
header svg{color:#4F5BD5}header b{color:#1F1E1B;font-size:13px}header span:last-child{margin-left:auto}
h1{font:600 30px/1.2 Georgia,serif;margin:22px 0 4px}.unter{color:#6B6960;margin:0 0 16px;font-size:12.5px}
h2{font:600 18px/1.3 Georgia,serif;margin:28px 0 8px;break-after:avoid}h3{font-size:12.5px;margin:16px 0 6px;break-after:avoid}
p{margin:0 0 8px}.lead{font-size:13.5px;line-height:1.6;margin-bottom:16px}
.k{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:0 0 6px}
.k div{border:1px solid #E4E1D6;border-radius:10px;padding:9px 11px;break-inside:avoid}
.k span{display:block;color:#6B6960;font-size:11px}.k b{font-size:20px;font-weight:600;font-variant-numeric:tabular-nums}
.k b small{font-size:12px;font-weight:500;color:#6B6960;margin-left:3px}.k em{display:block;font-style:normal;font-size:11px;color:#3A3934}
.block{break-inside:avoid}svg{display:block}.ax{font-size:9.5px;fill:#6B6960}.we{font-weight:700;fill:#1F1E1B}
.wert{font-size:10px;font-weight:600;fill:#1F1E1B}.gl{stroke:#ECE9E0}.g0{stroke:#B9B5A8}
.leg{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:11px;color:#3A3934;margin:0 0 6px}.leg i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px;vertical-align:-1px}
.leg i.l{height:3px;vertical-align:3px}.klein{font-size:10.5px;color:#6B6960}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}thead{display:table-header-group}tr{break-inside:avoid}
th{font-size:10.5px;font-weight:600;color:#6B6960;text-align:right;padding:5px 6px;border-bottom:1px solid #B9B5A8;vertical-align:bottom;white-space:nowrap}
td{text-align:right;padding:5px 6px;border-bottom:1px solid #ECE9E0}th:first-child,td:first-child{text-align:left;padding-left:0}
th:last-child,td:last-child{padding-right:0}td small{color:#6B6960}tr.s td{font-weight:600;border-bottom:0;border-top:1px solid #B9B5A8}
.tag td{padding:2.8px 6px;font-size:11px}.tag td:first-child{padding-left:0}.tag td:last-child{padding-right:0}
.bar{display:block;height:7px;border-radius:0 3px 3px 0;background:#5B7FE0;min-width:1px}td.b{width:130px}
ul{margin:0;padding:0;list-style:none}li{padding:8px 0;border-bottom:1px solid #ECE9E0;break-inside:avoid}li:last-child{border:0}
"""
LOGO = ('<svg width="24" height="24" viewBox="0 0 26 26"><circle cx="13" cy="13" r="11" fill="none" stroke="currentColor" '
        'stroke-width="1.6"/><circle cx="13" cy="13" r="6" fill="none" stroke="currentColor" stroke-width="1.6" '
        'stroke-dasharray="3 2.5"/><circle cx="13" cy="13" r="2.6" fill="currentColor"/></svg>')


def _kachel(titel, wert, einheit="", zusatz=""):
    return (f"<div><span>{titel}</span><b>{wert}{f'<small>{einheit}</small>' if einheit else ''}</b>"
            f"{f'<em>{zusatz}</em>' if zusatz else ''}</div>")


def _tag(x):
    return f"{x['tag'].day}{'*' if x['gemessen'] and not x['voll'] else ''}"


def _legende(*teile):
    return '<p class="leg">' + "".join(
        f'<span><i{" class=l" if art == "linie" else ""} style="background:{f}"></i>{t}</span>' for f, t, art in teile) + "</p>"


def _zeitraum(d):
    ende = d["ende"]
    letzter = (ende - dt.timedelta(seconds=1)).date()
    return f"{_datum(d['start'].date())} bis {_datum(letzter, True)}"


def als_html(d):
    solar, k, preis = d["e"] > 0, d["kosten"], d["preis"]
    vor = next((x for x in d["vergleich"] if x["art"] == "Vormonat"), None)
    s = []
    w = s.append
    titel = f"Energiebericht {d['name']}"
    w(f'<header>{LOGO}<b>Nova</b><span>Smart Home</span><span>Erstellt am {_datum(d["stand"], True)}, {d["stand"]:%H:%M} Uhr</span></header>')
    w(f"<h1>{titel}</h1>")
    unter = f"Gemessen vom {_zeitraum(d)}"
    if d["laufend"]:
        unter = f"Zwischenstand. {unter}, {d['ende']:%H:%M} Uhr"
    elif not d["voll"]:
        unter += f" ({z(d['tage'], 0)} von {d['tage_im_monat']} Tagen)"
    w(f'<p class="unter">{unter}</p>')

    # Zusammenfassung
    t = [f"Deine gemessenen Geräte haben <b>{kwh(d['v'])} kWh</b> verbraucht"
         + (f", im Schnitt {kwh(d['schnitt'])} kWh pro Tag" if d["schnitt"] else "") + "."]
    if vor and d["schnitt"]:
        alt = vor["v"] / vor["tage"]
        p = round((d["schnitt"] - alt) / alt * 100)
        t.append(f"Das {'sind pro Tag ' + str(abs(p)) + ' % ' + ('mehr' if p > 0 else 'weniger') + ' als' if p else 'ist pro Tag so viel wie'}"
                 f" im {MONATE[int(vor['monat'][5:]) - 1]}.")
    if k:
        t.append(f"Der Strom aus dem Netz kostet dafür <b>{euro(k['summe'])}</b>"
                 + (" einschließlich anteiligem Grundpreis" if k["grund"] and not d["voll"] else " einschließlich Grundpreis" if k["grund"] else "") + ".")
    if solar:
        t.append(f"Die Solaranlage hat {kwh(d['e'])} kWh erzeugt" + (f" und damit {z(d['eigen'] / d['v'] * 100, 0)} % des Verbrauchs gedeckt." if d["v"] and d["eigen"] / d["v"] >= 0.005 else "."))
    if d["verbraucher"]:
        g = d["verbraucher"][0]
        t.append(f"Größter Verbraucher war {_h(g['name'])} mit {kwh(g['v'])} kWh ({z(g['anteil'] * 100, 0)} %).")
    w(f'<p class="lead">{" ".join(t)}</p>')

    # Kennzahlen
    w('<div class="k">')
    w(_kachel("Verbrauch", kwh(d["v"]), "kWh", f"{kwh(d['schnitt'])} kWh pro Tag" if d["schnitt"] else ""))
    w(_kachel("Aus dem Netz", kwh(d["netz"]), "kWh", f"{z(d['netz'] / d['v'] * 100, 0)} % des Verbrauchs" if d["v"] else ""))
    if k:
        w(_kachel("Stromkosten", z(k["summe"], 2), "€", f"{euro(k['summe'] / d['tage'])} pro Tag" if d["tage"] >= 1 else ""))
    if solar:
        w(_kachel("Solar erzeugt", kwh(d["e"]), "kWh", f"{z(d['eigen'] / d['e'] * 100, 0)} % selbst genutzt"))
        w(_kachel("Durch Solar gespart", z(k["ersparnis"], 2), "€", f"{kwh(d['eigen'])} kWh nicht gekauft") if k else _kachel("Solar selbst genutzt", kwh(d["eigen"]), "kWh"))
    if d["prognose"]:
        p = d["prognose"]
        w(_kachel("Hochrechnung Monat", z(p["kosten"], 2) if p["kosten"] is not None else kwh(p["v"]), "€" if p["kosten"] is not None else "kWh",
                  f"bei {kwh(p['v'])} kWh Verbrauch" if p["kosten"] is not None else ""))
    if d["grundlast"]:
        w(_kachel("Grundlast", z(d["grundlast"], 0), "W", "läuft fast immer"))
    w("</div>")

    # Tage
    w('<div class="block"><h2>Verbrauch pro Tag</h2>')
    teile = [(BLAU, "aus dem Netz", "")] + ([(GELB, "eigener Solarstrom", "")] if solar else [])
    stern = any(x["gemessen"] and not x["voll"] for x in d["tagesliste"])
    if solar:
        w(_legende(*teile))
    w(saeulen([(_tag(x), [(x["eigen"] / 1000, GELB), (x["netz"] / 1000, BLAU)], x["tag"].weekday() >= 5) for x in d["tagesliste"]]))
    w(f'<p class="klein">Fett: Samstag und Sonntag.{" * nicht den ganzen Tag gemessen" if stern else ""}</p></div>')
    if len(d["volle"]) >= 3:
        hoch, tief = max(d["volle"], key=lambda x: x["v"]), min(d["volle"], key=lambda x: x["v"])
        t = (f"Der meiste Strom floss am {TAGE[hoch['tag'].weekday()]}, {_datum(hoch['tag'])} ({kwh(hoch['v'])} kWh), "
             f"der wenigste am {TAGE[tief['tag'].weekday()]}, {_datum(tief['tag'])} ({kwh(tief['v'])} kWh).")
        if d["werktag"] and d["wochenende"]:
            t += f" An Werktagen waren es im Schnitt {kwh(d['werktag'])} kWh, am Wochenende {kwh(d['wochenende'])} kWh."
        w(f"<p>{t}</p>")
    if d["auffaellig"]:
        w("<h2>Was auffällt</h2><ul>" + "".join(f"<li>{x}</li>" for x in d["auffaellig"]) + "</ul>")

    # Kosten
    if k:
        w('<div class="block"><h2>Kosten</h2><table><thead><tr><th>Posten</th><th>Rechnung</th><th>Betrag</th></tr></thead><tbody>')
        w(f"<tr><td>Strom aus dem Netz</td><td>{z(d['netz'] / 1000, 2)} kWh × {z(preis * 100, 2)} ct</td><td>{euro(k['arbeit'])}</td></tr>")
        if d["grund"]:
            r = f"{euro(d['grund'])} im Monat" + ("" if d["voll"] else f", davon {z(d['tage'], 1)} von {d['tage_im_monat']} Tagen")
            w(f"<tr><td>Grundpreis</td><td>{r}</td><td>{euro(k['grund'])}</td></tr>")
        w(f"<tr class=s><td>Stromkosten</td><td></td><td>{euro(k['summe'])}</td></tr>")
        if solar:
            w(f"<tr><td>Ersparnis durch eigenen Solarstrom</td><td>{z(d['eigen'] / 1000, 2)} kWh × {z(preis * 100, 2)} ct</td><td>{euro(k['ersparnis'])}</td></tr>")
            if d["verg"]:
                w(f"<tr><td>Einspeisevergütung</td><td>{z(d['ein'] / 1000, 2)} kWh × {z(d['verg'] * 100, 2)} ct</td><td>{euro(k['verguetung'])}</td></tr>")
        w("</tbody></table>")
        if d["prognose"]:
            p = d["prognose"]
            w(f"<p style='margin-top:8px'>Bleibt der Verbrauch so, {'werden' if d['laufend'] else 'wären'} es im ganzen Monat rund {kwh(p['v'])} kWh und "
              f"{euro(p['kosten'])}{' mit Grundpreis' if d['grund'] else ''}.</p>")
        w("</div>")

    # Vergleich
    if d["vergleich"] or len(d["monate"]) >= 2:
        w('<div class="block"><h2>Vergleich</h2>')
        if d["vergleich"]:
            sp = [d] + d["vergleich"]
            w("<table><thead><tr><th>Pro Tag</th>" + "".join(f"<th>{x['name']}{'' if i == 0 else '<br>(' + x['art'] + ')'}</th>" + ("<th>Änderung</th>" if i else "") for i, x in enumerate(sp)) + "</tr></thead><tbody>")
            for text, key in [("Verbrauch", "v"), ("Aus dem Netz", "netz")] + ([("Solar erzeugt", "e")] if solar else []):
                neu = d[key] / d["tage"]
                w(f"<tr><td>{text}</td><td>{kwh(neu)} kWh</td>" + "".join(
                    f"<td>{kwh(x[key] / x['tage'])} kWh</td><td>{prozent(neu, x[key] / x['tage']) if x[key] > 0 else '–'}</td>" for x in d["vergleich"]) + "</tr>")
            w('</tbody></table><p class="klein" style="margin-top:6px">Verglichen wird pro gemessenem Tag, damit unterschiedlich lange Monate zusammenpassen.</p>')
        if len(d["monate"]) >= 2:
            w("<h3>Verbrauch pro Monat</h3>")
            if solar:
                w(_legende(*teile))
            w(saeulen([(f"{MON_KURZ[int(m['monat'][5:]) - 1]} {m['monat'][2:4]}{'' if m['voll'] else '*'}", [(m["eigen"] / 1000, GELB), (m["netz"] / 1000, BLAU)], m["monat"] == d["monat"])
                       for m in d["monate"]], H=160))
            if any(not m["voll"] for m in d["monate"]):
                w('<p class="klein">* nicht den ganzen Monat gemessen</p>')
            jahr = [m for m in d["monate"] if m["monat"][:4] == d["monat"][:4]]
            if len(jahr) >= 2:
                sn = sum(m["netz"] for m in jahr)
                w(f"<p>{d['monat'][:4]} bisher: {kwh(sum(m['v'] for m in jahr))} kWh verbraucht, davon {kwh(sn)} kWh aus dem Netz"
                  + (f" ({euro(sn / 1000 * preis)} zum heutigen Arbeitspreis)" if preis else "")
                  + (f". Solar: {kwh(sum(m['e'] for m in jahr))} kWh erzeugt" if solar else "") + ".</p>")
        w("</div>")

    # Tagesverlauf
    if all(d["profil"]) and d["tage"] >= 3:
        w('<div class="block"><h2>So verteilt sich dein Strom über den Tag</h2>')
        w(_legende((BLAU, "Verbrauch", ""), *([(GELB, "Solar erzeugt", "linie")] if solar else [])) if solar else "")
        w(saeulen([(f"{h}", [(p[0], BLAU)], False) for h, p in enumerate(d["profil"])], H=170, einheit="Watt", spitze=False,
                  linie=[p[1] for p in d["profil"]] if solar else None))
        hoch, tief = max(range(24), key=lambda h: d["profil"][h][0]), min(range(24), key=lambda h: d["profil"][h][0])
        w(f"<p>Mittlere Leistung je Uhrzeit. Am meisten läuft zwischen {hoch} und {hoch + 1} Uhr ({z(d['profil'][hoch][0], 0)} W), am wenigsten "
          f"zwischen {tief} und {tief + 1} Uhr ({z(d['profil'][tief][0], 0)} W).</p></div>")
        if len(d["raster"]) == 168:
            w('<div class="block"><h3>Nach Wochentag und Uhrzeit</h3>' + waermebild(d["raster"])
              + f'<p class="klein">Je dunkler, desto mehr Verbrauch. Dunkelstes Feld: {z(max(d["raster"].values()), 0)} W im Mittel.</p></div>')

    # Geräte
    if d["verbraucher"]:
        w("<h2>Verbrauch nach Geräten</h2>")
        mit_vor = any(g["vormonat"] for g in d["verbraucher"])
        w("<table><thead><tr><th>Gerät</th><th></th><th>kWh</th><th>Anteil</th><th>pro Tag</th>"
          + ("<th>pro Tag zum<br>Vormonat</th>" if mit_vor else "") + ("<th>Wert</th>" if preis else "") + "</tr></thead><tbody>")
        maxv = d["verbraucher"][0]["v"]
        for g in d["verbraucher"]:
            pt = g["v"] / d["tage"] if d["tage"] >= 1 else None
            w(f"<tr><td>{_h(g['name'])}<br><small>{_h(g['raum'])}</small></td><td class=b><span class=bar style='width:{g['v'] / maxv * 100:.1f}%'></span></td>"
              f"<td>{z(g['v'] / 1000, 2)}</td><td>{z(g['anteil'] * 100, 1)} %</td><td>{z(pt / 1000, 2) if pt is not None else '–'}</td>"
              + (f"<td>{prozent(pt, g['vormonat']) if g['vormonat'] and pt else '–'}</td>" if mit_vor else "")
              + (f"<td>{euro(g['v'] / 1000 * preis)}</td>" if preis else "") + "</tr>")
        w(f"<tr class=s><td>Summe</td><td></td><td>{z(d['v'] / 1000, 2)}</td><td>100 %</td><td>{z(d['schnitt'] / 1000, 2) if d['schnitt'] else '–'}</td>"
          + ("<td></td>" if mit_vor else "") + (f"<td>{euro(d['v'] / 1000 * preis)}</td>" if preis else "") + "</tr></tbody></table>")
        if preis and solar:
            w('<p class="klein" style="margin-top:6px">Wert: Verbrauch × Arbeitspreis. Die Summe liegt über den Kosten für den Netzstrom, weil ein Teil aus eigenem Solarstrom kam.</p>')
        if len(d["raeume"]) >= 2:
            w('<div class="block"><h3>Nach Räumen</h3><table><tbody>' + "".join(
                f"<tr><td>{_h(r)}</td><td class=b><span class=bar style='width:{v / d['raeume'][0][1] * 100:.1f}%'></span></td><td>{z(v / 1000, 2)} kWh</td><td>{z(v / d['v'] * 100, 1)} %</td></tr>"
                for r, v in d["raeume"]) + "</tbody></table></div>")

    # Solar
    if solar:
        w('<div class="block"><h2>Solarstrom</h2>')
        w(_legende((GELB, "selbst genutzt", ""), (HELLGELB, "eingespeist", "")))
        w(saeulen([(_tag(x), [(x["eigen"] / 1000, GELB), (x["ein"] / 1000, HELLGELB)], x["tag"].weekday() >= 5) for x in d["tagesliste"]], H=150))
        best = max(d["tagesliste"], key=lambda x: x["e"])
        nutzung = (f"Von {kwh(d['e'])} kWh wurden rechnerisch {kwh(d['eigen'])} kWh selbst genutzt und {kwh(d['ein'])} kWh eingespeist."
                   if d["ein"] >= max(50, d["e"] * 0.005) else "Der Strom wurde rechnerisch praktisch vollständig selbst genutzt.")
        w(f"<p>Der beste Solartag war der {_datum(best['tag'])} mit {kwh(best['e'])} kWh. {nutzung} Mit dem deutschen Strommix ({CO2_JAHR}: {CO2_G_KWH} g CO₂ je kWh) entspricht der erzeugte Strom rund "
          f"{z(d['e'] / 1000 * CO2_G_KWH / 1000, 1)} kg CO₂.</p></div>")
        if len(d["erzeuger"]) >= 2:
            w('<div class="block"><table><thead><tr><th>Messgerät</th><th>erzeugt</th><th>Anteil</th></tr></thead><tbody>' + "".join(
                f"<tr><td>{_h(g['name'])}</td><td>{z(g['e'] / 1000, 2)} kWh</td><td>{z(g['e'] / d['e'] * 100, 1)} %</td></tr>" for g in d["erzeuger"]) + "</tbody></table></div>")

    # Tipps
    if d["tipps"]:
        w('<div class="block"><h2>Was du daraus machen kannst</h2><ul>' + "".join(f"<li>{x}</li>" for x in d["tipps"]) + "</ul></div>")

    # Grundlage
    w('<div class="block"><h2>So wurde gerechnet</h2><ul>')
    w(f"<li><b>Messung:</b> Nova zeichnet seit {_datum(d['erste'], True)} auf. Im Bericht stecken {len(d['ger'])} {'Gerät' if len(d['ger']) == 1 else 'Geräte'}. "
      "Geräte ohne Messung fehlen, der Bericht ersetzt also nicht die Stromrechnung.</li>")
    w("<li><b>Netz und Solar:</b> Für jede Stunde wird der gemessene Verbrauch mit der Erzeugung verrechnet. Was Solar nicht deckt, zählt als Netzstrom, was übrig bleibt als Einspeisung.</li>" if solar else
      "<li><b>Netz:</b> Es wurde keine Solarerzeugung gemessen, darum zählt der gesamte Verbrauch als Netzstrom.</li>")
    w("<li><b>Nachgetragene Werte:</b> War der PC aus, wird der Verbrauch vom Zähler im Gerät nachgetragen und gleichmäßig auf die fehlenden Stunden verteilt. Die Summe stimmt, der Verlauf in diesen Stunden ist geglättet.</li>")
    if d["geschaetzt"]:
        w(f"<li><b>Hochgerechnet:</b> {_h(', '.join(d['geschaetzt']))} {'hat' if len(d['geschaetzt']) == 1 else 'haben'} keinen eigenen Zähler. Der Verbrauch ist aus der Leistung berechnet und fehlt, solange der PC aus war.</li>")
    if d["grundlast"]:
        w("<li><b>Grundlast:</b> In neun von zehn Stunden lag der Verbrauch mindestens so hoch.</li>")
    if preis:
        w(f"<li><b>Tarif:</b> {z(preis * 100, 2)} ct/kWh Arbeitspreis" + (f", {euro(d['grund'])} Grundpreis im Monat" if d["grund"] else ", kein Grundpreis eingetragen")
          + (f", {z(d['verg'] * 100, 2)} ct/kWh Einspeisevergütung" if d["verg"] else "") + ".</li>")
    if solar:
        w(f"<li><b>CO₂:</b> Umweltbundesamt, Climate Change 16/2026, Wert für {CO2_JAHR} (Schätzung).</li>")
    w("</ul></div>")

    # Tagestabelle
    w(f'<div class="block"><h2>Alle Tage</h2><p class="klein">Mengen in kWh.{" * nicht den ganzen Tag gemessen." if stern else ""} Durch Runden kann die Summe leicht abweichen.</p>')
    w("<table class=tag><thead><tr><th>Tag</th><th>Verbrauch</th><th>aus dem Netz</th>" + ("<th>Solar erzeugt</th><th>selbst genutzt</th><th>eingespeist</th>" if solar else "")
      + ("<th>Netzstrom in €</th>" if preis else "") + "</tr></thead><tbody>")
    for x in d["tagesliste"]:
        if not x["gemessen"]:
            continue
        w(f"<tr><td>{TAGE[x['tag'].weekday()][:2]}, {_datum(x['tag'])}{'' if x['voll'] else ' *'}</td><td>{z(x['v'] / 1000, 2)}</td><td>{z(x['netz'] / 1000, 2)}</td>"
          + (f"<td>{z(x['e'] / 1000, 2)}</td><td>{z(x['eigen'] / 1000, 2)}</td><td>{z(x['ein'] / 1000, 2)}</td>" if solar else "") + (f"<td>{z(x['netz'] / 1000 * preis, 2)}</td>" if preis else "") + "</tr>")
    w(f"<tr class=s><td>Summe</td><td>{z(d['v'] / 1000, 2)}</td><td>{z(d['netz'] / 1000, 2)}</td>" + (f"<td>{z(d['e'] / 1000, 2)}</td><td>{z(d['eigen'] / 1000, 2)}</td><td>{z(d['ein'] / 1000, 2)}</td>" if solar else "")
      + (f"<td>{z(k['arbeit'], 2)}</td>" if k else "") + "</tr></tbody></table></div>")
    return (f'<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"><title>{titel}</title><style>{CSS}</style></head><body>'
            + re.sub(r"(?<=\d) (?=(?:kWh|W|€|ct|%|Uhr|kg|g)(?![\w]))", "\u00a0", "".join(s)) + "</body></html>")


# ------------------------------------------------------------------ Ablage, Automatik, Download
class EnergieBericht:
    def __init__(self, base: Path, cfg, energie, browser, log=print):
        self.base = Path(base)
        self.cfg = cfg
        self.energie = energie
        self.browser = browser            # Funktion → Pfad zu Edge/Chrome
        self.log = log
        self.ordner = self.base / "berichte"
        self.lock = threading.Lock()      # immer nur ein Bericht gleichzeitig

    @property
    def auto(self):
        e = self.cfg.get("energie")
        return (e if isinstance(e, dict) else {}).get("bericht_auto", True) is not False

    def _pdf(self, monat):
        return self.ordner / f"energiebericht_{monat}.pdf"

    def _meta(self, monat):
        try:
            m = json.loads(self._pdf(monat).with_suffix(".json").read_text(encoding="utf-8"))
            return m if isinstance(m, dict) and self._pdf(monat).is_file() else None
        except (OSError, ValueError):
            return None

    @staticmethod
    def _aktuell(jetzt=None):
        return (jetzt or dt.datetime.now()).strftime("%Y-%m")

    def fertig(self, monat):
        """Pfad des abgelegten Berichts oder None."""
        return self._pdf(monat) if MONAT_RE.match(monat or "") and self._meta(monat) else None

    def zustand(self):
        jetzt = self._aktuell()
        liste = []
        for m, (v, e) in reversed(self.energie.monatssummen().items()):
            meta = self._meta(m) if m < jetzt else None
            liste.append({"monat": m, "name": monatsname(m), "laufend": m >= jetzt, "kwh": round(v / 1000, 1),
                          "fertig": bool(meta), "erstellt": (meta or {}).get("erstellt")})
        return {"type": "berichte", "auto": self.auto, "monate": liste}

    def _drucken(self, d, ziel):
        import export_dok
        browser = self.browser()
        if not browser:
            raise BerichtFehler("Für das PDF braucht Nova Microsoft Edge oder Google Chrome – beides wurde nicht gefunden.")
        fuss = ('<div style="width:100%;padding:0 16mm;font:8px Segoe UI,Arial,sans-serif;color:#6B6960;display:flex;justify-content:space-between">'
                f'<span>Nova · Energiebericht {d["name"]}</span><span>Seite <span class="pageNumber"></span> von <span class="totalPages"></span></span></div>')
        tmp = Path(tempfile.mkdtemp(prefix="nova_bericht_"))
        try:
            seite = tmp / "bericht.html"
            seite.write_text(als_html(d), encoding="utf-8")
            export_dok.als_pdf(seite, tmp / "bericht.pdf", browser, fuss)
            ziel.parent.mkdir(parents=True, exist_ok=True)
            halb = ziel.with_name(ziel.name + ".tmp")      # erst fertig schreiben, dann austauschen
            shutil.copyfile(tmp / "bericht.pdf", halb)
            halb.replace(ziel)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return ziel

    def _erstellen(self, monat, neu=False):
        """Bericht eines abgelaufenen Monats: aus der Ablage, oder neu, wenn noch Messwerte nachgekommen sind."""
        meta = self._meta(monat)
        tarif = dict(self.energie.tarif_cfg)
        if meta and not neu:
            v, e = self.energie.monatssummen().get(monat, (0.0, 0.0))
            if abs(v - meta.get("verbrauch_wh", 0)) < 50 and abs(e - meta.get("erzeugung_wh", 0)) < 50:
                return self._pdf(monat)
            if (meta.get("tarif") or {}).get("arbeitspreis"):
                tarif = meta["tarif"]              # alter Monat bleibt beim Preis von damals
        d = auswerten(self.energie, monat, tarif)
        pdf = self._drucken(d, self._pdf(monat))
        pdf.with_suffix(".json").write_text(json.dumps({
            "monat": monat, "erstellt": dt.datetime.now().isoformat(timespec="seconds"), "tarif": tarif,
            "verbrauch_wh": round(d["v"], 1), "erzeugung_wh": round(d["e"], 1)}, indent=1), encoding="utf-8")
        self.log(f"Energiebericht {d['name']} erstellt.")
        return pdf

    def erstellen(self, monat, neu=False):
        if not MONAT_RE.match(monat or "") or monat >= self._aktuell():
            raise BerichtFehler("Den Bericht gibt es erst, wenn der Monat vorbei ist.")
        with self.lock:
            return self._erstellen(monat, neu)

    def herunterladen(self, monat, ordner: Path, frei, neu=False):
        """Legt den Bericht in 'ordner' ab (laufender Monat: Zwischenstand). frei(ordner, name) → freier Pfad.
        neu: nicht aus der Ablage nehmen, sondern mit aktuellen Messwerten und aktuellem Tarif neu anfertigen."""
        if not MONAT_RE.match(monat or ""):
            raise BerichtFehler("Unbekannter Monat")
        with self.lock:
            if monat >= self._aktuell():
                d = auswerten(self.energie, monat)
                return self._drucken(d, frei(ordner, f"Energiebericht {d['name']} (Stand {d['stand']:%d.%m.}).pdf"))
            pdf = self._erstellen(monat, neu)
            ziel = frei(ordner, f"Energiebericht {monatsname(monat)}.pdf")
            shutil.copyfile(pdf, ziel)
            return ziel

    def faellig(self, jetzt=None):
        """Monate, für die Nova jetzt von selbst einen Bericht anfertigen soll (meist keiner oder der Vormonat)."""
        jetzt = jetzt or dt.datetime.now()
        if not self.auto:
            return []
        aktuell = self._aktuell(jetzt)
        start = _null(grenzen(aktuell)[0])
        # Erst wenn nach dem Monatsende abgelesen wurde, sind die letzten Stunden gebucht (spätestens nach einem Tag).
        # Zehn Minuten Luft, damit auch Geräte dabei sind, die beim ersten Ablesen noch nicht antworten.
        if jetzt - start < dt.timedelta(minutes=10) or \
                (self.energie.letzte_ablesung() < start.timestamp() and jetzt - start < dt.timedelta(days=1)):
            return []
        summen = self.energie.monatssummen()
        abgelegt = [m for m in summen if m < aktuell and self._meta(m)]
        ab = max(abgelegt) if abgelegt else verschoben(aktuell, -2)      # beim ersten Mal nur der Vormonat
        erste = self.energie.erste_stunde()
        return [m for m in sorted(summen) if ab < m < aktuell
                and _null(grenzen(m)[1]) - max(_null(grenzen(m)[0]), erste) >= dt.timedelta(days=1)]

    def kurztext(self, monat):
        """Ein, zwei Sätze zum fertigen Bericht (Hinweis und Antwort im Chat)."""
        d = auswerten(self.energie, monat, (self._meta(monat) or {}).get("tarif"))      # gleicher Preis wie im PDF
        t = f"{kwh(d['v'])}\u00a0kWh verbraucht"
        if d["kosten"]:
            t += f", {euro(d['kosten']['summe'])} Stromkosten"
        if d["e"] > 0:
            t += f", {kwh(d['e'])}\u00a0kWh Solarstrom"
        return t
