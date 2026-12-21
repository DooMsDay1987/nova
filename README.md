# Nova – lokaler KI-Assistent

Läuft auf deinem PC: Sprachmodell (Ollama), Spracherkennung (Whisper), Stimme (Piper),
Wake Word („Hey Jarvis“), Smart Home, PC-Steuerung, UI- und FiveM-Entwürfe. Die Oberfläche läuft in einem eigenen Fenster.
Auf Wunsch helfen Cloud-KIs (Claude, Gemini, Groq) – nur mit eigenem Schlüssel und nur, wenn du es erlaubst.

## Installation – ohne Befehle

1. **`install.exe`** doppelklicken. Es öffnet sich ein Fenster:
   Ordner wählen (Vorschlag passt fast immer) → **Installieren**.
   Zeigt Windows „Der Computer wurde durch Windows geschützt“, weil die Datei nicht signiert ist:
   **Weitere Informationen → Trotzdem ausführen**.
2. Das Setup erledigt alles selbst, ohne Admin-Rechte, in etwa 10–20 Minuten:
   * Python 3.12 (nur falls keins da ist, landet dann im Nova-Ordner)
   * eigene Python-Umgebung und alle Programmpakete (CUDA nur, wenn eine NVIDIA-Karte steckt)
   * **Ollama** (das KI-Gehirn), unsichtbar installiert und gestartet
   * Stimme, Wake Word „Hey Jarvis“ und Spracherkennung
   * Verknüpfungen auf dem Desktop und im Startmenü (auf Wunsch auch Autostart)
   * Eintrag unter *Einstellungen → Apps*, darüber lässt sich Nova sauber deinstallieren
3. Beim **ersten Start** führt dich ein Einrichtungsassistent durch Name, KI-Modell (wird passend
   zur Grafikkarte vorgeschlagen und geladen), Mikrofon-Test, Stimme, Wohnort, Smart-Home-Suche und FiveM-Ordner.
   Jeden Schritt kann man überspringen. Später: Zahnrad → System → **Einrichtungsassistent**.

## Updates – automatisch

Nova holt sich neue Versionen selbst von GitHub (`DooMsDay1987/nova`, Zweig `main`):
kurz nach jedem Start und danach alle 12 Stunden, ohne Nachfrage – sobald sie gerade nichts zu tun hat.
Danach startet sie kurz neu. Ersetzt werden nur Programmdateien; Einstellungen, Schlüssel, Chats, Entwürfe,
Bilder und Gelerntes bleiben. Vor jedem Update wird gesichert (`.update\sicherung`).
Unter Zahnrad → System → **Updates über GitHub** siehst du den Stand, kannst von Hand prüfen,
das letzte Update zurücknehmen oder die automatischen Updates ausschalten.

### Neue Version veröffentlichen

`powershell -ExecutionPolicy Bypass -File setup\veroeffentlichen.ps1 -Text "Was sich geändert hat"` – zählt die
Versionsnummer hoch (1.0.5 → 1.0.6), baut mit dem in Windows eingebauten C#-Compiler die Datei **`install.exe`**
und lädt alles auf GitHub hoch. Nur die EXE bauen: `setup\baue_exe.ps1`. Persönliche Daten kommen **nicht** mit hinein (keine Einstellungen, Zugangsdaten, Geräte,
Notizen, Verlauf, Entwürfe oder Bilder).

### Für Bastler: der alte Weg

Python 3.12 und Ollama selbst installieren, dann `install.bat` und `start.bat`.

## Starten

Über die **Nova-Verknüpfung** auf dem Desktop oder im Startmenü (ohne schwarzes Konsolenfenster;
Meldungen landen dann in `jarvis.log`). Alternativ `start.bat`, dann mit Konsole. Wenn er hochgefahren ist, begrüßt er dich.

* **„Hey Jarvis“** sagen, nach dem Piepton deinen Befehl sprechen
* oder auf das **Mikrofon** klicken
* oder unten **tippen**
* Mit dem **Stopp-Knopf** unterbrichst du seine Antwort.

`start.bat --browser` öffnet die Oberfläche im Browser statt in einem eigenen Fenster.

## Was er kann

