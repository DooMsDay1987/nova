"""Screenshots aller Testentwürfe eines Laufs + Kontaktbogen (tests/ergebnisse/<lauf>/uebersicht.png)."""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
import designer
lauf = BASE / "tests" / "ergebnisse" / sys.argv[1]
exe = designer._browser("")
kacheln = []
for e in json.loads((lauf / "ergebnisse.json").read_text(encoding="utf-8")):
    if not e.get("ok"):
        kacheln.append((e, None, ["FEHLER: " + e.get("fehler", "")[:80]])); continue
    name = Path(e["ordner"]).name
    z = lauf / f"{e['nr']:02d}_{e['name']}" / "jetzt.png"
    z.parent.mkdir(exist_ok=True)
    gr = "1920,1080" if e["art"] == "fivem" else "1100,900"
    _, js = designer._screenshot_cdp(exe, f"http://127.0.0.1:8765/api/roh/{name}/html/index.html", z, gr)
    kacheln.append((e, z, js))
B, H = 550, 450
bogen = Image.new("RGB", (B * 4, (H + 40) * ((len(kacheln) + 3) // 4)), "white")
d = ImageDraw.Draw(bogen)
for i, (e, z, js) in enumerate(kacheln):
    x, y = (i % 4) * B, (i // 4) * (H + 40)
    if z:
        im = Image.open(z).convert("RGB"); im.thumbnail((B - 6, H)); bogen.paste(im, (x + 3, y + 36))
    ab = e.get("abgleich") or {}
    d.text((x + 6, y + 4), f"{e['nr']} {e['name']} {e['sekunden']}s R{e.get('runden')} note={ab.get('note')}", fill="black")
    d.text((x + 6, y + 18), ("; ".join(js) or "")[:85], fill="red")
bogen.save(lauf / "uebersicht.png")
print(lauf / "uebersicht.png")
