"""Claude als Experte für Nova (Cloud). Nur für Aufgaben, die der Nutzer freigeschaltet hat (UI-Entwürfe).

Zugang, in dieser Reihenfolge:
  1. API-Schlüssel, den der Nutzer in Novas Einstellungen eingetragen hat (claude.json, bleibt auf diesem PC)
  2. Umgebungsvariable ANTHROPIC_API_KEY
  3. Anmeldung per `ant auth login` (das SDK findet sie selbst)
Smart-Home-Daten, Zugangsdaten und der Chatverlauf werden nie an Claude geschickt – nur die UI-Aufgabe,
die Dateien des Entwurfs und Vorlage/Screenshot.
"""
import base64
import json
import os
from pathlib import Path

import anthropic

from verbrauch import V as _VERBRAUCH

MODI = {"aus": "Nur Nova", "fragen": "Nova zuerst, dann fragen",
        "auto": "Nova zuerst, dann automatisch", "gemini": "Immer Gemini", "groq": "Immer Groq",
        "immer": "Immer Claude"}
MODELLE = {"claude-opus-5-5": "Claude Opus 5.5", "claude-sonnet-5-5": "Claude Sonnet 5.5"}
STANDARD = "claude-opus-5-5"
# Aufwand (effort): wie gründlich Claude nachdenkt. „auto“ = Nova wählt je Aufgabe (UI/Code hoch, Fragen mittel, Bildprüfung niedrig).
AUFWAND = {"auto": "Automatisch (je nach Aufgabe)", "low": "Niedrig – schnell und günstig",
           "medium": "Mittel", "high": "Hoch", "xhigh": "Sehr hoch – für schwierigen Code", "max": "Maximal – am gründlichsten, am teuersten"}
_FALLBACK_BETA = "server-side-fallback-2026-07-01"
_BILD_TYP = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}


class ClaudeFehler(RuntimeError):
    pass


