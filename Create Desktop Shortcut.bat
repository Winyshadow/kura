@echo off
rem Puts a "K.U.R.A." shortcut with the storehouse icon on your desktop.
set "HERE=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$s = (New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop') + '\K.U.R.A.lnk');" ^
  "$s.TargetPath = $env:HERE + 'START.bat';" ^
  "$s.WorkingDirectory = $env:HERE;" ^
  "$s.IconLocation = $env:HERE + 'brand\icons\windows\kura.ico';" ^
  "$s.WindowStyle = 7;" ^
  "$s.Save()"
echo.
echo  Done: "K.U.R.A" is on your desktop. Double-click it to open your library.
pause