| Beispiel | Funktion |
|---|---|
| „Öffne Discord“ / „Starte Steam“ | Programme starten, findet alles aus dem Startmenü |
| „Schließ Spotify“ | Programme beenden |
| „Mach lauter“ / „Lautstärke auf 30“ / „Stumm“ | Lautstärke |
| „Nächstes Lied“ / „Pause“ | Mediensteuerung |
| „Wie wird das Wetter morgen in Hamburg?“ | Wetter (Open-Meteo, kein API-Key) |
| „Such auf YouTube nach …“ / „Google mal …“ | Browser-Suche |
| „Öffne meine Downloads“ | Ordner öffnen |
| „Timer 10 Minuten für die Pizza“ | Timer und Erinnerungen |
| „Notiere: …“ / „Lies meine Notizen“ | Notizen (`notizen.txt`) |
| „Wie ausgelastet ist mein PC?“ | Systeminfo |
| „Sperr den PC“ / „Fahr den PC in 5 Minuten runter“ / „Abbrechen“ | System |

Aus Sicherheitsgründen darf er **keine beliebigen Befehle oder Skripte** ausführen, nur die Funktionen oben.

## FiveM-Coding

Nova schreibt FiveM-Resources (Lua, ESX Legacy, oxmysql) mit einem eigenen Coding-Modell:

```
ollama pull qwen2.5-coder:7b
```

In `config.json` unter `coding` → `resources_dir` deinen Resources-Ordner eintragen, z. B.
`"C:\\FXServer\\server-data\\resources"` (doppelte Backslashes!). Nova liest ihn nur (er ändert dort nie etwas)
und übernimmt Stil und Aufbau deiner eigenen Scripts.

* „Schreib mir ein Script für eine Waschanlage, wo man Schwarzgeld mit 20 Prozent Gebühr waschen kann“
* „Prüf mal narco_weste/server.lua auf Fehler“
* „Wo benutze ich das Event narco_weste:server:anziehen?“

Entwürfe landen im Ordner `entwuerfe` – nie direkt auf dem Server. Der Code erscheint im Code-Fenster
(Kopieren, Ordner öffnen); eine automatische Prüfung warnt vor typischen Fehlern. Immer erst auf einem
Testserver ausprobieren.

**Musterbibliothek** (`wissen/muster`): Nova sucht sich pro Auftrag das passende Muster aus und passt es an –
Sammelpunkt, Verarbeitung, Geldwäsche, Shop mit NPC, benutzbares Item, Job-Fahrzeuge, NUI-Menü, Admin-Befehl mit Log.
Eigene Muster: neue `.md`-Datei dort anlegen, erste Zeile `STICHWORTE: wort1, wort2, …`, dann die Dateien im
Format `DATEI: name` + Codeblock. `wissen/_narco_server.md` enthält Regeln, die für jede Resource gelten.

Beim Wechsel zwischen Sprach- und Coding-Modell lädt Ollama kurz um (ein paar Sekunden), weil nicht beide
gleichzeitig in 8 GB passen.

## Smart Home (Licht, Steckdosen)

Nova steuert Geräte direkt im Heimnetz – ohne Cloud: **Shelly** (Gen1 und Plus/Pro), **Tasmota**, **Tapo**
und **Tuya / Smart Life**.

1. **`geraete_einrichten.bat`** starten – sucht die Geräte im Netz und legt `geraete.json` an.
   Bei Tapo fragt es nach den Zugangsdaten deiner Tapo-App (bleiben nur auf deinem PC in `geraete.json`).
2. `geraete.json` öffnen und jedem Gerät einen **Namen**, **Raum** und die **Art** geben
   (`licht`, `steckdose`, `schalter`), z. B. `"name": "Stehlampe", "raum": "Wohnzimmer", "art": "licht"`.
   Mit `"aliases": ["Leselampe"]` gehen weitere Namen. Dimmbare Lampen: `"dimmbar": true`.
3. Nova neu starten – unter MODULE leuchtet **SMART HOME** grün.

Beispiele: „Mach die Stehlampe an“, „Wohnzimmer aus“, „Alle Lichter aus“, „Stehlampe auf 30 Prozent“,
„Ist die Kaffeemaschine an?“