class ClaudeHilfe:
    def __init__(self, cfg, base: Path, log):
        self.cfg = cfg
        self.datei = base / "claude.json"
        self.log = log
        self._client = None
        self._client_key = None
        self.verbrauch = {"eingabe": 0, "ausgabe": 0, "anfragen": 0}
        self.letzte_quellen = []   # Webseiten, die Claude bei der letzten Antwort gelesen hat

    # ------------------------------------------------------------ Einstellungen
    def _d(self):
        return self.cfg.get("design", {}) if isinstance(self.cfg.get("design"), dict) else {}

    @property
    def modus(self):
        """aus | fragen | auto | gemini | immer – wann die Cloud-KI hilft.
        fragen: erst Nova, dann Knöpfe „Mit Claude“/„Mit Gemini“. auto: erst Nova, dann Gemini, notfalls Claude
        (mit Hinweis). gemini/immer: nur Gemini bzw. nur Claude, ohne Nachfrage."""
        m = self._d().get("claude_modus")
        if m in MODI:
            return m
        return "fragen" if self._d().get("claude") else "aus"     # ältere Einstellung (nur an/aus)

    def recht(self, bereich=""):
        """Ein Modus für alles (UI, Code, Fragen)."""
        return self.modus

    @property
    def an(self):
        return self.modus != "aus"

    @property
    def modell(self):
        m = self._d().get("claude_model") or STANDARD
        return m if m in MODELLE else STANDARD

    @property
    def aufwand(self):
        a = self._d().get("claude_aufwand") or "auto"
        return a if a in AUFWAND else "auto"

    @property
    def name(self):
        return MODELLE.get(self.modell, self.modell)

    def _schluessel(self):
        try:
            return (json.loads(self.datei.read_text(encoding="utf-8")).get("api_key") or "").strip()
        except (OSError, ValueError):
            return ""

    def schluessel_setzen(self, key: str):
        key = (key or "").strip()
        if key and not key.startswith("sk-ant-"):
            raise ValueError("Das sieht nicht wie ein Anthropic-API-Schlüssel aus (beginnt mit sk-ant-).")
        if key:
            self.datei.write_text(json.dumps({"api_key": key}), encoding="utf-8")
        elif self.datei.exists():
            self.datei.unlink()
        self._client = None

    def zugang(self):
        """Woher der Zugang kommt – für die Anzeige in den Einstellungen (ohne den Schlüssel zu verraten)."""
        if self._schluessel():
            return "schluessel"
        if os.environ.get("ANTHROPIC_API_KEY"):
            return "umgebung"
        return "anmeldung"

    def client(self):
        key = self._schluessel()
        if self._client is None or key != self._client_key:
            self._client = anthropic.AsyncAnthropic(api_key=key) if key else anthropic.AsyncAnthropic()
            self._client_key = key
        return self._client

    # ------------------------------------------------------------ Aufrufe
    @staticmethod
    def _fehlertext(e):
        if isinstance(e, anthropic.AuthenticationError):
            return "Claude: kein gültiger Zugang – bitte in Nova unter Einstellungen → Modelle einen API-Schlüssel eintragen."
        if isinstance(e, anthropic.PermissionDeniedError):
            return "Claude: Der Zugang darf dieses Modell nicht benutzen."
        if isinstance(e, anthropic.NotFoundError):
            return "Claude: Modell nicht gefunden."
        if isinstance(e, anthropic.RateLimitError):
            return "Claude: Gerade zu viele Anfragen – bitte gleich noch einmal."
        if isinstance(e, anthropic.BadRequestError):
            msg = str(getattr(e, "message", e))
            if "credit" in msg.lower():
                return "Claude: Kein Guthaben mehr auf dem Anthropic-Konto (Console → Billing)."
            return f"Claude: Anfrage abgelehnt ({msg[:160]})."
        if isinstance(e, anthropic.APIStatusError):
            return f"Claude: Serverfehler {e.status_code} – bitte später noch einmal."
        if isinstance(e, anthropic.APIConnectionError):
            return "Claude: keine Internetverbindung zu Anthropic."
        txt = str(e)
        if "authentication" in txt.lower() or "api_key" in txt.lower():
            return "Claude: kein Zugang eingerichtet – API-Schlüssel in den Einstellungen eintragen oder `ant auth login` ausführen."
        return f"Claude: {txt[:200]}"

    async def testen(self):
        """Kostenloser Verbindungstest (Modell-Info abrufen)."""
        try:
            m = await self.client().models.retrieve(self.modell)
            return True, f"Verbunden – {getattr(m, 'display_name', None) or self.name} ist bereit."
        except Exception as e:  # noqa: BLE001
            return False, self._fehlertext(e)

    @staticmethod
    def bild_block(pfad):
        if isinstance(pfad, str) and len(pfad) > 300:            # schon base64 (vom Bildmodell-Weg)
            typ = "image/png" if pfad.startswith("iVBOR") else "image/jpeg" if pfad.startswith("/9j/") else "image/webp"
            return {"type": "image", "source": {"type": "base64", "media_type": typ, "data": pfad}}
        pfad = Path(pfad)
        typ = _BILD_TYP.get(pfad.suffix.lower())
        if not typ or not pfad.is_file():
            return None
        return {"type": "image", "source": {"type": "base64", "media_type": typ,
                                            "data": base64.standard_b64encode(pfad.read_bytes()).decode("ascii")}}

    async def chat(self, system: str, nachrichten: list, bilder=(), effort="high", max_tokens=64000, websuche=False) -> str:
        """nachrichten: [{"role": "user"|"assistant", "content": str}, ...] – die Bilder kommen vor den Text
        der letzten Nutzernachricht. Gibt den Antworttext zurück oder wirft ClaudeFehler."""
        if self.aufwand != "auto":     # fester Aufwand aus den Einstellungen gilt für alle Aufgaben
            effort = self.aufwand
        msgs = [{"role": m["role"], "content": m["content"]} for m in nachrichten if m.get("role") in ("user", "assistant")]
        bl = [b for b in (self.bild_block(p) for p in bilder or ()) if b]
        if bl:
            for m in reversed(msgs):
                if m["role"] == "user":
                    m["content"] = bl + [{"type": "text", "text": m["content"]}]
                    break
        extra = {"tools": [{"type": "web_search_20260318", "name": "web_search", "max_uses": 5}]} if websuche else {}
        self.letzte_quellen = []
        teile = []
        for _ in range(4):     # Websuche läuft auf Anthropics Servern; bei langen Suchen pausiert die Antwort (pause_turn)
            try:
                async with self.client().beta.messages.stream(
                    model=self.modell,
                    max_tokens=max_tokens,
                    system=system,
                    messages=msgs,
                    output_config={"effort": effort},
                    cache_control={"type": "ephemeral"},
                    betas=[_FALLBACK_BETA],
                    fallbacks="default",
                    **extra,
                ) as stream:
                    antwort = await stream.get_final_message()
            except Exception as e:  # noqa: BLE001
                raise ClaudeFehler(self._fehlertext(e)) from e
            if antwort.stop_reason == "refusal":
                raise ClaudeFehler("Claude hat diese Aufgabe abgelehnt.")
            for b in antwort.content:
                if getattr(b, "type", "") == "text":
                    teile.append(b.text)
                elif getattr(b, "type", "") == "web_search_tool_result" and isinstance(getattr(b, "content", None), list):
                    for r in b.content:
                        url = getattr(r, "url", "")
                        if url and url not in [q["url"] for q in self.letzte_quellen]:
                            self.letzte_quellen.append({"titel": getattr(r, "title", "") or url, "url": url})
            self._zaehlen(antwort)
            if antwort.stop_reason != "pause_turn":
                break
            msgs = msgs + [{"role": "assistant", "content": antwort.content}]
        text = "".join(teile).strip()
        if not text:
            raise ClaudeFehler("Claude hat keinen Text geliefert" + (" (Antwort zu lang)" if antwort.stop_reason == "max_tokens" else "") + ".")
        return text

    def _zaehlen(self, antwort):
        u = antwort.usage
        neu, schreib, gelesen = u.input_tokens or 0, getattr(u, "cache_creation_input_tokens", 0) or 0, getattr(u, "cache_read_input_tokens", 0) or 0
        self.verbrauch["eingabe"] += neu + schreib + gelesen
        self.verbrauch["ausgabe"] += u.output_tokens or 0
        self.verbrauch["anfragen"] += 1
        _VERBRAUCH.add("Claude", neu + schreib + gelesen, u.output_tokens or 0)
        self.log(f"Claude ({self.name}): {neu + schreib + gelesen} Eingabe-Token (davon {gelesen} aus dem Cache), "
                 f"{u.output_tokens} Ausgabe-Token, Ende: {antwort.stop_reason}")
