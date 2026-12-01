@echo off
rem Fait demarrer le service MT5 (invisible) a chaque ouverture de session Windows, puis le lance tout de suite.
cd /d "%~dp0"
python -m pip install --quiet MetaTrader5
copy /y "%~dp0service_invisible.vbs" "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\MT5_Gold_finger.vbs" >nul
wscript "%~dp0service_invisible.vbs"
echo Service MT5 lance (et demarrera a chaque session). Tu peux fermer cette fenetre.
pause
