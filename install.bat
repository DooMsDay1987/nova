@echo off
chcp 65001 >nul
cd /d "%~dp0"
title J.A.R.V.I.S. Installation
echo.
echo  ===  J.A.R.V.I.S. Installation  ===
echo.

set "PY="
py -3.12 --version >nul 2>&1 && set "PY=py -3.12"
if not defined PY py -3.11 --version >nul 2>&1 && set "PY=py -3.11"
if not defined PY (
  echo  Python 3.12 oder 3.11 wurde nicht gefunden.
  echo  Bitte von https://www.python.org/downloads/ installieren
  echo  und beim Installieren "Add python.exe to PATH" anhaken.
  pause
  exit /b 1
)
echo  Verwende %PY%

if not exist ".venv" (
  echo  Erstelle virtuelle Umgebung ...
  %PY% -m venv .venv || goto :fehler
)
call ".venv\Scripts\activate.bat"

echo  Installiere Pakete (das dauert ein paar Minuten) ...
python -m pip install --upgrade pip >nul
pip install -r requirements.txt || goto :fehler
where nvidia-smi >nul 2>&1 && (
  echo  NVIDIA-Grafikkarte gefunden - installiere CUDA fuer die Spracherkennung ...
  pip install -r requirements-nvidia.txt
)
if not exist "config.json" copy "config.vorlage.json" "config.json" >nul

echo.
echo  Lade Modelle ...
python setup_models.py || goto :fehler

echo.
echo  Fertig! Starte Jarvis jetzt mit start.bat
echo.
pause
exit /b 0

:fehler
echo.
echo  Bei der Installation ist ein Fehler aufgetreten. Siehe Meldungen oben.
pause
exit /b 1
