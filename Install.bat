@echo off
rem Double-click to set everything up: Dolphin, controllers and game add-ons. Safe to run again.
cd /d "%~dp0"
if not exist "scripts\setup.ps1" (
  echo Unzip this folder first: right-click the zip file, choose Extract All, then open the new folder and double-click Install.bat.
  pause
  exit /b 1
)
set "PSModulePath="
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "scripts\setup.ps1" %*
pause
