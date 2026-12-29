@echo off
REM Daily runner wrapper for Windows Task Scheduler
cd /d "%~dp0\.."
if not exist "output\logs" mkdir "output\logs"
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd"') do set TODAY=%%i
python main.py run >> "output\logs\run_%TODAY%.log" 2>&1
