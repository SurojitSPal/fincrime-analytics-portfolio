@echo off
rem ============================================================
rem  ARGUS Dashboard launcher - double-click, no Anaconda Prompt
rem  Opens the dashboard in its own window at http://localhost:8765
rem  Also starts the Scenario lab (http://127.0.0.1:8766) and the Review desk
rem  (http://127.0.0.1:8767) and Sanctions screening (http://127.0.0.1:8768) for the sidebar links.
rem  To stop: close the minimised "ARGUS server", "ARGUS lab server",
rem  "ARGUS review desk server" and "ARGUS screening server" windows.
rem  If something goes wrong, read argus_server.log in this folder.
rem ============================================================
title ARGUS Dashboard launcher
cd /d "%~dp0"
if not exist app.py cd /d "%USERPROFILE%\Documents\GitHub\fincrime-analytics-portfolio\argus\dashboard"
if not exist app.py (
  echo Could not find the ARGUS dashboard folder. Use a SHORTCUT to the file inside argus\dashboard, not a copy.
  pause
  exit /b 1
)

set "ACT="
for %%P in ("%USERPROFILE%\anaconda3" "%USERPROFILE%\miniconda3" "%USERPROFILE%\AppData\Local\anaconda3" "C:\ProgramData\anaconda3" "C:\ProgramData\miniconda3") do (
  if not defined ACT if exist "%%~P\Scripts\activate.bat" set "ACT=%%~P\Scripts\activate.bat"
)
if not defined ACT (
  echo Could not find Anaconda or Miniconda. Ask Surojit/Claude to adjust this file.
  pause
  exit /b 1
)

netstat -ano | findstr ":8765 " | findstr LISTENING >nul
if %errorlevel%==0 goto open

call "%ACT%" base
python -c "import streamlit, plotly, openpyxl, pandas" 2>nul
if errorlevel 1 (
  echo First run: installing the few packages the dashboard needs. Please wait...
  pip install streamlit plotly openpyxl pandas
)

rem Phase 11 needs Streamlit 1.50 or newer (panel styling and the fit-to-screen column)
python -c "import streamlit,sys; v=tuple(int(x) for x in streamlit.__version__.split('.')[:2]); sys.exit(0 if v>=(1,50) else 1)" 2>nul
if errorlevel 1 (
  echo Your Streamlit is older than 1.50. The dashboard needs a newer one.
  echo Press any key to update it now, or close this window to stop.
  pause >nul
  pip install --upgrade "streamlit>=1.50"
)

echo Starting ARGUS. This window closes by itself when the dashboard is ready.
start "ARGUS server" /min cmd /c ""%ACT%" base && streamlit run app.py --server.port 8765 --server.headless true > "%CD%\argus_server.log" 2>&1"

set /a tries=0
:wait
netstat -ano | findstr ":8765 " | findstr LISTENING >nul
if %errorlevel%==0 goto open
set /a tries+=1
if %tries% GEQ 90 goto failed
ping -n 2 127.0.0.1 >nul
goto wait

:failed
echo.
echo ARGUS did not start within 90 seconds. Last lines of the log:
echo ------------------------------------------------------------
if exist "%CD%\argus_server.log" (powershell -NoProfile -Command "Get-Content -Tail 15 '%CD%\argus_server.log'") else (echo no log file was written)
echo ------------------------------------------------------------
pause
exit /b 1

:open
rem Also start the Scenario lab (argus\scenario_lab, synthetic data only) for the sidebar link, if it is here and not running
netstat -ano | findstr ":8766 " | findstr LISTENING >nul
if errorlevel 1 if exist "%CD%\..\scenario_lab\lab_app.py" (
  start "ARGUS lab server" /min /d "%CD%\..\scenario_lab" cmd /c ""%ACT%" base && streamlit run lab_app.py --server.port 8766 --server.address 127.0.0.1 --server.headless true"
)
rem Also start the Review desk (alert review, below-the-line testing, STR drafter; synthetic data only) for the sidebar links
netstat -ano | findstr ":8767 " | findstr LISTENING >nul
if errorlevel 1 if exist "%CD%\..\scenario_lab\review_desk_app.py" (
  start "ARGUS review desk server" /min /d "%CD%\..\scenario_lab" cmd /c ""%ACT%" base && streamlit run review_desk_app.py --server.port 8767 --server.address 127.0.0.1 --server.headless true"
)
rem Refresh the sanctions lists in the background if they are more than 24 hours old (keeps the old lists if a download fails)
if exist "%CD%\..\screening\update_lists.py" (
  start "ARGUS list update" /min /d "%CD%\..\screening" cmd /c ""%ACT%" base && python update_lists.py --if-older-than 24"
)
rem Also start Sanctions screening (public UN, OFAC and UAPA lists against synthetic customers) for the sidebar box
netstat -ano | findstr ":8768 " | findstr LISTENING >nul
if errorlevel 1 if exist "%CD%\..\screening\screening_app.py" (
  start "ARGUS screening server" /min /d "%CD%\..\screening" cmd /c ""%ACT%" base && streamlit run screening_app.py --server.port 8768 --server.address 127.0.0.1 --server.headless true"
)
rem Also start the TM alerts demo (argus\tm_alerts, fictional bank only) for the sidebar card
netstat -ano | findstr ":8772 " | findstr LISTENING >nul
if errorlevel 1 if exist "%CD%\..\tm_alerts\tm_app.py" (
  start "ARGUS TM alerts server" /min /d "%CD%\..\tm_alerts" cmd /c ""%ACT%" base && streamlit run tm_app.py --server.port 8772 --server.address 127.0.0.1 --server.headless true"
)
rem Also start the ARGUS Command Center (front page, synthetic data only) for the sidebar card
netstat -ano | findstr ":8773 " | findstr LISTENING >nul
if errorlevel 1 if exist "%CD%\..\command_center\cc_app.py" (
  start "ARGUS command center server" /min /d "%CD%\..\command_center" cmd /c ""%ACT%" base && streamlit run cc_app.py --server.port 8773 --server.address 127.0.0.1 --server.headless true"
)
rem Also start the LEA requests desk (argus\lea_desk, fictional mails only) for the sidebar card
netstat -ano | findstr ":8774 " | findstr LISTENING >nul
if errorlevel 1 if exist "%CD%\..\lea_desk\lea_app.py" (
  start "ARGUS LEA desk server" /min /d "%CD%\..\lea_desk" cmd /c ""%ACT%" base && streamlit run lea_app.py --server.port 8774 --server.address 127.0.0.1 --server.headless true"
)
start "" msedge --app=http://localhost:8765
if errorlevel 1 start "" http://localhost:8765
rem Open the Command Center last, so it sits on top as the front page (the dashboard window stays open behind it)
if not exist "%CD%\..\command_center\cc_app.py" goto ccdone
set /a cctries=0
:ccwait
netstat -ano | findstr ":8773 " | findstr LISTENING >nul
if %errorlevel%==0 goto ccopen
set /a cctries+=1
if %cctries% GEQ 40 goto ccdone
ping -n 2 127.0.0.1 >nul
goto ccwait
:ccopen
start "" msedge --app=http://127.0.0.1:8773
if errorlevel 1 start "" http://127.0.0.1:8773
:ccdone
exit /b 0
