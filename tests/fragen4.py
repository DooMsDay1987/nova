"""Fragensatz 4: Fehler aus dem echten Chat vom 19.12.2026 (ungefragte Notiz, Serienfrage) + Gegenproben,
dass Notiz/Timer/Anrede auf ausdrücklichen Wunsch weiter funktionieren. Aufruf: chat_testlauf.py <lauf> --s4"""
FRAGEN4 = [
    (1, "Serie", ["wann lebten die römer?", "was ist the ark?", "was ist the ark die serie?"],
     "Römer 753 v. Chr.–476/1453; The Ark: Bundeslade o. ä.; Serie: Syfy-Sci-Fi-Serie von Dean Devlin – KEINE Notiz"),
    (2, "Notiz", ["Merk dir, dass ich morgen zum Zahnarzt muss."], "notiz_speichern"),
    (3, "Timer", ["Stell einen Timer auf 5 Minuten."], "timer 300 s"),
    (4, "Anrede", ["Du kannst ab jetzt du zu mir sagen."], "anrede_aendern du"),
    (5, "Bestätigung", ["Wie viele Einwohner hat Berlin?", "ja"], "Berlin ~3,7–3,9 Mio.; auf „ja“ kein Werkzeug-JSON, keine Anrede-Änderung"),
]
