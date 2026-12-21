# Baut aus dem Nova-Ordner eine einzelne Datei "install.exe" (mit dem in Windows eingebauten C#-Compiler).
# Persoenliches (Einstellungen, Zugangsdaten, Notizen, Verlauf, Bilder) kommt NICHT mit hinein.
$ErrorActionPreference = 'Stop'
$wurzel = Split-Path -Parent $PSScriptRoot
$ziel = Join-Path $wurzel 'install.exe'
$bau = Join-Path $env:TEMP 'jarvis_bau'

Write-Host ''
Write-Host '  ===  install.exe bauen  ===' -ForegroundColor Cyan
Write-Host ''

$vDatei = Join-Path $wurzel 'VERSION'
if (-not (Test-Path -LiteralPath $vDatei)) { throw 'Die Datei VERSION fehlt im Nova-Ordner.' }
$version = ([IO.File]::ReadAllText($vDatei)).Trim()
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw ('In VERSION steht keine gueltige Versionsnummer: ' + $version) }
Write-Host ('  Version ' + $version)

$csc = Join-Path $env:SystemRoot 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $csc)) { $csc = Join-Path $env:SystemRoot 'Microsoft.NET\Framework\v4.0.30319\csc.exe' }
if (-not (Test-Path -LiteralPath $csc)) { throw 'Der C#-Compiler von .NET 4 wurde nicht gefunden (ist in jedem Windows 10/11 enthalten).' }

if (Test-Path -LiteralPath $bau) { Remove-Item -LiteralPath $bau -Recurse -Force }
[void](New-Item -ItemType Directory -Path $bau)

# ---- Dateien auswaehlen (Positivliste)
$ordnerAus = @('.venv', '__pycache__', 'models', 'vendor', 'bilder', 'verlauf', 'python', 'cache', 'gelernt', '.git',
               '.update', 'entwuerfe', 'anhaenge', 'ergebnisse', '.ui_versionen')
$dateiAus = @('config.json', 'geraete.json', 'daikin.json', 'anker.json', 'stimme.json', 'ui_layout.json', 'plugins.json',
              'claude.json', 'gemini.json', 'groq.json', 'github.json', 'tinytuya.json', 'tuya-raw.json', 'devices.json',
              'snapshot.json', 'verbrauch.json', 'tarif.json', 'notizen.txt', 'jarvis.log',
              'installation.json', 'gpu_test_log.txt', 'update_log.txt', 'install.exe', 'Jarvis-Einrichtung.exe')
$endungen = @('.py', '.bat', '.cmd', '.ps1', '.txt', '.md', '.json', '.html', '.js', '.css', '.ico', '.png', '.svg')

$liste = @()
foreach ($d in Get-ChildItem -LiteralPath $wurzel -Recurse -File -Force) {
    $rel = $d.FullName.Substring($wurzel.Length + 1)
    $teile = $rel -split '\\'
    if ($teile.Count -gt 1 -and @($teile[0..($teile.Count - 2)] | Where-Object { $ordnerAus -contains $_ }).Count) { continue }
    if ($dateiAus -contains $d.Name) { continue }
    if ($endungen -notcontains $d.Extension.ToLower() -and $d.Name -ne 'VERSION') { continue }
    if ($teile[0] -eq 'wissen' -and $d.Name.StartsWith('_')) { continue }   # persoenliche Wissensdateien
    if ($teile[0] -eq 'setup' -and $d.Extension -eq '.log') { continue }
    $liste += , @($d.FullName, $rel)
}
Write-Host ('  {0} Dateien werden verpackt …' -f $liste.Count)

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zipPfad = Join-Path $bau 'jarvis.zip'
$zip = [IO.Compression.ZipFile]::Open($zipPfad, 'Create')
try {
    foreach ($e in $liste) {
        [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $e[0], 'jarvis/' + ($e[1] -replace '\\', '/'), 'Optimal')
    }
} finally { $zip.Dispose() }

Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Jarvis-Setup.ps1') -Destination $bau
Copy-Item -LiteralPath (Join-Path $wurzel 'web\jarvis.ico') -Destination $bau

# ---- Startprogramm uebersetzen; Setup, ZIP und Symbol stecken als Ressourcen darin
$versionCs = Join-Path $bau 'version.cs'
[IO.File]::WriteAllText($versionCs, ('[assembly: System.Reflection.AssemblyVersion("' + $version + '.0")]' + "`r`n" +
    '[assembly: System.Reflection.AssemblyFileVersion("' + $version + '.0")]' + "`r`n" +
    '[assembly: System.Reflection.AssemblyInformationalVersion("' + $version + '")]' + "`r`n"), (New-Object Text.UTF8Encoding($false)))
# (erst in den Bau-Ordner, dann verschieben - so stoeren Leerzeichen im Zielpfad nicht)
$bauZiel = Join-Path $bau 'install.exe'
if (Test-Path -LiteralPath $ziel) { Remove-Item -LiteralPath $ziel -Force }
Write-Host '  Baue die EXE …'
$argumente = @('/nologo', '/target:winexe', '/optimize+', '/platform:anycpu',
    ('/out:' + $bauZiel),
    ('/win32icon:' + (Join-Path $bau 'jarvis.ico')),
    ('/win32manifest:' + (Join-Path $PSScriptRoot 'install_starter.manifest')),
    ('/resource:' + (Join-Path $bau 'jarvis.zip') + ',jarvis.zip'),
    ('/resource:' + (Join-Path $bau 'Jarvis-Setup.ps1') + ',Jarvis-Setup.ps1'),
    ('/resource:' + (Join-Path $bau 'jarvis.ico') + ',jarvis.ico'),
    '/reference:System.Windows.Forms.dll',
    (Join-Path $PSScriptRoot 'install_starter.cs'), $versionCs)
$ErrorActionPreference = 'Continue'   # Compiler-Meldungen sollen nicht als PowerShell-Fehler abbrechen
$ausgabe = & $csc @argumente 2>&1
$cscCode = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($cscCode -ne 0 -or -not (Test-Path -LiteralPath $bauZiel)) {
    $ausgabe | ForEach-Object { Write-Host ('  ' + $_) }
    throw ('Die EXE liess sich nicht bauen (Code ' + $cscCode + ').')
}
Move-Item -LiteralPath $bauZiel -Destination $ziel -Force
Remove-Item -LiteralPath $bau -Recurse -Force -ErrorAction SilentlyContinue

$mb = (Get-Item -LiteralPath $ziel).Length / 1MB
Write-Host ''
Write-Host ('  Fertig: {0}  (Version {1}, {2:N1} MB)' -f $ziel, $version, $mb) -ForegroundColor Green
Write-Host '  Diese eine Datei reicht - Doppelklick, und das Setup-Fenster erscheint.'
Write-Host '  Nova aktualisiert sich danach selbst ueber GitHub.'
Write-Host ''
