"""Sucht Smart-Home-Geräte im Heimnetz und legt geraete.json an bzw. ergänzt sie.
Findet: Shelly (Gen1 + Plus/Pro), Tasmota, Tapo (python-kasa), Tuya/Smart Life (tinytuya, Schlüssel nötig)."""
import asyncio
import ipaddress
import json
import socket
import sys
from pathlib import Path

import httpx

BASE = Path(__file__).resolve().parent
DATEI = BASE / "geraete.json"


def eigenes_netz():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.168.0.1", 80))   # es wird nichts gesendet, nur die Route bestimmt
        ip = s.getsockname()[0]
    finally:
        s.close()
    return ipaddress.ip_network(f"{ip}/24", strict=False), ip


async def pruefe(client, ip, sem):
    async with sem:
        try:
            r = await client.get(f"http://{ip}/shelly")
            if r.status_code == 200:
                d = r.json()
                gen = d.get("gen", 1)
                name = d.get("name") or d.get("id") or d.get("type") or f"Shelly {ip}"
                modell = d.get("model") or d.get("type", "")
                dimmbar = any(x in str(modell).upper() for x in ("DIMMER", "BULB", "RGBW", "DUO", "VINTAGE", "SHDM"))
                eintrag = {"name": name, "typ": "shelly2" if gen and int(gen) >= 2 else "shelly1", "host": str(ip),
                           "modell": modell, "dimmbar": dimmbar}
                try:  # Namen aus dem Gerät (so wie in der Shelly-App vergeben)
                    if gen and int(gen) >= 2:
                        cfg = (await client.get(f"http://{ip}/rpc/Shelly.GetConfig")).json()
                        kn = next((cfg[k].get("name") for k in ("switch:0", "light:0", "pm1:0", "em1:0", "cover:0")
                                   if isinstance(cfg.get(k), dict) and cfg[k].get("name")), None)
                        dn = (cfg.get("sys", {}).get("device", {}) or {}).get("name")
                    else:
                        st = (await client.get(f"http://{ip}/settings")).json()
                        kan = (st.get("relays") or st.get("lights") or [{}])
                        kn, dn = (kan[0] or {}).get("name"), st.get("name")
                    if kn or dn:
                        eintrag["name"] = kn or dn
                except Exception:  # noqa: BLE001
                    pass
                if gen and int(gen) >= 2:
                    try:
                        keys = (await client.get(f"http://{ip}/rpc/Shelly.GetStatus")).json().keys()
                        if not any(k.startswith(("switch:", "light:")) for k in keys) and any(
                                k.startswith("pm1:") for k in keys):
                            eintrag["art"] = "messgeraet"
                    except Exception:  # noqa: BLE001
                        pass
                return eintrag
        except Exception:  # noqa: BLE001
            pass
        try:
            r = await client.get(f"http://{ip}/cm", params={"cmnd": "Status"})
            if r.status_code == 200 and "Status" in r.text:
                st = r.json().get("Status", {})
                fn = st.get("FriendlyName") or [st.get("DeviceName") or f"Tasmota {ip}"]
                return {"name": fn[0] if isinstance(fn, list) else fn, "typ": "tasmota", "host": str(ip),
                        "modell": "Tasmota", "dimmbar": False}
        except Exception:  # noqa: BLE001
            pass
    return None


async def scan_http(netz, eigene_ip):
    sem = asyncio.Semaphore(64)
    async with httpx.AsyncClient(timeout=1.5) as client:
        ips = [ip for ip in netz.hosts() if str(ip) != eigene_ip]
        res = await asyncio.gather(*(pruefe(client, ip, sem) for ip in ips))
    return [r for r in res if r]


async def scan_tapo(email, passwort):
    try:
        from kasa import Discover
    except ImportError:
        return []
    gefunden = []
    try:
        devs = await Discover.discover(username=email or None, password=passwort or None, timeout=5)
    except Exception as e:  # noqa: BLE001
        print(f"  Tapo-Suche fehlgeschlagen: {e}")
        return []
    for host, dev in devs.items():
        try:
            await dev.update()
            name = dev.alias or f"Tapo {host}"
            modell = dev.model
        except Exception:  # noqa: BLE001
            name, modell = f"Tapo {host}", "Tapo (Login nötig)"
        art = "licht" if any(x in str(modell).upper() for x in ("L5", "L6", "L9", "KL", "LB")) else "steckdose"
        gefunden.append({"name": name, "typ": "tapo", "host": host, "modell": modell,
                         "art": art, "dimmbar": art == "licht"})
        try:
            await dev.disconnect()
        except Exception:  # noqa: BLE001
            pass
    return gefunden


