@echo off
rem ============================================================
rem  ARGUS Sanctions screening launcher - double-click, no Anaconda Prompt
rem  Opens Sanctions screening in its own window at http://127.0.0.1:8768
rem  Public UN, OFAC and UAPA lists against synthetic customers. It never reads your NCRP files.
rem  Never files, freezes or reports anything.
rem  To stop: close the minimised "ARGUS screening server" window.
rem ============================================================
title ARGUS Sanctions screening launcher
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
netstat -ano | findstr ":8768 " | findstr LISTENING >nul
if %errorlevel%==0 goto open

call "%ACT%" base
rem Screening uses the same packages as the ARGUS dashboard. It installs nothing by itself.
python -c "import streamlit, plotly, pandas, numpy" 2>nul
if errorlevel 1 (
  echo Sanctions screening needs streamlit, plotly, pandas and numpy, the same as the ARGUS dashboard.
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

rem Refresh the lists in the background if they are more than 24 hours old (keeps the old lists if a download fails)
start "ARGUS list update" /min cmd /c ""%ACT%" base && python update_lists.py --if-older-than 24"
start "ARGUS screening server" /min cmd /c ""%ACT%" base && streamlit run screening_app.py --server.port 8768 --server.address 127.0.0.1 --server.headless true"
echo Starting ARGUS Sanctions screening... (about 10 seconds)
ping -n 11 127.0.0.1 >nul

:open
start "" msedge --app=http://127.0.0.1:8768
if errorlevel 1 start "" http://127.0.0.1:8768
exit /b 0
