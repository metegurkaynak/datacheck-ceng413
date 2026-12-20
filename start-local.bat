@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" --version >nul 2>&1
if errorlevel 1 (
    py -3.13 --version >nul 2>&1
    if errorlevel 1 (
        py -3.12 -m venv .venv
    ) else (
        py -3.13 -m venv .venv
    )
    if errorlevel 1 goto failed
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed
set "DJANGO_DEBUG=1"
set "DATABASE_URL="
if not defined DJANGO_SECRET_KEY (
    for /f "delims=" %%K in ('.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"') do set "DJANGO_SECRET_KEY=%%K"
)
if not defined DATACHECK_EDITOR_KEY (
    for /f "delims=" %%K in ('.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(24))"') do (
        set "DATACHECK_EDITOR_KEY=%%K"
        echo Temporary local DATACHECK_EDITOR_KEY: %%K
    )
)
if not defined DATACHECK_EVIDENCE_KEY (
    for /f "delims=" %%K in ('.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(24))"') do (
        set "DATACHECK_EVIDENCE_KEY=%%K"
        echo Temporary local DATACHECK_EVIDENCE_KEY: %%K
    )
)
if not defined DATACHECK_TRASH_KEY (
    for /f "delims=" %%K in ('.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(24))"') do (
        set "DATACHECK_TRASH_KEY=%%K"
        echo Temporary local DATACHECK_TRASH_KEY: %%K
    )
)
if not defined DATACHECK_EVIDENCE_KEY (
    for /f "delims=" %%K in ('.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(24))"') do (
        set "DATACHECK_EVIDENCE_KEY=%%K"
        echo Temporary local DATACHECK_EVIDENCE_KEY: %%K
    )
)
set "SEED_DEMO=0"
if not exist "var\db.sqlite3" set "SEED_DEMO=1"
.venv\Scripts\python.exe manage.py migrate --noinput
if errorlevel 1 goto failed
if "%SEED_DEMO%"=="1" .venv\Scripts\python.exe manage.py seed_demo
if errorlevel 1 goto failed
echo.
echo DataCheck: http://127.0.0.1:8000/
echo Keep this window open. Press Ctrl+C to stop.
.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --noreload
exit /b %errorlevel%
:failed
echo.
echo Startup failed. Read QUICKSTART.md and check the error above.
pause
exit /b 1
