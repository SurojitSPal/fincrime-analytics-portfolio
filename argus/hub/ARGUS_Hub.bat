@echo off
rem ============================================================
rem  ARGUS Hub launcher - double-click, no Anaconda Prompt
rem  One screen to start, open and stop every Argus part, at http://127.0.0.1:8760
rem  Runs on this computer only. It reads no data file and sends nothing over the network.
rem  To stop: close the minimised "ARGUS Hub server" window.
rem  First time on a new laptop: run Setup_ARGUS.bat in this folder once.
rem ============================================================
title ARGUS Hub launcher
cd /d "%~dp0"
if not exist hub_app.py (
  echo Could not find the ARGUS Hub folder. Use a SHORTCUT to the file inside argus\hub, not a copy.
  pause
  exit /b 1
)

set "ACT="
for %%P in ("%USERPROFILE%\anaconda3" "%USERPROFILE%\miniconda3" "%USERPROFILE%\AppData\Local\anaconda3" "C:\ProgramData\anaconda3" "C:\ProgramData\miniconda3") do (
  if not defined ACT if exist "%%~P\Scripts\activate.bat" set "ACT=%%~P\Scripts\activate.bat"
)
if not defined ACT (
  echo Could not find Anaconda or Miniconda. Install Anaconda ^(free^), then try again.
  pause
  exit /b 1
)

netstat -ano | findstr ":8760 " | findstr LISTENING >nul
if %errorlevel%==0 goto open

call "%ACT%" base
python -c "import streamlit,sys; v=tuple(int(x) for x in streamlit.__version__.split('.')[:2]); sys.exit(0 if v>=(1,50) else 1)" 2>nul
if errorlevel 1 (
  echo The Hub needs Streamlit 1.50 or newer. Double-click Setup_ARGUS.bat in this folder once, then try again.
  pause
  exit /b 1
)
if not exist local mkdir local
echo Starting the ARGUS Hub. This window closes by itself when it is ready.
start "ARGUS Hub server" /min cmd /c ""%ACT%" base && streamlit run hub_app.py --server.port 8760 --server.address 127.0.0.1 --server.headless true > "%CD%\local\hub_server.log" 2>&1"

set /a tries=0
:wait
netstat -ano | findstr ":8760 " | findstr LISTENING >nul
if %errorlevel%==0 goto open
set /a tries+=1
if %tries% GEQ 60 goto failed
ping -n 2 127.0.0.1 >nul
goto wait

:failed
echo.
echo The Hub did not start within 60 seconds. Last lines of its log:
echo ------------------------------------------------------------
if exist "%CD%\local\hub_server.log" (powershell -NoProfile -Command "Get-Content -Tail 15 '%CD%\local\hub_server.log'") else (echo no log file was written)
echo ------------------------------------------------------------
pause
exit /b 1

:open
start "" msedge --app=http://127.0.0.1:8760
if errorlevel 1 start "" http://127.0.0.1:8760
exit /b 0
