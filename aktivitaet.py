"""Aktivitätsanzeige – „was macht Jarvis gerade“ (wie bei Claude).

Eine Aktivität gehört zu einer Antwort. Sie besteht aus Schritten (Nachdenken,
Werkzeugaufrufe) und optional Unterschritten (z.B. die Phasen beim FiveM-Coding).
Während sie läuft, zeigt das HUD den aktuellen Schritt mit Laufzeit; danach eine
Zusammenfassung wie „5 Dateien erstellt, 2 Befehle ausgeführt“.
"""
import json
import time
import uuid


def _a(args, *keys):
    for k in keys:
        v = args.get(k)
        if v not in (None, ""):
            return str(v)
    return ""


# Werkzeug → (Text während es läuft, Kategorie für die Zusammenfassung)
def beschreibung(name, args):
    if isinstance(args, str):
        try:
            args = json.loads(args) if args.strip() else {}
        except ValueError:
            args = {}
    args = args or {}
    texte = {
        "programm_oeffnen": (f"Öffnet {_a(args, 'name', 'programm') or 'ein Programm'}", "befehl"),
        "programm_schliessen": (f"Schließt {_a(args, 'name', 'programm') or 'ein Programm'}", "befehl"),
        "webseite_oeffnen": ("Öffnet eine Webseite", "befehl"),
        "websuche": (f"Sucht im Web nach „{_a(args, 'suchbegriff', 'query', 'begriff')}“", "suche"),
        "youtube_suche": (f"Sucht auf YouTube nach „{_a(args, 'suchbegriff', 'query', 'begriff')}“", "suche"),
        "ordner_oeffnen": ("Öffnet einen Ordner", "befehl"),
        "lautstaerke": ("Stellt die Lautstärke ein", "befehl"),
        "medien": ("Steuert die Wiedergabe", "befehl"),
        "systeminfo": ("Liest die Systemwerte", "abfrage"),
        "pc_sperren": ("Sperrt den PC", "befehl"),
        "pc_herunterfahren": ("Bereitet das Herunterfahren vor", "befehl"),
        "herunterfahren_abbrechen": ("Bricht das Herunterfahren ab", "befehl"),
        "uhrzeit_datum": ("Schaut auf die Uhr", "abfrage"),
        "wetter": ("Ruft das Wetter ab", "abfrage"),
        "timer": ("Stellt einen Timer", "befehl"),
        "notiz_speichern": ("Speichert eine Notiz", "notiz"),
        "notizen_lesen": ("Liest deine Notizen", "abfrage"),
        "fivem_script_erstellen": (f"Schreibt das FiveM-Script {_a(args, 'name')}".strip(), "code"),
        "code_pruefen": (f"Prüft {_a(args, 'datei') or 'den Code'}", "abfrage"),
        "native_suchen": (f"Schlägt Natives nach: {_a(args, 'begriffe')}", "abfrage"),
        "anrede_aendern": ("Merkt sich, wie du angesprochen werden willst", "befehl"),
        "recherchieren": (f"Recherchiert „{_a(args, 'frage')[:70]}“", "suche"),
        "ui_entwerfen": (f"Entwirft das Menü {_a(args, 'name')}".strip(), "code"),
        "ui_aendern": (f"Ändert das Menü: {_a(args, 'aenderung')[:60]}".strip().rstrip(":"), "code"),
        "ui_rueckgaengig": ("Stellt die vorige Version wieder her", "code"),
        "code_suchen": (f"Durchsucht deine Resources nach „{_a(args, 'suchbegriff')}“", "suche"),
        "geraet_schalten": (f"Schaltet {_a(args, 'geraet') or 'ein Gerät'} {_a(args, 'aktion')}".strip(), "geraet"),
        "geraete_status": ("Fragt die Geräte ab", "abfrage"),
        "klima_steuern": (f"Stellt das Klima ein: {_a(args, 'raum')}".strip(), "geraet"),
        "klima_status": ("Fragt die Klimageräte ab", "abfrage"),
        "stromkosten": ("Rechnet die Stromkosten aus", "abfrage"),
        "energiebericht": ("Fertigt den Energiebericht an", "abfrage"),
        "solarbank_status": ("Fragt die Solarbank ab", "geraet"),
        "bild_erstellen": ("Ändert das Bild" if args.get("gleiche_basis") else "Malt ein Bild", "bild"),
    }
    return texte.get(name, ("Führt einen Befehl aus", "befehl"))


def dauer_text(s):
    s = int(round(s))
    if s < 60:
        return f"{s} Sek."
    m, s = divmod(s, 60)
    if m < 60:
        return f"{m} Min. {s} Sek." if s else f"{m} Min."
    h, m = divmod(m, 60)
    return f"{h} Std. {m} Min."


def _zahl(n, eins, mehr):
    return f"{'eine' if eins.startswith(('Datei', 'Suche', 'Notiz', 'Abfrage')) else 'ein'} {eins}" if n == 1 else f"{n} {mehr}"


