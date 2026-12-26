@echo off
rem ============================================================
rem  ARGUS Command Center launcher - double-click, no Anaconda Prompt
rem  Opens the Command Center in its own window at http://127.0.0.1:8773
rem  Synthetic data only. It never reads any real file.
rem  To stop: close the minimised "ARGUS command center server" window.
rem ============================================================
title ARGUS Command Center launcher
cd /d "%~dp0"

set "ACT="
for %%P in ("%USERPROFILE%\anaconda3" "%USERPROFILE%\miniconda3" "%USERPROFILE%\AppData\Local\anaconda3" "C:\ProgramData\anaconda3" "C:\ProgramData\miniconda3") do (
  if not defined ACT if exist "%%~P\Scripts\activate.bat" set "ACT=%%~P\Scripts\activate.bat"
)
if not defined ACT (
  echo Could not find Anaconda or Miniconda. Ask Claude to adjust this file.
  pause
  exit /b 1
)

netstat -ano | findstr ":8773 " | findstr LISTENING >nul
if %errorlevel%==0 goto open

call "%ACT%" base
rem Uses the same packages as the ARGUS dashboard. It installs nothing by itself.
python -c "import streamlit, plotly, pandas, numpy" 2>nul
if errorlevel 1 (
  echo The Command Center needs streamlit, plotly, pandas and numpy, the same as the ARGUS dashboard.
  echo Run ARGUS_Dashboard.bat once to set them up, then try again.
  pause
  exit /b 1
)
start "ARGUS command center server" /min cmd /c ""%ACT%" base && streamlit run cc_app.py --server.port 8773 --server.address 127.0.0.1 --server.headless true"
echo Starting the ARGUS Command Center...
set /a tries=0
:wait
netstat -ano | findstr ":8773 " | findstr LISTENING >nul
if %errorlevel%==0 goto open
set /a tries+=1
if %tries% GEQ 40 (
  echo It did not start within 40 seconds. Close this window and try again, or ask Claude.
  pause
  exit /b 1
)
ping -n 2 127.0.0.1 >nul
goto wait

:open
start "" msedge --app=http://127.0.0.1:8773
if errorlevel 1 start "" http://127.0.0.1:8773
exit /b 0
