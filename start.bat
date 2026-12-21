@echo off
chcp 65001 >nul
cd /d "%~dp0"
title J.A.R.V.I.S.
if not exist ".venv\Scripts\activate.bat" (
  echo Bitte zuerst install.bat ausfuehren.
  pause
  exit /b 1
)
call ".venv\Scripts\activate.bat"
python app.py %*
if errorlevel 1 pause
