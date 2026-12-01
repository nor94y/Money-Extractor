@echo off
rem Lance le service Kronos dans une fenetre visible, avec Kronos deja charge (garde la fenetre ouverte).
rem Plus pratique : installer_demarrage_auto.bat une fois, puis les boutons du site.
cd /d "%~dp0"
".venv\Scripts\python.exe" kronos_service.py --demarrer
pause
