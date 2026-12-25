@echo off
rem Double-click this to open the app in your browser. Keep the window it opens; closing it closes the app.
title UGC studio
cd /d "%~dp0"
set "UGC=ugc"
if exist "venv\Scripts\ugc.exe" set "UGC=venv\Scripts\ugc.exe"
if exist ".venv\Scripts\ugc.exe" set "UGC=.venv\Scripts\ugc.exe"
"%UGC%" app
if errorlevel 1 (
  echo.
  echo It didn't start. If it says ugc isn't recognised, run this once in this folder, then try again:
  echo     python -m pip install -e .
  pause
)
