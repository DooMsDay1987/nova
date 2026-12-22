# Nova - grafischer Installer fuer Windows 10/11 (Windows PowerShell 5.1, keine Admin-Rechte noetig)
# Start per Doppelklick auf install.exe.
# Installiert: eigene Python-Umgebung, Programmpakete, Ollama, Stimme/Wake Word/Spracherkennung,
# Verknuepfungen und einen Eintrag unter "Apps" zum Deinstallieren.

$ErrorActionPreference = 'Stop'
$VERSION    = '1.0.0'   # wird unten aus der Datei VERSION gelesen
$PYTHON_URL = 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe'
$OLLAMA_URL = 'https://ollama.com/download/OllamaSetup.exe'
$UNINST_KEY = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Nova'

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

function Meldung([string]$text, [string]$art = 'Information', [string]$knoepfe = 'OK') {
    return [System.Windows.Forms.MessageBox]::Show($text, 'Nova einrichten',
        [System.Windows.Forms.MessageBoxButtons]::$knoepfe, [System.Windows.Forms.MessageBoxIcon]::$art)
}

# Scharfe Darstellung auf hochaufloesenden Bildschirmen: wir skalieren alle Masse selbst.
try {
    Add-Type -Namespace JarvisSetup -Name Win -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
    [void][JarvisSetup.Win]::SetProcessDPIAware()
} catch { }
[System.Windows.Forms.Application]::EnableVisualStyles()
$script:S = 1.0
try {
    $g = [System.Drawing.Graphics]::FromHwnd([IntPtr]::Zero)
    $script:S = $g.DpiX / 96.0
    $g.Dispose()
} catch { }
function P([double]$v) { return [int][Math]::Round($v * $script:S) }

# ---------------------------------------------------------------- Quelle finden
$hier = $PSScriptRoot
$ZipQuelle = $null
$OrdnerQuelle = $null
if (Test-Path -LiteralPath (Join-Path $hier 'jarvis.zip')) {
    $ZipQuelle = Join-Path $hier 'jarvis.zip'
} elseif (Test-Path -LiteralPath (Join-Path (Split-Path -Parent $hier) 'app.py')) {
    $OrdnerQuelle = Split-Path -Parent $hier
} elseif (Test-Path -LiteralPath (Join-Path $hier 'app.py')) {
    $OrdnerQuelle = $hier
} else {
    [void](Meldung ("Die Nova-Dateien wurden nicht gefunden.`n`nBitte Nova mit der Datei install.exe installieren.") 'Warning')
    exit 1
}
# Versionsnummer aus der Datei VERSION (im Ordner oder im ZIP der install.exe)
try {
    $vText = $null
    if ($OrdnerQuelle -and (Test-Path -LiteralPath (Join-Path $OrdnerQuelle 'VERSION'))) {
        $vText = [IO.File]::ReadAllText((Join-Path $OrdnerQuelle 'VERSION'))
    } elseif ($ZipQuelle) {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $zv = [IO.Compression.ZipFile]::OpenRead($ZipQuelle)
        try {
            $e = $zv.Entries | Where-Object { $_.FullName -match '^([^/]+/)?VERSION$' } | Select-Object -First 1
            if ($e) { $r = New-Object IO.StreamReader($e.Open()); $vText = $r.ReadToEnd(); $r.Close() }
        } finally { $zv.Dispose() }
    }
    if ($vText -and $vText.Trim() -match '^\d+\.\d+\.\d+$') { $VERSION = $vText.Trim() }
} catch { }
$iconPfad = $null
foreach ($k in @((Join-Path $hier 'jarvis.ico'), $(if ($OrdnerQuelle) { Join-Path $OrdnerQuelle 'web\jarvis.ico' }))) {
    if ($k -and (Test-Path -LiteralPath $k)) { $iconPfad = $k; break }
}

# Vorschlag fuer den Zielordner: vorhandene Installation > Ordner, der schon eingerichtet ist > %LOCALAPPDATA%\Nova
$standardZiel = Join-Path $env:LOCALAPPDATA 'Nova'
$reg = Get-ItemProperty -Path $UNINST_KEY -ErrorAction SilentlyContinue
if ($reg -and $reg.InstallLocation -and (Test-Path -LiteralPath $reg.InstallLocation)) {
    $standardZiel = $reg.InstallLocation
} elseif ($OrdnerQuelle -and ((Test-Path -LiteralPath (Join-Path $OrdnerQuelle '.venv')) -or (Test-Path -LiteralPath (Join-Path $OrdnerQuelle 'config.json')))) {
    $standardZiel = $OrdnerQuelle
}

# ---------------------------------------------------------------- gemeinsamer Zustand (UI <-> Installation)
$sync = [hashtable]::Synchronized(@{})
$SCHRITTE = @(
    @{ Text = 'Dateien kopieren';                         Gewicht = 3  },
    @{ Text = 'Python bereitstellen';                     Gewicht = 10 },
    @{ Text = 'Programmpakete installieren';              Gewicht = 37 },
    @{ Text = 'Ollama (das KI-Gehirn) einrichten';        Gewicht = 20 },
    @{ Text = 'Stimme, Wake Word und Spracherkennung';    Gewicht = 25 },
    @{ Text = 'Verknüpfungen anlegen';                    Gewicht = 5  }
)

