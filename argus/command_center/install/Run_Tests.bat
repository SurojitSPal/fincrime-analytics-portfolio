@echo off
rem Runs the Command Center checks on synthetic data (under a minute). The last line should say passed.
cd /d "%~dp0.."
set "ACT="
for %%P in ("%USERPROFILE%\anaconda3" "%USERPROFILE%\miniconda3" "%USERPROFILE%\AppData\Local\anaconda3" "C:\ProgramData\anaconda3" "C:\ProgramData\miniconda3") do (
  if not defined ACT if exist "%%~P\Scripts\activate.bat" set "ACT=%%~P\Scripts\activate.bat"
)
if not defined ACT (echo Could not find Anaconda or Miniconda. & pause & exit /b 1)
call "%ACT%" base
python -c "import pytest" 2>nul || pip install pytest
python -m pytest -q tests -p no:cacheprovider
pause
