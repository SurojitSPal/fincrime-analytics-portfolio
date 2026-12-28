@echo off
rem ============================================================
rem  ARGUS Scenario MI launcher - double-click, no Anaconda Prompt
rem  Opens the Scenario MI app in its own window at http://127.0.0.1:8779
rem  Synthetic data only. It never reads any real file.
rem  To stop: close the minimised "ARGUS Scenario MI server" window.
rem ============================================================
title ARGUS Scenario MI launcher
cd /d "%~dp0"
netstat -ano | findstr ":8779 " | findstr LISTENING >nul
if %errorlevel%==0 goto open
set "ACT="
for %%P in ("%USERPROFILE%\anaconda3" "%USERPROFILE%\miniconda3" "%USERPROFILE%\AppData\Local\anaconda3" "C:\ProgramData\anaconda3" "C:\ProgramData\miniconda3") do (
  if not defined ACT if exist "%%~P\Scripts\activate.bat" set "ACT=%%~P\Scripts\activate.bat"
)
if not defined ACT (
  echo Could not find Anaconda or Miniconda. Ask Claude to adjust this file.
  pause
  exit /b 1
)
call "%ACT%" base
rem Uses the same packages as the ARGUS dashboard. It installs nothing by itself.
python -c "import streamlit, pandas, numpy, openpyxl" 2>nul
if errorlevel 1 (
  echo Scenario MI needs streamlit, pandas, numpy and openpyxl, the same as the ARGUS dashboard.
  echo Run ARGUS_Dashboard.bat once to set them up, then try again.
  pause
  exit /b 1
)
if not exist results\summary.json (
  echo First run: building the test banks and the MI. About 3 to 5 minutes...
  python pipeline.py
)
start "ARGUS Scenario MI server" /min cmd /c ""%ACT%" base && streamlit run mi_app.py --server.port 8779 --server.address 127.0.0.1 --server.headless true"
echo Starting ARGUS Scenario MI... (about 10 seconds)
ping -n 11 127.0.0.1 >nul

:open
start "" msedge --app=http://127.0.0.1:8779
if errorlevel 1 start "" http://127.0.0.1:8779
exit /b 0
