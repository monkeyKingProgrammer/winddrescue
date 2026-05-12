@echo off
setlocal

set "APPDIR=%LOCALAPPDATA%\Programs\winddrescue"

if not exist "%APPDIR%" mkdir "%APPDIR%"
copy /Y "%~dp0winddrescue-ui.exe" "%APPDIR%\winddrescue-ui.exe" >nul
copy /Y "%~dp0winddrescue.exe" "%APPDIR%\winddrescue.exe" >nul
copy /Y "%~dp0README.md" "%APPDIR%\README.md" >nul

> "%APPDIR%\uninstall.bat" (
  echo @echo off
  echo del "%%USERPROFILE%%\Desktop\winddrescue.lnk" 2^>nul
  echo del "%%APPDATA%%\Microsoft\Windows\Start Menu\Programs\winddrescue.lnk" 2^>nul
  echo cd /d "%%TEMP%%"
  echo rmdir /S /Q "%%LOCALAPPDATA%%\Programs\winddrescue"
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "$app=Join-Path $env:LOCALAPPDATA 'Programs\winddrescue'; $target=Join-Path $app 'winddrescue-ui.exe'; $ws=New-Object -ComObject WScript.Shell; $desktop=[Environment]::GetFolderPath('Desktop'); $shortcut=$ws.CreateShortcut((Join-Path $desktop 'winddrescue.lnk')); $shortcut.TargetPath=$target; $shortcut.WorkingDirectory=$app; $shortcut.Description='winddrescue'; $shortcut.Save(); $start=[Environment]::GetFolderPath('StartMenu'); $startShortcut=$ws.CreateShortcut((Join-Path $start 'Programs\winddrescue.lnk')); $startShortcut.TargetPath=$target; $startShortcut.WorkingDirectory=$app; $startShortcut.Description='winddrescue'; $startShortcut.Save()"

echo winddrescue installed to "%APPDIR%".
echo A desktop shortcut named "winddrescue" has been created.
