@echo off
rem Envoie tes prix MT5 vers le site en ligne (base Upstash). Laisse cette fenetre ouverte.
rem Il faut : le service MT5 lance (lancer_mt5.bat) + le fichier relais.txt (voir relais.py).
cd /d "%~dp0"
python relais.py
pause
