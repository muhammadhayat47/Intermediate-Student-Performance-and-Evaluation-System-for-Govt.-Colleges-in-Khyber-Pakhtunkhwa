@echo off
REM ============================================================
REM  Student Insight - take a screenshot of every page
REM  Double-click this file. Close the normal app window first.
REM  Pictures are saved in:  thesis\screenshots\
REM ============================================================

cd /d "%~dp0"

if not exist venv\Scripts\activate.bat (
    echo.
    echo [!] Virtual environment not found. Set the project up first.
    echo.
    pause
    exit /b
)

call venv\Scripts\activate.bat

python -c "import playwright" 2>nul
if errorlevel 1 (
    echo Installing the screenshot tool ^(only needed once^)...
    python -m pip install playwright
)

python scripts\take_screenshots.py %*
echo.
pause