**Tuya / Smart Life** braucht einmalig die lokalen Schlüssel der Geräte:
1. Auf https://iot.tuya.com ein kostenloses Konto anlegen → *Cloud* → *Create Cloud Project*
   (Rechenzentrum *Central Europe*).
2. Im Projekt unter *Devices* → *Link App Account* den QR-Code mit der Smart-Life-App scannen.
3. Im Nova-Ordner in der Eingabeaufforderung:
   ```
   .venv\Scripts\activate
   python -m tinytuya wizard
   ```
   Access ID und Secret aus dem Projekt eingeben → es entsteht `devices.json`.
4. `geraete_einrichten.bat` erneut starten – die Tuya-Geräte werden übernommen.
Die Schlüssel bleiben gültig, solange du ein Gerät nicht neu in der App einrichtest.

**Leistungsfluss & Solar:** Die Smart-Home-Ansicht zeigt oben, wohin der Strom fließt – nach Räumen oder Geräten,
als Fluss oder Balken. Solar-Messgeräte erkennt Nova automatisch, wenn sie negative Werte melden oder ihr Name mit
„PV“, „Solar“ oder „BKW“ beginnt. Sicher geht es mit `"art": "pv"` in `geraete.json`. Dann zeigt der Fluss links
**Solar** und **Netz**, in der Mitte, wie viel Prozent deines Verbrauchs die Solaranlage gerade deckt, und rechts
die **Einspeisung**, wenn mehr erzeugt als verbraucht wird.

**Historie:** Unter Smart Home → Historie siehst du Verbrauch und Erzeugung pro Tag, Woche, Monat und Jahr –
mit Summen, Solar-Anteil und Aufteilung nach Geräten. Nova schreibt dafür jede Minute in `energie.db` mit.
Shellys der neueren Generationen haben einen eingebauten Zähler: War der PC aus, wird die Lücke beim nächsten Start
nachgetragen. Für Kosten in `config.json` ergänzen:
```json
  "energie": { "preis_kwh": 0.35, "einspeiseverguetung_kwh": 0.08 },
```

**Shelly/Tasmota mit Passwort:** im Gerät in `geraete.json` `"user"` und `"passwort"` ergänzen.

**Alexa:** Alexa hat keine lokale Schnittstelle, die Nova nutzen könnte. Viele „Alexa-Geräte“ sind
aber Tuya/Smart-Life-Geräte – die gehen über den Tuya-Weg oben.

## UI-Design (NUI-Menüs)

Nova entwirft Menüs im einheitlichen **Narco-Nation-Look** (dunkel, Gold-Akzent, Geld in Grün).
Er baut nur aus den Bausteinen des UI-Kits in `wissen/ui/` – dadurch sehen alle Menüs gleich hochwertig aus.
Alle Bausteine ansehen: Vorschau → **+** → „Narco UI-Kit ansehen“.

Beispiele:
- „Entwirf mir ein Menü für die Waschanlage mit drei Paketen und Gebühr-Anzeige“
- „Mach die Buttons grüner“ / „Liste zweispaltig“ / „Titel: Geldwäsche“
- „Mach das rückgängig“

Ablauf: Coding-Modell entwirft → Edge macht im Hintergrund einen Screenshot → Bildmodell sucht sichtbare
Fehler (und JavaScript-Fehler) → einmal nachbessern. Das Ergebnis öffnet sich rechts in der Vorschau.
Gehört das Menü zu einem vorhandenen Entwurf, landet es dort in `html/` und `fxmanifest.lua` wird ergänzt.
Bei einem neuen Menü legt Nova `fxmanifest.lua` und eine `client.lua` mit Testbefehl `/<name>` an.
Vor jeder Änderung wird gesichert (`<entwurf>/.ui_versionen/`, die letzten 15 Versionen).

Modelle (16 GB VRAM empfohlen):
```
ollama pull qwen2.5-coder:14b
ollama pull qwen3-vl:8b
```
Nova nimmt `qwen2.5-coder:14b` automatisch, sobald es installiert ist. Gibt es `qwen3-vl:8b` nicht,
`qwen2.5vl:7b` laden und in `config.json` unter `"design": {"vision_model": "qwen2.5vl:7b"}` eintragen.
Bild-Check ausschalten: `"design": {"pruefen": false}`.

