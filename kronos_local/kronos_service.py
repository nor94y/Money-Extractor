"""Service local Kronos pour Gold_finger (pilotable depuis le site).

Tourne en arrière-plan sur ton PC (démarrage auto avec Windows : installer_demarrage_auto.bat) et répond sur
http://127.0.0.1:8765. Tant que Kronos est « arrêté », le service est léger : la carte graphique n'est pas utilisée.
  GET  /etat                     état : arrete / chargement / pret / erreur
  POST /demarrer                 charge Kronos-small sur la carte graphique (bouton ▶ du site)
  POST /arreter                  décharge Kronos et libère la carte graphique (bouton ⏹ du site)
  GET  /kronos?market=gold&tf=15m prévision (24 scénarios) si Kronos est prêt

Seules les pages Gold_finger (localhost:8010 et le site Vercel) peuvent envoyer les commandes.
Les bougies viennent du même code que Gold_finger (../mon_robot_or/serveur.py).
Options : --demarrer (charge Kronos tout de suite), --port 8765
"""
import gc
import json
import os
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
if sys.stdout is None or sys.stderr is None:   # lancé sans fenêtre (pythonw) : journal dans un fichier
    sys.stdout = sys.stderr = open(os.path.join(HERE, "kronos.log"), "a", encoding="utf-8", buffering=1)
sys.path.insert(0, os.path.join(HERE, "Kronos"))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "mon_robot_or"))
import serveur  # noqa: E402  (bougies : même code que Gold_finger)

