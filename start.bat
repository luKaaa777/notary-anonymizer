@echo off
rem Starts the app on Windows and opens the browser.
chcp 65001 >nul
cd /d "%~dp0"
title Anonimizare documente notariale
set PYTHONUTF8=1

py -3 -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>nul
if errorlevel 1 goto nopython
if exist .venv\gata goto run

echo Prima pornire: se instalează componentele. Poate dura câteva minute.
py -3 -m venv .venv
if errorlevel 1 goto failed
.venv\Scripts\python -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
type nul > .venv\gata

:run
.venv\Scripts\python -m app.main
if errorlevel 1 pause
exit /b

:nopython
echo Este necesar Python 3.12 sau mai nou. Îl puteți descărca de la python.org
pause
exit /b 1

:failed
echo Instalarea nu a reușit. Verificați conexiunea la internet și încercați din nou.
pause
exit /b 1