## Klima (Daikin über Onecta)

Die Daikin-Split-Geräte mit WLAN-Adapter BRP069C4x (neuere Firmware ohne lokale Schnittstelle) steuert Nova
über die offizielle Onecta-Cloud. Einrichtung einmalig unter **Smart Home › Geräte › Klima** (Assistent):
1. developer.cloud.daikineurope.com – mit derselben E-Mail wie in der Onecta-App anmelden
2. „My Apps“ → neue App: Name nur Kleinbuchstaben (z. B. `jarvis`), Beschreibung ausfüllen,
   Redirect URI `https://my.home-assistant.io/redirect/oauth` (lokale Adressen lehnt das Portal oft mit 403 ab)
3. Client ID + Client Secret in Nova eintragen → „Bei Daikin anmelden“
4. Nach der Anmeldung die komplette Adresse aus der Adresszeile (`…/redirect/oauth?code=…`) einfügen → „Verbinden“

Räume werden über die IP zugeordnet (.101 Wohnzimmer, .38 Badezimmer, .222 Schlafzimmer) – Namen per Klick
änderbar. Sprache: „Stell das Wohnzimmer auf 22 Grad“, „Schlafzimmer kühlen“, „Mach alle Klimas aus“,
„Wie warm ist es im Bad?“.

Daikin erlaubt nur **200 Anfragen pro Tag**: Nova fragt alle 15 Minuten ab (alle Geräte in einer Anfrage),
wird bei knappem Budget seltener und hält immer Reserve für Befehle. Temperatur-Klicks (+/−) werden
gesammelt und erst nach 1,5 s Ruhe als ein Befehl gesendet. Zugangsdaten liegen nur lokal in `daikin.json`.

## Internet-Recherche & Gelerntes

Weiß Nova etwas nicht oder muss es aktuell sein, sucht er selbst im Netz (DuckDuckGo, ohne Konto),
liest die besten 4 Seiten, antwortet mit Quellen (Chips unter der Antwort) und merkt sich das Wichtigste.
- „Schau mal nach, wie …“, „Was ist die aktuelle Version von …“, „Wie heißt die Native für …“
- Gelerntes liegt in `wissen/gelernt/` und in der Bibliothek unter **Gelernt** (ansehen, Quellen öffnen,
  „Vergessen“). Bei der nächsten ähnlichen Frage antwortet er aus seinen Notizen; „schau neu nach“ erzwingt
  eine frische Suche. Das Coding-Modell nutzt Gelerntes ebenfalls.
- Ein-/Ausschalten: Plugins → **Internet-Recherche**.

Sicherheit:
- Nova ruft nur öffentliche Adressen ab – nie Geräte in deinem Heimnetz, auch nicht über Weiterleitungen.
- Unsichtbarer Text auf Webseiten wird verworfen; Seiteninhalt geht nur als markierte *Daten* ans Modell.
- Nach einer Recherche führt er in derselben Anfrage **keine PC- oder Smart-Home-Befehle** aus. Einfach
  den Befehl danach einzeln geben.

FiveM-Natives: Beim ersten Start lädt Nova die offizielle Natives-Liste (runtime.fivem.net) und
aktualisiert sie alle 14 Tage (`wissen/cache/natives.json`). Jeder Entwurf wird dagegen geprüft:
erfundene Natives und Natives auf der falschen Seite (Client/Server) gehen mit Vorschlag und Signatur in
die Korrekturrunde. Frag auch direkt: „Welche Native setzt die Fahrzeugfarbe?“

Optional in `config.json`:
```
"recherche": { "seiten": 4, "merken": true, "brave_api_key": "", "searxng_url": "" }
```
Für sauberere Texte von Webseiten: `pip install trafilatura` (sonst eingebauter Leser).
Empfohlenes Chat-Modell bei 16 GB VRAM: `ollama pull qwen3:14b` – Nova nimmt es automatisch.

## Bibliothek & Plugins

