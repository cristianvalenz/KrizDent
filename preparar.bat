@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Preparando Python. La primera vez tarda unos minutos...
  py -3 -m venv .venv 2>nul || python -m venv .venv || goto error
)
.venv\Scripts\python -m pip install -q --disable-pip-version-check -r requirements.txt || goto error
.venv\Scripts\python preparar_base.py --demo || goto error
if not defined KRIZDENT_SIN_PAUSA pause
exit /b 0
:error
echo.
echo No se pudo terminar. Copia el mensaje de arriba para revisarlo.
if not defined KRIZDENT_SIN_PAUSA pause
exit /b 1
