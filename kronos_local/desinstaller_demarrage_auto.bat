@echo off
rem Retire le demarrage automatique du service Kronos et l'arrete.
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Kronos_Gold_finger.vbs" 2>nul
wmic process where "name='pythonw.exe' and commandline like '%%kronos_service.py%%'" call terminate >nul 2>&1
echo Demarrage automatique retire et service arrete.
pause
