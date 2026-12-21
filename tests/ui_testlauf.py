"""Testlauf für Novas UI-Designer: 10 verschiedene Aufträge nacheinander, alles wird mitgeschrieben.

Aufruf (Nova muss laufen, der Screenshot kommt über ihren Server):
    .venv\\Scripts\\python.exe tests\\ui_testlauf.py <lauf-name> [nr nr ...]

Ergebnisse: tests/ergebnisse/<lauf-name>/  (ergebnisse.json, je Fall Screenshot + Code + Antworten des Bildmodells)
"""
import asyncio
import datetime
import json
import shutil
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from coder import Coder          # noqa: E402
from designer import Designer    # noqa: E402

V = BASE / "tests" / "vorlagen"
FAELLE = [
    # (nr, name, art, vorlage, beschreibung)
    (1, "uitest_wetter", "web", V / "wetter.png",
     "Wetter-App genau wie im Bild nachbauen: Ort, aktuelle Temperatur, Zustand, Höchst/Tiefst, Wind, Luftfeuchte, "
     "Sonnenzeiten, 5-Tage-Vorhersage."),
    (2, "uitest_login", "web", V / "login.png",
     "Anmeldeseite genau wie im Bild nachbauen."),
    (3, "uitest_player", "web", V / "player.png",
     "Musikplayer genau wie im Bild nachbauen, Play/Pause soll umschalten."),
    (4, "uitest_todo", "web", None,
     "Todo-Liste: Eingabefeld + Hinzufügen-Button, Aufgaben abhaken und löschen, Filter Alle/Offen/Erledigt, "
     "Zähler 'x offen'. Helles, freundliches Design."),
    (5, "uitest_rechner", "web", None,
     "Taschenrechner mit Ziffern 0-9, + − × ÷, Komma, = und C. Muss wirklich rechnen. Dunkles Design, runde Tasten."),
    (6, "uitest_dashboard", "web", None,
     "Smart-Home-Dashboard mit 4 Kacheln: Stromverbrauch jetzt (W), Solarertrag heute (kWh), Klima (Raumtemperatur mit "
     "+/- Knöpfen), Lichter (3 Schalter Wohnzimmer, Küche, Flur)."),
    (7, "uitest_pomodoro", "web", None,
     "Pomodoro-Timer: 25:00 groß in der Mitte mit kreisförmigem Fortschrittsring, Start/Pause und Zurücksetzen, "
     "Umschalter Fokus/Pause (5 min)."),
    (8, "uitest_autohaus", "fivem", None,
     "Autohaus-Menü: links Kategorien (Sportwagen, SUV, Motorräder), Mitte Fahrzeugliste mit Name und Preis, rechts "
     "Werte des gewählten Fahrzeugs (Tempo, Beschleunigung, Bremsen als Balken) und ein Kaufen-Button."),
    (9, "uitest_bank", "fivem", None,
     "Bankautomat: Kontostand oben, Buttons Einzahlen und Abheben mit Betragseingabe, Schnellbeträge 100/500/1000, "
     "Liste der letzten 5 Transaktionen."),
    (10, "uitest_tanke", "fivem", None,
     "Tankstellen-Menü: Kraftstoff wählen (Benzin, Diesel, Elektro), Liter per Schieberegler, Preis wird live "
     "berechnet, Bezahlen bar oder Karte."),
]


def lade_cfg():
    return json.loads((BASE / "config.json").read_text(encoding="utf-8"))


async def main():
    lauf = sys.argv[1] if len(sys.argv) > 1 else datetime.datetime.now().strftime("lauf-%H%M")
    nur = {int(a) for a in sys.argv[2:] if a.isdigit()}
    aus = BASE / "tests" / "ergebnisse" / lauf
    aus.mkdir(parents=True, exist_ok=True)
    cfg = lade_cfg()
    log = lambda t: print(time.strftime("%H:%M:%S"), t, flush=True)  # noqa: E731
    coder = Coder(cfg, BASE, log)
    port = int(cfg.get("port", 8765))
    d = Designer(cfg, BASE, coder, log, f"http://127.0.0.1:{port}")
    if "--lokal" not in sys.argv:          # Claude schreibt, wenn in Nova eingeschaltet (design.claude)
        from claude_hilfe import ClaudeHilfe
        d.claude = ClaudeHilfe(cfg, BASE, log)
    log(f"Code schreibt: {d.wer}")

    # alles mitschreiben, was das Bildmodell sagt
    roh = []
    orig_vision = d._vision

    async def vision(prompt, bilder, json_format=False, timeout=300, **kw):
        t0 = time.time()
        try:
            out = await orig_vision(prompt, bilder, json_format, timeout, **kw)
        except Exception as e:  # noqa: BLE001
            roh.append({"prompt": prompt[:120], "fehler": repr(e), "s": round(time.time() - t0)})
            raise
        roh.append({"prompt": prompt[:120], "antwort": out, "s": round(time.time() - t0)})
        return out
    d._vision = vision

    schritte = []
    coder._melde = lambda t: (schritte.append((round(time.time() - start), t)), log("  · " + t))

    ergebnisse = []
    datei = aus / "ergebnisse.json"
    for nr, name, art, vorlage, text in FAELLE:
        if nur and nr not in nur:
            continue
        roh.clear(); schritte.clear()
        log(f"=== Fall {nr}: {name} ({art}{', Vorlage ' + vorlage.name if vorlage else ''})")
        start = time.time()
        e = {"nr": nr, "name": name, "art": art, "vorlage": vorlage.name if vorlage else None, "auftrag": text}
        try:
            res = await d.entwerfen(name, text, [text], art=art, vorlage=vorlage)
            e.update(ok=True, ordner=res["folder"], summary=res.get("summary"), warnings=res.get("warnings"),
                     abgleich=res.get("abgleich"))
            ordner = Path(res["folder"])
            ziel = aus / f"{nr:02d}_{name}"
            ziel.mkdir(exist_ok=True)
            for f in ("html/index.html", "html/style.css", "html/script.js"):
                if (ordner / f).exists():
                    shutil.copy2(ordner / f, ziel / Path(f).name)
            if (ordner / ".ui_versionen" / "check.png").exists():
                shutil.copy2(ordner / ".ui_versionen" / "check.png", ziel / "screenshot.png")
        except Exception as ex:  # noqa: BLE001
            e.update(ok=False, fehler=repr(ex))
        e["sekunden"] = round(time.time() - start)
        e["schritte"] = list(schritte)
        e["bildmodell"] = list(roh)
        e["runden"] = sum(1 for _, t in schritte if t.startswith("Bessert"))
        if d.claude:
            e["claude_verbrauch"] = dict(d.claude.verbrauch)   # aufsummiert seit Laufbeginn
        ergebnisse.append(e)
        datei.write_text(json.dumps(ergebnisse, ensure_ascii=False, indent=1), encoding="utf-8")
        log(f"=== Fall {nr} fertig in {e['sekunden']} s, ok={e['ok']}, abgleich={e.get('abgleich')}, runden={e['runden']}")
    log("ALLE FERTIG")


if __name__ == "__main__":
    asyncio.run(main())
