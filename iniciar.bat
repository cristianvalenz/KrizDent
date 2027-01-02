@echo off
chcp 65001 >nul
cd /d "%~dp0"
title KrizDent
if not exist .venv\Scripts\python.exe (
  echo Primero ejecuta preparar.bat
  pause
  exit /b 1
)
rem Si ya estaba encendido, solo abre el navegador.
.venv\Scripts\python abrir_navegador.py --ya && exit /b 0
.venv\Scripts\python respaldar.py --si-hace-falta
echo Encendiendo KrizDent. El navegador se abre solo en unos segundos.
echo.
echo NO CIERRES ESTA VENTANA mientras lo uses: al cerrarla, KrizDent se apaga.
echo Dirección: http://localhost:5000
echo.
start "" /b .venv\Scripts\python abrir_navegador.py
.venv\Scripts\python app.py
echo.
echo KrizDent se apagó. Si no lo cerraste tú, copia el mensaje de arriba.
pause
