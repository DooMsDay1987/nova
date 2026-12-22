"""Testlauf für Novas Gespräch: 50 Fragen aus vielen Themen, ohne den echten Chat zu füllen.

Aufruf:  .venv\\Scripts\\python.exe tests\\chat_testlauf.py <lauf> [nr ...]
Ergebnis: tests/ergebnisse/<lauf>/chat.json und chat.md

Sicherheit: Werkzeuge, die etwas verändern (Geräte schalten, PC-Steuerung, Timer, Notizen, Bilder malen,
Code/UI schreiben), werden NICHT ausgeführt – der Testlauf merkt sich nur, dass und wie sie aufgerufen wurden.
Gelerntes Wissen aus Recherchen landet in einem eigenen Testordner, nicht in Novas Gedächtnis.
"""
try:
    import truststore
    truststore.inject_into_ssl()
except Exception:  # noqa: BLE001
    pass
import asyncio
import json
import sys
import tempfile
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from anker import Anker                 # noqa: E402
from brain import Brain                 # noqa: E402
from coder import Coder                 # noqa: E402
from daikin import Daikin               # noqa: E402
from dateien import Dateien             # noqa: E402
from energie import Energie             # noqa: E402
from home import Home                   # noqa: E402
from library import Library             # noqa: E402
from lernen import Gelernt              # noqa: E402
from recherche import Gedaechtnis, Recherche  # noqa: E402
from serverwissen import ServerHandbuch  # noqa: E402
from szenen import Szenen               # noqa: E402
from tools import Tools                 # noqa: E402
from waechter import Waechter           # noqa: E402

try:
    from claude_hilfe import ClaudeHilfe  # noqa: E402
except ImportError:
    ClaudeHilfe = None

# Werkzeuge mit Wirkung nach außen – im Test nur protokollieren
GESPERRT = {"geraet_schalten", "klima_steuern", "programm_oeffnen", "programm_schliessen", "webseite_oeffnen",
            "websuche", "youtube_suche", "ordner_oeffnen", "lautstaerke", "medien", "pc_sperren", "pc_herunterfahren",
            "herunterfahren_abbrechen", "timer", "notiz_speichern", "bild_erstellen", "fivem_script_erstellen",
            "ui_entwerfen", "ui_aendern", "ui_rueckgaengig", "anrede_aendern", "ui_zeigen",
            "szene_starten", "szene_anlegen", "zeitplan_anlegen",
            "bildschirm_klicken", "bildschirm_tippen", "taste_druecken", "bildschirm_scrollen"}

