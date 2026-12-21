"""Bilder malen – lokal auf der eigenen Grafikkarte mit Z-Image-Turbo (Tongyi-MAI, Apache-2.0).

Ollama kann unter Windows keine Bilder erzeugen, deshalb läuft das hier über diffusers/PyTorch.
Die großen Teile (PyTorch ~3 GB, Modell ~20 GB) werden erst geladen, wenn der Nutzer unter
Plugins › Bilder auf „Einrichten“ klickt.
"""
import datetime
import gc
import importlib
import importlib.util
import json
import random
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

REPO = "Tongyi-MAI/Z-Image-Turbo"
TEILE = ["model_index.json", "scheduler/*", "tokenizer/*", "text_encoder/*", "transformer/*", "vae/*"]
GROESSE_GB = 21          # Schätzung, falls die genaue Größe nicht abgefragt werden kann
SCHRITTE = 9             # laut Modellkarte: 9 → 8 Durchläufe, guidance 0
FORMATE = {"quadrat": (1024, 1024), "quer": (1344, 768), "hoch": (768, 1344), "breit": (1536, 640)}
LEERLAUF_MIN = 10        # danach wird das Modell wieder aus dem Arbeitsspeicher entfernt
TORCH_INDEX = "https://download.pytorch.org/whl/cu128"   # CUDA 12.8 – nötig für RTX 50xx (Blackwell)


def _slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower())[:40].strip("-")
    return s or "bild"


def _ordner_groesse(p: Path):
    total = 0
    if p.exists():
        for f in p.rglob("*"):
            try:
                if f.is_file():
                    total += f.stat().st_size
            except OSError:
                pass
    return total


class BildFehler(Exception):
    pass


