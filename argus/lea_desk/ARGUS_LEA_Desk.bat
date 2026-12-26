@echo off
rem ============================================================
rem  ARGUS LEA requests desk (demo) launcher - double-click, no Anaconda Prompt
rem  Opens the desk in its own window at http://127.0.0.1:8774
rem  Fictional mails only (mails.py). It reads no real mailbox and sends nothing.
rem  To stop: close the minimised "ARGUS LEA desk server" window.
rem ============================================================
title ARGUS LEA desk launcher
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

netstat -ano | findstr ":8774 " | findstr LISTENING >nul
if %errorlevel%==0 goto open

call "%ACT%" base
rem Uses the same packages as the ARGUS dashboard. It installs nothing by itself.
python -c "import streamlit, plotly, pandas" 2>nul
if errorlevel 1 (
  echo The LEA desk needs streamlit, plotly and pandas, the same as the ARGUS dashboard.
  echo Run ARGUS_Dashboard.bat once to set them up, then try again.
  pause
  exit /b 1
)
if not exist data\inbox (
  echo First run: writing the fictional LEA mails...
  python mails.py
)
start "ARGUS LEA desk server" /min cmd /c ""%ACT%" base && streamlit run lea_app.py --server.port 8774 --server.address 127.0.0.1 --server.headless true"
echo Starting the ARGUS LEA desk... (about 10 seconds)
ping -n 11 127.0.0.1 >nul

:open
start "" msedge --app=http://127.0.0.1:8774
if errorlevel 1 start "" http://127.0.0.1:8774
exit /b 0
