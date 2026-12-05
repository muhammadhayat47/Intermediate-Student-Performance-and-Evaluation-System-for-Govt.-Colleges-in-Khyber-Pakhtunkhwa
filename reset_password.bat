@echo off
REM ============================================================
REM  Student Insight - reset a forgotten password
REM  Double-click this file, type the account's email, then type
REM  the new password twice (it stays hidden while you type).
REM ============================================================

cd /d "%~dp0"

if not exist venv\Scripts\activate.bat (
    echo.
    echo [!] Virtual environment not found. Run start.bat's setup steps first.
    echo.
    pause
    exit /b
)

call venv\Scripts\activate.bat
python reset_password.py
echo.
pause
