@echo off
setlocal
title Brabant in Beeld
pushd "%~dp0" || exit /b 1
set "PYTHON_EXE=.venv\Scripts\python.exe"

if exist "%PYTHON_EXE%" goto dependencies
echo Eerste keer opstarten: de Python-omgeving wordt aangemaakt...
py -3.11 --version >nul 2>&1
if errorlevel 1 (
    python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
    if errorlevel 1 goto python_missing
    python -m venv .venv
) else (
    py -3.11 -m venv .venv
)
if errorlevel 1 goto setup_failed

:dependencies
echo Brabant in Beeld wordt gestart...
"%PYTHON_EXE%" -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto setup_failed

curl.exe -fsS --max-time 2 http://127.0.0.1:11434/api/version >nul 2>&1
if errorlevel 1 (
    if exist "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe" (
        start "" "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe"
    ) else (
        echo Start Ollama om de AI-assistent te gebruiken.
    )
)

echo Laat dit venster open. Druk op Ctrl+C om het dashboard te stoppen.
"%PYTHON_EXE%" -m streamlit run app.py --server.address=127.0.0.1 --browser.serverAddress=localhost --server.headless=false --browser.gatherUsageStats=false
if errorlevel 1 goto failed
popd
exit /b 0

:python_missing
echo Installeer Python 3.11 en kies 'Add Python to PATH'. Open dit bestand daarna opnieuw.
goto failed

:setup_failed
echo Controleer je Python-installatie en internetverbinding en probeer het opnieuw.

:failed
pause
popd
exit /b 1
