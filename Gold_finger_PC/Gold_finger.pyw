"""Gold_finger — application de bureau (Windows).

Lance tout ce qu'il faut sur ce PC puis ouvre Gold_finger dans sa propre fenêtre (sans onglets ni barre d'adresse) :
  1. le serveur du site (mon_robot_or/serveur.py) sur http://localhost:8010, sans fenêtre noire ;
  2. le service MT5 (mt5_local/mt5_service.py) s'il ne tourne pas déjà ;
  3. une fenêtre Microsoft Edge en mode application, avec son propre profil (tes analyses, réglages, journal restent dans ce profil).
Quand tu fermes la fenêtre, le serveur du site s'arrête. Le service MT5 (et donc le relais vers le site en ligne) continue.

Rien à installer : Python + Edge (déjà dans Windows 11).
"""
import os
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.dirname(HERE)
SITE = os.path.join(PROJET, "mon_robot_or")
MT5 = os.path.join(PROJET, "mt5_local")
PORT = 8010
URL = f"http://localhost:{PORT}/"
PROFIL = os.path.join(os.environ.get("LOCALAPPDATA", HERE), "Gold_finger", "profil")
NOWIN = 0x08000000   # CREATE_NO_WINDOW
PYW = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
if not os.path.exists(PYW):
    PYW = sys.executable


def repond(url, t=1.5):
    try:
        with urllib.request.urlopen(url, timeout=t):
            return True
    except urllib.error.HTTPError:
        return True   # le serveur répond (même avec une erreur) : il tourne
    except Exception:
        return False


def message(txt):
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, txt, "Gold_finger", 0x10)
    except Exception:
        print(txt)


def edge():
    for base in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""), os.environ.get("LOCALAPPDATA", "")):
        p = os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
        if base and os.path.exists(p):
            return p
    return None


def main():
    os.makedirs(PROFIL, exist_ok=True)
    log = open(os.path.join(HERE, "serveur.log"), "a", encoding="utf-8")
    serveur = None
    # 1. serveur du site (si un autre Gold_finger tourne déjà sur 8010, on le réutilise)
    if not repond(URL + "api/sante"):
        env = dict(os.environ, PORT=str(PORT), HOST="127.0.0.1", PYTHONIOENCODING="utf-8")
        for k in ("USERS", "ADMINS", "ACCES_PUBLIC", "PUBLIC_ACCESS"):   # sur ce PC : toi seul, pas de connexion
            env.pop(k, None)
        serveur = subprocess.Popen([PYW, "-u", "serveur.py"], cwd=SITE, env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=NOWIN)
        for _ in range(60):
            if repond(URL + "api/sante"):
                break
            if serveur.poll() is not None:
                return message("Le serveur du site n'a pas démarré. Regarde Gold_finger_PC\\serveur.log")
            time.sleep(0.25)
    # 2. service MT5 (bougies MT5 en direct, relais, Kronos)
    if os.path.exists(os.path.join(MT5, "mt5_service.py")) and not repond("http://127.0.0.1:8766/etat"):
        subprocess.Popen([PYW, os.path.join(MT5, "mt5_service.py")], cwd=MT5, creationflags=NOWIN)
    # 3. fenêtre de l'application
    e = edge()
    if not e:
        import webbrowser
        webbrowser.open(URL)
        if serveur:
            serveur.wait()
        return
    fen = subprocess.Popen([e, f"--app={URL}", f"--user-data-dir={PROFIL}", "--no-first-run", "--no-default-browser-check",
                            "--disable-features=msEdgeSidebarV2,msHubApps", "--start-maximized",
                            "--disable-background-timer-throttling", "--disable-renderer-backgrounding"])
    fen.wait()
    # Edge peut rendre la main tout de suite si ce profil est déjà ouvert : on attend que plus aucune fenêtre de ce profil ne tourne
    while profil_ouvert():
        time.sleep(5)
    if serveur and serveur.poll() is None:
        serveur.terminate()


def profil_ouvert():
    try:
        out = subprocess.run(["wmic", "process", "where", "name='msedge.exe'", "get", "commandline"], capture_output=True, text=True, creationflags=NOWIN, timeout=10).stdout
        return PROFIL.lower() in out.lower()
    except Exception:
        try:
            ps = f"(Get-CimInstance Win32_Process -Filter \"name='msedge.exe'\").CommandLine -join \"`n\""
            out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, creationflags=NOWIN, timeout=15).stdout
            return PROFIL.lower() in out.lower()
        except Exception:
            return False


if __name__ == "__main__":
    main()
