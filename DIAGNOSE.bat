@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title WordPilot - Diagnostics
set "LOG_FILE=%~dp0wordpilot-diagnostics.txt"
(
  echo WORDPILOT DIAGNOSTICS
  echo Date: %DATE% %TIME%
  echo Folder: %CD%
  echo.
  echo Python launcher:
  where py
  echo.
  echo Installed Python versions:
  py -0p
  echo.
  echo Virtual environment:
  if exist ".venv\Scripts\python.exe" (
    .venv\Scripts\python.exe --version
    .venv\Scripts\python.exe -m pip show PySide6 keyboard wordfreq
  ) else (
    echo .venv not found. Run INSTALL.bat first.
  )
) > "%LOG_FILE%" 2>&1

echo Diagnostics saved to:
echo %LOG_FILE%
echo.
type "%LOG_FILE%"
echo.
pause
