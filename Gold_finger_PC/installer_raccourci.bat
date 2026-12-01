@echo off
REM Cree le raccourci "Gold_finger" (vers Gold_finger.exe) sur le Bureau et dans le menu Demarrer. A relancer seulement si tu deplaces le dossier.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$exe = Join-Path '%~dp0' 'Gold_finger.exe'; $sh = New-Object -ComObject WScript.Shell;" ^
  "foreach ($d in @([Environment]::GetFolderPath('Desktop'), (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'))) {" ^
  "  $l = $sh.CreateShortcut((Join-Path $d 'Gold_finger.lnk')); $l.TargetPath = $exe; $l.WorkingDirectory = '%~dp0';" ^
  "  $l.IconLocation = $exe + ',0'; $l.Description = 'Gold_finger'; $l.Save() }"
echo Raccourci Gold_finger cree sur le Bureau et dans le menu Demarrer.
pause
