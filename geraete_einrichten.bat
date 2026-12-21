@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Jarvis - Smart Home einrichten
if not exist ".venv\Scripts\activate.bat" (
  echo Bitte zuerst install.bat ausfuehren.
  pause
  exit /b 1
)
call ".venv\Scripts\activate.bat"
echo  Installiere Smart-Home-Pakete ...
pip install -q python-kasa tinytuya
echo.
python setup_geraete.py
echo.
pause
