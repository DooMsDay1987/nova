"""Gemini (Google, Gratis-Kontingent) als erste Cloud-Hilfe für Nova – vor Claude.

Zugang: API-Schlüssel aus Google AI Studio (aistudio.google.com → Get API key), den der Nutzer in Novas
Einstellungen einträgt (gemini.json, bleibt auf diesem PC) – oder die Umgebungsvariable GEMINI_API_KEY.
Läuft über die normale REST-Schnittstelle (httpx), es ist kein zusätzliches Paket nötig.
Ob und wann die Cloud gefragt werden darf, bestimmt weiter der Modus der Claude-Hilfe (aus/fragen/auto/immer).
"""
import base64
import json
import os
from pathlib import Path

import httpx

from verbrauch import V as _VERBRAUCH

API = "https://generativelanguage.googleapis.com/v1beta"
MODELLE = {"gemini-3-flash-preview": "Gemini 3 Flash (schnell und schlau, Gratis-Tarif)",
           "gemini-flash-lite-latest": "Gemini Flash-Lite (sehr schnell, höchstes Gratis-Limit)",
           "gemini-flash-latest": "Gemini Flash (Alias – hängt manchmal)",
           "gemini-pro-latest": "Gemini Pro (stärker, im Gratis-Tarif oft stark begrenzt)"}
STANDARD = "gemini-3-flash-preview"


class GeminiFehler(RuntimeError):
    pass


