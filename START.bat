@echo off
title K.U.R.A.
cd /d "%~dp0app"
set "OK=import sys; sys.exit(0 if (3,10)<=sys.version_info[:2]<=(3,14) else 1)"

if not exist ".venv\Scripts\python.exe" goto :find_python
".venv\Scripts\python.exe" -c "%OK%" >nul 2>nul <nul && goto :parts
echo  The Python that K.U.R.A. used is gone or was changed. Setting it up again...
rmdir /s /q ".venv" 2>nul
if exist ".venv" (
  echo  Couldn't remove the old setup. Quit K.U.R.A. ^(tray icon^), then run START.bat again.
  pause
  exit /b 1
)

:find_python
call :find
if defined PY goto :setup
echo.
echo  K.U.R.A. needs Python 3.10 to 3.14, a free program it runs on.
echo  Press any key to install Python 3.12 now with winget ^(Windows' built-in installer^).
echo  Or close this window and get it from https://www.python.org/downloads/
echo  ^(tick "Add python.exe to PATH" in the installer^).
pause >nul
winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
call :find
if defined PY goto :setup
echo.
echo  Python is installed. Close this window and double-click START.bat again.
pause
exit /b

:setup
echo  First start: setting things up ^(takes a minute or two^)...
%PY% -m venv .venv || goto :fail

:parts
rem Install K.U.R.A.'s parts when requirements.txt isn't the one installed last.
fc /b requirements.txt ".venv\installed.txt" >nul 2>nul && goto :run
echo  Installing the parts K.U.R.A. needs...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --no-input -q -r requirements.txt || goto :fail
copy /y requirements.txt ".venv\installed.txt" >nul

:run
start "" ".venv\Scripts\pythonw.exe" kura.py
exit /b

:fail
echo.
echo  Setup failed. Check your internet connection and run START.bat again.
echo  Still stuck? Look under "When something is wrong" in README.md.
pause
exit /b 1

rem ---- helpers
:find
rem Sets PY to the first Python 3.10 to 3.14: the py launcher, the usual install folders, then PATH.
set "PY="
for %%V in (3.12 3.13 3.14 3.11 3.10) do if not defined PY call :try py -%%V
for %%V in (312 313 314 311 310) do if not defined PY call :try "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
for %%V in (312 313 314 311 310) do if not defined PY call :try "%ProgramFiles%\Python%%V\python.exe"
if not defined PY call :try python
exit /b

:try
rem <nul: never wait on a hidden "install this version?" question from the py launcher
%* -c "%OK%" >nul 2>nul <nul && set "PY=%*"
exit /b
