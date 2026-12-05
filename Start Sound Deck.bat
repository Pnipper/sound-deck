@echo off
title Sound Deck
cd /d "%~dp0"
where py >/dev/null 2>&1 && (py -3 sounddeck.py %* & goto :end)
python --version >/dev/null 2>&1 && (python sounddeck.py %* & goto :end)
echo.
echo Python 3 is not installed.
echo Get it from https://www.python.org/downloads/ and tick "Add python.exe to PATH" during setup.
echo.
:end
pause
