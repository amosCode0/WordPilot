@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title WordPilot - Install
set "PYTHON_EXE="
if exist "%LocalAppData%\Programs\Python\Python313\python.exe" set "PYTHON_EXE=%LocalAppData%\Programs\Python\Python313\python.exe"
if not defined PYTHON_EXE if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PYTHON_EXE=%LocalAppData%\Programs\Python\Python312\python.exe"
if not defined PYTHON_EXE if exist "%LocalAppData%\Programs\Python\Python311\python.exe" set "PYTHON_EXE=%LocalAppData%\Programs\Python\Python311\python.exe"
if not defined PYTHON_EXE (
  for /f "delims=" %%P in ('where python 2^>nul') do (
    if not defined PYTHON_EXE (
      "%%P" -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" >nul 2>&1
      if not errorlevel 1 set "PYTHON_EXE=%%P"
    )
  )
)
if not defined PYTHON_EXE (
  for %%V in (3.13 3.12 3.11) do (
    if not defined PYTHON_EXE (
      py -%%V -c "import sys; print(sys.version)" >nul 2>&1
      if not errorlevel 1 set "PYTHON_EXE=py -%%V"
    )
  )
)
if not defined PYTHON_EXE (
  echo [ERROR] Python 3.11 or newer is not installed or not accessible.
  echo Download Python for Windows from https://www.python.org/downloads/windows/
  echo Check "Add python.exe to PATH" during setup, then run INSTALL.bat again.
  pause
  exit /b 1
)
echo Using %PYTHON_EXE%
if not exist ".venv\Scripts\python.exe" (
  %PYTHON_EXE% -m venv .venv
  if errorlevel 1 goto :fail
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :fail
echo.
echo [OK] Installed. Open RUN.bat
pause
exit /b 0
:fail
echo [ERROR] Installation failed. Check the message above.
pause
exit /b 1