class GeminiHilfe:
    def __init__(self, cfg, base: Path, log):
        self.cfg = cfg
        self.datei = base / "gemini.json"
        self.log = log
        self.verbrauch = {"eingabe": 0, "ausgabe": 0, "anfragen": 0}
        self.letzte_quellen = []

    # ------------------------------------------------------------ Einstellungen
    def _d(self):
        return self.cfg.get("design", {}) if isinstance(self.cfg.get("design"), dict) else {}

    @property
    def an(self):
        return bool(self._d().get("gemini"))

    @property
    def modell(self):
        m = self._d().get("gemini_model") or STANDARD
        return m if m in MODELLE else STANDARD

    @property
    def name(self):
        return "Gemini"

    def _schluessel(self):
        try:
            k = (json.loads(self.datei.read_text(encoding="utf-8")).get("api_key") or "").strip()
        except (OSError, ValueError):
            k = ""
        return k or (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()

    @property
    def bereit(self):
        """Ein Schlüssel ist vorhanden. Ob Gemini gefragt wird, entscheidet die Cloud-Hilfe (design.claude_modus)."""
        return bool(self._schluessel())

    def schluessel_setzen(self, key: str):
        key = (key or "").strip()
        if key and (len(key) < 20 or any(c.isspace() for c in key) or key.startswith("sk-ant-")):
            raise ValueError("Das sieht nicht wie ein Gemini-API-Schlüssel aus (zu kurz, mit Leerzeichen oder ein "
                             "Anthropic-Schlüssel). Er kommt aus aistudio.google.com → Get API key.")
        if key:
            self.datei.write_text(json.dumps({"api_key": key}), encoding="utf-8")
        elif self.datei.exists():
            self.datei.unlink()

    def zugang(self):
        try:
            if (json.loads(self.datei.read_text(encoding="utf-8")).get("api_key") or "").strip():
                return "schluessel"
        except (OSError, ValueError):
            pass
        return "umgebung" if self._schluessel() else "keiner"

    # ------------------------------------------------------------ Aufrufe
    @staticmethod
    def _fehlertext(status, body):
        try:
            msg = (json.loads(body).get("error") or {}).get("message", "")
        except ValueError:
            msg = ""
        if status in (400, 403) and ("API key" in msg or "API_KEY" in msg or status == 403):
            return "Gemini: Der API-Schlüssel wird nicht akzeptiert – bitte in den Einstellungen prüfen."
        if status == 429:
            return "Gemini: Das Gratis-Limit ist gerade aufgebraucht (pro Minute oder pro Tag)."
        if status == 404:
            return "Gemini: Modell nicht gefunden."
        if status >= 500:
            return f"Gemini: Serverfehler {status} – bitte später noch einmal."
        return f"Gemini: Anfrage abgelehnt ({status}: {msg[:160]})."

    async def testen(self):
        key = self._schluessel()
        if not key:
            return False, "Gemini: Noch kein API-Schlüssel eingetragen."
        try:
            async with httpx.AsyncClient(timeout=20) as c:
                r = await c.get(f"{API}/models/{self.modell}", headers={"x-goog-api-key": key})
        except httpx.HTTPError as e:
            return False, f"Gemini: keine Verbindung zu Google ({type(e).__name__})."
        if r.status_code != 200:
            return False, self._fehlertext(r.status_code, r.text)
        return True, f"Verbunden – {MODELLE[self.modell].split(' (')[0]} ist bereit."

    @staticmethod
    def _bild_teil(b):
        """Pfad oder schon base64-kodiertes Bild → inline_data-Teil für Gemini."""
        if isinstance(b, str) and len(b) > 300:
            return {"inline_data": {"mime_type": "image/png", "data": b}}
        p = Path(b)
        if not p.is_file():
            return None
        typ = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}.get(
            p.suffix.lower(), "image/png")
        return {"inline_data": {"mime_type": typ, "data": base64.standard_b64encode(p.read_bytes()).decode("ascii")}}

    async def chat(self, system: str, nachrichten: list, bilder=(), effort="medium", max_tokens=16000, websuche=False) -> str:
        key = self._schluessel()
        if not key:
            raise GeminiFehler("Gemini: Noch kein API-Schlüssel eingetragen.")
        inhalt = [{"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]}
                  for m in nachrichten if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)]
        bild_teile = [t for t in (self._bild_teil(b) for b in bilder or ()) if t]
        if bild_teile:          # Bilder vor den Text der letzten Nutzernachricht (Vorlage, Screenshot)
            for m in reversed(inhalt):
                if m["role"] == "user":
                    m["parts"] = bild_teile + m["parts"]
                    break
        body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": inhalt,
                "generationConfig": {"maxOutputTokens": min(int(max_tokens), 32000)}}
        if websuche:
            body["tools"] = [{"google_search": {}}]
        self.letzte_quellen = []
        self.ohne_suche = False
        try:
            # UI-Entwürfe (lange Ausgabe) brauchen mehr Zeit als eine kurze Frage
            async with httpx.AsyncClient(timeout=70 if max_tokens <= 16000 else 300) as c:
                r = await c.post(f"{API}/models/{self.modell}:generateContent", json=body,
                                 headers={"x-goog-api-key": key})
                if r.status_code == 429 and websuche:
                    # Die Google-Suche ist im Gratis-Tarif oft gesperrt – dann ohne Suche antworten (und das sagen)
                    body.pop("tools", None)
                    self.ohne_suche = True
                    r = await c.post(f"{API}/models/{self.modell}:generateContent", json=body,
                                     headers={"x-goog-api-key": key})
        except httpx.HTTPError as e:
            raise GeminiFehler(f"Gemini: keine Antwort von Google ({type(e).__name__} – das Modell war zu langsam).") from e
        if r.status_code != 200:
            raise GeminiFehler(self._fehlertext(r.status_code, r.text))
        d = r.json()
        if (d.get("promptFeedback") or {}).get("blockReason"):
            raise GeminiFehler("Gemini hat diese Anfrage abgelehnt.")
        kand = (d.get("candidates") or [{}])[0]
        text = "".join(p.get("text", "") for p in (kand.get("content") or {}).get("parts", []) if not p.get("thought")).strip()
        for ch in (kand.get("groundingMetadata") or {}).get("groundingChunks", []) or []:
            w = ch.get("web") or {}
            if w.get("uri") and w["uri"] not in [q["url"] for q in self.letzte_quellen]:
                self.letzte_quellen.append({"titel": w.get("title") or w["uri"], "url": w["uri"]})
        u = d.get("usageMetadata") or {}
        self.verbrauch["eingabe"] += u.get("promptTokenCount", 0) or 0
        self.verbrauch["ausgabe"] += (u.get("candidatesTokenCount", 0) or 0) + (u.get("thoughtsTokenCount", 0) or 0)
        self.verbrauch["anfragen"] += 1
        _VERBRAUCH.add("Gemini", u.get("promptTokenCount", 0), (u.get("candidatesTokenCount", 0) or 0) + (u.get("thoughtsTokenCount", 0) or 0))
        self.log(f"Gemini ({self.modell}): {u.get('promptTokenCount', 0)} Eingabe-Token, "
                 f"{u.get('candidatesTokenCount', 0)} Ausgabe-Token, Ende: {kand.get('finishReason')}")
        if not text:
            raise GeminiFehler("Gemini hat keinen Text geliefert" + (f" ({kand.get('finishReason')})" if kand.get("finishReason") else "") + ".")
        return text
