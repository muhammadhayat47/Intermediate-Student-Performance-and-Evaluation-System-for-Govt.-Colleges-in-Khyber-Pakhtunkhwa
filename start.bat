@echo off
REM ============================================================
REM  Student Insight - one-click launcher
REM  Double-click this file to start the server and open the
REM  dashboard in your browser automatically.
REM ============================================================

cd /d "%~dp0"

if not exist venv\Scripts\activate.bat (
    echo.
    echo [!] Virtual environment not found.
    echo     Run these commands once first, then try this file again:
    echo.
    echo       python -m venv venv
    echo       venv\Scripts\activate
    echo       pip install -r requirements.txt
    echo.
    pause
    exit /b
)

echo Starting Student Insight server...
start "Student Insight Server - keep this window open" cmd /k "call venv\Scripts\activate.bat && python app\backend\app.py"

echo Waiting for the server to start...
timeout /t 4 /nobreak >nul

echo Opening dashboard in your browser...
start "" http://127.0.0.1:5000

echo.
echo Done. The server is running in the other window titled
echo "Student Insight Server" - keep that window open while you
echo use the dashboard. Close it when you're finished.
echo.
pause
