@echo off
rem Fait demarrer le service Kronos (invisible, leger) a chaque ouverture de session Windows,
rem puis le lance tout de suite. Ensuite : boutons Demarrer / Arreter Kronos dans Gold_finger.
cd /d "%~dp0"
copy /y "%~dp0service_invisible.vbs" "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Kronos_Gold_finger.vbs" >nul
if errorlevel 1 (
  echo Echec de l'installation du demarrage automatique.
) else (
  echo Demarrage automatique installe : le service Kronos se lancera a chaque ouverture de session.
)
wscript "%~dp0service_invisible.vbs"
echo Service lance. Tu peux fermer cette fenetre et utiliser les boutons dans Gold_finger.
pause
