@echo off
title Sound Deck
cd /d "%~dp0"
if not exist "sounddeck.py" (
  echo The Sound Deck files are not here. Unzip the download first ^(right-click the ZIP, Extract All^),
  echo then run Start Sound Deck.bat from the unzipped folder.
  goto :end
)
set "PY="
rem 1. Look for a real python.exe in the usual install folders.
for /d %%D in ("%LocalAppData%\Python\pythoncore-3*" "%LocalAppData%\Programs\Python\Python3*" "%ProgramFiles%\Python3*" "%ProgramFiles%\Python\Python3*" "C:\Python3*") do if exist "%%~D\python.exe" set "PY=%%~D\python.exe"
rem 2. Otherwise use python or py from PATH, skipping the Microsoft Store placeholder.
if not defined PY for %%P in (python.exe py.exe) do if not defined PY for /f "delims=" %%X in ('where %%P 2^>nul ^| findstr /v /i "WindowsApps"') do if not defined PY set "PY=%%X"
if not defined PY (
  echo Could not find Python 3.
  echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  goto :end
)
echo Using Python: %PY%
"%PY%" -c "import pyaudiowpatch, numpy" >nul 2>&1
if errorlevel 1 (
  echo Installing the analyzer add-ons ^(one time only, about a minute^)...
  "%PY%" -m pip install --user --disable-pip-version-check --quiet --only-binary=:all: PyAudioWPatch numpy
  if errorlevel 1 echo Could not install them. Sound Deck still works; the analyzer will show levels only.
)
"%PY%" sounddeck.py %*
:end
pause