class BildGenerator:
    def __init__(self, base: Path, cfg, log):
        self.base = base
        self.cfg = cfg
        self.log = log
        self.modell_dir = base / "models" / "z-image-turbo"
        self.ausgabe = base / "bilder"
        self.ausgabe.mkdir(exist_ok=True)
        self.pipe = None
        self.lock = threading.Lock()
        self.job = None            # {"phase", "text", "prozent"} während Einrichtung/Malen
        self.fehler = ""
        self.letzter_seed = None
        self.letztes_format = "quadrat"
        self._benutzt = 0
        self._groesse = None
        self.schritt = None        # Rückruf für die Aktivitätszeile (app.py)
        self.on_aenderung = None   # Rückruf: Zustand hat sich geändert (app.py, thread-sicher)
        threading.Thread(target=self._aufraeumen, daemon=True).start()

    # ------------------------------------------------------------ Zustand
    @staticmethod
    def pakete_da():
        for m in ("torch", "diffusers", "transformers", "accelerate"):
            if importlib.util.find_spec(m) is None:
                return False
        return True

    def modell_da(self):
        return (self.modell_dir / "model_index.json").exists() and (self.modell_dir / ".fertig").exists()

    @property
    def bereit(self):
        return self.pakete_da() and self.modell_da()

    def galerie(self, n=60):
        out = []
        for p in sorted(self.ausgabe.glob("*.png"), key=lambda x: x.stat().st_mtime, reverse=True)[:n]:
            meta = {}
            j = p.with_suffix(".json")
            if j.exists():
                try:
                    meta = json.loads(j.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    pass
            out.append({"datei": p.name, "url": f"/api/bild/{p.name}", "prompt": meta.get("prompt", ""),
                        "wunsch": meta.get("wunsch", ""), "zeit": meta.get("zeit", ""),
                        "breite": meta.get("breite"), "hoehe": meta.get("hoehe")})
        return out

    def zustand(self):
        stufe = "bereit" if self.bereit else ("modell" if self.pakete_da() else "pakete")
        return {"type": "bilder", "stufe": stufe, "job": self.job, "fehler": self.fehler,
                "groesse_gb": GROESSE_GB, "galerie": self.galerie(), "ordner": str(self.ausgabe)}

    def _setze(self, phase=None, text="", prozent=None):
        self.job = {"phase": phase, "text": text, "prozent": prozent} if phase else None
        if self.on_aenderung:
            self.on_aenderung()

    def _sub(self, text):
        if self.schritt:
            try:
                self.schritt(text)
            except Exception:  # noqa: BLE001
                pass

    # ------------------------------------------------------------ Einrichten
    def einrichten(self):
        """Pakete installieren und Modell herunterladen. Blockiert (im Thread aufrufen)."""
        if self.job:
            raise BildFehler("Läuft bereits.")
        self.fehler = ""
        try:
            if not self.pakete_da():
                self._pakete()
            if not self.modell_da():
                self._modell()
            self._setze(None)
            self.log("Bildgenerator ist eingerichtet.")
        except Exception as e:  # noqa: BLE001
            self.fehler = str(e) or e.__class__.__name__
            self._setze(None)
            raise

    def _pip(self, args, text):
        self._setze("pakete", text)
        cmd = [sys.executable, "-m", "pip", "install", "--upgrade", *args]
        self.log("pip " + " ".join(args))
        r = subprocess.run(cmd, capture_output=True, text=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            zeilen = [z for z in (r.stderr or r.stdout).strip().splitlines() if z.strip()]
            raise BildFehler("Installation fehlgeschlagen: " + (zeilen[-1] if zeilen else "unbekannter Fehler"))

    def _pakete(self):
        if importlib.util.find_spec("torch") is None:
            self._pip(["torch", "torchvision", "--index-url", TORCH_INDEX],
                      "Installiere PyTorch mit CUDA (ca. 3 GB) …")
        self._pip(["diffusers>=0.36", "transformers>=4.51", "accelerate", "safetensors", "huggingface_hub"],
                  "Installiere diffusers …")
        importlib.invalidate_caches()
        try:
            importlib.import_module("diffusers").ZImagePipeline  # noqa: B018
        except AttributeError:
            # Ältere Paketstände: Z-Image ist dann nur in der Entwicklerversion
            self._pip(["git+https://github.com/huggingface/diffusers"], "Installiere neueste diffusers-Version …")
        importlib.invalidate_caches()

    def _gesamtgroesse(self):
        if self._groesse:
            return self._groesse
        try:
            from fnmatch import fnmatch
            from huggingface_hub import HfApi
            info = HfApi().model_info(REPO, files_metadata=True)
            self._groesse = sum((s.size or 0) for s in info.siblings
                                if any(fnmatch(s.rfilename, m) for m in TEILE)) or None
        except Exception:  # noqa: BLE001
            self._groesse = None
        return self._groesse or GROESSE_GB * 1024 ** 3

    def _modell(self):
        from huggingface_hub import snapshot_download
        gesamt = self._gesamtgroesse()
        fertig = threading.Event()

        def beobachten():
            while not fertig.wait(2):
                da = _ordner_groesse(self.modell_dir)
                pct = min(99, int(da * 100 / gesamt))
                self._setze("modell", f"Lade das Bildmodell: {da / 1024 ** 3:.1f} von {gesamt / 1024 ** 3:.0f} GB",
                            pct)

        self._setze("modell", f"Lade das Bildmodell (ca. {gesamt / 1024 ** 3:.0f} GB) …", 0)
        t = threading.Thread(target=beobachten, daemon=True)
        t.start()
        try:
            snapshot_download(REPO, local_dir=str(self.modell_dir), allow_patterns=TEILE)
        finally:
            fertig.set()
        (self.modell_dir / ".fertig").write_text(datetime.datetime.now().isoformat(), encoding="utf-8")

    # ------------------------------------------------------------ Malen
    def _ollama_entladen(self):
        """Gibt den Grafikspeicher frei, den das Sprachmodell gerade belegt (lädt beim nächsten Chat neu)."""
        llm = self.cfg.get("llm", {})
        url = re.sub(r"/v1/?$", "", llm.get("base_url", "http://127.0.0.1:11434/v1").rstrip("/"))
        try:
            with httpx.Client(timeout=10) as c:
                r = c.get(url + "/api/ps")
                if r.status_code != 200:
                    return
                for m in r.json().get("models", []):
                    c.post(url + "/api/generate", json={"model": m["name"], "keep_alive": 0})
        except Exception:  # noqa: BLE001
            pass   # kein Ollama oder anderes Backend – dann eben ohne Freigabe

    def _laden(self):
        if self.pipe is not None:
            return
        import torch
        from diffusers import ZImagePipeline
        if not torch.cuda.is_available():
            raise BildFehler("PyTorch findet keine NVIDIA-Grafikkarte (CUDA). Grafiktreiber aktuell?")
        self._sub("Lädt das Bildmodell (beim ersten Mal ca. 1 Minute)")
        pipe = ZImagePipeline.from_pretrained(str(self.modell_dir), torch_dtype=torch.bfloat16,
                                              low_cpu_mem_usage=True)
        frei = torch.cuda.mem_get_info()[0] / 1024 ** 3
        if frei >= 22:
            pipe.to("cuda")
        else:
            # 16-GB-Karten: Textmodell und Bildmodell nacheinander auf die Grafikkarte
            pipe.enable_model_cpu_offload()
        self.pipe = pipe

    def entladen(self):
        with self.lock:
            if self.pipe is None:
                return
            self.pipe = None
            gc.collect()
            try:
                import torch
                torch.cuda.empty_cache()
            except Exception:  # noqa: BLE001
                pass
            self.log("Bildmodell aus dem Speicher entfernt.")

    def _aufraeumen(self):
        while True:
            time.sleep(60)
            if self.pipe is not None and not self.job and time.time() - self._benutzt > LEERLAUF_MIN * 60:
                self.entladen()

    def malen(self, prompt, format="quadrat", gleiche_basis=False, wunsch=""):
        """Erzeugt ein Bild, gibt den Dateinamen zurück. Blockiert (im Thread aufrufen)."""
        if not self.bereit:
            raise BildFehler("nicht eingerichtet")
        prompt = (prompt or "").strip()
        if not prompt:
            raise BildFehler("Keine Bildbeschreibung.")
        fmt = format if format in FORMATE else (self.letztes_format if gleiche_basis else "quadrat")
        if gleiche_basis and self.letzter_seed is not None:
            seed = self.letzter_seed
        else:
            seed = random.randint(0, 2 ** 31 - 1)
        w, h = FORMATE[fmt]
        if not self.lock.acquire(timeout=1):
            raise BildFehler("Es wird gerade schon ein Bild gemalt.")
        try:
            import torch
            self._setze("malen", "Malt …", 0)
            self._sub("Gibt Grafikspeicher frei")
            self._ollama_entladen()
            self._laden()
            self._sub(f"Malt {w}×{h} Pixel")
            start = time.time()

            def schritt_ende(_pipe, i, _t, kw):
                pct = int((i + 1) * 100 / SCHRITTE)
                self._setze("malen", f"Malt … {pct} %", pct)
                return kw

            args = dict(prompt=prompt, height=h, width=w, num_inference_steps=SCHRITTE, guidance_scale=0.0,
                        generator=torch.Generator("cuda").manual_seed(seed))
            try:
                bild = self.pipe(**args, callback_on_step_end=schritt_ende).images[0]
            except TypeError:
                bild = self.pipe(**args).images[0]
            dauer = time.time() - start
            n = datetime.datetime.now()
            name = f"{n.strftime('%Y%m%d-%H%M%S')}-{_slug(wunsch or prompt)}.png"
            i = 2
            while (self.ausgabe / name).exists():
                name = f"{n.strftime('%Y%m%d-%H%M%S')}-{_slug(wunsch or prompt)}-{i}.png"
                i += 1
            bild.save(self.ausgabe / name)
            (self.ausgabe / name).with_suffix(".json").write_text(json.dumps(
                {"prompt": prompt, "wunsch": wunsch, "seed": seed, "format": fmt, "breite": w, "hoehe": h,
                 "zeit": n.isoformat(timespec="seconds"), "sekunden": round(dauer, 1), "modell": REPO},
                ensure_ascii=False, indent=1), encoding="utf-8")
            self.letzter_seed, self.letztes_format = seed, fmt
            self.log(f"Bild gemalt in {dauer:.0f} s: {name}")
            return name, dauer
        except Exception as e:  # noqa: BLE001
            if e.__class__.__name__ != "OutOfMemoryError":
                raise
            self.entladen_ohne_lock()
            raise BildFehler("Der Grafikspeicher hat nicht gereicht. Schließe Spiele oder andere KI-Programme "
                             "und versuch es noch einmal.") from e
        finally:
            self._benutzt = time.time()
            self.lock.release()
            self._setze(None)

    def entladen_ohne_lock(self):
        self.pipe = None
        gc.collect()
        try:
            import torch
            torch.cuda.empty_cache()
        except Exception:  # noqa: BLE001
            pass