def scan_tuya():
    """Nutzt devices.json aus 'python -m tinytuya wizard' (enthält Namen und Schlüssel)."""
    wiz = BASE / "devices.json"
    if not wiz.exists():
        return []
    try:
        import tinytuya
    except ImportError:
        return []
    geraete = json.loads(wiz.read_text(encoding="utf-8"))
    print("  Suche Tuya-Geräte im Netz (ca. 20 Sekunden) …")
    try:
        gescannt = tinytuya.deviceScan(False, 20)   # {ip: {gwId, version, ...}}
    except Exception as e:  # noqa: BLE001
        print(f"  Tuya-Scan fehlgeschlagen: {e}")
        gescannt = {}
    ip_von = {v.get("gwId") or v.get("id"): (ip, v.get("version", "3.3")) for ip, v in gescannt.items()}
    out = []
    for g in geraete:
        if not g.get("key"):
            continue
        ip, version = ip_von.get(g.get("id"), (g.get("ip", ""), g.get("version", "3.3")))
        if not ip:
            print(f"  {g.get('name')}: im Netz nicht gefunden (Gerät aus?)")
            continue
        kat = str(g.get("category", ""))
        art = "licht" if kat in ("dj", "dd", "fwd", "dc", "xdd") else "steckdose"
        out.append({"name": g.get("name") or g["id"], "typ": "tuya", "host": ip, "id": g["id"], "key": g["key"],
                    "version": str(version), "art": art, "dimmbar": art == "licht", "modell": g.get("product_name", "")})
    return out


def main():
    daten = {"tapo_email": "", "tapo_passwort": "", "geraete": []}
    if DATEI.exists():
        daten.update(json.loads(DATEI.read_text(encoding="utf-8")))
    vorhandene = {(g.get("typ"), g.get("host"), g.get("id")) for g in daten["geraete"]}

    netz, eigene_ip = eigenes_netz()
    print(f"\nDein PC: {eigene_ip} – durchsuche {netz} …\n")

    print("[1/3] Shelly und Tasmota")
    gefunden = asyncio.run(scan_http(netz, eigene_ip))
    print(f"  {len(gefunden)} gefunden")

    print("[2/3] Tapo")
    if not daten.get("tapo_email") and "--ohne-tapo" not in sys.argv:
        print("  Für Tapo-Geräte brauche ich die Anmeldedaten deiner Tapo-App (bleiben nur auf deinem PC).")
        email = input("  Tapo-E-Mail (leer lassen = keine Tapo-Geräte): ").strip()
        if email:
            daten["tapo_email"] = email
            daten["tapo_passwort"] = input("  Tapo-Passwort: ").strip()
    tapo = asyncio.run(scan_tapo(daten.get("tapo_email"), daten.get("tapo_passwort"))) if daten.get("tapo_email") else []
    print(f"  {len(tapo)} gefunden")
    gefunden += tapo

    print("[3/3] Tuya / Smart Life")
    tuya = scan_tuya()
    if not tuya and not (BASE / "devices.json").exists():
        print("  übersprungen – zuerst die Schlüssel holen (siehe README, Abschnitt Smart Home).")
    print(f"  {len(tuya)} gefunden")
    gefunden += tuya

    neu = 0
    for g in gefunden:
        if (g["typ"], g["host"], g.get("id")) in vorhandene:
            continue
        g.setdefault("art", "licht" if g.get("dimmbar") else "steckdose")
        g.setdefault("raum", "")
        g.setdefault("aliases", [])
        daten["geraete"].append(g)
        neu += 1

    DATEI.write_text(json.dumps(daten, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n{neu} neue Geräte gespeichert in {DATEI.name} (insgesamt {len(daten['geraete'])}).")
    print("Öffne geraete.json und trage für jedes Gerät einen schönen Namen, den Raum und die Art")
    print("(licht / steckdose / schalter) ein – so verstehst du dich am besten mit Jarvis.\n")
    for g in daten["geraete"]:
        print(f"  - {g['name']:28} {g['typ']:8} {g['host']:15} {g.get('raum', '')}")


if __name__ == "__main__":
    main()
