@echo off
REM ============================================================
REM  Student Insight - turn ON automatic weekly report submission
REM  Double-click this file once. It registers a Windows scheduled
REM  task that runs scripts\send_reports.py every week.
REM
REM  Change the day / time below if you want (MON TUE WED THU FRI SAT SUN).
REM ============================================================

set TASKNAME=StudentInsightWeeklyReports
set RUNDAY=MON
set RUNTIME=08:00

cd /d "%~dp0"

if not exist venv\Scripts\python.exe (
    echo.
    echo [!] Virtual environment not found. Set up the project first ^(see README^).
    echo.
    pause
    exit /b
)

schtasks /Create /TN "%TASKNAME%" /SC WEEKLY /D %RUNDAY% /ST %RUNTIME% /F ^
  /TR "\"%~dp0venv\Scripts\python.exe\" \"%~dp0scripts\send_reports.py\""

if errorlevel 1 (
    echo.
    echo [!] Could not create the scheduled task. Try right-click ^> Run as administrator.
    echo.
    pause
    exit /b
)

echo.
echo Done. Reports will be generated and submitted every %RUNDAY% at %RUNTIME%.
echo.
echo  - The computer must be ON at that time ^(a missed run is not repeated^).
echo  - Reports are saved to reports\outbox\ every time.
echo  - E-mails go out only if data\smtp.json and data\recipients.json are set up.
echo.
echo To switch this off later, double-click unschedule_reports.bat
echo To test right now without waiting:  schtasks /Run /TN %TASKNAME%
echo.
pause
