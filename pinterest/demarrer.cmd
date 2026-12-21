@echo off
cd /d "%~dp0"
call npm.cmd run build
if errorlevel 1 (
  echo La compilation a echoue. Verifiez que npm install a ete execute.
  pause
  exit /b 1
)
echo Ouvrez http://127.0.0.1:3001 dans votre navigateur.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/start-local.ps1
pause
