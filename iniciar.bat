@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Primero ejecuta preparar.bat
  pause
  exit /b 1
)
echo KrizDent se abre en http://localhost:5000
echo Para apagarlo, cierra esta ventana.
start "" /min cmd /c "timeout /t 4 /nobreak >nul & start http://localhost:5000"
.venv\Scripts\python app.py
pause
