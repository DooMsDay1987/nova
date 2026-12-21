@echo off
chcp 65001 >nul
cd /d "%~dp0"
title J.A.R.V.I.S. GPU-Test
echo  GPU-Test laeuft (ca. 1 Minute) ...
call :main > "%~dp0gpu_test_log.txt" 2>&1
echo  Fertig.
timeout /t 3 >nul
exit /b 0

:main
nvidia-smi --query-gpu=name,pstate,clocks.gr,clocks.mem,power.draw,power.limit,temperature.gpu,utilization.gpu,memory.used --format=csv
ollama ps
echo --- Lauf 1 ---
ollama run qwen3:8b "Erzaehl mir in drei Saetzen etwas ueber Ostfriesland. /no_think" --verbose
echo --- Lauf 2 ---
start /b cmd /c "timeout /t 4 >nul & nvidia-smi --query-gpu=pstate,clocks.gr,clocks.mem,power.draw,utilization.gpu,memory.used --format=csv"
ollama run qwen3:8b "Nenne zehn Staedte in Niedersachsen mit je einem Satz. /no_think" --verbose
echo --- Drosselung ---
nvidia-smi -q -d PERFORMANCE
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv
tasklist /fi "imagename eq 3DMark*"
echo === ENDE ===
exit /b 0
