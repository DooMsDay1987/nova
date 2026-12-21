"""Groq (sehr schnelle Cloud-KI mit offenen Modellen, Gratis-Kontingent) als dritte Cloud-Hilfe für Nova.

Zugang: API-Schlüssel von console.groq.com → API Keys (beginnt mit gsk_), den der Nutzer in Novas Einstellungen
einträgt (groq.json, bleibt auf diesem PC) – oder die Umgebungsvariable GROQ_API_KEY.
Läuft über die OpenAI-kompatible REST-Schnittstelle von Groq (httpx), es ist kein zusätzliches Paket nötig.
Ob und wann die Cloud gefragt werden darf, bestimmt der Modus der Cloud-Hilfe (design.claude_modus).
"""
import asyncio
import base64
import json
import os
import re
from pathlib import Path

import httpx

from verbrauch import V as _VERBRAUCH

API = "https://api.groq.com/openai/v1"
MODELLE = {"openai/gpt-oss-120b": "GPT-OSS 120B (stark, kann im Web suchen – empfohlen)",
           "llama-3.3-70b-versatile": "Llama 3.3 70B (vielseitig, gut für Texte)",
           "openai/gpt-oss-20b": "GPT-OSS 20B (schneller, kann im Web suchen)",
           "llama-3.1-8b-instant": "Llama 3.1 8B (blitzschnell, nur einfache Fragen)"}
STANDARD = "openai/gpt-oss-120b"
# Bilder (Vorlage, Screenshot-Prüfung) kann nur dieses Modell ansehen (bei Groq noch „Preview“), höchstens 3 je Anfrage
BILD_MODELL = "qwen/qwen3.8-27b"
MAX_AUSGABE = {"openai/gpt-oss-120b": 65536, "openai/gpt-oss-20b": 65536, "llama-3.3-70b-versatile": 32768,
               "llama-3.1-8b-instant": 32768, BILD_MODELL: 16384}
_BILD_TYP = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}


class GroqFehler(RuntimeError):
    pass


