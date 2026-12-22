"""Lädt die lokalen Modelle herunter: Piper-Stimme, Wake Word und Whisper."""
import json
import shutil
import sys
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
if not (BASE / "config.json").exists() and (BASE / "config.vorlage.json").exists():
    # frische Installation: Einstellungen aus der Vorlage anlegen (der Einrichtungsassistent füllt sie)
    (BASE / "config.json").write_text((BASE / "config.vorlage.json").read_text(encoding="utf-8"), encoding="utf-8")
CFG = json.loads((BASE / "config.json").read_text(encoding="utf-8"))

VOICE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/thorsten/high/"
VOICE = "de_DE-thorsten-high"


def download(url, dest: Path):
    if dest.exists() and dest.stat().st_size > 0:
        print(f"  vorhanden: {dest.name}")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"  lade {dest.name} …")

    letzter = [-1]

    def hook(n, bs, total):
        if total > 0:
            pct = min(100, n * bs * 100 // total)
            if pct // 5 != letzter[0]:          # nur alle 5 % eine Zeile – sonst flutet es das Setup-Protokoll
                letzter[0] = pct // 5
                print(f"    {pct:3d} %", flush=True)

    tmp = dest.with_suffix(dest.suffix + ".part")
    urllib.request.urlretrieve(url, tmp, hook)
    tmp.replace(dest)
    print()


def main():
    print("[1/3] Stimme (Piper, Thorsten)")
    target = BASE / "models" / "piper"
    download(VOICE_URL + VOICE + ".onnx", target / f"{VOICE}.onnx")
    download(VOICE_URL + VOICE + ".onnx.json", target / f"{VOICE}.onnx.json")

    print("[2/3] Wake Word (Hey Nova)")
    try:
        import openwakeword
        name = CFG.get("wakeword", {}).get("model", "hey_nova")
        # „Hey Nova“ liegt bei (rufwort/) – hier fehlen dann nur noch die Grundmodelle von openWakeWord
        openwakeword.utils.download_models(["hey_jarvis" if (BASE / "rufwort" / f"{name}.onnx").exists() else name])
        print("  ok")
    except Exception as e:  # noqa: BLE001
        print(f"  übersprungen: {e}")

    print("[3/3] Spracherkennung (Whisper) – kann einige Minuten dauern")
    stt = CFG.get("stt", {})
    namen = [stt.get("model", "small")]
    if shutil.which("nvidia-smi") and stt.get("device", "auto") != "cpu":
        namen.insert(0, stt.get("model_gpu", "large-v3-turbo"))   # großes Modell für die Grafikkarte
    try:
        from faster_whisper.utils import download_model
        for name in namen:
            print(f"  lade Whisper {name} …", flush=True)
            download_model(name)
        print("  ok")
    except Exception as e:  # noqa: BLE001
        print(f"  Fehler: {e}")

    print("\nAlle Modelle bereit.")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    main()