class Aktivitaet:
    def __init__(self):
        self.id = uuid.uuid4().hex[:10]
        self.start = time.time()
        self.ende = None
        self.schritte = []
        self.dateien = 0
        self.geaendert = 0

    @property
    def laeuft(self):
        return self.ende is None

    # ------------------------------------------------------------ Schritte
    def denken(self):
        self._schliessen()
        return self._neu("denken", "Denkt nach")

    def werkzeug(self, name, args):
        self._schliessen()
        text, kat = beschreibung(name, args)
        detail = args if isinstance(args, str) else json.dumps(args or {}, ensure_ascii=False)
        s = self._neu("werkzeug", text, detail=f"{name}({detail if detail not in ('{}', '') else ''})")
        s["kat"] = kat
        s["name"] = name
        return s

    def werkzeug_ende(self, ergebnis):
        s = self._offen()
        if not s:
            return
        ergebnis = str(ergebnis or "")
        s["ok"] = not ergebnis.startswith(("Fehler", "Unbekanntes Werkzeug", "Falsche Parameter", "Dieses Plugin ist aus",
                                           "Nicht ausgeführt"))
        s["ergebnis"] = ergebnis[:300]
        self._schliessen()

    def unterschritt(self, text):
        s = self._offen()
        if not s:
            return
        jetzt = time.time()
        for u in s["unter"]:
            u["ende"] = u["ende"] or jetzt
        s["unter"].append({"text": text, "start": jetzt, "ende": None})

    def fertig(self):
        self._schliessen()
        self.ende = time.time()

    def _neu(self, art, text, detail=""):
        s = {"art": art, "text": text, "detail": detail, "start": time.time(), "ende": None,
             "ok": None, "ergebnis": "", "unter": []}
        self.schritte.append(s)
        return s

    def _offen(self):
        return self.schritte[-1] if self.schritte and self.schritte[-1]["ende"] is None else None

    def _schliessen(self):
        s = self._offen()
        if s:
            jetzt = time.time()
            s["ende"] = jetzt
            if s["ok"] is None:
                s["ok"] = True
            for u in s["unter"]:
                u["ende"] = u["ende"] or jetzt

    # ------------------------------------------------------------ Ausgabe
    @property
    def hat_werkzeuge(self):
        return any(s["art"] == "werkzeug" for s in self.schritte)

    def dateien_zaehlen(self, n):
        s = self.schritte[-1] if self.schritte else None
        if s and s.get("name") in ("ui_aendern", "ui_rueckgaengig"):
            self.geaendert += n
        else:
            self.dateien += n

    def zusammenfassung(self):
        kats = [s.get("kat", "befehl") for s in self.schritte if s["art"] == "werkzeug" and s["ok"] is not False]
        abgelehnt = sum(1 for s in self.schritte if s["art"] == "werkzeug" and s["ok"] is False)
        teile = []
        if self.dateien:
            teile.append(_zahl(self.dateien, "Datei erstellt", "Dateien erstellt"))
        if self.geaendert:
            teile.append(_zahl(self.geaendert, "Datei geändert", "Dateien geändert"))
        n = kats.count("geraet")
        if n:
            teile.append(_zahl(n, "Gerät geschaltet", "Geräte geschaltet"))
        n = kats.count("suche")
        if n:
            teile.append(_zahl(n, "Suche durchgeführt", "Suchen durchgeführt"))
        n = kats.count("notiz")
        if n:
            teile.append(_zahl(n, "Notiz gespeichert", "Notizen gespeichert"))
        n = kats.count("abfrage")
        if n:
            teile.append(_zahl(n, "Abfrage", "Abfragen"))
        n = kats.count("befehl") + (kats.count("code") if not (self.dateien or self.geaendert) else 0)
        if n:
            teile.append(_zahl(n, "Befehl ausgeführt", "Befehle ausgeführt"))
        if abgelehnt:
            teile.append(_zahl(abgelehnt, "Befehl nicht ausgeführt", "Befehle nicht ausgeführt"))
        if not teile:
            return "Nachgedacht"
        satz = ", ".join(teile)
        return satz[0].upper() + satz[1:]

    def titel(self):
        if not self.laeuft:
            return self.zusammenfassung()
        s = self.schritte[-1] if self.schritte else None
        if not s:
            return "Denkt nach"
        if s["unter"] and s["ende"] is None:
            return f"{s['text']} · {s['unter'][-1]['text']}"
        return s["text"]

    def als_dict(self):
        jetzt = time.time()
        d = lambda a, b: round((b or jetzt) - a, 1)  # noqa: E731
        return {
            "id": self.id, "laeuft": self.laeuft, "titel": self.titel(),
            "laufzeit": d(self.start, self.ende),
            "schritte": [{"art": s["art"], "text": s["text"], "detail": s["detail"], "ok": s["ok"],
                          "ergebnis": s["ergebnis"], "laeuft": s["ende"] is None, "dauer": d(s["start"], s["ende"]),
                          "unter": [{"text": u["text"], "laeuft": u["ende"] is None, "dauer": d(u["start"], u["ende"])}
                                    for u in s["unter"]]}
                         for s in self.schritte],
        }