class GroqHilfe:
    def __init__(self, cfg, base: Path, log):
        self.cfg = cfg
        self.datei = base / "groq.json"
        self.log = log
        self.verbrauch = {"eingabe": 0, "ausgabe": 0, "anfragen": 0}
        self.letzte_quellen = []
        self.ohne_suche = False

    # ------------------------------------------------------------ Einstellungen
    def _d(self):
        return self.cfg.get("design", {}) if isinstance(self.cfg.get("design"), dict) else {}

    @property
    def modell(self):
        m = self._d().get("groq_model") or STANDARD
        return m if m in MODELLE else STANDARD

    @property
    def name(self):
        return "Groq"

    def _schluessel(self):
        try:
            k = (json.loads(self.datei.read_text(encoding="utf-8")).get("api_key") or "").strip()
        except (OSError, ValueError):
            k = ""
        return k or (os.environ.get("GROQ_API_KEY") or "").strip()

    @property
    def bereit(self):
        """Ein Schlüssel ist vorhanden. Ob Groq gefragt wird, entscheidet die Cloud-Hilfe (design.claude_modus)."""
        return bool(self._schluessel())

    def schluessel_setzen(self, key: str):
        key = (key or "").strip()
        if key and (not key.startswith("gsk_") or len(key) < 20 or any(c.isspace() for c in key)):
            raise ValueError("Das sieht nicht wie ein Groq-API-Schlüssel aus (er beginnt mit gsk_). "
                             "Er kommt aus console.groq.com → API Keys.")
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
        if status == 401:
            return "Groq: Der API-Schlüssel wird nicht akzeptiert – bitte in den Einstellungen prüfen."
        if status == 403:
            return "Groq: Der Zugang darf dieses Modell nicht benutzen."
        if status == 404:
            return "Groq: Modell nicht gefunden."
        if status == 413:
            return "Groq: Die Anfrage ist für das Gratis-Limit zu groß (zu viele Token pro Minute)."
        if status == 429:
            return "Groq: Das Gratis-Limit ist gerade aufgebraucht (pro Minute oder pro Tag)."
        if status >= 500:
            return f"Groq: Serverfehler {status} – bitte später noch einmal."
        return f"Groq: Anfrage abgelehnt ({status}: {msg[:160]})."

    def _kopf(self, key):
        return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}

    async def testen(self):
        key = self._schluessel()
        if not key:
            return False, "Groq: Noch kein API-Schlüssel eingetragen."
        try:
            async with httpx.AsyncClient(timeout=20) as c:
                r = await c.get(f"{API}/models/{self.modell}", headers=self._kopf(key))
        except httpx.HTTPError as e:
            return False, f"Groq: keine Verbindung ({type(e).__name__})."
        if r.status_code != 200:
            return False, self._fehlertext(r.status_code, r.text)
        return True, f"Verbunden – {MODELLE[self.modell].split(' (')[0]} ist bereit."

    @staticmethod
    def _bild_url(b):
        """Pfad oder schon base64-kodiertes Bild → data-URL für Groq."""
        if isinstance(b, str) and len(b) > 300:
            return "data:image/png;base64," + b
        p = Path(b)
        if not p.is_file():
            return None
        typ = _BILD_TYP.get(p.suffix.lower(), "image/png")
        return f"data:{typ};base64," + base64.standard_b64encode(p.read_bytes()).decode("ascii")

    @staticmethod
    def _quellen(nachricht):
        """Webseiten aus der eingebauten Suche (browser_search) – Aufbau vorsichtig lesen, er ist nicht fest zugesagt."""
        out = []
        for t in nachricht.get("executed_tools") or []:
            sr = t.get("search_results") if isinstance(t, dict) else None
            res = (sr.get("results") if isinstance(sr, dict) else sr) or []
            for q in res if isinstance(res, list) else []:
                if isinstance(q, dict) and q.get("url") and q["url"] not in [x["url"] for x in out]:
                    out.append({"titel": q.get("title") or q["url"], "url": q["url"]})
        return out

    async def chat(self, system: str, nachrichten: list, bilder=(), effort="medium", max_tokens=16000, websuche=False) -> str:
        key = self._schluessel()
        if not key:
            raise GroqFehler("Groq: Noch kein API-Schlüssel eingetragen.")
        msgs = [{"role": "system", "content": system}] + [
            {"role": m["role"], "content": m["content"]}
            for m in nachrichten if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)]
        urls = [u for u in (self._bild_url(b) for b in bilder or ()) if u][:3]
        if urls and max_tokens > 8000:
            # Schreiben (UI-Entwurf, Nachbessern): das Bild-Modell hat bei Groq nur ein kleines Limit pro Minute
            # und wenig Ausgabe – dann schreibt das starke Text-Modell, ohne Bild. Die Fehlerliste aus dem
            # Bild-Check steht ohnehin im Text.
            urls = []
            for m in reversed(msgs):
                if m["role"] == "user":
                    m["content"] += ("\n\n(Hinweis: Du siehst das Bild/den Screenshot nicht. Was dort falsch ist, steht "
                                     "oben in der Fehlerliste – richte dich genau danach.)")
                    break
        modell = BILD_MODELL if urls else self.modell
        if urls:                # Bilder zur letzten Nutzernachricht (Vorlage, Screenshot)
            for m in reversed(msgs):
                if m["role"] == "user":
                    m["content"] = [{"type": "text", "text": m["content"]}] + [
                        {"type": "image_url", "image_url": {"url": u}} for u in urls]
                    break
        body = {"model": modell, "messages": msgs,
                "max_completion_tokens": min(int(max_tokens), MAX_AUSGABE.get(modell, 16384))}
        if modell.startswith("openai/gpt-oss"):
            body["reasoning_effort"] = {"low": "low", "medium": "medium"}.get(effort, "high")
            if websuche:
                body["tools"] = [{"type": "browser_search"}]
        self.letzte_quellen = []
        self.ohne_suche = bool(websuche and "tools" not in body)
        try:
            async with httpx.AsyncClient(timeout=70 if max_tokens <= 16000 else 300) as c:
                r = await c.post(f"{API}/chat/completions", json=body, headers=self._kopf(key))
                if r.status_code == 429:
                    # kurz warten, wenn Groq es so sagt (Limit pro Minute), sonst gleich aufgeben
                    try:
                        warten = float(r.headers.get("retry-after", "0"))
                    except ValueError:
                        warten = 0
                    # Entwürfe dürfen bis zu 65 s auf die nächste Minute warten, kurze Fragen höchstens 20 s
                    if 0 < warten <= (65 if max_tokens > 16000 else 20):
                        self.log(f"Groq: Limit pro Minute erreicht – warte {round(warten)} s")
                        await asyncio.sleep(warten + 1)
                        r = await c.post(f"{API}/chat/completions", json=body, headers=self._kopf(key))
                if r.status_code == 413:
                    # „Limit 8000, Requested 9500“: Groq rechnet die erlaubte Ausgabelänge mit – kleiner anfragen
                    m = re.search(r"Limit (\d+), Requested (\d+)", r.text)
                    if m:
                        neu = body["max_completion_tokens"] - (int(m.group(2)) - int(m.group(1))) - 300
                        if neu >= 1500:
                            self.log(f"Groq: Anfrage zu groß – nochmal mit höchstens {neu} Ausgabe-Token")
                            body["max_completion_tokens"] = neu
                            r = await c.post(f"{API}/chat/completions", json=body, headers=self._kopf(key))
                if r.status_code == 400 and "tools" in body:
                    # Suche abgelehnt – dann ohne Suche antworten (und das sagen)
                    body.pop("tools", None)
                    self.ohne_suche = True
                    r = await c.post(f"{API}/chat/completions", json=body, headers=self._kopf(key))
        except httpx.HTTPError as e:
            raise GroqFehler(f"Groq: keine Antwort ({type(e).__name__} – das Modell war zu langsam).") from e
        if r.status_code != 200:
            try:
                grund = (json.loads(r.text).get("error") or {}).get("message", "")
            except ValueError:
                grund = r.text
            grund = re.sub(r" in organization `[^`]*`", "", grund).split(" Need more tokens")[0]
            self.log(f"Groq ({modell}) lehnt ab: {r.status_code} {grund[:240]}")
            raise GroqFehler(self._fehlertext(r.status_code, r.text))
        d = r.json()
        wahl = (d.get("choices") or [{}])[0]
        nachricht = wahl.get("message") or {}
        text = (nachricht.get("content") or "").strip()
        self.letzte_quellen = self._quellen(nachricht)
        u = d.get("usage") or {}
        ein, aus = u.get("prompt_tokens", 0) or 0, u.get("completion_tokens", 0) or 0
        self.verbrauch["eingabe"] += ein
        self.verbrauch["ausgabe"] += aus
        self.verbrauch["anfragen"] += 1
        _VERBRAUCH.add("Groq", ein, aus)
        self.log(f"Groq ({modell}): {ein} Eingabe-Token, {aus} Ausgabe-Token, Ende: {wahl.get('finish_reason')}")
        if not text:
            raise GroqFehler("Groq hat keinen Text geliefert" + (f" ({wahl.get('finish_reason')})" if wahl.get("finish_reason") else "") + ".")
        return text
