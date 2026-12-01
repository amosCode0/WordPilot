@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Run INSTALL.bat first.
  pause
  exit /b 1
)
call .venv\Scripts\activate.bat
pyinstaller --noconfirm --clean --onefile --windowed --collect-all wordfreq --name WordPilot main.py
if errorlevel 1 (
  echo Build failed.
  pause
  exit /b 1
)
echo.
echo EXE created: dist\WordPilot.exe
pause
