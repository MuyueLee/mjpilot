@echo off
rem Double-click to install. Calls install.ps1 with ExecutionPolicy Bypass.
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
if errorlevel 1 pause
endlocal
