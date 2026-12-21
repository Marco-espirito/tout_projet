@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Environnement Python introuvable.
  echo Consultez README.md pour installer les dependances.
  pause
  exit /b 1
)

echo Demarrage de SuperData Atelier...
".venv\Scripts\python.exe" -m streamlit run app.py

