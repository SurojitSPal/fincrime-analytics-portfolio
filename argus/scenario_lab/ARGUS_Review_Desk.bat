@echo off
rem ============================================================
rem  ARGUS Review desk launcher - double-click, no Anaconda Prompt
rem  Opens the Review desk in its own window at http://127.0.0.1:8767
rem  Synthetic data only. It never reads your NCRP files.
rem  Alert review, below-the-line testing and STR drafter. Never files anything.
rem  To stop: close the minimised "ARGUS review desk server" window.
rem ============================================================
title ARGUS Review desk launcher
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

rem already running? then just open the window
netstat -ano | findstr ":8767 " | findstr LISTENING >nul
if %errorlevel%==0 goto open

call "%ACT%" base
rem The desk uses the same packages as the ARGUS dashboard. It installs nothing by itself.
python -c "import streamlit, plotly, pandas, numpy" 2>nul
if errorlevel 1 (
  echo The Review desk needs streamlit, plotly, pandas and numpy, the same as the ARGUS dashboard.
  echo Run ARGUS_Dashboard.bat once to set them up, then try again.
  pause
  exit /b 1
)
python -c "import streamlit,sys; v=tuple(int(x) for x in streamlit.__version__.split('.')[:2]); sys.exit(0 if v>=(1,50) else 1)" 2>nul
if errorlevel 1 (
  echo Your Streamlit is older than 1.50. Run ARGUS_Dashboard.bat once to update it, then try again.
  pause
  exit /b 1
)

start "ARGUS review desk server" /min cmd /c ""%ACT%" base && streamlit run review_desk_app.py --server.port 8767 --server.address 127.0.0.1 --server.headless true"
echo Starting the ARGUS Review desk... (about 10 seconds)
ping -n 11 127.0.0.1 >nul

:open
start "" msedge --app=http://127.0.0.1:8767
if errorlevel 1 start "" http://127.0.0.1:8767
exit /b 0
