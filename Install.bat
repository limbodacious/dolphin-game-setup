@echo off
rem Double-click this file to copy the game settings and controller setup into Dolphin.
rem Close Dolphin first. Your old files are kept in dolphin\User\Backup-dolphin-game-setup.
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python is not installed. Get it from https://www.python.org/downloads/ and double-click this file again.
  pause
  exit /b 1
)
%PY% scripts\dolphin_settings.py install
if errorlevel 1 (echo. & echo Something went wrong: read the message above.) else (echo. & echo Done. Open Dolphin and play.)
pause
