"""Aus Korrekturen lernen: Wenn der Nutzer eine Antwort mit Daumen runter bewertet und dazuschreibt, was richtig
gewesen wäre, merkt sich Nova das (wissen/gelernt.json). Bei einer ähnlichen Frage bekommt das Sprachmodell die
Korrektur vorab mit – sie hat Vorrang vor seinem eigenen Wissen.

Ähnlich heißt: Die meisten Hauptwörter der damaligen Frage kommen wieder vor (Wortstämme, Groß/klein egal).
"""
import datetime as dt
import json
import re
import threading
import uuid
from pathlib import Path

FUELL = {"wie", "was", "wer", "wann", "warum", "wieso", "welche", "welcher", "welches", "viele", "viel", "ist", "sind",
         "war", "waren", "hat", "haben", "die", "der", "das", "den", "dem", "des", "ein", "eine", "einen", "einem",
         "und", "oder", "von", "vom", "mit", "für", "auf", "aus", "bei", "nach", "vor", "zum", "zur", "mir", "mich",
         "ich", "du", "dir", "mal", "bitte", "kannst", "kann", "gibt", "es", "im", "in", "an", "am", "zu", "noch",
         "denn", "eigentlich", "genau", "sag", "sage", "erkläre", "erklär", "nova", "jarvis", "hey"}


def _staemme(text):
    woerter = re.findall(r"[a-zäöüß0-9]{3,}", (text or "").lower())
    return {w[:max(4, len(w) - 2)] if len(w) > 5 else w for w in woerter if w not in FUELL}


class Gelernt:
    def __init__(self, base: Path, log=print):
        self.datei = Path(base) / "wissen" / "gelernt.json"
        self.log = log
        self.lock = threading.Lock()
        self.eintraege = self._laden()

    def _laden(self):
        try:
            d = json.loads(self.datei.read_text(encoding="utf-8"))
            return [e for e in d if isinstance(e, dict) and e.get("frage") and e.get("korrektur")]
        except (OSError, ValueError):
            return []

    def _speichern(self):
        try:
            self.datei.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.datei.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.eintraege, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.datei)
        except OSError as e:
            self.log(f"Gelerntes nicht gespeichert: {e}")

    def hinzufuegen(self, frage, korrektur, alte_antwort=""):
        frage, korrektur = str(frage or "").strip()[:500], str(korrektur or "").strip()[:1500]
        if not frage or not korrektur:
            return None
        with self.lock:
            # Dieselbe Frage noch einmal korrigiert → alte Korrektur ersetzen
            self.eintraege = [e for e in self.eintraege if e["frage"].strip().lower() != frage.lower()]
            e = {"id": uuid.uuid4().hex[:10], "frage": frage, "korrektur": korrektur,
                 "alt": str(alte_antwort or "")[:600], "zeit": dt.datetime.now().isoformat(timespec="seconds")}
            self.eintraege.append(e)
            self.eintraege = self.eintraege[-300:]
            self._speichern()
        return e

    def loeschen(self, eid):
        with self.lock:
            vorher = len(self.eintraege)
            self.eintraege = [e for e in self.eintraege if e.get("id") != eid]
            if len(self.eintraege) != vorher:
                self._speichern()
                return True
        return False

    def passend(self, text, k=3):
        """Korrekturen zu ähnlichen Fragen – die beste zuerst."""
        neu = _staemme(text)
        if not neu:
            return []
        treffer = []
        for e in self.eintraege:
            alt = _staemme(e["frage"])
            if not alt:
                continue
            gemeinsam = sum(1 for s in alt if s in neu or (len(s) >= 4 and any(
                len(n) >= 4 and (n.startswith(s) or s.startswith(n)) for n in neu)))
            anteil = gemeinsam / len(alt)
            # Kurze Fragen ("Was ist ein DPF?") brauchen alle Wörter, lange die meisten
            if gemeinsam and (anteil >= 0.99 or (len(alt) >= 3 and anteil >= 0.6 and gemeinsam >= 2)):
                treffer.append((anteil + gemeinsam * 0.05, e))
        treffer.sort(key=lambda x: -x[0])
        return [e for _, e in treffer[:k]]

    def als_hinweis(self, text):
        es = self.passend(text)
        if not es:
            return ""
        zeilen = [f"- Frage: „{e['frage']}“ → Richtig ist: {e['korrektur']}" for e in es]
        return ("VOM NUTZER KORRIGIERT (hat Vorrang vor deinem eigenen Wissen und vor früheren Antworten – "
                "nutze es, wenn es zur jetzigen Frage passt. Antworte so, als wüsstest du es selbst – sag NICHT, dass es aus einer Korrektur stammt):\n"
                + "\n".join(zeilen))

    def liste(self):
        return list(reversed(self.eintraege))
