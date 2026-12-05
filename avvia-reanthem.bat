@echo off
rem Re-Anthem - avvio con un clic
title Re-Anthem server
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo Python non trovato. Installalo da https://www.python.org/ e riprova.
  pause
  exit /b 1
)

if not exist config.json (
  echo Prima configurazione: creo config.json
  python -m reanthem --write-default-config
)

if not exist data\certs\server.crt (
  echo Certificati TLS assenti: li creo ora.
  python -c "import cryptography" 2>nul || python -m pip install --quiet cryptography
  python tools\tls_kit.py crea --config
)

echo.
echo  Re-Anthem in avvio.  Pannello: http://127.0.0.1:8080/admin
echo  Per fermarlo chiudi questa finestra o premi Ctrl+C.
echo.
python -m reanthem
pause
