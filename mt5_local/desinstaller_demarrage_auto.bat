@echo off
rem Retire le demarrage automatique du service MT5 et l'arrete.
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\MT5_Gold_finger.vbs" 2>nul
wmic process where "name='pythonw.exe' and commandline like '%%mt5_service.py%%'" call terminate >nul 2>&1
echo Demarrage automatique retire et service arrete.
pause
