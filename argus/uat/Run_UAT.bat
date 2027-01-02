@echo off
rem ============================================================
rem  ARGUS UAT run - double-click. Synthetic data only.
rem  Runs the demo-sheet checks, every add-on's automated tests and opens
rem  each screen headless. Takes about 10 to 15 minutes. Changes no Argus file.
rem  The dated results file lands in argus\uat\results\.
rem ============================================================
title ARGUS UAT run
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
call "%ACT%" base
python runner\run_all.py
pause
