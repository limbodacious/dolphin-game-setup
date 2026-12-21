@echo off
rem Double-click when a Switch Pro Controller won't connect over Bluetooth: pairs up to 4 again, one by one.
setlocal
title Reconnect controllers
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\reconnect.ps1"
set "result=%errorlevel%"
if not "%result%"=="0" (
  pause
) else (
  timeout /t 3 /nobreak >nul
)
exit /b %result%
