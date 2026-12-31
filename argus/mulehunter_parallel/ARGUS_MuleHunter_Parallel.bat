@echo off
rem ============================================================
rem  ARGUS MuleHunter parallel run (simulated) - double-click, no Anaconda Prompt
rem  Opens the pane in its own window at http://127.0.0.1:8780
rem  Synthetic data only. The MuleHunter-style score is simulated.
rem  To stop: close the minimised "ARGUS MuleHunter parallel server" window.
rem ============================================================
title ARGUS MuleHunter parallel run launcher
cd /d "%~dp0"
netstat -ano | findstr ":8780 " | findstr LISTENING >nul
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
python -c "import streamlit, pandas, numpy, openpyxl, plotly" 2>nul
if errorlevel 1 (
  echo This pane needs streamlit, pandas, numpy, openpyxl and plotly, the same as the ARGUS dashboard.
  echo Run ARGUS_Dashboard.bat once to set them up, then try again.
  pause
  exit /b 1
)
start "ARGUS MuleHunter parallel server" /min cmd /c ""%ACT%" base && streamlit run mh_app.py --server.port 8780 --server.address 127.0.0.1 --server.headless true"
echo Starting ARGUS MuleHunter parallel run... (about 10 seconds)
ping -n 11 127.0.0.1 >nul

:open
start "" msedge --app=http://127.0.0.1:8780
if errorlevel 1 start "" http://127.0.0.1:8780
exit /b 0
