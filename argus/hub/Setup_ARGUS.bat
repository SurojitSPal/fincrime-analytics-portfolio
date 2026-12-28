@echo off
rem ============================================================
rem  Setup_ARGUS - run ONCE on a new laptop (or after a fresh download of the project)
rem  1. Finds Anaconda or Miniconda
rem  2. Installs every package the Argus parts need into Anaconda "base"
rem     (the same Python all Argus start files use), from requirements-all.txt
rem  3. Checks the two separate programs: PostgreSQL (THEMIS, ATLAS) and Power BI Desktop
rem  4. Puts an "ARGUS Hub" shortcut on your desktop
rem  Needs internet for step 2. It changes nothing else on the computer.
rem ============================================================
title ARGUS setup
cd /d "%~dp0"
if not exist requirements-all.txt (
  echo Could not find requirements-all.txt. Run this file from inside argus\hub.
  pause
  exit /b 1
)

set "ACT="
for %%P in ("%USERPROFILE%\anaconda3" "%USERPROFILE%\miniconda3" "%USERPROFILE%\AppData\Local\anaconda3" "C:\ProgramData\anaconda3" "C:\ProgramData\miniconda3") do (
  if not defined ACT if exist "%%~P\Scripts\activate.bat" set "ACT=%%~P\Scripts\activate.bat"
)
if not defined ACT (
  echo Could not find Anaconda or Miniconda. Install Anaconda ^(free^) first, then run this again.
  pause
  exit /b 1
)
call "%ACT%" base

echo.
echo Step 1 of 3: installing the packages Argus needs. This can take 10 to 20 minutes on a slower laptop.
echo Press any key to start, or close this window to stop.
pause >nul
python -m pip install -r requirements-all.txt
if errorlevel 1 (
  echo.
  echo The install stopped. Read the message above, check the internet connection, and run this again.
  pause
  exit /b 1
)

echo.
echo Step 2 of 3: checking the separate programs
netstat -ano | findstr ":5432 " | findstr LISTENING >nul
if %errorlevel%==0 (echo   PostgreSQL: running. THEMIS and ATLAS can be used.) else (echo   PostgreSQL: not running or not installed. Only needed for THEMIS and ATLAS; see themis\docs\PHASE1_RUNBOOK.)
where pbidesktop >nul 2>nul
if %errorlevel%==0 (echo   Power BI Desktop: found.) else (echo   Power BI Desktop: not found on the path. Only needed for the MI report; free from the Microsoft Store.)

echo.
echo Step 3 of 3: desktop shortcut
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\ARGUS Hub.lnk'); $s.TargetPath='%CD%\ARGUS_Hub.bat'; $s.WorkingDirectory='%CD%'; $s.WindowStyle=7; $s.Save()"
if errorlevel 1 (echo   Could not make the shortcut. Make one yourself: right-click ARGUS_Hub.bat, Send to, Desktop.) else (echo   "ARGUS Hub" shortcut is on your desktop.)

echo.
echo Done. Double-click "ARGUS Hub" on your desktop to start.
pause
exit /b 0
