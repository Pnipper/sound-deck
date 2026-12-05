@echo off
title Sound Deck shortcut
cd /d "%~dp0"
rem Puts a "Sound Deck" shortcut with the Sound Deck logo on your desktop.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut($d+'\Sound Deck.lnk'); $s.TargetPath='%~dp0Start Sound Deck.bat'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0sounddeck.ico,0'; $s.Description='Sound Deck: game audio control panel'; $s.WindowStyle=7; $s.Save()"
if errorlevel 1 (
  echo Could not create the shortcut.
) else (
  echo Done. A "Sound Deck" shortcut with its logo is on your desktop.
)
pause