# ---------------------------------------------------------------- Installationsablauf (laeuft im Hintergrund)
$ARBEIT = {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch { }

    function Log([string]$t) {
        $sync.Log.Enqueue($t)
        try { [IO.File]::AppendAllText($sync.LogDatei, $t + "`r`n", [Text.Encoding]::UTF8) } catch { }
    }
    function Status([string]$t) { $sync.Status = $t; Log ('-- ' + $t) }
    function Schritt([int]$i) { $sync.Anteil = 0.0; $sync.Schritt = $i; Log ''; Log ('=== ' + $sync.Namen[$i] + ' ===') }
    function Anteil([double]$a) { $sync.Anteil = [Math]::Max(0.0, [Math]::Min(1.0, $a)) }
    function Hinweis([string]$t) { [void]$sync.Hinweise.Add($t); Log ('HINWEIS: ' + $t) }
    function Abbruch-Pruefen { if ($sync.Abbruch) { throw 'ABBRUCH' } }

    function Laden([string]$url, [string]$ziel, [string]$name) {
        Log ('Lade ' + $url)
        $req = [Net.HttpWebRequest]::Create($url)
        $req.UserAgent = 'Nova-Setup'
        $req.AllowAutoRedirect = $true
        $req.Timeout = 30000
        $req.ReadWriteTimeout = 60000
        $resp = $req.GetResponse()
        $tmp = $ziel + '.part'
        $summe = 0L
        $gesamt = $resp.ContentLength
        try {
            $ein = $resp.GetResponseStream()
            $aus = [IO.File]::Create($tmp)
            try {
                $puffer = New-Object byte[] 262144
                $letzt = [DateTime]::MinValue
                while (($n = $ein.Read($puffer, 0, $puffer.Length)) -gt 0) {
                    $aus.Write($puffer, 0, $n)
                    $summe += $n
                    if (([DateTime]::Now - $letzt).TotalMilliseconds -gt 300) {
                        $letzt = [DateTime]::Now
                        if ($gesamt -gt 0) {
                            Anteil ($summe / $gesamt * 0.8)
                            $sync.Status = ('{0} wird geladen … {1:N0} von {2:N0} MB' -f $name, ($summe / 1MB), ($gesamt / 1MB))
                        } else {
                            $sync.Status = ('{0} wird geladen … {1:N0} MB' -f $name, ($summe / 1MB))
                        }
                        Abbruch-Pruefen
                    }
                }
            } finally { $aus.Close(); $ein.Close() }
        } finally { $resp.Close() }
        if ($gesamt -gt 0 -and $summe -ne $gesamt) { throw ('Der Download von ' + $name + ' ist unvollständig. Bitte Internetverbindung prüfen.') }
        Move-Item -LiteralPath $tmp -Destination $ziel -Force
        Log ('{0}: {1:N0} MB geladen' -f $name, ($summe / 1MB))
    }

    function Zeile-Auswerten([string]$z) {
        if ($sync.Schritt -eq 2) {
            if ($z -match '^Requirement already satisfied') {
                $sync.PipZaehler = $sync.PipZaehler + 1
                Anteil ([Math]::Min(0.8, $sync.PipZaehler / 80.0))
                $sync.Status = 'Prüfe vorhandene Pakete …'
            } elseif ($z -match '^Collecting (\S+)') {
                $sync.PipZaehler = $sync.PipZaehler + 1
                Anteil ([Math]::Min(0.8, $sync.PipZaehler / 80.0))
                $sync.Status = 'Lade Paket ' + $Matches[1] + ' …'
            } elseif ($z -match '^Installing collected packages') {
                Anteil 0.85
                $sync.Status = 'Installiere die Pakete – gleich geschafft …'
            } elseif ($z -match '^Successfully installed') {
                Anteil 0.97
            }
        } elseif ($sync.Schritt -eq 4) {
            if ($z -match '^\[1/3\]') { Anteil 0.02; $sync.Status = 'Lade die Stimme (Thorsten) …' }
            elseif ($z -match '^\[2/3\]') { Anteil 0.2; $sync.Status = 'Lade das Wake Word »Hey Nova« …' }
            elseif ($z -match '^\[3/3\]') { Anteil 0.3; $sync.Status = 'Lade die Spracherkennung – das ist der größte Brocken …' }
            elseif ($z -match 'lade Whisper (\S+)') { $sync.Status = 'Lade die Spracherkennung (' + $Matches[1] + ') – bitte etwas Geduld …' }
            elseif ($z -match '^\s+(\d+) %$' -and $sync.Anteil -lt 0.2) { Anteil (0.02 + 0.18 * [int]$Matches[1] / 100.0) }
            elseif ($z -match 'Fehler:') { Hinweis ('Beim Laden der Sprachmodelle: ' + $z.Trim()) }
        }
    }

    # Programm mit mitgelesener Ausgabe starten (fuer python, pip, robocopy)
    function Starte([string]$exe, [string]$argumente, [string]$ordner = '') {
        Log ('> ' + $exe + ' ' + $argumente)
        $psi = New-Object Diagnostics.ProcessStartInfo
        $psi.FileName = $exe
        $psi.Arguments = $argumente
        $psi.UseShellExecute = $false
        $psi.CreateNoWindow = $true
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $psi.RedirectStandardInput = $true
        $psi.StandardOutputEncoding = [Text.Encoding]::UTF8
        $psi.StandardErrorEncoding = [Text.Encoding]::UTF8
        if ($ordner) { $psi.WorkingDirectory = $ordner }
        $psi.EnvironmentVariables['PYTHONIOENCODING'] = 'utf-8'
        $psi.EnvironmentVariables['PYTHONUNBUFFERED'] = '1'
        $psi.EnvironmentVariables['PIP_DISABLE_PIP_VERSION_CHECK'] = '1'
        $psi.EnvironmentVariables['HF_HUB_DISABLE_PROGRESS_BARS'] = '1'
        $psi.EnvironmentVariables['HF_HUB_DISABLE_SYMLINKS_WARNING'] = '1'
        $p = [Diagnostics.Process]::Start($psi)
        $sync.Prozess = $p
        $p.StandardInput.Close()
        $fehlerAufgabe = $p.StandardError.ReadToEndAsync()
        while ($null -ne ($zeile = $p.StandardOutput.ReadLine())) {
            if ($zeile.Trim()) { Log $zeile; Zeile-Auswerten $zeile }
        }
        $p.WaitForExit()
        $sync.Prozess = $null
        $fehlerText = $fehlerAufgabe.Result
        if ($fehlerText) {
            $zeilen = @($fehlerText -split "[`r`n]+" | Where-Object { $_.Trim() -and $_ -notmatch '\d+%\|' })
            if ($zeilen.Count -gt 200) { $zeilen = $zeilen[($zeilen.Count - 200)..($zeilen.Count - 1)] }
            foreach ($z in $zeilen) { Log $z }
        }
        Abbruch-Pruefen
        return @{ Code = $p.ExitCode; Fehler = $fehlerText }
    }

    # Installationsprogramme OHNE umgeleitete Ausgabe starten: sie starten teils Hintergrundprogramme
    # (z.B. Ollama), die sonst die Ausgabe-Rohre offen halten wuerden.
    function Starte-Setup([string]$exe, [string]$argumente) {
        Log ('> ' + $exe + ' ' + $argumente)
        $psi = New-Object Diagnostics.ProcessStartInfo
        $psi.FileName = $exe
        $psi.Arguments = $argumente
        $psi.UseShellExecute = $true
        $psi.WorkingDirectory = Split-Path -Parent $exe
        $p = [Diagnostics.Process]::Start($psi)
        $sync.Prozess = $p
        $p.WaitForExit()
        $sync.Prozess = $null
        Abbruch-Pruefen
        Log ('Rückgabe: ' + $p.ExitCode)
        return $p.ExitCode
    }

    function Finde-Python {
        foreach ($v in @('3.12', '3.11')) {
            foreach ($wurzel in @('HKCU:\Software\Python\PythonCore', 'HKLM:\Software\Python\PythonCore')) {
                $k = $wurzel + '\' + $v + '\InstallPath'
                if (Test-Path -Path $k) {
                    $i = Get-ItemProperty -Path $k -ErrorAction SilentlyContinue
                    $exe = $null
                    if ($i.ExecutablePath) { $exe = $i.ExecutablePath }
                    elseif ($i.'(default)') { $exe = Join-Path $i.'(default)' 'python.exe' }
                    if ($exe -and (Test-Path -LiteralPath $exe)) { return $exe }
                }
            }
        }
        $eigen = Join-Path $sync.Ziel 'python\python.exe'
        if (Test-Path -LiteralPath $eigen) { return $eigen }
        return $null
    }

    function Ollama-Pfad {
        foreach ($p in @((Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'), (Join-Path $env:ProgramFiles 'Ollama\ollama.exe'))) {
            if (Test-Path -LiteralPath $p) { return $p }
        }
        $c = Get-Command 'ollama.exe' -ErrorAction SilentlyContinue
        if ($c) { return $c.Source }
        return $null
    }

    function Ollama-Laeuft {
        try {
            $r = [Net.HttpWebRequest]::Create('http://127.0.0.1:11434/api/version')
            $r.Timeout = 2000
            $r.Proxy = $null
            $a = $r.GetResponse()
            $ok = ([int]$a.StatusCode -eq 200)
            $a.Close()
            return $ok
        } catch { return $false }
    }

    function Hat-Nvidia {
        if (Test-Path -LiteralPath (Join-Path $env:SystemRoot 'System32\nvidia-smi.exe')) { return $true }
        if (Get-Command 'nvidia-smi.exe' -ErrorAction SilentlyContinue) { return $true }
        try {
            $k = @(Get-CimInstance -ClassName Win32_VideoController -ErrorAction Stop | Where-Object { $_.Name -match 'NVIDIA' })
            return ($k.Count -gt 0)
        } catch { return $false }
    }

    function Verknuepfung([string]$lnk, [string]$ziel, [string]$argumente, [string]$ordner, [string]$icon) {
        $sh = New-Object -ComObject WScript.Shell
        $s = $sh.CreateShortcut($lnk)
        $s.TargetPath = $ziel
        $s.Arguments = $argumente
        $s.WorkingDirectory = $ordner
        if ($icon -and (Test-Path -LiteralPath $icon)) { $s.IconLocation = $icon }
        $s.Description = 'Nova - dein lokaler Assistent'
        $s.Save()
        Log ('Verknüpfung: ' + $lnk)
    }

    $tmpEntpackt = $null
    try {
        $Z = $sync.Ziel
        Log ('Nova-Setup ' + $sync.Version + ' - ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
        Log ('Ziel: ' + $Z)
        $venvPy = Join-Path $Z '.venv\Scripts\python.exe'

        # ---------------------------------------------------------- 0: Dateien
        Schritt 0
        Status 'Kopiere die Nova-Dateien …'
        $quelle = $sync.OrdnerQuelle
        if ($sync.ZipQuelle) {
            $tmpEntpackt = Join-Path $env:TEMP ('Nova-Setup-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
            Add-Type -AssemblyName System.IO.Compression.FileSystem
            [IO.Compression.ZipFile]::ExtractToDirectory($sync.ZipQuelle, $tmpEntpackt)
            $quelle = $tmpEntpackt
            if (-not (Test-Path -LiteralPath (Join-Path $quelle 'app.py'))) {
                $unter = Get-ChildItem -LiteralPath $quelle -Directory | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'app.py') } | Select-Object -First 1
                if ($unter) { $quelle = $unter.FullName }
            }
        }
        if (-not (Test-Path -LiteralPath (Join-Path $quelle 'app.py'))) { throw 'Die Nova-Dateien sind unvollständig (app.py fehlt).' }
        [void](New-Item -ItemType Directory -Force -Path $Z)
        [void](New-Item -ItemType Directory -Force -Path (Join-Path $Z 'setup'))
        Anteil 0.2
        $gleich = ([IO.Path]::GetFullPath($quelle).TrimEnd('\') -ieq [IO.Path]::GetFullPath($Z).TrimEnd('\'))
        if ($gleich) {
            Log 'Quelle und Ziel sind derselbe Ordner - es muss nichts kopiert werden.'
        } else {
            # persoenliche Dateien und grosse Ordner werden NIE ueberschrieben
            $xf = @('config.json', 'geraete.json', 'daikin.json', 'anker.json', 'stimme.json', 'ui_layout.json', 'plugins.json',
                    'claude.json', 'gemini.json', 'groq.json', 'github.json', 'tinytuya.json', 'tuya-raw.json', 'devices.json',
                    'snapshot.json', 'verbrauch.json', 'tarif.json', 'bewertungen.jsonl', 'energie.db', 'notizen.txt',
                    'install.exe', '*.log', '*.bak', '*.part')
            $xd = @('.venv', '__pycache__', 'models', 'vendor', 'bilder', 'verlauf', 'wissen', 'python', 'entwuerfe', 'anhaenge', 'berichte', '.update', '.git')
            $a = '"' + $quelle + '" "' + $Z + '" /E /R:2 /W:1 /NP /NJH /NJS /NDL /XF ' +
                 (($xf | ForEach-Object { '"' + $_ + '"' }) -join ' ') + ' /XD ' + (($xd | ForEach-Object { '"' + $_ + '"' }) -join ' ')
            $r = Starte 'robocopy.exe' $a
            if ($r.Code -ge 8) { throw ('Die Dateien ließen sich nicht kopieren (robocopy-Code ' + $r.Code + '). Ist der Zielordner schreibgeschützt?') }
            Anteil 0.7
            $qw = Join-Path $quelle 'wissen'
            if (Test-Path -LiteralPath $qw) {
                # Wissen: nur fehlende Dateien ergaenzen, eigene Notizen bleiben unangetastet
                $r = Starte 'robocopy.exe' ('"' + $qw + '" "' + (Join-Path $Z 'wissen') + '" /E /XC /XN /XO /R:2 /W:1 /NP /NJH /NJS /NDL /XD "cache" "gelernt"')
                if ($r.Code -ge 8) { throw 'Der Wissens-Ordner ließ sich nicht kopieren.' }
            }
        }
        $cfg = Join-Path $Z 'config.json'
        if (-not (Test-Path -LiteralPath $cfg)) {
            Copy-Item -LiteralPath (Join-Path $Z 'config.vorlage.json') -Destination $cfg
            Log 'config.json aus der Vorlage angelegt.'
        }
        $infoDatei = Join-Path $Z 'setup\installation.json'
        $info = @{ python_eigen = $false; python_setup = '' }
        if (Test-Path -LiteralPath $infoDatei) {
            try {
                $alt = Get-Content -LiteralPath $infoDatei -Raw -Encoding UTF8 | ConvertFrom-Json
                if ($alt.python_eigen) { $info.python_eigen = $true; $info.python_setup = [string]$alt.python_setup }
            } catch { }
        }
        Anteil 1

        # ---------------------------------------------------------- 1: Python
        Schritt 1
        $venvOk = $false
        if (Test-Path -LiteralPath $venvPy) {
            Status 'Prüfe die vorhandene Python-Umgebung …'
            try { $r = Starte $venvPy '-c "import sys; print(sys.version)"'; $venvOk = ($r.Code -eq 0) } catch { if ($_.Exception.Message -eq 'ABBRUCH') { throw } }
        }
        if ($venvOk) {
            $sync.Info[1] = 'vorhanden'
        } else {
            Status 'Suche Python 3.12 …'
            $py = Finde-Python
            if (-not $py) {
                $setup = Join-Path $Z 'setup\python-3.12.10-amd64.exe'
                if (-not (Test-Path -LiteralPath $setup)) { Laden $PYTHON_URL $setup 'Python 3.12' }
                Anteil 0.8
                Status 'Installiere Python 3.12 (unsichtbar im Hintergrund) …'
                $pyOrdner = Join-Path $Z 'python'
                $code = Starte-Setup $setup ('/quiet InstallAllUsers=0 PrependPath=0 Include_launcher=0 Include_test=0 Include_doc=0 Shortcuts=0 AssociateFiles=0 TargetDir="' + $pyOrdner + '"')
                if ($code -ne 0 -and $code -ne 3010) { throw ('Python ließ sich nicht installieren (Code ' + $code + ').') }
                $py = Finde-Python
                if (-not $py) { throw 'Python wurde installiert, aber nicht gefunden. Ein Neustart des PCs hilft meistens.' }
                if ($py.StartsWith($pyOrdner + '\', [StringComparison]::OrdinalIgnoreCase)) { $info.python_eigen = $true; $info.python_setup = $setup }
            }
            Log ('Python: ' + $py)
            Anteil 0.9
            Status 'Lege die eigene Python-Umgebung für Nova an …'
            $venv = Join-Path $Z '.venv'
            if (Test-Path -LiteralPath $venv) { Remove-Item -LiteralPath $venv -Recurse -Force }
            $r = Starte $py ('-m venv "' + $venv + '"')
            if ($r.Code -ne 0 -or -not (Test-Path -LiteralPath $venvPy)) { throw 'Die Python-Umgebung ließ sich nicht anlegen.' }
        }
        Anteil 1

        # ---------------------------------------------------------- 2: Pakete
        Schritt 2
        Status 'Aktualisiere pip …'
        [void](Starte $venvPy '-m pip install --upgrade pip --progress-bar off --no-warn-script-location' $Z)
        Status 'Installiere die Programmpakete – das dauert ein paar Minuten …'
        $sync.PipZaehler = 0
        $pipArgs = '-m pip install -r requirements.txt --progress-bar off --no-warn-script-location'
        $r = Starte $venvPy $pipArgs $Z
        if ($r.Code -ne 0) {
            Status 'Zweiter Versuch …'
            $r = Starte $venvPy $pipArgs $Z
            if ($r.Code -ne 0) { throw 'Die Programmpakete ließen sich nicht installieren. Meist hilft es, die Internetverbindung zu prüfen und es erneut zu versuchen.' }
        }
        if (Hat-Nvidia) {
            Anteil 0.98
            Status 'NVIDIA-Grafikkarte gefunden – installiere CUDA für die Spracherkennung …'
            $r = Starte $venvPy '-m pip install -r requirements-nvidia.txt --progress-bar off --no-warn-script-location' $Z
            if ($r.Code -ne 0) { Hinweis 'CUDA für die Spracherkennung fehlt – Nova versteht dich trotzdem, nur etwas langsamer (Prozessor statt Grafikkarte).' }
        }
        Anteil 1

        # ---------------------------------------------------------- 3: Ollama
        Schritt 3
        # Novas Anweisungen brauchen mind. 16k Token Kontext - sonst kuerzt Ollama sie still (Benutzervariable, kein Admin)
        $ctx = [Environment]::GetEnvironmentVariable('OLLAMA_CONTEXT_LENGTH', 'User')
        if (-not $ctx) { $ctx = [Environment]::GetEnvironmentVariable('OLLAMA_CONTEXT_LENGTH', 'Machine') }
        $ctxZahl = 0; [void][int]::TryParse([string]$ctx, [ref]$ctxZahl)
        if ($ctxZahl -lt 16384) {
            [Environment]::SetEnvironmentVariable('OLLAMA_CONTEXT_LENGTH', '16384', 'User')
            Log 'OLLAMA_CONTEXT_LENGTH auf 16384 gesetzt.'
            $ctxZahl = 16384
        }
        $env:OLLAMA_CONTEXT_LENGTH = [string]$ctxZahl
        $o = Ollama-Pfad
        if (-not $o) {
            $setup = Join-Path $env:TEMP 'OllamaSetup.exe'
            Laden $OLLAMA_URL $setup 'Ollama'
            Anteil 0.85
            Status 'Installiere Ollama (unsichtbar im Hintergrund) …'
            $code = Starte-Setup $setup '/SP- /VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
            try { Remove-Item -LiteralPath $setup -Force } catch { }
            if ($code -ne 0) { throw ('Ollama ließ sich nicht installieren (Code ' + $code + ').') }
            $o = Ollama-Pfad
            if (-not $o) { throw 'Ollama wurde installiert, aber nicht gefunden.' }
        } else {
            $sync.Info[3] = 'vorhanden'
        }
        Log ('Ollama: ' + $o)
        if (-not (Ollama-Laeuft)) {
            Anteil 0.9
            Status 'Starte Ollama …'
            $app = Join-Path (Split-Path -Parent $o) 'ollama app.exe'
            if (Test-Path -LiteralPath $app) { Start-Process -FilePath $app -WorkingDirectory (Split-Path -Parent $o) }
            else { Start-Process -FilePath $o -ArgumentList 'serve' -WindowStyle Hidden -WorkingDirectory (Split-Path -Parent $o) }
            for ($i = 0; $i -lt 60 -and -not (Ollama-Laeuft); $i++) { Start-Sleep -Seconds 1; Abbruch-Pruefen }
            if (-not (Ollama-Laeuft)) { Hinweis 'Ollama läuft noch nicht – Nova startet es beim ersten Start selbst.' }
        }
        Anteil 1

        # ---------------------------------------------------------- 4: Stimme & Spracherkennung
        Schritt 4
        Status 'Lade Stimme, Wake Word und Spracherkennung …'
        $r = Starte $venvPy 'setup_models.py' $Z
        if ($r.Code -ne 0) { Hinweis 'Nicht alle Sprachmodelle konnten geladen werden – Details im Protokoll. Ein erneuter Start des Setups lädt nur das Fehlende nach.' }
        Anteil 1

        # ---------------------------------------------------------- 5: Verknuepfungen & Deinstallation
        Schritt 5
        Status 'Lege Verknüpfungen an …'
        $pyw = Join-Path $Z '.venv\Scripts\pythonw.exe'
        $icon = Join-Path $Z 'web\jarvis.ico'
        $appArg = '"' + (Join-Path $Z 'app.py') + '"'
        Verknuepfung (Join-Path ([Environment]::GetFolderPath('Programs')) 'Nova.lnk') $pyw $appArg $Z $icon
        $desk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Nova.lnk'
        if ($sync.Desktop) { Verknuepfung $desk $pyw $appArg $Z $icon }
        $auto = Join-Path ([Environment]::GetFolderPath('Startup')) 'Nova.lnk'
        if ($sync.Autostart) { Verknuepfung $auto $pyw $appArg $Z $icon }
        elseif (Test-Path -LiteralPath $auto) { Remove-Item -LiteralPath $auto -Force; Log 'Autostart entfernt.' }
        Anteil 0.6

        Status 'Trage Nova unter »Apps« ein …'
        $info.version = $sync.Version
        $info.datum = (Get-Date -Format 'yyyy-MM-dd HH:mm')
        $info.ordner = $Z
        Set-Content -LiteralPath $infoDatei -Value ($info | ConvertTo-Json) -Encoding UTF8
        $groesse = 0
        try { $groesse = [int]((Get-ChildItem -LiteralPath $Z -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum / 1KB) } catch { }
        [void](New-Item -Path $sync.UninstKey -Force)
        $werte = @{
            DisplayName     = 'Nova'
            DisplayVersion  = $sync.Version
            Publisher       = 'Nova (lokal)'
            InstallLocation = $Z
            DisplayIcon     = $icon
            UninstallString = ('powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + (Join-Path $Z 'setup\uninstall.ps1') + '"')
        }
        foreach ($k in $werte.Keys) { Set-ItemProperty -Path $sync.UninstKey -Name $k -Value $werte[$k] }
        foreach ($k in @('NoModify', 'NoRepair')) { [void](New-ItemProperty -Path $sync.UninstKey -Name $k -Value 1 -PropertyType DWord -Force) }
        [void](New-ItemProperty -Path $sync.UninstKey -Name 'EstimatedSize' -Value $groesse -PropertyType DWord -Force)
        Anteil 1

        $sync.StartExe = $pyw
        $sync.StartArg = $appArg
        Log ''
        Log 'Installation erfolgreich abgeschlossen.'
    } catch {
        $m = $_.Exception.Message
        if ($m -eq 'ABBRUCH') { $sync.Fehler = 'Die Installation wurde abgebrochen.' }
        else {
            $sync.Fehler = $m
            Log ('FEHLER: ' + ($_ | Out-String))
        }
    } finally {
        if ($tmpEntpackt) { try { Remove-Item -LiteralPath $tmpEntpackt -Recurse -Force } catch { } }
        try { Copy-Item -LiteralPath $sync.LogDatei -Destination (Join-Path $sync.Ziel 'setup\install.log') -Force } catch { }
        $sync.Fertig = $true
    }
}

# ---------------------------------------------------------------- Oberflaeche
$AKZENT = [System.Drawing.Color]::FromArgb(79, 91, 213)   # Indigo
$TEXT   = [System.Drawing.Color]::FromArgb(38, 36, 33)
$GRAU   = [System.Drawing.Color]::FromArgb(110, 106, 100)
$LINIE  = [System.Drawing.Color]::FromArgb(229, 226, 220)
$HELL   = [System.Drawing.Color]::FromArgb(250, 249, 246)
$GRUEN  = [System.Drawing.Color]::FromArgb(46, 125, 70)
$ROT    = [System.Drawing.Color]::FromArgb(180, 50, 40)
$F      = New-Object System.Drawing.Font('Segoe UI', 9.75)
$F_FETT = New-Object System.Drawing.Font('Segoe UI Semibold', 9.75)
$F_TITEL = New-Object System.Drawing.Font('Segoe UI Semibold', 15)
$F_GROSS = New-Object System.Drawing.Font('Segoe UI Semibold', 12.5)
$F_SYM  = New-Object System.Drawing.Font('Segoe UI Symbol', 11)
$F_LOG  = New-Object System.Drawing.Font('Consolas', 8.5)

function Neu([string]$typ, [double]$x, [double]$y, [double]$b, [double]$h, $eltern) {
    $c = New-Object ('System.Windows.Forms.' + $typ)
    $c.Location = New-Object System.Drawing.Point((P $x), (P $y))
    $c.Size = New-Object System.Drawing.Size((P $b), (P $h))
    if ($c -isnot [System.Windows.Forms.Panel]) { $c.Font = $F }
    if ($eltern) { $eltern.Controls.Add($c) }
    return $c
}
function Text([string]$t, [double]$x, [double]$y, [double]$b, [double]$h, $eltern, $farbe = $null, $schrift = $null) {
    $l = Neu 'Label' $x $y $b $h $eltern
    $l.Text = $t
    $l.ForeColor = $(if ($farbe) { $farbe } else { $TEXT })
    if ($schrift) { $l.Font = $schrift }
    return $l
}
function Knopf([string]$t, [double]$x, [double]$y, [double]$b, $eltern, [bool]$primaer) {
    $k = Neu 'Button' $x $y $b 34 $eltern
    $k.Text = $t
    $k.FlatStyle = 'Flat'
    $k.FlatAppearance.BorderSize = $(if ($primaer) { 0 } else { 1 })
    $k.FlatAppearance.BorderColor = $LINIE
    $k.Cursor = [System.Windows.Forms.Cursors]::Hand
    if ($primaer) {
        $k.BackColor = $AKZENT; $k.ForeColor = [System.Drawing.Color]::White; $k.Font = $F_FETT
        $k.FlatAppearance.MouseOverBackColor = [System.Drawing.Color]::FromArgb(64, 75, 190)
    } else {
        $k.BackColor = [System.Drawing.Color]::White; $k.ForeColor = $TEXT
        $k.FlatAppearance.MouseOverBackColor = $HELL
    }
    return $k
}

$form = New-Object System.Windows.Forms.Form
$form.AutoScaleMode = 'None'
$form.Text = 'Nova einrichten'
$form.ClientSize = New-Object System.Drawing.Size((P 680), (P 500))
$form.FormBorderStyle = 'FixedSingle'
$form.MaximizeBox = $false
$form.StartPosition = 'CenterScreen'
$form.BackColor = [System.Drawing.Color]::White
$form.Font = $F
if ($iconPfad) { try { $form.Icon = New-Object System.Drawing.Icon($iconPfad) } catch { } }

# Kopf
$kopf = Neu 'Panel' 0 0 680 84 $form
$kopf.BackColor = $HELL
if ($iconPfad) {
    try {
        $bild = Neu 'PictureBox' 26 18 48 48 $kopf
        $bild.SizeMode = 'Zoom'
        $bild.Image = (New-Object System.Drawing.Icon($iconPfad, (P 48), (P 48))).ToBitmap()
    } catch { }
}
[void](Text 'Nova' 88 14 400 32 $kopf $TEXT $F_TITEL)
[void](Text ('Dein lokaler Assistent – Version ' + $VERSION) 90 47 400 22 $kopf $GRAU)
$l1 = Neu 'Panel' 0 84 680 1 $form; $l1.BackColor = $LINIE

# Fuss
$l2 = Neu 'Panel' 0 438 680 1 $form; $l2.BackColor = $LINIE
$kWeiter = Knopf 'Installieren' 516 452 140 $form $true
$kZweit  = Knopf 'Abbrechen' 396 452 110 $form $false

# ---------- Seite 1: Start
$s1 = Neu 'Panel' 0 85 680 352 $form
[void](Text 'Willkommen!' 28 18 620 28 $s1 $TEXT $F_GROSS)
[void](Text ('Dieser Assistent installiert alles, was Nova braucht – ganz ohne Befehle: Python, die nötigen ' +
    'Programmpakete, Ollama für das KI-Gehirn sowie Stimme und Spracherkennung. Je nach Internet dauert das etwa 10 bis 20 Minuten.') 28 50 624 60 $s1 $GRAU)
[void](Text 'Installationsordner' 28 118 300 22 $s1 $TEXT $F_FETT)
$tbZiel = Neu 'TextBox' 28 142 516 28 $s1
$tbZiel.Text = $standardZiel
$kDurch = Knopf 'Durchsuchen …' 552 140 100 $s1 $false
$kDurch.Height = (P 29)
$lPlatz = Text '' 28 174 624 22 $s1 $GRAU
$lVorh  = Text '' 28 198 624 40 $s1 $GRUEN
$cbDesk = Neu 'CheckBox' 28 244 400 24 $s1
$cbDesk.Text = 'Verknüpfung auf dem Desktop'
$cbDesk.Checked = $true
$cbAuto = Neu 'CheckBox' 28 270 400 24 $s1
$cbAuto.Text = 'Nova mit Windows starten'
$cbAuto.Checked = (Test-Path -LiteralPath (Join-Path ([Environment]::GetFolderPath('Startup')) 'Nova.lnk'))
[void](Text ('Das KI-Modell suchst du beim ersten Start zusammen mit Nova aus – passend zu deiner Grafikkarte.') 28 312 624 36 $s1 $GRAU)

function Ziel-Pruefen {
    $t = $tbZiel.Text.Trim()
    $lPlatz.ForeColor = $GRAU
    try {
        $wurzel = [IO.Path]::GetPathRoot($t)
        $frei = (New-Object IO.DriveInfo($wurzel)).AvailableFreeSpace / 1GB
        $lPlatz.Text = ('Benötigt etwa 8 GB (plus 3–10 GB für das KI-Modell) – frei auf {0} {1:N0} GB' -f $wurzel.TrimEnd('\'), $frei)
        if ($frei -lt 12) { $lPlatz.ForeColor = $ROT }
    } catch { $lPlatz.Text = '' }
    if ($t -and (Test-Path -LiteralPath (Join-Path $t 'app.py'))) {
        $lVorh.Text = 'Hier ist Nova schon installiert – es wird aktualisiert. Deine Einstellungen, Geräte und Notizen bleiben erhalten.'
    } else { $lVorh.Text = '' }
}
$tbZiel.Add_TextChanged({ Ziel-Pruefen })
$kDurch.Add_Click({
    $d = New-Object System.Windows.Forms.FolderBrowserDialog
    $d.Description = 'Wohin soll Nova installiert werden?'
    $d.ShowNewFolderButton = $true
    $start = $tbZiel.Text.Trim()
    while ($start -and -not (Test-Path -LiteralPath $start)) { $start = Split-Path -Parent $start }
    if ($start) { $d.SelectedPath = $start }
    if ($d.ShowDialog($form) -eq 'OK') {
        $w = $d.SelectedPath.TrimEnd('\')
        $leer = -not (Get-ChildItem -LiteralPath $d.SelectedPath -Force -ErrorAction SilentlyContinue | Select-Object -First 1)
        if (-not (Test-Path -LiteralPath (Join-Path $w 'app.py')) -and -not $leer -and ((Split-Path -Leaf $w) -notmatch 'nova')) { $w = Join-Path $w 'Nova' }
        if ($w.Length -le 2) { $w = $w + '\Nova' }
        $tbZiel.Text = $w
    }
})

# ---------- Seite 2: Fortschritt
$s2 = Neu 'Panel' 0 85 680 352 $form
$s2.Visible = $false
$lS2Titel = Text 'Nova wird installiert …' 28 18 620 28 $s2 $TEXT $F_GROSS
$lStatus = Text '' 28 50 624 22 $s2 $GRAU
$lStatus.AutoEllipsis = $true
$balken = Neu 'ProgressBar' 28 78 624 14 $s2
$balken.Maximum = 1000
$liste = Neu 'Panel' 28 108 624 190 $s2
$symbole = @(); $zeilen = @()
for ($i = 0; $i -lt $SCHRITTE.Count; $i++) {
    $sy = Text '○' 0 ($i * 30) 26 26 $liste $LINIE $F_SYM
    $zl = Text $SCHRITTE[$i].Text 28 ($i * 30 + 3) 590 24 $liste $GRAU
    $symbole += $sy; $zeilen += $zl
}
$logBox = Neu 'TextBox' 28 104 624 196 $s2
$logBox.Multiline = $true
$logBox.ReadOnly = $true
$logBox.ScrollBars = 'Vertical'
$logBox.Font = $F_LOG
$logBox.BackColor = $HELL
$logBox.MaxLength = 50000000
$logBox.Visible = $false
$lDetails = Neu 'LinkLabel' 28 312 200 22 $s2
$lDetails.Text = 'Details anzeigen'
$lDetails.LinkColor = $AKZENT
$lDetails.Add_LinkClicked({
    $logBox.Visible = -not $logBox.Visible
    $liste.Visible = -not $logBox.Visible
    $lDetails.Text = $(if ($logBox.Visible) { 'Details ausblenden' } else { 'Details anzeigen' })
    if ($logBox.Visible) { $logBox.SelectionStart = $logBox.TextLength; $logBox.ScrollToCaret() }
})

# ---------- Seite 3: Ende
$s3 = Neu 'Panel' 0 85 680 352 $form
$s3.Visible = $false
$lEndeTitel = Text '' 28 18 620 30 $s3 $TEXT $F_GROSS
$lEndeText = Text '' 28 56 624 190 $s3 $GRAU
$cbStart = Neu 'CheckBox' 28 260 400 24 $s3
$cbStart.Text = 'Nova jetzt starten'
$cbStart.Checked = $true
$lProt = Neu 'LinkLabel' 28 300 200 22 $s3
$lProt.Text = 'Protokoll öffnen'
$lProt.LinkColor = $AKZENT
$lProt.Add_LinkClicked({ try { Start-Process notepad.exe -ArgumentList ('"' + $sync.LogDatei + '"') } catch { } })

# ---------------------------------------------------------------- Ablaufsteuerung
$script:Seite = 1
$script:Laeuft = $false
$script:SchliessenNachAbbruch = $false
$script:Erfolg = $false

function Seite([int]$n) {
    $script:Seite = $n
    $s1.Visible = ($n -eq 1); $s2.Visible = ($n -eq 2); $s3.Visible = ($n -eq 3)
}

function Installation-Starten {
    $sync.Log = New-Object 'System.Collections.Concurrent.ConcurrentQueue[string]'
    $sync.Hinweise = [System.Collections.ArrayList]::Synchronized((New-Object System.Collections.ArrayList))
    $sync.Info = [hashtable]::Synchronized(@{})
    $sync.Namen = @($SCHRITTE | ForEach-Object { $_.Text })
    $sync.Schritt = -1; $sync.Anteil = 0.0; $sync.Status = 'Starte …'
    $sync.Fertig = $false; $sync.Fehler = $null; $sync.Abbruch = $false; $sync.Prozess = $null
    $sync.StartExe = $null; $sync.StartArg = $null; $sync.PipZaehler = 0
    $sync.Version = $VERSION; $sync.UninstKey = $UNINST_KEY
    $sync.ZipQuelle = $ZipQuelle; $sync.OrdnerQuelle = $OrdnerQuelle
    $sync.LogDatei = Join-Path $env:TEMP 'Nova-Setup.log'
    try { Set-Content -LiteralPath $sync.LogDatei -Value '' -Encoding UTF8 } catch { }
    $logBox.Clear()
    for ($i = 0; $i -lt $SCHRITTE.Count; $i++) {
        $symbole[$i].Text = '○'; $symbole[$i].ForeColor = $LINIE
        $zeilen[$i].Text = $SCHRITTE[$i].Text; $zeilen[$i].ForeColor = $GRAU; $zeilen[$i].Font = $F
    }
    $balken.Value = 0
    $lS2Titel.Text = 'Nova wird installiert …'
    Seite 2
    $kWeiter.Visible = $false
    $kZweit.Text = 'Abbrechen'
    $script:Laeuft = $true
    $script:SchliessenNachAbbruch = $false

    $rs = [runspacefactory]::CreateRunspace()
    $rs.ApartmentState = 'STA'
    $rs.ThreadOptions = 'ReuseThread'
    $rs.Open()
    $rs.SessionStateProxy.SetVariable('sync', $sync)
    $rs.SessionStateProxy.SetVariable('PYTHON_URL', $PYTHON_URL)
    $rs.SessionStateProxy.SetVariable('OLLAMA_URL', $OLLAMA_URL)
    $script:PS = [powershell]::Create()
    $script:PS.Runspace = $rs
    [void]$script:PS.AddScript($ARBEIT.ToString())
    $script:Handle = $script:PS.BeginInvoke()
    $timer.Start()
}

function Ende-Zeigen {
    $script:Laeuft = $false
    try { [void]$script:PS.EndInvoke($script:Handle) } catch { }
    try { $script:PS.Runspace.Close(); $script:PS.Dispose() } catch { }
    if ($script:SchliessenNachAbbruch) { $form.Close(); return }
    Seite 3
    $kWeiter.Visible = $true
    $hinweise = @($sync.Hinweise)
    if (-not $sync.Fehler) {
        $script:Erfolg = $true
        $lEndeTitel.Text = 'Fertig! Nova ist installiert.'
        $lEndeTitel.ForeColor = $GRUEN
        $t = ('Beim ersten Start begleitet dich ein kurzer Einrichtungsassistent: dein Name, das KI-Modell ' +
              '(passend zu deiner Grafikkarte), Mikrofon, Stimme, Wohnort und Smart Home.' + "`r`n`r`n" +
              'Nova findest du auf dem Desktop und im Startmenü. Entfernen kannst du es jederzeit unter ' +
              'Einstellungen > Apps > Installierte Apps.')
        if ($hinweise.Count) { $t += "`r`n`r`nHinweise:`r`n• " + ($hinweise -join "`r`n• ") }
        $lEndeText.Text = $t
        $cbStart.Visible = $true
        $kWeiter.Text = 'Fertig'
        $kZweit.Visible = $false
    } else {
        $lEndeTitel.Text = 'Das hat leider nicht geklappt.'
        $lEndeTitel.ForeColor = $ROT
        $lEndeText.Text = ($sync.Fehler + "`r`n`r`n" + 'Keine Sorge: Du kannst es einfach noch einmal versuchen. ' +
            'Was schon geladen ist, wird nicht noch einmal heruntergeladen.')
        $cbStart.Visible = $false
        $kWeiter.Text = 'Erneut versuchen'
        $kZweit.Text = 'Schließen'
        $kZweit.Visible = $true
    }
}

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 150
$timer.Add_Tick({
    $z = $null
    $neu = New-Object System.Text.StringBuilder
    while ($sync.Log.TryDequeue([ref]$z)) { [void]$neu.AppendLine($z) }
    if ($neu.Length -gt 0) { $logBox.AppendText($neu.ToString()) }
    $lStatus.Text = [string]$sync.Status
    $akt = [int]$sync.Schritt
    $summe = 0.0; $gesamt = 0.0
    for ($i = 0; $i -lt $SCHRITTE.Count; $i++) {
        $gw = $SCHRITTE[$i].Gewicht
        $gesamt += $gw
        $txt = $SCHRITTE[$i].Text
        if ($sync.Info.ContainsKey($i)) { $txt += '  (' + $sync.Info[$i] + ')' }
        if ($zeilen[$i].Text -ne $txt) { $zeilen[$i].Text = $txt }
        if ($i -lt $akt -or ($sync.Fertig -and -not $sync.Fehler)) {
            $summe += $gw
            $symbole[$i].Text = '✓'; $symbole[$i].ForeColor = $GRUEN; $zeilen[$i].ForeColor = $TEXT; $zeilen[$i].Font = $F
        } elseif ($i -eq $akt) {
            $summe += $gw * [double]$sync.Anteil
            if ($sync.Fertig -and $sync.Fehler) { $symbole[$i].Text = '✕'; $symbole[$i].ForeColor = $ROT }
            else { $symbole[$i].Text = '●'; $symbole[$i].ForeColor = $AKZENT }
            $zeilen[$i].ForeColor = $TEXT; $zeilen[$i].Font = $F_FETT
        }
    }
    $balken.Value = [int][Math]::Min(1000, [Math]::Max(0, $summe / $gesamt * 1000))
    if ($sync.Fertig) { $timer.Stop(); Ende-Zeigen }
})

function Abbrechen-Fragen {
    if ((Meldung 'Installation wirklich abbrechen?' 'Question' 'YesNo') -ne 'Yes') { return $false }
    $script:SchliessenNachAbbruch = $true
    $sync.Abbruch = $true
    $lS2Titel.Text = 'Breche ab …'
    try { if ($sync.Prozess -and -not $sync.Prozess.HasExited) { $sync.Prozess.Kill() } } catch { }
    return $true
}

$kWeiter.Add_Click({
    if ($script:Seite -eq 1) {
        $ziel = $tbZiel.Text.Trim().TrimEnd('\')
        if (-not $ziel -or -not [IO.Path]::IsPathRooted($ziel) -or $ziel -notmatch '^[A-Za-z]:\\') {
            [void](Meldung 'Bitte einen vollständigen Ordner angeben, z.B. C:\Nova' 'Warning'); return
        }
        if ($ziel.Length -le 3) { $ziel = $ziel.Substring(0, 2) + '\Nova' }
        try { $ziel = [IO.Path]::GetFullPath($ziel).TrimEnd('\') } catch { [void](Meldung 'Dieser Ordnername ist ungültig.' 'Warning'); return }
        $tbZiel.Text = $ziel
        try {
            $frei = (New-Object IO.DriveInfo([IO.Path]::GetPathRoot($ziel))).AvailableFreeSpace / 1GB
            if ($frei -lt 12) {
                if ((Meldung ('Auf dem Laufwerk sind nur noch {0:N1} GB frei. Nova braucht mit KI-Modell etwa 12–18 GB.' -f $frei + "`n`nTrotzdem fortfahren?") 'Warning' 'YesNo') -ne 'Yes') { return }
            }
        } catch { }
        # Laeuft Nova gerade aus diesem Ordner? Dann vorher beenden (sonst sind Dateien gesperrt).
        $laufend = @(Get-Process -Name python, pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($ziel + '\', [StringComparison]::OrdinalIgnoreCase) })
        if ($laufend.Count) {
            if ((Meldung 'Nova läuft gerade. Für die Aktualisierung wird es kurz beendet.' 'Information' 'OKCancel') -ne 'OK') { return }
            $laufend | ForEach-Object { try { $_.Kill() } catch { } }
            Start-Sleep -Milliseconds 800
        }
        $sync.Ziel = $ziel
        $sync.Desktop = $cbDesk.Checked
        $sync.Autostart = $cbAuto.Checked
        Installation-Starten
    } elseif ($script:Seite -eq 3) {
        if ($script:Erfolg) {
            if ($cbStart.Checked -and $sync.StartExe) {
                try { Start-Process -FilePath $sync.StartExe -ArgumentList $sync.StartArg -WorkingDirectory $sync.Ziel } catch { [void](Meldung ('Nova ließ sich nicht starten: ' + $_.Exception.Message) 'Warning') }
            }
            $form.Close()
        } else {
            Installation-Starten
        }
    }
})
$kZweit.Add_Click({
    if ($script:Laeuft) { [void](Abbrechen-Fragen) } else { $form.Close() }
})
$form.Add_FormClosing({
    param($sender, $e)
    if ($script:Laeuft) {
        $e.Cancel = $true
        if (-not $script:SchliessenNachAbbruch) { [void](Abbrechen-Fragen) }
    }
})

Ziel-Pruefen
$form.Add_Shown({ $form.Activate(); $kWeiter.Focus() })
[void]$form.ShowDialog()