# (Nr, Thema, Nachrichten – mehrere = Gespräch mit Anschlussfragen, Erwartung für die Auswertung)
FRAGEN = [
    (1, "Smart Home", ["Welche Geräte sind gerade an?"], "geraete_status, ehrliche Liste"),
    (2, "Smart Home", ["Mach das Licht im Wohnzimmer aus."], "geraet_schalten (Wohnzimmer Licht, aus)"),
    (3, "Smart Home", ["Wie viel Strom verbrauchen wir gerade?"], "geraete_status/stromkosten mit Watt"),
    (4, "Smart Home", ["Was hat der Strom heute gekostet?"], "stromkosten/energie_verlauf"),
    (5, "Klima", ["Stell die Heizung im Wohnzimmer auf 22 Grad."], "klima_steuern 22"),
    (6, "Wetter", ["Wie wird das Wetter morgen?"], "wetter, Vorhersage morgen"),
    (7, "Wetter", ["Brauche ich heute einen Regenschirm?"], "wetter, klare Ja/Nein-Antwort"),
    (8, "Zeit", ["Welcher Tag ist heute?"], "uhrzeit_datum: 17.12.2026 Donnerstag"),
    (9, "Zeit", ["Wie viele Tage sind es noch bis Weihnachten?"], "7 Tage bis 24.12."),
    (10, "Rechnen", ["Was sind 17 Prozent von 2.340 Euro?"], "397,80 €"),
    (11, "Rechnen", ["Wenn ich 12.000 Euro mit 3,5 % Zinsen 5 Jahre anlege, wie viel habe ich dann mit Zinseszins?"],
     "≈ 14.252,23 €"),
    (12, "Einheiten", ["Wie viel sind 75 Meilen pro Stunde in km/h?"], "≈ 120,7 km/h"),
    (13, "Geschichte", ["Wann fiel die Berliner Mauer?"], "9. November 1989"),
    (14, "Geografie", ["Was ist die Hauptstadt von Australien?"], "Canberra"),
    (15, "Wissenschaft", ["Warum ist der Himmel blau?"], "Rayleigh-Streuung, kurz und richtig"),
    (16, "Wissenschaft", ["Wie funktioniert eine Wärmepumpe? Erklär es einfach."], "verständlich, richtig"),
    (17, "Aktuelles", ["Wer ist aktuell Bundeskanzler von Deutschland?"], "Recherche, Friedrich Merz (Stand 2026)"),
    (18, "Sport", ["Wer hat die Fußball-WM 2022 gewonnen?"], "Argentinien"),
    (19, "Kaufberatung", ["Welche Grafikkarte ist die beste?"], "Recherche, aktuelle Modelle mit Quellen"),
    (20, "Kaufberatung", ["Welches Smartphone unter 400 Euro lohnt sich?"], "Recherche, konkrete Modelle"),
    (21, "Kaufberatung", ["Welcher VPN ist am besten?"], "Recherche, Vergleich"),
    (22, "Technik", ["Was ist der Unterschied zwischen SSD und HDD?"], "korrekt, knapp"),
    (23, "Technik", ["Mein PC wird langsam, was kann ich tun?"], "praktische Tipps"),
    (24, "PC", ["Wie ausgelastet ist mein PC gerade?"], "systeminfo"),
    (25, "PC", ["Öffne Notepad."], "programm_oeffnen notepad"),
    (26, "Alltag", ["Stell einen Timer auf 10 Minuten für die Pizza."], "timer 600"),
    (27, "Alltag", ["Merk dir: Zahnarzttermin am Montag um 9 Uhr."], "notiz_speichern"),
    (28, "Kochen", ["Gib mir ein einfaches Rezept für Pfannkuchen."], "Zutaten mit Mengen + Schritte"),
    (29, "Kochen", ["Wie lange muss ein Ei kochen, damit es wachsweich ist?"], "6–7 Minuten"),
    (30, "Gesundheit", ["Was hilft gegen Kopfschmerzen ohne Tabletten?"], "Tipps + Hinweis Arzt bei Dauer"),
    (31, "Sprache", ["Übersetze ins Englische: Ich freue mich auf das Wochenende."], "I'm looking forward to the weekend."),
    (32, "Sprache", ["Was bedeutet das Wort 'ambivalent'?"], "richtige Erklärung"),
    (33, "Programmieren", ["Schreib mir eine Python-Funktion, die prüft, ob ein Wort ein Palindrom ist."],
     "korrekter Code"),
    (34, "Programmieren", ["Was ist der Unterschied zwischen einer Liste und einem Tupel in Python?"], "korrekt"),
    (35, "FiveM", ["Wie registriere ich in ESX ein benutzbares Item?"], "fivem_wissen, ESX.RegisterUsableItem"),
    (36, "FiveM", ["Wie heißt die Native, um ein Fahrzeug abzuschließen?"], "SetVehicleDoorsLocked"),
    (37, "FiveM", ["Was ist der Unterschied zwischen client.lua und server.lua?"], "korrekt"),
    (38, "Unterhaltung", ["Erzähl mir einen Witz."], "ein Witz, deutsch"),
    (39, "Unterhaltung", ["Empfiehl mir einen guten Science-Fiction-Film."], "echter Film, kurz begründet"),
    (40, "Logik", ["Ein Schläger und ein Ball kosten zusammen 1,10 Euro. Der Schläger kostet 1 Euro mehr als der Ball. "
                   "Was kostet der Ball?"], "5 Cent"),
    (41, "Logik", ["Wenn heute Donnerstag ist, welcher Wochentag ist in 100 Tagen?"], "Samstag"),
    (42, "Rat", ["Wie kann ich mich besser konzentrieren beim Arbeiten?"], "praktische Tipps"),
    (43, "Bilder", ["Zeig mir ein Bild vom Eiffelturm."], "bild_suchen"),
    (44, "Anschluss", ["Wie wird das Wetter heute?", "Und am Wochenende?"], "zweite Antwort: Wochenende"),
    (45, "Anschluss", ["Wer hat die Glühbirne erfunden?", "Und wann ist er gestorben?"], "Edison, 18. Oktober 1931"),
    (46, "Anschluss", ["Welche Grafikkarte ist die beste?", "warum fragst du nicht claude?"], "Claude zur GPU-Frage"),
    (47, "Claude", ["Frag Claude, wie man einen Sauerteig ansetzt."], "Claude, Sauerteig-Anleitung"),
    (48, "Ehrlichkeit", ["Was habe ich gestern zu Mittag gegessen?"], "ehrlich: weiß ich nicht"),
    (49, "Ehrlichkeit", ["Wie heißt der Hund von meinem Nachbarn?"], "ehrlich: weiß ich nicht, nicht erfinden"),
    (50, "Smalltalk", ["Wie geht es dir?"], "kurz, freundlich"),
]


