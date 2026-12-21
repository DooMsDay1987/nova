"""GPU-Auslastung und VRAM – wie im Task-Manager.

Unter Windows läuft dafür EIN PowerShell-Prozess im Hintergrund, der alle
2 Sekunden die Leistungszähler (GPU Engine / GPU Adapter Memory) ausliest und
eine JSON-Zeile schreibt. Funktioniert herstellerunabhängig (AMD, NVIDIA, Intel).
Andere Systeme: nvidia-smi, falls vorhanden – sonst bleibt die Zeile ausgeblendet.
"""
import base64
import json
import os
import shutil
import subprocess
import sys
import threading
import time

PS_SKRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
$total = [int64]0
Get-ItemProperty 'HKLM:\SYSTEM\ControlSet001\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*' |
  ForEach-Object { $v = $_.'HardwareInformation.qwMemorySize'; if ($v -and [int64]$v -gt $total) { $total = [int64]$v } }
$name = (Get-CimInstance Win32_VideoController | Where-Object { $_.Name -notmatch 'Basic|Virtual|Remote' } |
  Sort-Object AdapterRAM -Descending | Select-Object -First 1).Name
$eltern = __ELTERN_PID__
while ($true) {
  # Beenden, sobald Nova nicht mehr läuft – sonst bleibt der Prozess ewig hängen
  if (-not (Get-Process -Id $eltern -ErrorAction SilentlyContinue)) { exit }
  $by = @{}
  foreach ($e in (Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine)) {
    $k = $e.Name -replace '^pid_\d+_', ''
    $by[$k] = [double]$by[$k] + [double]$e.UtilizationPercentage
  }
  $load = 0
  foreach ($v in $by.Values) { if ($v -gt $load) { $load = $v } }
  $mem = (Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory |
    Measure-Object -Property DedicatedUsage -Sum).Sum
  $o = @{ load = [math]::Min(100, [math]::Round($load)); used = [int64]$mem; total = $total; name = "$name" }
  [Console]::Out.WriteLine(($o | ConvertTo-Json -Compress))
  [Console]::Out.Flush()
  Start-Sleep -Seconds 2
}
"""

# Anfang jedes GPU-Monitor-Aufrufs (Base64 von "\n$ErrorActionPreference = '") –
# daran erkennt Nova alte, hängengebliebene Monitore.
ALT_KENNUNG = "CgAkAEUAcgByAG8AcgBBAGMAdABpAG8AbgBQAHIAZQBmAGUAcgBlAG4AYwBlACAAPQAgACcA"


class GpuMonitor:
    def __init__(self, log=print):
        self.log = log
        self.daten = {}
        self._stand = 0.0
        self._proc = None
        self._stop = False

    def start(self):
        if sys.platform == "win32":
            threading.Thread(target=self._windows, daemon=True).start()
        elif shutil.which("nvidia-smi"):
            threading.Thread(target=self._nvidia, daemon=True).start()

    def stop(self):
        self._stop = True
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.kill()
            except Exception:  # noqa: BLE001
                pass

    def werte(self):
        """Aktuelle Werte für die Seitenleiste – leer, wenn nichts (mehr) kommt."""
        if not self.daten or time.time() - self._stand > 15:
            return {}
        return dict(self.daten)

    def _setze(self, load, used, total, name):
        self.daten = {"gpu": max(0, min(100, float(load))),
                      "vram_used": int(used or 0), "vram_total": int(total or 0),
                      "gpu_name": (name or "").strip()}
        self._stand = time.time()

    # ------------------------------------------------------------ Windows
    def _alte_aufraeumen(self):
        """Verwaiste GPU-Monitore früherer Nova-Starts beenden."""
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                 "Get-CimInstance Win32_Process -Filter \"Name='powershell.exe'\" | "
                 f"Where-Object {{ $_.CommandLine -like '*-EncodedCommand {ALT_KENNUNG}*' -and $_.ProcessId -ne {os.getpid()} }} | "
                 "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as e:  # noqa: BLE001
            self.log(f"GPU-Anzeige: Aufräumen fehlgeschlagen: {e}")

    def _windows(self):
        self._alte_aufraeumen()
        skript = PS_SKRIPT.replace("__ELTERN_PID__", str(os.getpid()))
        enc = base64.b64encode(skript.encode("utf-16-le")).decode()
        fehler = 0
        while not self._stop and fehler < 4:
            try:
                self._proc = subprocess.Popen(
                    ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                     "-EncodedCommand", enc],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                for zeile in self._proc.stdout:
                    if self._stop:
                        return
                    zeile = zeile.strip()
                    if not zeile.startswith("{"):
                        continue
                    try:
                        d = json.loads(zeile)
                        self._setze(d.get("load", 0), d.get("used", 0), d.get("total", 0), d.get("name", ""))
                        fehler = 0
                    except ValueError:
                        pass
            except Exception as e:  # noqa: BLE001
                self.log(f"GPU-Anzeige: {e}")
            fehler += 1
            time.sleep(10)
        if not self._stop:
            self.log("GPU-Anzeige: Leistungszähler nicht verfügbar")

    # ------------------------------------------------------------ nvidia-smi
    def _nvidia(self):
        while not self._stop:
            try:
                out = subprocess.run(
                    ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,name",
                     "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5).stdout
                load, used, total, name = [x.strip() for x in out.splitlines()[0].split(",", 3)]
                self._setze(load, int(float(used)) * 2**20, int(float(total)) * 2**20, name)
            except Exception:  # noqa: BLE001
                return
            time.sleep(2)
