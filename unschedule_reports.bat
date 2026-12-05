@echo off
REM Turns OFF the automatic weekly report submission created by schedule_reports.bat

schtasks /Delete /TN "StudentInsightWeeklyReports" /F

echo.
echo Automatic weekly report submission is now OFF.
echo ^(You can still send reports any time from the dashboard's "Automatic Reports" page.^)
echo.
pause
