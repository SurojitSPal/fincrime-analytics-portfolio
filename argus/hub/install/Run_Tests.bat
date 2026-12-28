@echo off
rem Runs the ARGUS Hub tests (fictional set-up only; touches no data file).
cd /d "%~dp0.."
set "ACT="
for %%P in ("%USERPROFILE%\anaconda3" "%USERPROFILE%\miniconda3" "%USERPROFILE%\AppData\Local\anaconda3" "C:\ProgramData\anaconda3" "C:\ProgramData\miniconda3") do (
  if not defined ACT if exist "%%~P\Scripts\activate.bat" set "ACT=%%~P\Scripts\activate.bat"
)
if not defined ACT (echo Could not find Anaconda or Miniconda. & pause & exit /b 1)
call "%ACT%" base
python -m pytest -q tests
pause
