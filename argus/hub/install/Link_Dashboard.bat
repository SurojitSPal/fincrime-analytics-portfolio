@echo off
rem Adds an ARGUS Hub button to the ARGUS dashboard's add-on strip and the Command Center. Run once. Undo: Unlink_Dashboard.bat
cd /d "%~dp0.."
set "ACT="
for %%P in ("%USERPROFILE%\anaconda3" "%USERPROFILE%\miniconda3" "%USERPROFILE%\AppData\Local\anaconda3" "C:\ProgramData\anaconda3" "C:\ProgramData\miniconda3") do (
  if not defined ACT if exist "%%~P\Scripts\activate.bat" set "ACT=%%~P\Scripts\activate.bat"
)
if not defined ACT (echo Could not find Anaconda or Miniconda. & pause & exit /b 1)
call "%ACT%" base
python install\link_dashboard.py
pause
