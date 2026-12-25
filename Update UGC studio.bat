@echo off
rem Double-click this to get the newest version of the project and open the app.
rem It never throws anything away: if you have changes that aren't saved in git, it stops and says so.
title Update UGC studio

rem The update replaces this file too, so carry on from a copy.
if "%~1"=="run" goto run
copy /y "%~f0" "%TEMP%\ugc-studio-update.bat" >nul
if errorlevel 1 goto nocopy
"%TEMP%\ugc-studio-update.bat" run "%~dp0."

:run
cd /d "%~2"
if errorlevel 1 goto nofolder
where git >nul 2>nul
if errorlevel 1 goto nogit
if not exist ".git" goto nofolder

set "PY="
if exist "venv\Scripts\python.exe" set "PY=venv\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
rem Installed without a folder of its own: use the Python that has it.
if not defined PY (
  python -c "import ugc" >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY goto check
"%PY%" -c "import sys; from ugc.app import server; sys.exit(7 if server.already_open() else 0)" >nul 2>nul
if %errorlevel%==7 goto open

:check
set "CHANGED="
git status --porcelain --untracked-files=no >"%TEMP%\ugc-studio-changes.txt"
if errorlevel 1 goto nofolder
for /f "usebackq delims=" %%a in ("%TEMP%\ugc-studio-changes.txt") do set "CHANGED=yes"
if defined CHANGED goto changed

echo Looking for the newest version...
rem Windows' own certificate store, for this download only. Certificates are still checked.
git -c http.sslBackend=schannel fetch --quiet origin
if errorlevel 1 git fetch --quiet origin
if errorlevel 1 goto nodownload
git -c http.sslBackend=schannel remote set-head origin --auto >nul 2>nul
set "MAIN="
for /f "delims=" %%a in ('git symbolic-ref --short refs/remotes/origin/HEAD') do set "MAIN=%%a"
if not defined MAIN set "MAIN=origin/claude/ugc-script-trend-automation-gk3yzk"
set "BRANCH=%MAIN:~7%"
git switch --quiet "%BRANCH%"
if errorlevel 1 goto noswitch
git merge --ff-only --quiet "%MAIN%"
if errorlevel 1 goto nomerge

if defined PY goto install
echo Setting up Python for this project...
py -3 -m venv .venv 2>nul
if errorlevel 1 python -m venv .venv 2>nul
if errorlevel 1 goto nopython
set "PY=.venv\Scripts\python.exe"

:install
echo Installing it. This can take a minute...
"%PY%" -m pip install --quiet --disable-pip-version-check -e .
if errorlevel 1 goto noinstall
echo Up to date. Opening the app...
"UGC studio.bat"

:changed
echo.
echo Nothing was updated. These files have changes that aren't saved in git yet:
type "%TEMP%\ugc-studio-changes.txt"
echo.
echo Nothing was thrown away. Commit them in git, then double-click this again.
goto stop
:open
echo.
echo Nothing was updated, because the app is open. Close it, then double-click this again.
goto stop
:nogit
echo.
echo Nothing was updated, because Git isn't installed or can't be found.
goto stop
:nofolder
echo.
echo Nothing was updated. This file has to be inside the project folder that git made.
goto stop
:nocopy
echo.
echo Nothing was updated, because a temporary file couldn't be written.
goto stop
:nodownload
echo.
echo Nothing was updated. The newest version couldn't be downloaded. Check your internet connection.
goto stop
:noswitch
echo.
echo Nothing was updated. The main version couldn't be opened; Git says why above.
goto stop
:nomerge
echo.
echo Nothing was updated. The main version on this PC has commits of its own, and they were left alone.
goto stop
:nopython
echo.
echo The files are up to date, but Python isn't installed or can't be found.
goto stop
:noinstall
echo.
echo The files are up to date, but installing them didn't work. The reason is above.
:stop
echo.
pause
