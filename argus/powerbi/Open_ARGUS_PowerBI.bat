@echo off
rem ============================================================
rem  ARGUS Power BI MI report - double-click to open
rem  1. Points the report at the CSV files in this folder (data\)
rem  2. Builds the synthetic CSV files first if they are missing
rem  3. Opens ARGUS_MI.pbip in Power BI Desktop
rem  Power BI Desktop is free from the Microsoft Store (search "Power BI Desktop").
rem  Synthetic data only. Never put a real NCRP export in this folder.
rem ============================================================
title ARGUS Power BI launcher
cd /d "%~dp0"
if not exist ARGUS_MI.pbip (
  echo Could not find ARGUS_MI.pbip. Use a SHORTCUT to this file inside argus\powerbi, not a copy.
  pause
  exit /b 1
)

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

if not exist "data\fact_complaints.csv" (
  echo First run: building the synthetic CSV files. Please wait...
  python build_powerbi_data.py
  if errorlevel 1 (
    echo The data build stopped. Read the message above.
    pause
    exit /b 1
  )
)

python tools\set_data_folder.py
if errorlevel 1 (
  pause
  exit /b 1
)

echo Opening the report in Power BI Desktop...
start "" "%~dp0ARGUS_MI.pbip"
if errorlevel 1 (
  echo Windows could not open ARGUS_MI.pbip. Install Power BI Desktop from the Microsoft Store, then try again.
  pause
  exit /b 1
)
exit /b 0
