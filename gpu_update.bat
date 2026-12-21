@echo off
chcp 65001 >nul
cd /d "%~dp0"
title J.A.R.V.I.S. GPU-Update
echo.
echo  ===  J.A.R.V.I.S. Update fuer RTX 5060 Ti  ===
echo  Das dauert einige Minuten (ca. 11 GB Download). Fenster bitte offen lassen.
echo  Protokoll: update_log.txt
echo.
call :main > "%~dp0update_log.txt" 2>&1
type "%~dp0update_log.txt"
echo.
echo  Fertig. Starte Jarvis jetzt mit start.bat
pause
exit /b 0

:main
echo [1/5] Ollama aktualisieren
winget upgrade --id Ollama.Ollama -e --silent --accept-source-agreements --accept-package-agreements
echo.

echo [2/5] AMD-Einstellung OLLAMA_VULKAN entfernen (falls vorhanden)
reg query HKCU\Environment /v OLLAMA_VULKAN >nul 2>&1 && (reg delete HKCU\Environment /v OLLAMA_VULKAN /f & echo   entfernt) || echo   nicht gesetzt
set OLLAMA_VULKAN=
echo.

echo [3/5] Ollama starten und Coding-Modell laden
ollama list >nul 2>&1
if errorlevel 1 (
  if exist "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe" start "" "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe"
  timeout /t 10 /nobreak >nul
)
ollama --version
ollama pull qwen2.5-coder:14b
ollama pull qwen3:8b
echo.

echo [4/5] Python-Pakete (CUDA fuer Whisper) und Modelle
if not exist ".venv\Scripts\activate.bat" (
  echo   FEHLER: .venv fehlt - bitte install.bat ausfuehren
  exit /b 1
)
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
pip install -r requirements.txt
python setup_models.py
echo.

echo [5/5] Test
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
ollama run qwen3:8b "Sag nur: Hallo" --verbose
ollama ps
python -c "import ctranslate2; print('CUDA-Geraete fuer Whisper:', ctranslate2.get_cuda_device_count())"
echo === ENDE ===
exit /b 0
