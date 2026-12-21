"""Token-Zähler für alle KIs (Nova lokal, Gemini, Claude) – pro Tag und insgesamt, bleibt in verbrauch.json."""
import datetime
import json
import threading
from pathlib import Path

KIS = ("Nova", "Gemini", "Groq", "Claude")


class Verbrauch:
    def __init__(self, datei: Path):
        self.datei = datei
        self.lock = threading.Lock()
        try:
            self.d = json.loads(datei.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.d = {}
        self.d.setdefault("tage", {})
        self.d.setdefault("gesamt", {})

    @staticmethod
    def _heute():
        return datetime.date.today().isoformat()

    def add(self, ki, ein, aus):
        ein, aus = int(ein or 0), int(aus or 0)
        with self.lock:
            for tab in (self.d["tage"].setdefault(self._heute(), {}), self.d["gesamt"]):
                z = tab.setdefault(ki, {"ein": 0, "aus": 0, "n": 0})
                z["ein"] += ein
                z["aus"] += aus
                z["n"] += 1
            for alt in sorted(self.d["tage"])[:-30]:      # nur die letzten 30 Tage behalten
                del self.d["tage"][alt]
            try:
                self.datei.write_text(json.dumps(self.d), encoding="utf-8")
            except OSError:
                pass

    def stand(self):
        with self.lock:
            heute = self._heute()
            tage = self.d["tage"]
            woche = []
            for i in range(6, -1, -1):
                tag = (datetime.date.today() - datetime.timedelta(days=i)).isoformat()
                t = tage.get(tag, {})
                woche.append({"tag": tag, **{k: (t.get(k, {}).get("ein", 0) + t.get(k, {}).get("aus", 0)) for k in KIS}})
            leer = {"ein": 0, "aus": 0, "n": 0}
            return {"heute": {k: dict(tage.get(heute, {}).get(k, leer)) for k in KIS},
                    "gesamt": {k: dict(self.d["gesamt"].get(k, leer)) for k in KIS},
                    "woche": woche}


V = Verbrauch(Path(__file__).parent / "verbrauch.json")
