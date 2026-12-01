"""Gold_finger — logiciel Windows (source de Gold_finger.exe).

Au lancement :
  1. démarre le serveur du site (mon_robot_or/serveur.py) sur http://localhost:8010, sans fenêtre noire ;
  2. démarre le service MT5 (mt5_local/mt5_service.py : prix MT5, relais, tunnel) s'il ne tourne pas ;
  3. ouvre Gold_finger dans sa propre fenêtre (Edge en mode application, profil séparé) ;
  4. met une icône près de l'horloge : Ouvrir · Démarrer avec Windows · Quitter.
Fermer la fenêtre range Gold_finger dans l'icône (le serveur reste prêt) ; « Quitter » arrête tout sauf le service MT5
(qui continue d'alimenter le relais et le tunnel pour ton iPhone).
Une seule instance : relancer le .exe rouvre simplement la fenêtre.

Construire le .exe :  python -m PyInstaller --noconsole --onefile --icon Gold_finger.ico --name Gold_finger gold_finger_app.py
"""
import ctypes
import glob
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

FROZEN = getattr(sys, "frozen", False)
HERE = os.path.dirname(sys.executable if FROZEN else os.path.abspath(__file__))
PROJET = os.path.dirname(HERE)
SITE = os.path.join(PROJET, "mon_robot_or")
MT5 = os.path.join(PROJET, "mt5_local")
ICO = os.path.join(HERE, "Gold_finger.ico")
PORT = 8010
URL = f"http://localhost:{PORT}/"
DATA = os.path.join(os.environ.get("LOCALAPPDATA", HERE), "Gold_finger")
PROFIL = os.path.join(DATA, "profil")
NOWIN = 0x08000000   # CREATE_NO_WINDOW
STARTUP_LNK = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup\Gold_finger.lnk")


def message(txt, title="Gold_finger"):
    try:
        ctypes.windll.user32.MessageBoxW(0, txt, title, 0x10)
    except Exception:
        print(txt)


def pythonw():
    """Python du PC (le serveur et le service MT5 sont des scripts Python)."""
    if not FROZEN:
        p = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        if os.path.exists(p):
            return p
    for name in ("pythonw.exe", "pythonw"):
        p = shutil.which(name)
        if p and "WindowsApps" not in p:
            return p
    for pat in (os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Programs\Python\Python3*\pythonw.exe"), r"C:\Python3*\pythonw.exe", r"C:\Program Files\Python3*\pythonw.exe"):
        found = sorted(glob.glob(pat), reverse=True)
        if found:
            return found[0]
    return None


def repond(url, t=1.5):
    try:
        with urllib.request.urlopen(url, timeout=t):
            return True
    except urllib.error.HTTPError:
        return True
    except Exception:
        return False


def edge():
    for base in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""), os.environ.get("LOCALAPPDATA", "")):
        p = os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
        if base and os.path.exists(p):
            return p
    return None


def ps(cmd, timeout=20):
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd], capture_output=True, text=True, creationflags=NOWIN, timeout=timeout).stdout


class App:
    def __init__(self):
        self.server = None
        self.icon = None
        self.py = pythonw()

    # ---------- services
    def start_services(self):
        os.makedirs(PROFIL, exist_ok=True)
        if not self.py:
            message("Python est introuvable sur ce PC.\nInstalle Python depuis python.org (coche « Add python to PATH »).")
            sys.exit(1)
        if not repond(URL + "api/sante"):
            env = dict(os.environ, PORT=str(PORT), HOST="127.0.0.1", PYTHONIOENCODING="utf-8")
            for k in ("USERS", "ADMINS", "ACCES_PUBLIC", "PUBLIC_ACCESS"):   # sur ce PC : toi seul, pas de connexion
                env.pop(k, None)
            log = open(os.path.join(DATA, "serveur.log"), "a", encoding="utf-8")
            self.server = subprocess.Popen([self.py, "-u", "serveur.py"], cwd=SITE, env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=NOWIN)
            for _ in range(80):
                if repond(URL + "api/sante"):
                    break
                if self.server.poll() is not None:
                    message("Le serveur du site n'a pas démarré.\nDétails : " + os.path.join(DATA, "serveur.log"))
                    sys.exit(1)
                time.sleep(0.25)
        if os.path.exists(os.path.join(MT5, "mt5_service.py")) and not repond("http://127.0.0.1:8766/etat", 3):
            subprocess.Popen([self.py, os.path.join(MT5, "mt5_service.py")], cwd=MT5, creationflags=NOWIN)

    # ---------- fenêtre
    def open_window(self, *_):
        e = edge()
        if not e:
            import webbrowser
            return webbrowser.open(URL)
        subprocess.Popen([e, f"--app={URL}", f"--user-data-dir={PROFIL}", "--no-first-run", "--no-default-browser-check",
                          "--start-maximized", "--disable-background-timer-throttling", "--disable-renderer-backgrounding"], creationflags=NOWIN)

    def close_window(self):
        try:
            ps(f"Get-CimInstance Win32_Process -Filter \"name='msedge.exe'\" | Where-Object {{ $_.CommandLine -like '*{PROFIL}*' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}")
        except Exception:
            pass

    # ---------- démarrage avec Windows
    def autostart_on(self, *_):
        return os.path.exists(STARTUP_LNK)

    def toggle_autostart(self, *_):
        try:
            if os.path.exists(STARTUP_LNK):
                os.remove(STARTUP_LNK)
            else:
                target = sys.executable if FROZEN else self.py
                args = "--tray" if FROZEN else f'"{os.path.abspath(__file__)}" --tray'
                ps(f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{STARTUP_LNK}'); $s.TargetPath='{target}'; $s.Arguments='{args}'; "
                   f"$s.WorkingDirectory='{HERE}'; $s.IconLocation='{ICO},0'; $s.Description='Gold_finger'; $s.Save()")
        except Exception as e:
            message(f"Impossible de régler le démarrage avec Windows : {e}")
        if self.icon:
            self.icon.update_menu()

    # ---------- quitter
    def quit(self, *_):
        self.close_window()
        if self.server and self.server.poll() is None:
            self.server.terminate()
        if self.icon:
            self.icon.stop()

    def run(self, show_window=True):
        self.start_services()
        if show_window:
            self.open_window()
        import pystray
        from PIL import Image
        img = Image.open(ICO) if os.path.exists(ICO) else Image.new("RGB", (64, 64), (245, 184, 28))
        menu = pystray.Menu(
            pystray.MenuItem("Ouvrir Gold_finger", self.open_window, default=True),
            pystray.MenuItem("Démarrer avec Windows", self.toggle_autostart, checked=lambda item: self.autostart_on()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quitter Gold_finger", self.quit))
        self.icon = pystray.Icon("Gold_finger", img, "Gold_finger", menu)
        self.icon.run()


def main():
    # une seule instance : si Gold_finger tourne déjà, on rouvre juste sa fenêtre
    ctypes.windll.kernel32.CreateMutexW(None, False, "Gold_finger_instance_unique")
    if ctypes.windll.kernel32.GetLastError() == 183:   # ERROR_ALREADY_EXISTS
        App().open_window()
        return
    App().run(show_window="--tray" not in sys.argv)


if __name__ == "__main__":
    main()
