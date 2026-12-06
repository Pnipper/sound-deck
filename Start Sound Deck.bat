@echo off
title Sound Deck
cd /d "%~dp0"

rem 0. Started from inside the ZIP? Windows runs it from a temporary copy that disappears, so stop and explain.
set "SD_HERE=%~dp0"
set "SD_ZIP="
if /i not "%SD_HERE:.zip\=%"=="%SD_HERE%" set "SD_ZIP=1"
if /i not "%SD_HERE:\AppData\Local\Temp\=%"=="%SD_HERE%" set "SD_ZIP=1"
if defined SD_ZIP (
  echo.
  echo  Sound Deck is being started from inside the ZIP file.
  echo.
  echo  Windows can't run it from there. To fix it:
  echo    1. Close this window.
  echo    2. Right-click the Sound Deck ZIP file and choose "Extract All...", then click Extract.
  echo    3. Open the new folder and double-click "Start Sound Deck.bat" in there.
  echo.
  echo  Tip: run "Create Desktop Shortcut.bat" from that folder once, then start it from your desktop.
  echo.
  goto :end
)
if not exist "sounddeck.py" (
  echo The Sound Deck files are not here. Unzip the download first ^(right-click the ZIP, Extract All^),
  echo then run Start Sound Deck.bat from the unzipped folder.
  goto :end
)

call :findpy
if defined PY goto :checkpy
rem Python's install manager is installed but no Python yet? It installs Python with one command.
set "PYMGR="
for /f "delims=" %%X in ('where pymanager.exe 2^>nul') do if not defined PYMGR set "PYMGR=%%X"
if not defined PYMGR goto :nopy
echo Python's install manager is here, but Python itself isn't installed yet.
echo Installing Python now (one time only, a minute or two)...
"%PYMGR%" install default
call :findpy
if defined PY goto :checkpy
:nopy
echo Could not find Python 3.
echo Install it from https://www.python.org/downloads/ then start Sound Deck again.
echo If you get "Python install manager": run it, then open Terminal and type  py install default
goto :end
:checkpy
"%PY%" -c "import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)" >nul 2>&1
if not errorlevel 1 goto :runpy
echo Found %PY% but it doesn't start. Reinstall Python 3 from https://www.python.org/downloads/
goto :end
:runpy
echo Using Python: %PY%
"%PY%" sounddeck.py --setup
"%PY%" sounddeck.py %*
:end
pause
exit /b

rem Finds Python 3 and puts its path in PY.
:findpy
set "PY="
rem 1. A real python.exe in the usual install folders (python.org installer, Python Install Manager, all-users installs).
for /d %%D in ("%LocalAppData%\Python\pythoncore-3*" "%LocalAppData%\Programs\Python\Python3*" "%ProgramFiles%\Python3*" "%ProgramFiles%\Python\Python3*" "C:\Python3*") do if exist "%%~D\python.exe" set "PY=%%~D\python.exe"
rem 2. The same folders listed with dir, in case the wildcard above found nothing.
if not defined PY for %%R in ("%LocalAppData%\Programs\Python" "%LocalAppData%\Python" "%ProgramFiles%\Python") do if exist "%%~R" for /f "delims=" %%D in ('dir /b /ad "%%~R" 2^>nul') do if exist "%%~R\%%D\python.exe" set "PY=%%~R\%%D\python.exe"
rem 3. Python Install Manager's shortcut, then the py launcher.
if not defined PY for %%F in ("%LocalAppData%\Python\bin\python.exe" "%LocalAppData%\Programs\Python\Launcher\py.exe" "%SystemRoot%\py.exe") do if not defined PY if exist "%%~F" set "PY=%%~F"
rem 4. Otherwise python or py from PATH, skipping the Microsoft Store placeholder.
if not defined PY for %%P in (python.exe py.exe) do if not defined PY for /f "delims=" %%X in ('where %%P 2^>nul ^| findstr /v /i "WindowsApps"') do if not defined PY set "PY=%%X"
exit /b
