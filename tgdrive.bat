@echo off
REM Пульт TG Drive RE — обёртка для Windows.
REM Использует .venv приложения, иначе системный python.
setlocal
cd /d "%~dp0"
set "PY=python"
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
"%PY%" "%~dp0tgdrive.py" %*
endlocal
