@echo off
rem ============================================================
rem  ARGUS TM alerts (demo) launcher - double-click, no Anaconda Prompt
rem  Opens the TM alerts app in its own window at http://127.0.0.1:8772
rem  Fictional bank only (world.py). It never reads any real file.
rem  Demo only: never connect it to a live server.
rem  To stop: close the minimised "ARGUS TM alerts server" window.
rem ============================================================
title ARGUS TM alerts launcher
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

netstat -ano | findstr ":8772 " | findstr LISTENING >nul
if %errorlevel%==0 goto open

call "%ACT%" base
rem Uses the same packages as the ARGUS dashboard. It installs nothing by itself.
python -c "import streamlit, plotly, pandas, numpy, openpyxl" 2>nul
if errorlevel 1 (
  echo TM alerts needs streamlit, plotly, pandas, numpy and openpyxl, the same as the ARGUS dashboard.
  echo Run ARGUS_Dashboard.bat once to set them up, then try again.
  pause
  exit /b 1
)
if not exist data\alerts.csv (
  echo First run: building the fictional bank and running the alert engine. About 20 seconds...
  python world.py >nul
  python engine.py
)
start "ARGUS TM alerts server" /min cmd /c ""%ACT%" base && streamlit run tm_app.py --server.port 8772 --server.address 127.0.0.1 --server.headless true"
echo Starting ARGUS TM alerts... (about 10 seconds)
ping -n 11 127.0.0.1 >nul

:open
start "" msedge --app=http://127.0.0.1:8772
if errorlevel 1 start "" http://127.0.0.1:8772
exit /b 0