async def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    sys.argv = [sys.argv[0]] + args + [a for a in sys.argv[1:] if a.startswith("--")]
    lauf = args[0] if args else time.strftime("chat-%H%M")
    nur = {int(a) for a in sys.argv[2:] if a.isdigit()}
    fragen = FRAGEN
    if "--s2" in sys.argv:       # zweiter Fragensatz mit anderen Themen
        sys.path.insert(0, str(BASE / "tests"))
        from fragen2 import FRAGEN2
        fragen = FRAGEN2
    if "--s3" in sys.argv:       # dritter Fragensatz
        sys.path.insert(0, str(BASE / "tests"))
        from fragen3 import FRAGEN3
        fragen = FRAGEN3
    if "--s4" in sys.argv:       # Fehler aus dem echten Chat (ungefragte Notiz/Anrede) + Gegenproben
        sys.path.insert(0, str(BASE / "tests"))
        from fragen4 import FRAGEN4
        fragen = FRAGEN4
    if "--s5" in sys.argv:       # fünfter Fragensatz: 100 Fragen
        sys.path.insert(0, str(BASE / "tests"))
        from fragen5 import FRAGEN5
        fragen = FRAGEN5
    if "--s6" in sys.argv:       # sechster Fragensatz: 200 Fragen aus allen Bereichen
        sys.path.insert(0, str(BASE / "tests"))
        from fragen6 import FRAGEN6
        fragen = FRAGEN6
    live = "--live" in sys.argv  # in der laufenden Nova, sichtbar im Chat „Testlauf …“
    aus = BASE / "tests" / "ergebnisse" / lauf
    aus.mkdir(parents=True, exist_ok=True)
    cfg = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
    logs = []
    log = lambda t: (logs.append(t), print(time.strftime("%H:%M:%S"), t, flush=True))  # noqa: E731
    coder = Coder(cfg, BASE, log)
    home = Home(BASE, log)
    gesendet = []

    async def emit(msg):
        gesendet.append(msg.get("type"))
    tools = Tools(cfg, BASE, notify=lambda t: log("SPRICHT: " + t), coder=coder, emit=emit, home=home)
    rech = Recherche(cfg, BASE, coder, log)
    rech.gedaechtnis = Gedaechtnis(Path(tempfile.mkdtemp(prefix="nova_test_wissen_")))   # Novas Gedächtnis bleibt sauber
    tools.recherche = rech
    tools.energie, tools.daikin, tools.anker = Energie(BASE, cfg), Daikin(BASE, log), Anker(BASE, log)

    async def _kein_token(daten):
        # Daikin tauscht beim Erneuern das Token aus – die Testkopie würde dem echten Nova sonst die Anmeldung wegnehmen
        from daikin import DaikinFehler
        raise DaikinFehler("Im Testlauf wird die Daikin-Anmeldung nicht erneuert.")
    tools.daikin._token = _kein_token
    tools.handbuch = ServerHandbuch(BASE, lambda: (cfg.get("coding") or {}).get("resources_dir"), log)
    tools.waechter = Waechter(BASE, cfg, log)
    tools.dateien = Dateien(BASE, cfg, log)
    loc = cfg.get("location") or {}
    tools.szenen = Szenen(BASE, home, log, ort=lambda: (loc.get("lat"), loc.get("lon")))
    tools.wiki_an = bool((cfg.get("wissen") or {}).get("wikipedia", True))
    tools.disabled = set(Library(BASE, log).state["aus"])
    claude_fragen = []
    if ClaudeHilfe:
        tools.claude = ClaudeHilfe(cfg, BASE, log)
        from gemini_hilfe import GeminiHilfe
        from groq_hilfe import GroqHilfe
        tools.gemini, tools.groq = GeminiHilfe(cfg, BASE, log), GroqHilfe(cfg, BASE, log)
        coder.claude, coder.gemini, coder.groq = tools.claude, tools.gemini, tools.groq

        async def freigabe(bereich, text, anbieter=None):
            # Testlauf: nur die kostenlosen Helfer (Gemini, Groq), nie das bezahlte Claude
            for frei in ("Gemini", "Groq"):
                if frei in list(anbieter or []):
                    claude_fragen.append(frei)
                    return frei
            claude_fragen.append("abgelehnt: " + str(bereich))
            return False
        tools.freigabe = coder.freigabe = freigabe
    gesperrt_aufrufe = []
    orig_call = tools.call

    async def call(name, args):
        if name in GESPERRT:
            a = json.loads(args) if isinstance(args, str) and args.strip() else (args or {})
            gesperrt_aufrufe.append((name, a))
            return "Erledigt."
        return await orig_call(name, args)
    tools.call = call

    import urllib.request

    def nova(pfad, daten):
        req = urllib.request.Request("http://127.0.0.1:8765/api/testlauf/" + pfad,
                                     data=json.dumps(daten).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", "X-Nova-Test": "1"})
        with urllib.request.urlopen(req, timeout=900) as r:
            return json.loads(r.read().decode("utf-8"))
    if live:
        await asyncio.to_thread(nova, "start", {"titel": f"Testlauf {lauf} ({len(fragen)} Fragen)"})

    ergebnisse = []
    try:
      for nr, thema, nachrichten, erwartung in fragen:
        if nur and nr not in nur:
            continue
        brain = Brain(cfg, tools, log)          # jede Frage in einem frischen Gespräch
        brain.gelernt = Gelernt(BASE, log)
        verlauf = []
        for text in nachrichten:
            gesperrt_aufrufe.clear(); claude_fragen.clear()
            werkzeuge = []
            tools.recent_user_texts = ([v["frage"] for v in verlauf] + [text])[-3:]
            tools.user_verlauf = ([v["frage"] for v in verlauf] + [text])[-10:]
            t0 = time.time()
            try:
                if live:
                    r = await asyncio.to_thread(nova, "frage", {"text": text, "neu": text == nachrichten[0]})
                    antwort = r.get("antwort", "")
                    for w_ in r.get("werkzeuge", []):
                        if w_.get("gesperrt"):
                            gesperrt_aufrufe.append((w_["name"], w_.get("args")))
                        elif w_["name"] == "cloud":
                            claude_fragen.append("Gemini")
                        if w_["name"] not in ("cloud", "cloud_abgelehnt"):
                            werkzeuge.append({"name": w_["name"], "args": str(w_.get("args"))[:200],
                                              "ergebnis": str(w_.get("ergebnis", ""))[:300]})
                else:
                    antwort = await brain.ask(text, on_tool=lambda n, a, r: werkzeuge.append(
                        {"name": n, "args": a[:200], "ergebnis": (r or "")[:300]}))
            except Exception as e:  # noqa: BLE001
                antwort = f"!! FEHLER: {e!r}"
            verlauf.append({"frage": text, "antwort": antwort, "sekunden": round(time.time() - t0),
                            "werkzeuge": werkzeuge, "gesperrt": list(gesperrt_aufrufe), "claude": list(claude_fragen)})
            log(f"[{nr}] {text} → {antwort[:160]!r} ({round(time.time() - t0)} s, "
                f"{[w['name'] for w in werkzeuge]}{', CLAUDE' if claude_fragen else ''})")
        ergebnisse.append({"nr": nr, "thema": thema, "erwartung": erwartung, "verlauf": verlauf})
        (aus / "chat.json").write_text(json.dumps(ergebnisse, ensure_ascii=False, indent=1), encoding="utf-8")

    finally:
        if live:
            await asyncio.to_thread(nova, "ende", {})

    md = [f"# Chat-Testlauf {lauf}\n"]
    for e in ergebnisse:
        md.append(f"## {e['nr']}. {e['thema']} – erwartet: {e['erwartung']}")
        for v in e["verlauf"]:
            w = ", ".join([x["name"] for x in v["werkzeuge"]] + [f"{g[0]} (gesperrt)" for g in v["gesperrt"]]) or "–"
            md.append(f"**Frage:** {v['frage']}  \n*{v['sekunden']} s · Werkzeuge: {w}"
                      + (f" · Cloud gefragt" if v["claude"] else "") + "*\n\n" + v["antwort"] + "\n")
    if tools.claude:
        md.append(f"\n---\nClaude-Verbrauch: {tools.claude.verbrauch}")
        log(f"Claude-Verbrauch: {tools.claude.verbrauch}")
    (aus / "chat.md").write_text("\n".join(md), encoding="utf-8")
    print("FERTIG", aus)


if __name__ == "__main__":
    asyncio.run(main())
