@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" bootstrap.py %*
  goto done
)
for %%P in (python3.15 python3.14 python3.13 python3.12 python3.11 python python3) do (
  %%P -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
  if not errorlevel 1 (
    %%P bootstrap.py %*
    goto done
  )
)
py -3 bootstrap.py %*
:done
if errorlevel 1 (
  echo Startup failed. Check Python 3.11+ and the messages above.
  if not defined CI pause
  exit /b 1
)