**Bibliothek** (Seitenleiste): Jeder Chat wird automatisch im Ordner `verlauf` gespeichert. Die Bibliothek zeigt
Chats, FiveM-Entwürfe (Ordner `entwuerfe`) und Notizen als Karten – mit Suche und Filtern. Einen alten Chat öffnest
du per Klick und kannst ihn direkt weiterführen; Nova erinnert sich an den Verlauf. Chats lassen sich löschen
(zweimal auf „Löschen“ klicken).

**Plugins**: Jede Fähigkeit lässt sich ein- und ausschalten – PC-Steuerung, Smart Home, FiveM-Coding, Wetter,
Timer & Notizen, Wake Word. Unter **Skills** stehen deine FiveM-Muster; ausgeschaltete Muster nutzt Nova beim
Coden nicht. „Eigenes Muster hinzufügen“ öffnet den Ordner `wissen/muster`. Die Auswahl wird in `plugins.json`
gespeichert.

## Einstellungen (`config.json`)

* `location`: deine Stadt mit Koordinaten, für das Wetter
* `anrede`: wie er dich nennt („Sir“, dein Name …)
* `programs`: eigene Kurznamen, z. B. `"server": "C:\\FXServer\\start.bat"`
* `stt.model`: `base` ist schneller, `small` ist der Standard, `medium` ist genauer, aber langsam auf der CPU
* `wakeword.threshold`: höher bedeutet weniger Fehlauslöser, niedriger reagiert empfindlicher
* `audio.input_device`: falls das falsche Mikrofon genommen wird. Liste der Geräte anzeigen mit
  `.venv\Scripts\python -m sounddevice`, dann die Nummer eintragen.
* `window.fullscreen`: `true` für Vollbild
* `ui.akzent`: Akzentfarbe der Oberfläche, z. B. `"ui": {"akzent": "#8b5cf6"}` für Narco-Lila (Standard: Terrakotta `#C2613F`).
  Hell oder dunkel folgt automatisch deiner Windows-Einstellung.

## Probleme

* **Modul-Punkt rot bei SPRACHMODELL:** Ollama läuft nicht, oder das Modell fehlt (`ollama list`).
* **Er hört nichts:** Prüfe in den Windows-Einstellungen unter Datenschutz → Mikrofon, ob der Zugriff für Desktop-Apps erlaubt ist.
* **Er reagiert auf alles Mögliche:** Setz `wakeword.threshold` auf `0.7`.
* **Setup meldet „Programmpakete ließen sich nicht installieren“:** meist Internet/Firewall. *Erneut versuchen* klicken, Details unter „Details anzeigen“.
* **Nova startet nach dem Setup nicht (kein Fenster):** `jarvis.log` im Nova-Ordner ansehen. Fehlt die „Microsoft Visual C++ Runtime“ (Fehler mit *DLL*), hilft das Paket „Visual C++ Redistributable x64“ von Microsoft.
* **Fenster bleibt weiß:** Die „Microsoft Edge WebView2 Runtime“ fehlt (bei Windows 11 immer dabei, bei altem Windows 10 manchmal nicht).

## Stimme (weiblich oder männlich)

Unter **Plugins → Stimme** wählst du, wie Nova spricht:

- **Microsoft** (Katja, Amala, Seraphina, Ingrid, Leni, Conrad …): sehr natürlich, kostenlos, braucht aber Internet. Jeder gesprochene Satz geht dafür an Microsoft. Fehlt das Paket, gibt es dort einen Knopf „Jetzt installieren“.
- **Lokal** (Kerstin, Ramona, Eva, Thorsten …): läuft komplett offline auf deinem PC. Die Stimme lädt beim ersten Probehören oder Auswählen automatisch herunter (20–115 MB).
- Ist eine Microsoft-Stimme aktiv und das Internet weg, spricht Nova automatisch mit der **Ersatzstimme** weiter („Als Ersatz ohne Internet nutzen“).
- Mit **Tempo** stellst du ein, wie schnell Nova spricht (0,7× bis 1,5×).

Die Wahl wird in `stimme.json` gespeichert, die Stimmen liegen in `models/piper/`.

## Bilder malen

Nova malt Bilder lokal auf deiner Grafikkarte mit **Z-Image-Turbo** (Ollama kann unter Windows keine Bilder erzeugen).

