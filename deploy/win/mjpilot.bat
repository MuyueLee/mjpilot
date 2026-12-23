@echo off
setlocal
rem mjpilot launcher (ASCII only, CRLF; cmd reads batch as OEM codepage)
set "PYTHONPATH=%~dp0;%PYTHONPATH%"
chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

set "MJPILOT_PY="
where py >nul 2>&1
if not errorlevel 1 (
  py -3 -c "import sys;sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1
  if not errorlevel 1 set "MJPILOT_PY=py -3"
)
if not defined MJPILOT_PY (
  where python >nul 2>&1
  if not errorlevel 1 (
    python -c "import sys;sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1
    if not errorlevel 1 set "MJPILOT_PY=python"
  )
)
if not defined MJPILOT_PY (
  echo [ERROR] Python 3.10+ not found. Install from:
  echo         https://www.python.org/downloads/windows/
  echo         and tick "Add python.exe to PATH".
  exit /b 9009
)

rem Log by default (skip for serve: the daemon logs to journald)
set "MJPILOT_AUTOLOG=--auto-log="
if /I "%~1"=="serve" set "MJPILOT_AUTOLOG="

%MJPILOT_PY% -m mjpilot %MJPILOT_AUTOLOG% %*
exit /b %errorlevel%
