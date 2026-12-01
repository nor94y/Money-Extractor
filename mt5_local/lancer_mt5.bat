@echo off
rem Lance le service MT5 de Gold_finger dans une fenetre visible (garde-la ouverte).
rem Il lit les prix de tes MetaTrader 5 (XM, The5ers...) pour l'onglet Graphiques du site. Lecture seule.
cd /d "%~dp0"
python -m pip install --quiet MetaTrader5
python mt5_service.py
pause
