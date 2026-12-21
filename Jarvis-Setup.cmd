@echo off
rem Nova einrichten - einfach doppelklicken. Es oeffnet sich ein Fenster, das alles erledigt.
cd /d "%~dp0"
set "PS1=%~dp0setup\Jarvis-Setup.ps1"
if not exist "%PS1%" set "PS1=%~dp0Jarvis-Setup.ps1"
if not exist "%PS1%" (
  echo Jarvis-Setup.ps1 wurde nicht gefunden. Bitte das ZIP vollstaendig entpacken.
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File "%PS1%"
