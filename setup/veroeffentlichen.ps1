# Neue Nova-Version veroeffentlichen: Versionsnummer hochzaehlen, install.exe bauen, einchecken, Tag setzen, auf GitHub laden.
# Danach holen sich alle Novas das Update selbst (beim Start oder spaetestens nach 12 Stunden).
#
#   powershell -ExecutionPolicy Bypass -File setup\veroeffentlichen.ps1 -Text "Was sich geaendert hat"
#   ... -Stufe minor   (1.0.7 -> 1.1.0)      ... -Stufe major   (1.4.2 -> 2.0.0)      Standard: patch (1.0.1 -> 1.0.2)
param(
    [Parameter(Mandatory = $true)][string]$Text,
    [ValidateSet('patch', 'minor', 'major')][string]$Stufe = 'patch'
)
$ErrorActionPreference = 'Stop'
$wurzel = Split-Path -Parent $PSScriptRoot
$git = Join-Path $env:ProgramFiles 'Git\cmd\git.exe'
if (-not (Test-Path -LiteralPath $git)) { $git = 'git' }
$utf8 = New-Object Text.UTF8Encoding($false)

function Git([string[]]$argumente) {
    # git schreibt Hinweise auf stderr - das ist kein Fehler; entscheidend ist nur der Rueckgabewert
    $vorher = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    & $git -C $wurzel @argumente 2>&1 | ForEach-Object { Write-Host ('  ' + $_) }
    $code = $LASTEXITCODE; $ErrorActionPreference = $vorher
    if ($code -ne 0) { throw ('git ' + ($argumente -join ' ') + ' ist fehlgeschlagen (Code ' + $code + ').') }
}

$Text = $Text.Trim()
if (-not $Text) { throw 'Bitte mit -Text kurz beschreiben, was sich geaendert hat.' }

# 1) Versionsnummer hochzaehlen
$vDatei = Join-Path $wurzel 'VERSION'
$alt = ([IO.File]::ReadAllText($vDatei)).Trim()
if ($alt -notmatch '^(\d+)\.(\d+)\.(\d+)$') { throw ('In VERSION steht keine gueltige Versionsnummer: ' + $alt) }
$ma = [int]$Matches[1]; $mi = [int]$Matches[2]; $pa = [int]$Matches[3]
switch ($Stufe) {
    'major' { $ma++; $mi = 0; $pa = 0 }
    'minor' { $mi++; $pa = 0 }
    default { $pa++ }
}
$neu = '{0}.{1}.{2}' -f $ma, $mi, $pa
$vorhanden = & $git -C $wurzel tag --list ('v' + $neu)
if ($vorhanden) { throw ('Die Version ' + $neu + ' gibt es schon (Tag v' + $neu + ').') }
Write-Host ''
Write-Host ('  ===  Nova ' + $alt + '  ->  ' + $neu + '  ===') -ForegroundColor Cyan
[IO.File]::WriteAllText($vDatei, $neu + "`r`n", $utf8)

# 2) install.exe mit der neuen Nummer bauen, 3) einchecken und Tag setzen
#    Geht hier etwas schief, wird die Nummer zurueckgesetzt - es ist dann nichts veroeffentlicht.
$nachricht = Join-Path $env:TEMP 'nova_commit.txt'
try {
    & (Join-Path $PSScriptRoot 'baue_exe.ps1')
    [IO.File]::WriteAllText($nachricht, ('Version ' + $neu + ': ' + $Text + "`n"), $utf8)
    Git @('add', '-A')
    Git @('commit', '-q', '-F', $nachricht)
} catch {
    [IO.File]::WriteAllText($vDatei, $alt + "`r`n", $utf8)
    & $git -C $wurzel reset -q 2>$null
    Write-Host ('  Abgebrochen - Version bleibt ' + $alt + ', nichts hochgeladen.') -ForegroundColor Red
    throw
} finally {
    Remove-Item -LiteralPath $nachricht -Force -ErrorAction SilentlyContinue
}
Git @('tag', '-a', ('v' + $neu), '-m', ('Version ' + $neu))

# 4) hochladen (schlaegt das fehl: spaeter einfach  git push origin main --follow-tags  ausfuehren)
Git @('push', 'origin', 'main')
Git @('push', 'origin', ('v' + $neu))
Write-Host ''
Write-Host ('  Nova ' + $neu + ' ist auf GitHub. Alle Novas holen sich das Update beim Start oder spaetestens nach 12 Stunden.') -ForegroundColor Green
Write-Host ''