1. **Plugins → Bilder → Einrichten** klicken. Einmalig werden PyTorch mit CUDA (ca. 3 GB) und das Bildmodell (ca. 21 GB) geladen, das Modell landet in `models/z-image-turbo/`. Ein abgebrochener Download macht beim nächsten Klick dort weiter.
2. Danach einfach sagen oder schreiben: „Mal mir ein Haus mit Sonne“, „Erstell ein Wallpaper von …“, „Mach ein Logo für Narco Nation“.
3. Änderungen: „Mach es nachts“, „die Sonne größer“ – Nova behält dabei den Bildaufbau bei.

- Das Bild erscheint im Chat; ein Klick öffnet es groß in der Vorschau, dort lässt es sich herunterladen.
- Alle Bilder liegen in `bilder/` (mit der Beschreibung daneben als .json), die Galerie unter Plugins › Bilder.
- Vor jedem Bild gibt Nova den Grafikspeicher des Sprachmodells frei. Die erste Antwort danach dauert deshalb ein paar Sekunden länger.
- Ein Bild dauert auf einer RTX 5060 Ti etwa 15–40 Sekunden, das erste nach dem Start länger (Modell laden). Nach 10 Minuten ohne Bild wird das Modell wieder aus dem Arbeitsspeicher entfernt.
- Während ein Spiel oder ein anderes KI-Programm viel Grafikspeicher belegt, kann ein Bild fehlschlagen – Nova sagt dann Bescheid.

## Anker Solarbank

Unter **Smart Home › Übersicht › Solarbank › Verbinden** mit dem Konto der Anker-App anmelden (E-Mail + Passwort, Land).

- Beim ersten Verbinden lädt Nova die inoffizielle Bibliothek „anker-solix-api“ (thomluther, GitHub) nach `vendor/` und installiert ihre Abhängigkeiten.
- Das Passwort bleibt nur lokal in `anker.json`. Die Anker-App kann parallel weiter benutzt werden (ab App-Version 3.10).
- Nova fragt die Anker-Cloud etwa jede Minute ab: Akkustand, Solarleistung, Laden/Entladen, Ausgang ins Haus.
- Leistungsfluss: Der Ausgang der Solarbank steckt schon in der Solarleistung deines Shelly-Messgeräts. Entlädt der Akku, zeigt Nova diesen Teil als „Akku“ statt „Solar“. Ohne PV-Messgerät nimmt Nova den Ausgang der Solarbank.
- Sprachbefehl: „Wie voll ist der Akku?“ / „Was macht die Solarbank?“
- Zur Fehlersuche speichert Nova die letzten Rohdaten in `wissen/cache/anker_roh.json` (bleibt lokal).

## Einstellungsfenster (Zahnrad unten links)

Die wichtigsten Werte aus `config.json` lassen sich bequem im Einstellungsfenster ändern – über das Zahnrad neben „Verbunden“ unten links.

- **Allgemein:** Name, Du/Sie, Wetter-Ort (Suche), Design System/Hell/Dunkel, Begrüßung beim Start.
- **KI-Modelle:** Modell für Gespräch, Code und Bildprüfung wählen; installierte Modelle mit Größe, Fähigkeiten (Werkzeuge, Bilder, Denkmodus) und GPU-Anteil; empfohlene Modelle mit einem Klick installieren (mit Fortschritt) oder löschen; Kreativität, Gesprächsgedächtnis, Code-Kontext.
- **Grafikkarte:** erkannte Karten mit Speicher und Treiber, Auslastung/Temperatur/Leistung, was gerade auf der GPU läuft (KI, Spracherkennung, Bilder), „Grafikspeicher freigeben“.
- **Sprache & Stimme:** Mikrofon (mit Pegeltest) und Lautsprecher (Testton), Wake Word (Wort, Empfindlichkeit), Aufnahme-Pausen, Spracherkennung auf Grafikkarte oder Prozessor, Vorlesen, Sprechtempo.
- **System:** mit Windows starten, Vollbild, Zustand aller Teile, Nova-Ordner öffnen.

Änderungen gelten sofort (Ausnahme: Vollbild – ab dem nächsten Start). Vor der ersten Änderung legt Nova eine Sicherung `config.json.bak` an.
