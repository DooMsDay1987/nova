# Nova entfernen - wird ueber Einstellungen > Apps > Installierte Apps > Nova > Deinstallieren aufgerufen.
param([string]$Ordner = '')
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
$UNINST_KEY = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Nova'

function Meldung([string]$text, [string]$art = 'Information', [string]$knoepfe = 'OK') {
    return [System.Windows.Forms.MessageBox]::Show($text, 'Nova entfernen',
        [System.Windows.Forms.MessageBoxButtons]::$knoepfe, [System.Windows.Forms.MessageBoxIcon]::$art)
}

if (-not $Ordner) { $Ordner = Split-Path -Parent $PSScriptRoot }
$Ordner = [IO.Path]::GetFullPath($Ordner).TrimEnd('\')

# Aus dem Temp-Ordner weiterlaufen, damit der Nova-Ordner komplett geloescht werden kann
if ($PSScriptRoot.StartsWith($Ordner + '\', [StringComparison]::OrdinalIgnoreCase)) {
    $tmp = Join-Path $env:TEMP 'Nova-Deinstallation.ps1'
    Copy-Item -LiteralPath $PSCommandPath -Destination $tmp -Force
    Start-Process -FilePath 'powershell.exe' -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $tmp + '" -Ordner "' + $Ordner + '"')
    exit 0
}

# Sicherheitsnetz: nur einen echten Nova-Ordner loeschen
if (-not (Test-Path -LiteralPath (Join-Path $Ordner 'app.py')) -or -not (Test-Path -LiteralPath (Join-Path $Ordner 'setup\installation.json'))) {
    [void](Meldung ('In ' + $Ordner + ' wurde keine vom Setup angelegte Nova-Installation gefunden. Es wird nichts gelöscht.') 'Warning')
    Remove-Item -Path $UNINST_KEY -Recurse -Force -ErrorAction SilentlyContinue
    exit 1
}

$frage = ('Nova wirklich entfernen?' + "`n`n" +
    'Gelöscht wird der komplette Ordner mit Programm, Einstellungen, Notizen und gemalten Bildern:' + "`n" + $Ordner + "`n`n" +
    'Ollama und die KI-Modelle bleiben erhalten. Die kannst du bei Bedarf separat unter Einstellungen > Apps entfernen.')
if ((Meldung $frage 'Question' 'YesNo') -ne 'Yes') { exit 0 }

# 1) Nova beenden
Get-Process -Name python, pythonw -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -and $_.Path.StartsWith($Ordner + '\', [StringComparison]::OrdinalIgnoreCase) } |
    ForEach-Object { try { $_.Kill() } catch { } }
Start-Sleep -Milliseconds 800

# 2) Verknuepfungen entfernen - nur solche, die wirklich auf diesen Ordner zeigen
$sh = New-Object -ComObject WScript.Shell
foreach ($ort in @('Desktop', 'Programs', 'Startup')) {
    $lnk = Join-Path ([Environment]::GetFolderPath($ort)) 'Nova.lnk'
    if (Test-Path -LiteralPath $lnk) {
        try {
            $ziel = $sh.CreateShortcut($lnk).TargetPath
            if ($ziel -and $ziel.StartsWith($Ordner + '\', [StringComparison]::OrdinalIgnoreCase)) { Remove-Item -LiteralPath $lnk -Force }
        } catch { }
    }
}

# 3) Das vom Setup mitgebrachte Python wieder abmelden
try {
    $info = Get-Content -LiteralPath (Join-Path $Ordner 'setup\installation.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($info.python_eigen -and $info.python_setup -and (Test-Path -LiteralPath $info.python_setup)) {
        $p = Start-Process -FilePath $info.python_setup -ArgumentList '/quiet /uninstall' -PassThru
        $p.WaitForExit()
    }
} catch { }

# 4) Ordner loeschen (ein paar Versuche, falls noch etwas kurz gesperrt ist)
$ok = $false
for ($i = 0; $i -lt 5 -and -not $ok; $i++) {
    try { Remove-Item -LiteralPath $Ordner -Recurse -Force; $ok = $true } catch { Start-Sleep -Seconds 2 }
}
Remove-Item -Path $UNINST_KEY -Recurse -Force -ErrorAction SilentlyContinue

if ($ok) {
    [void](Meldung 'Nova wurde entfernt.')
} else {
    [void](Meldung ('Fast fertig - ein paar Dateien waren noch gesperrt. Lösche den Ordner bitte nach einem Neustart von Hand:' + "`n" + $Ordner) 'Warning')
}
