@echo off
rem Baut install.exe (eine einzige Datei zum Weitergeben). Ohne persoenliche Daten.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0baue_exe.ps1"
if errorlevel 1 echo. & echo  Beim Bauen ist ein Fehler aufgetreten - siehe oben.
pause
