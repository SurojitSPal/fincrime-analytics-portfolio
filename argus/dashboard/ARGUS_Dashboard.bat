@echo off
rem ============================================================
rem  ARGUS Dashboard launcher - double-click, no Anaconda Prompt
rem  Opens the dashboard in its own window at http://localhost:8765
rem  To stop: close the minimised "ARGUS server" window.
rem ============================================================
title ARGUS Dashboard launcher
cd /d "%~dp0"

set "ACT="
for %%P in ("%USERPROFILE%\anaconda3" "%USERPROFILE%\miniconda3" "%USERPROFILE%\AppData\Local\anaconda3" "C:\ProgramData\anaconda3" "C:\ProgramData\miniconda3") do (
  if not defined ACT if exist "%%~P\Scripts\activate.bat" set "ACT=%%~P\Scripts\activate.bat"
)
if not defined ACT (
  echo Could not find Anaconda or Miniconda. Ask Surojit/Claude to adjust this file.
  pause
  exit /b 1
)

rem already running? then just open the window
netstat -ano | findstr ":8765 " | findstr LISTENING >nul
if %errorlevel%==0 goto open

call "%ACT%" base
python -c "import streamlit, plotly, openpyxl, pandas" 2>nul
if errorlevel 1 (
  echo First run: installing the few packages the dashboard needs...
  pip install streamlit plotly openpyxl pandas
)

start "ARGUS server" /min cmd /c ""%ACT%" base && streamlit run app.py --server.port 8765 --server.headless true"
echo Starting ARGUS... (about 8 seconds)
ping -n 9 127.0.0.1 >nul

:open
start "" msedge --app=http://localhost:8765
if errorlevel 1 start "" http://localhost:8765
exit /b 0