PORT = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8765
_ORIG_TXT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mt5_local", "origines.txt")   # ton site, une adresse par ligne
ORIGINS = {"http://localhost:8010", "http://127.0.0.1:8010"} | ({l.strip().rstrip("/") for l in open(_ORIG_TXT, encoding="utf-8") if l.strip().startswith("http")} if os.path.exists(_ORIG_TXT) else set())
PATHS = 24
CONTEXT = 400
HORIZON = {"5m": 24, "15m": 16, "1h": 12, "4h": 12, "1d": 5}
STEP = {"5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
PIP = {"gold": 0.1, "silver": 0.01, "oil": 0.01, "btc": 1, "eth": 0.1, "eurusd": 0.0001, "gbpusd": 0.0001,
       "usdjpy": 0.01, "nas100": 1, "sp500": 1, "us30": 1}
CACHE_S = 600

state = {"etat": "arrete", "device": None, "erreur": None, "depuis": time.time()}
predictor = None
LOCK = threading.Lock()
CACHE = {}


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def load():
    global predictor
    with LOCK:
        if predictor is not None:
            return
        state.update(etat="chargement", erreur=None, depuis=time.time())
        try:
            from model import Kronos, KronosPredictor, KronosTokenizer
            tok = KronosTokenizer.from_pretrained("NeoQuasar/Kronos-Tokenizer-base")
            mdl = Kronos.from_pretrained("NeoQuasar/Kronos-small")
            predictor = KronosPredictor(mdl, tok, max_context=512)
            state.update(etat="pret", device=str(predictor.device), depuis=time.time())
            log("Kronos prêt sur", predictor.device)
        except Exception as e:
            state.update(etat="erreur", erreur=str(e)[:300], depuis=time.time())
            log("Erreur au chargement :", e)


def unload():
    global predictor
    with LOCK:
        predictor = None
        CACHE.clear()
        gc.collect()
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass
        state.update(etat="arrete", device=None, depuis=time.time())
        log("Kronos arrêté, carte graphique libérée")


def forecast(market, tf):
    import numpy as np
    import pandas as pd
    key = (market, tf)
    if key in CACHE and time.time() - CACHE[key][0] < CACHE_S:
        return CACHE[key][1]
    if tf not in HORIZON or market not in serveur.MARKETS:
        raise ValueError("marché / unité inconnus")
    c = serveur.candles(tf, CONTEXT + 1, market)[:-1]          # bougies clôturées seulement
    if len(c) < 100:
        raise ValueError("pas assez de bougies")
    df = pd.DataFrame(c)
    ts = pd.to_datetime(df["time"], unit="s")
    n, step = HORIZON[tf], STEP[tf]
    fut = pd.Series(pd.to_datetime([c[-1]["time"] + step * (k + 1) for k in range(n)], unit="s"))
    x = df[["open", "high", "low", "close", "volume"]].astype(float)
    t0 = time.time()
    with LOCK:
        if predictor is None:
            raise RuntimeError("Kronos arrêté")
        preds = predictor.predict_batch([x] * PATHS, [ts] * PATHS, [fut] * PATHS, pred_len=n, T=1.0, top_p=0.9, sample_count=1, verbose=False)
    closes = np.array([p["close"].values for p in preds])
    highs = np.array([p["high"].values for p in preds]); lows = np.array([p["low"].values for p in preds])
    last, pip, final = float(df["close"].iloc[-1]), PIP[market], closes[:, -1]
    rng = highs.max(axis=1) - lows.min(axis=1)
    out = dict(
        market=market, tf=tf, device=state["device"], calcul_s=round(time.time() - t0, 1), genere=int(time.time()),
        derniere_bougie=int(c[-1]["time"]), dernier_prix=last, horizon_bougies=n, scenarios=PATHS,
        temps=[int(c[-1]["time"] + step * (k + 1)) for k in range(n)],
        median=[round(float(v), 6) for v in np.median(closes, axis=0)],
        p10=[round(float(v), 6) for v in np.percentile(closes, 10, axis=0)],
        p90=[round(float(v), 6) for v in np.percentile(closes, 90, axis=0)],
        proba_hausse=round(float((final > last).mean()) * 100),
        mouvement_median_pips=round(float(np.median(final) - last) / pip),
        range_attendu_pips=round(float(np.median(rng)) / pip),
        haut_probable=round(float(np.percentile(highs.max(axis=1), 75)), 6),
        bas_probable=round(float(np.percentile(lows.min(axis=1), 25)), 6),
    )
    CACHE[key] = (time.time(), out)
    return out


class H(BaseHTTPRequestHandler):
    def origin_ok(self):
        return self.headers.get("Origin") in ORIGINS

    def cors(self):
        o = self.headers.get("Origin")
        if o in ORIGINS:
            self.send_header("Access-Control-Allow-Origin", o)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "X-Gold-Finger")
            self.send_header("Access-Control-Allow-Private-Network", "true")   # page https -> 127.0.0.1 (Chrome)

    def do_OPTIONS(self):
        self.send_response(204 if self.origin_ok() else 403); self.cors(); self.send_header("Content-Length", "0"); self.end_headers()

    def send_json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code); self.cors()
        self.send_header("Content-Type", "application/json"); self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_POST(self):
        # commandes : seulement depuis Gold_finger, avec l'en-tête X-Gold-Finger (force la vérification CORS du navigateur)
        if not self.origin_ok() or self.headers.get("X-Gold-Finger") != "1":
            return self.send_json({"error": "refusé"}, 403)
        u = urllib.parse.urlparse(self.path)
        if u.path == "/demarrer":
            if state["etat"] in ("arrete", "erreur"):
                threading.Thread(target=load, daemon=True).start()
                state["etat"] = "chargement"
            return self.send_json(state)
        if u.path == "/arreter":
            unload()
            return self.send_json(state)
        self.send_json({"error": "introuvable"}, 404)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path in ("/etat", "/sante"):
            return self.send_json(dict(state, modele="Kronos-small"))
        if u.path == "/kronos":
            if state["etat"] != "pret":
                return self.send_json({"error": "Kronos " + state["etat"], "etat": state["etat"]}, 503)
            try:
                return self.send_json(forecast(q.get("market", ["gold"])[0], q.get("tf", ["15m"])[0]))
            except Exception as e:
                return self.send_json({"error": str(e)[:200]}, 500)
        self.send_json({"error": "introuvable"}, 404)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    except OSError:
        log(f"Le port {PORT} est déjà utilisé : le service Kronos tourne sûrement déjà.")
        sys.exit(0)
    log(f"Service Kronos : http://127.0.0.1:{PORT}/etat (Kronos {'en chargement' if '--demarrer' in sys.argv else 'arrêté, à démarrer depuis Gold_finger'})")
    if "--demarrer" in sys.argv:
        threading.Thread(target=load, daemon=True).start()
    srv.serve_forever()
