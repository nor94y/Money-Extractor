"""Service local MT5 pour Gold_finger : lit les bougies et les prix directement dans tes MetaTrader 5
(XM, The5ers, ...) et les donne à l'onglet Graphiques du site.

- Trouve tout seul les MT5 installés sur ce PC (un processus par MT5 : le module MetaTrader5
  ne parle qu'à un terminal à la fois). Si un MT5 n'est pas ouvert, il est lancé avec le compte enregistré.
- Convertit l'heure du serveur du broker en UTC (comme le reste du site).
- Lecture seule : aucun ordre n'est jamais envoyé.

http://127.0.0.1:8766/etat        terminaux trouvés + connexion
     /bougies?t=ID&market=gold&tf=15m&limit=1000   (ou &symbol=XAUUSD)
     /prix?t=ID&markets=gold,btc   dernier prix bid/ask
     /symboles?t=ID&q=xau          recherche de symboles
"""
import glob
import json
import multiprocessing as mp
import os
import re
import sys
import threading
import time
import urllib.parse
import subprocess
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8766
ORIGINS = {"http://localhost:8010", "http://127.0.0.1:8010", "http://localhost:8011", "http://127.0.0.1:8011"}   # ajoute TON site dans origines.txt
HERE = os.path.dirname(os.path.abspath(__file__))


def extra_origins():
    """Adresses de site en plus (une par ligne) dans origines.txt, ex. https://mon-site.vercel.app"""
    try:
        with open(os.path.join(HERE, "origines.txt"), encoding="utf-8") as f:
            return {l.strip().rstrip("/") for l in f if l.strip().startswith("http")}
    except OSError:
        return set()
CONFIG = os.path.join(HERE, "terminaux.json")   # optionnel : [{"nom": "XM", "chemin": "C:\\...\\terminal64.exe"}]

# noms possibles du même marché selon le broker (on accepte aussi les suffixes : XAUUSD.m, GOLD#, US100Cash...)
CANDIDATS = {
    "gold": ["XAUUSD", "GOLD"], "silver": ["XAGUSD", "SILVER"],
    "oil": ["USOIL", "XTIUSD", "WTI", "USOUSD", "OILCASH", "CRUDE", "OIL", "CL"],
    "btc": ["BTCUSD", "BITCOIN"], "eth": ["ETHUSD", "ETHEREUM"],
    "eurusd": ["EURUSD"], "gbpusd": ["GBPUSD"], "audusd": ["AUDUSD"], "usdjpy": ["USDJPY"],
    "nas100": ["US100", "NAS100", "USTEC", "NDX100", "NQ100", "USTECH"],
    "sp500": ["US500", "SPX500", "SP500", "USSPX500"],
    "us30": ["US30", "DJ30", "WS30", "DOWJONES", "USA30"],
}
TFS = ["1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "1d", "1w", "1M"]


def log(*a):
    try:
        print(time.strftime("%H:%M:%S"), *a, flush=True)
    except Exception:
        pass


def trouver_terminaux():
    """Liste des terminal64.exe : fichier terminaux.json s'il existe, sinon recherche automatique."""
    if os.path.exists(CONFIG):
        with open(CONFIG, encoding="utf-8") as f:
            return [dict(nom=t.get("nom"), chemin=t["chemin"]) for t in json.load(f)]
    vus, out = set(), []
    pf = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432")]
    paths = []
    for base in filter(None, pf):
        paths += glob.glob(os.path.join(base, "*", "terminal64.exe"))
    appdata = os.environ.get("APPDATA", "")
    for o in glob.glob(os.path.join(appdata, "MetaQuotes", "Terminal", "*", "origin.txt")):
        try:
            raw = open(o, "rb").read()
            txt = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", "ignore")
            p = os.path.join(txt.strip().strip("\ufeff"), "terminal64.exe")
            paths.append(p)
        except Exception:
            pass
    for p in paths:
        k = os.path.normcase(os.path.abspath(p))
        if k not in vus and os.path.exists(p):
            vus.add(k)
            out.append(dict(nom=None, chemin=p))
    return out


OFF_FILE = os.path.join(HERE, "decalages.json")   # dernier décalage horaire fiable de chaque MT5 (pour le week-end)


def load_off(chemin):
    try:
        with open(OFF_FILE, encoding="utf-8") as f:
            return json.load(f).get(chemin)
    except Exception:
        return None


def save_off(chemin, h):
    try:
        d = {}
        if os.path.exists(OFF_FILE):
            with open(OFF_FILE, encoding="utf-8") as f:
                d = json.load(f)
        if d.get(chemin) != h:
            d[chemin] = h
            with open(OFF_FILE, "w", encoding="utf-8") as f:
                json.dump(d, f)
    except Exception:
        pass


# ------------------------------------------------------------------ processus MT5 (un par terminal)
def norm(s):
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def worker(chemin, conn):
    import MetaTrader5 as mt5
    TF = {"1m": mt5.TIMEFRAME_M1, "3m": mt5.TIMEFRAME_M3, "5m": mt5.TIMEFRAME_M5, "15m": mt5.TIMEFRAME_M15,
          "30m": mt5.TIMEFRAME_M30, "1h": mt5.TIMEFRAME_H1, "2h": mt5.TIMEFRAME_H2, "4h": mt5.TIMEFRAME_H4,
          "1d": mt5.TIMEFRAME_D1, "1w": mt5.TIMEFRAME_W1, "1M": mt5.TIMEFRAME_MN1}
    st = dict(ok=False, err=None, at=0, off=None, symbols=None, resolved={})

    def connect():
        if st["ok"] and mt5.terminal_info() is not None and mt5.account_info() is not None:
            return True
        if time.time() - st["at"] < 10 and st["err"]:
            return False
        st["at"] = time.time()
        mt5.shutdown()
        if not mt5.initialize(path=chemin, timeout=10000):
            st.update(ok=False, err=f"MT5 non connecté ({mt5.last_error()[1]}) — ouvre ce MT5 et connecte ton compte")
            return False
        if mt5.account_info() is None:
            st.update(ok=False, err="MT5 ouvert mais aucun compte connecté")
            return False
        st.update(ok=True, err=None, symbols=None, resolved={})
        return True

    def symbols():
        if st["symbols"] is None:
            st["symbols"] = list(mt5.symbols_get() or [])
        return st["symbols"]

    def resolve(market=None, symbol=None):
        if symbol:
            return symbol
        if market in st["resolved"]:
            return st["resolved"][market]
        best = None
        for rank, cand in enumerate(CANDIDATS.get(market, [])):
            for s in symbols():
                if re.search(r"(^|\\)(STOCKS?|ETFS?|WARRANTS?|SHARES?|ACTIONS?)(\\|$)", (s.path or "").upper()):
                    continue   # jamais une action / un ETF à la place d'un marché (ex. action « WTI » ≠ pétrole)
                n = norm(s.name)
                if n.startswith(cand) and len(n) - len(cand) <= 6:
                    score = (rank, n != cand, not s.visible, len(n))
                    if best is None or score < best[0]:
                        best = (score, s.name)
            if best:
                break
        name = best[1] if best else None
        st["resolved"][market] = name
        return name

    def offset():
        """Décalage heure serveur - UTC (en s), mesuré sur un tick récent ; sinon règle GMT+2/+3 (heure d'été US)."""
        now = time.time()
        names = [n for n in (resolve("btc"), resolve("gold"), resolve("eurusd")) if n]
        for n in names:
            mt5.symbol_select(n, True)
            t = mt5.symbol_info_tick(n)
            if t and t.time:
                d = t.time - now
                h = round(d / 3600) * 3600
                # tick « frais » seulement : décalage serveur réaliste (-12 h..+14 h) et à moins de 2 min d'une heure ronde
                # (le week-end le dernier tick date de vendredi : ne surtout pas s'en servir)
                if -12 * 3600 <= h <= 14 * 3600 and abs(d - h) < 120:
                    st["off"] = h
                    save_off(chemin, h)
                    return h
        if st["off"] is None:
            st["off"] = load_off(chemin)
        if st["off"] is not None:
            return st["off"]
        y = time.gmtime(now).tm_year
        # heure d'été US : 2e dimanche de mars -> 1er dimanche de novembre
        def nth_sunday(month, n):
            for day in range(1, 15):
                if time.gmtime(time.mktime((y, month, day, 12, 0, 0, 0, 0, 0))).tm_wday == 6:
                    return time.mktime((y, month, day + 7 * (n - 1), 7, 0, 0, 0, 0, 0))
        summer = nth_sunday(3, 2) <= now < nth_sunday(11, 1)
        return 3 * 3600 if summer else 2 * 3600

    def handle(cmd, a):
        if cmd == "info":
            ok = connect()
            out = dict(ok=ok, err=st["err"], chemin=chemin)
            if ok:
                ai, ti = mt5.account_info(), mt5.terminal_info()
                out.update(company=ai.company, server=ai.server, demo=ai.trade_mode == 0, name=ti.name,
                           offset=offset())
            return out
        if not connect():
            raise RuntimeError(st["err"])
        if cmd == "rates":
            sym = resolve(a.get("market"), a.get("symbol"))
            if not sym:
                raise RuntimeError(f"marché {a.get('market')} introuvable chez ce broker")
            tf = a.get("tf", "15m")
            SEC = {"1s": 1, "5s": 5, "15s": 15, "30s": 30}
            if tf not in TF and tf not in SEC:
                raise ValueError("unité de temps")
            mt5.symbol_select(sym, True)
            n = max(10, min(50000, int(a.get("limit", 1000))))
            start = max(0, int(a.get("start") or 0))   # >0 : bougies plus anciennes (défilement vers la gauche)
            info = mt5.symbol_info(sym)
            if tf in SEC:   # bougies en secondes : fabriquées à partir des ticks (bid), volume = nombre de ticks
                secs, off = SEC[tf], offset()
                last = mt5.symbol_info_tick(sym)
                to = int(last.time if last and last.time else time.time() + off) - start * secs + 1
                frm = to - min(n, 20000) * secs - secs
                ticks = mt5.copy_ticks_range(sym, frm, to, mt5.COPY_TICKS_ALL)
                bars = []
                for t in ticks if ticks is not None else []:
                    bid, ask = float(t["bid"]), float(t["ask"])
                    if bid <= 0:
                        continue
                    b = int(t["time"]) // secs * secs - off
                    if bars and bars[-1]["time"] == b:
                        k = bars[-1]; k["high"] = max(k["high"], bid); k["low"] = min(k["low"], bid); k["close"] = bid; k["volume"] += 1; k["_s"] += ask - bid
                    else:
                        bars.append(dict(time=b, open=bid, high=bid, low=bid, close=bid, volume=1, _s=ask - bid))
                pt = info.point if info and info.point else 0
                for k in bars:
                    k["spread"] = round(k.pop("_s") / k["volume"] / pt) if pt else 0
                return dict(symbol=sym, digits=info.digits if info else None, point=pt, offset=off, candles=bars[-n:])
            r = mt5.copy_rates_from_pos(sym, TF[tf], start, n)
            if r is None or len(r) == 0:
                time.sleep(0.4)   # premier accès : MT5 télécharge l'historique
                r = mt5.copy_rates_from_pos(sym, TF[tf], start, n)
            if r is None and start:
                r = []
            if r is None:
                raise RuntimeError(f"pas de bougies pour {sym} ({mt5.last_error()[1]})")
            off = offset() if tf not in ("1d", "1w", "1M") else 0   # D1/W1 : on garde la date du broker
            return dict(symbol=sym, digits=info.digits if info else None, point=info.point if info else 0, offset=off,
                        candles=[dict(time=int(x["time"]) - off, open=float(x["open"]), high=float(x["high"]),
                                      low=float(x["low"]), close=float(x["close"]), volume=int(x["tick_volume"]), spread=int(x["spread"])) for x in r])
        if cmd == "ticks":
            out, off = {}, offset()
            keys = [("m:" + m, m, None) for m in a.get("markets", [])] + [("s:" + x, None, x) for x in a.get("symbols", [])]
            for k, m, x in keys:
                sym = resolve(m, x)
                if not sym:
                    continue
                if sym not in st.setdefault("sel", set()):
                    mt5.symbol_select(sym, True); st["sel"].add(sym)
                t = mt5.symbol_info_tick(sym)
                if t:
                    out[k[2:] if a.get("legacy") else k] = dict(symbol=sym, bid=t.bid, ask=t.ask, time=int(t.time) - off, ms=int(t.time_msc) - off * 1000)
            return out
        if cmd == "search":
            q = norm(a.get("q", ""))
            res = [dict(name=s.name, desc=s.description, path=s.path) for s in symbols()
                   if not q or q in norm(s.name) or q in norm(s.description or "")]
            res.sort(key=lambda s: (not norm(s["name"]).startswith(q), len(s["name"])))
            return res[:60]
        raise ValueError("commande inconnue")

    while True:
        try:
            cmd, a = conn.recv()
        except EOFError:
            break
        try:
            conn.send((True, handle(cmd, a)))
        except Exception as e:
            conn.send((False, str(e)))


class Terminal:
    def __init__(self, i, nom, chemin):
        self.id, self.nom, self.chemin = str(i), nom, chemin
        self.lock = threading.Lock()
        self.proc = self.conn = None
        self.info = {}

    def ask(self, cmd, a=None, timeout=60):
        with self.lock:
            if self.proc is None or not self.proc.is_alive():
                self.conn, child = mp.Pipe()
                self.proc = mp.Process(target=worker, args=(self.chemin, child), daemon=True)
                self.proc.start()
            self.conn.send((cmd, a or {}))
            if not self.conn.poll(timeout):
                self.proc.kill(); self.proc = None
                raise RuntimeError("MT5 ne répond pas")
            ok, res = self.conn.recv()
        if not ok:
            raise RuntimeError(res)
        return res

    def label(self):
        if self.nom:
            return self.nom
        c = (self.info.get("company") or "") + " " + (self.info.get("server") or "")
        for k, v in (("XM", "XM"), ("5ERS", "The5ers"), ("FIVE PERCENT", "The5ers"), ("FTMO", "FTMO"), ("ICMARKETS", "IC Markets")):
            if k in norm(c) or k in c.upper():
                return v
        return self.info.get("company") or os.path.basename(os.path.dirname(self.chemin))


TERMINAUX = []


def etat():
    def check(t):
        if t.info.get("ok") is False and time.time() - t.info.get("_at", 0) < 30:
            return   # terminal en échec : on ne le re-teste qu'une fois toutes les 30 s
        if t.lock.locked() and t.info:
            return   # déjà occupé (téléchargement d'historique…) : on garde le dernier état
        try:
            t.info = t.ask("info", timeout=40)
        except Exception as e:
            t.info = dict(ok=False, err=str(e))
        t.info["_at"] = time.time()
    th = [threading.Thread(target=check, args=(t,)) for t in TERMINAUX]
    [x.start() for x in th]
    [x.join(45) for x in th]
    out = []
    for t in TERMINAUX:
        out.append(dict(id=t.id, label=t.label(), ok=t.info.get("ok"), err=t.info.get("err"),
                        server=t.info.get("server"), demo=t.info.get("demo"), dossier=os.path.dirname(t.chemin)))
    return dict(service="mt5", version=1, terminaux=out)


def term(q):
    tid = q.get("t", [None])[0]
    for t in TERMINAUX:
        if tid is None or t.id == tid:
            return t
    raise ValueError("terminal inconnu")


class H(BaseHTTPRequestHandler):
    def origin_ok(self):
        o = self.headers.get("Origin")
        return (o is None or o in ORIGINS or o in extra_origins() or bool(re.match(r"^http://(localhost|127\.0\.0\.1):\d+$", o)))

    def cors(self):
        o = self.headers.get("Origin")
        if o and self.origin_ok():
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

    def from_internet(self):
        # cloudflared ajoute ces en-têtes à chaque requête venue d'Internet ; en local ils n'existent pas
        return bool(self.headers.get("Cf-Connecting-Ip") or self.headers.get("Cf-Ray"))

    def do_POST(self):
        if self.from_internet():
            return self.send_json({"error": "refusé"}, 403)
        # commandes (relais, Kronos) : seulement depuis Gold_finger, avec l'en-tête X-Gold-Finger (vérification CORS forcée)
        o = self.headers.get("Origin")
        if not o or not self.origin_ok() or self.headers.get("X-Gold-Finger") != "1":
            return self.send_json({"error": "refusé"}, 403)
        u = urllib.parse.urlparse(self.path)
        try:
            return self.send_json(pc_cmd(u.path.strip("/").replace("pc/", "", 1)))
        except Exception as e:
            return self.send_json({"error": str(e)}, 502)

    def do_GET(self):
        if not self.origin_ok():
            return self.send_json({"error": "origine refusée"}, 403)
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        g = lambda k, d=None: q.get(k, [d])[0]
        if self.from_internet():   # visiteurs du site : seulement les derniers ticks des marchés du site
            if u.path != "/tick":
                return self.send_json({"error": "refusé"}, 403)
            import hmac
            if not hmac.compare_digest(g("key", "") or "", tunnel_cle()):   # réservé à l'admin du site
                return self.send_json({"error": "refusé"}, 403)
            keys = [k for k in g("k", "").split(",") if re.match(r"^m:[a-z0-9]{2,12}$", k)][:12]
            try:
                return self.tick(TERMINAUX[0] if TERMINAUX else None, keys, g("since", "0"), public=True)
            except Exception as e:
                return self.send_json({"error": str(e)}, 502)
        try:
            if u.path == "/tick":
                return self.tick(term(q), [k for k in g("k", "").split(",") if k[:2] in ("m:", "s:")][:40], g("since", "0"))
            if u.path == "/pc":
                return self.send_json(pc_etat())
            if u.path == "/etat":
                return self.send_json(etat())
            if u.path == "/bougies":
                return self.send_json(term(q).ask("rates", dict(market=g("market"), symbol=g("symbol"), tf=g("tf", "15m"), limit=g("limit", "1000"), start=g("start", "0"))))
            if u.path == "/prix":
                return self.send_json(term(q).ask("ticks", dict(markets=[m for m in g("markets", "").split(",") if m], legacy=True)))
            if u.path == "/flux":
                return self.flux(term(q), [k for k in g("k", "").split(",") if k[:2] in ("m:", "s:")][:40])
            if u.path == "/symboles":
                return self.send_json(term(q).ask("search", dict(q=g("q", ""))))
            return self.send_json({"error": "introuvable"}, 404)
        except Exception as e:
            return self.send_json({"error": str(e)}, 502)

    PUBLIC_WAIT = {"n": 0}

    def tick(self, t, keys, since, public=False):
        if not t or not keys:
            return self.send_json({"error": "k= manquant"}, 400)
        try:
            since = int(since or 0)
        except ValueError:
            since = 0
        hub = Hub.of(t)
        hub.sub(keys)
        lim = public and H.PUBLIC_WAIT["n"] >= 150   # le tunnel gratuit accepte 200 requêtes en cours au maximum
        if public and not lim:
            H.PUBLIC_WAIT["n"] += 1
        try:
            end = time.time() + (0 if lim else 8)
            while True:
                with hub.cond:
                    out = {k: hub.ticks[k] for k in keys if k in hub.ticks and hub.ticks[k]["ms"] > since}
                    left = end - time.time()
                    if out or left <= 0:
                        break
                    hub.cond.wait(min(left, 1))
            return self.send_json({"ticks": out, "now": int(time.time() * 1000)})
        finally:
            if public and not lim:
                H.PUBLIC_WAIT["n"] -= 1
            threading.Timer(15, hub.unsub, args=(keys,)).start()   # garde le marché « surveillé » entre deux demandes

    def flux(self, t, keys):
        if not keys:
            return self.send_json({"error": "k= manquant (m:gold, s:XAUUSD…)"}, 400)
        hub = Hub.of(t)
        self.send_response(200); self.cors()
        self.send_header("Content-Type", "text/event-stream"); self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no"); self.end_headers()
        sent = {}
        hub.sub(keys)
        try:
            self.wfile.write(b"retry: 1500\n\n"); self.wfile.flush()
            last_ping = time.time()
            while True:
                with hub.cond:
                    hub.cond.wait(10)
                    snap = {k: hub.ticks.get(k) for k in keys}
                out = {k: v for k, v in snap.items() if v and sent.get(k) != (v["ms"], v["bid"], v["ask"])}
                if out:
                    for k, v in out.items():
                        sent[k] = (v["ms"], v["bid"], v["ask"])
                    self.wfile.write(b"data: " + json.dumps(out).encode() + b"\n\n"); self.wfile.flush()
                elif time.time() - last_ping > 10:
                    self.wfile.write(b": ping\n\n"); self.wfile.flush(); last_ping = time.time()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            hub.unsub(keys)

    def log_message(self, *a):
        pass


class Hub:
    """Lit les derniers ticks des clés demandées par les pages ouvertes (toutes les 50 ms) et réveille les flux."""
    _all, _lock = {}, threading.Lock()

    @classmethod
    def of(cls, t):
        with cls._lock:
            if t.id not in cls._all:
                cls._all[t.id] = Hub(t)
            return cls._all[t.id]

    def __init__(self, t):
        self.t, self.cond, self.ticks, self.want = t, threading.Condition(), {}, {}
        threading.Thread(target=self.loop, daemon=True).start()

    def sub(self, keys):
        with self.cond:
            for k in keys:
                self.want[k] = self.want.get(k, 0) + 1

    def unsub(self, keys):
        with self.cond:
            for k in keys:
                self.want[k] = self.want.get(k, 1) - 1
                if self.want[k] <= 0:
                    self.want.pop(k, None)

    def loop(self):
        while True:
            with self.cond:
                keys = list(self.want)
            if not keys:
                time.sleep(0.2); continue
            try:
                r = self.t.ask("ticks", dict(markets=[k[2:] for k in keys if k.startswith("m:")], symbols=[k[2:] for k in keys if k.startswith("s:")]), timeout=5)
                with self.cond:
                    changed = False
                    for k, v in r.items():
                        o = self.ticks.get(k)
                        if not o or (o["ms"], o["bid"], o["ask"]) != (v["ms"], v["bid"], v["ask"]):
                            self.ticks[k] = v; changed = True
                    if changed:
                        self.cond.notify_all()
            except Exception:
                time.sleep(1)
            time.sleep(0.05)


# ------------------------------------------------------------------ pilotage depuis le site (bouton 🖥️ PC, admin)
KRONOS_DIR = os.path.join(os.path.dirname(HERE), "kronos_local")
RELAIS_AUTO = os.path.join(HERE, "relais_auto.txt")   # présent = le relais démarre avec ce service
_RELAIS = {"proc": None}
NOWIN = 0x08000000 if os.name == "nt" else 0   # pas de fenêtre noire


def relais_on():
    p = _RELAIS["proc"]
    return p is not None and p.poll() is None


def relais_start():
    if relais_on():
        return
    if not os.path.exists(os.path.join(HERE, "relais.txt")):
        raise RuntimeError("relais.txt manquant (adresse + token Upstash)")
    log_f = open(os.path.join(HERE, "relais.log"), "a", encoding="utf-8")
    _RELAIS["proc"] = subprocess.Popen([sys.executable, "-u", os.path.join(HERE, "relais.py")], cwd=HERE, stdout=log_f, stderr=subprocess.STDOUT, creationflags=NOWIN)


def relais_stop():
    p = _RELAIS["proc"]
    if p is not None and p.poll() is None:
        p.terminate()
    _RELAIS["proc"] = None


def relais_last_log():
    try:
        with open(os.path.join(HERE, "relais.log"), encoding="utf-8", errors="replace") as f:
            return [l.strip() for l in f.readlines()[-3:] if l.strip()]
    except OSError:
        return []


def kronos_call(path, post=False):
    req = urllib.request.Request("http://127.0.0.1:8765" + path, method="POST" if post else "GET",
                                 headers={"Origin": "http://localhost:8010", "X-Gold-Finger": "1"}, data=b"" if post else None)
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read() or b"{}")


def kronos_etat():
    try:
        return kronos_call("/etat").get("etat", "?")
    except Exception:
        return "absent"


def kronos_service_start():
    """Lance le petit service Kronos (invisible) s'il ne tourne pas, comme son .vbs."""
    if kronos_etat() != "absent":
        return
    vbs = os.path.join(KRONOS_DIR, "service_invisible.vbs")
    if not os.path.exists(vbs):
        raise RuntimeError("kronos_local introuvable")
    subprocess.Popen(["wscript", vbs], cwd=KRONOS_DIR, creationflags=NOWIN)
    for _ in range(30):
        time.sleep(0.5)
        if kronos_etat() != "absent":
            return


TUNNEL_AUTO = os.path.join(HERE, "tunnel_auto.txt")   # présent = le tunnel démarre avec ce service
TUNNEL_TXT = os.path.join(HERE, "tunnel.txt")         # adresse actuelle du tunnel (lue par relais.py)
_TUN = {"proc": None, "url": None, "want": False}
TUNNEL_CLE = os.path.join(HERE, "tunnel_cle.txt")   # clé secrète du tunnel : seul le compte admin du site la reçoit


def tunnel_cle():
    try:
        k = open(TUNNEL_CLE, encoding="utf-8").read().strip()
        if len(k) >= 20:
            return k
    except OSError:
        pass
    import secrets
    k = secrets.token_urlsafe(24)
    open(TUNNEL_CLE, "w", encoding="utf-8").write(k)
    return k


def cloudflared_exe():
    import shutil
    p = shutil.which("cloudflared")
    if p:
        return p
    for base in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""), os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Links")):
        for c in (os.path.join(base, "cloudflared", "cloudflared.exe"), os.path.join(base, "cloudflared.exe")):
            if base and os.path.exists(c):
                return c
    return None


def tunnel_on():
    p = _TUN["proc"]
    return p is not None and p.poll() is None


def _tunnel_url(u):
    _TUN["url"] = u
    try:
        if u:
            open(TUNNEL_TXT, "w", encoding="utf-8").write(u)
        elif os.path.exists(TUNNEL_TXT):
            os.remove(TUNNEL_TXT)
    except OSError:
        pass


def _tunnel_run():
    """Garde le tunnel en vie tant qu'il est voulu (redémarre s'il tombe) et note son adresse."""
    tunnel_cle()
    while _TUN["want"]:
        exe = cloudflared_exe()
        if not exe:
            log("Tunnel : cloudflared introuvable (winget install --id Cloudflare.cloudflared)")
            _TUN["want"] = False
            break
        log_f = open(os.path.join(HERE, "tunnel.log"), "a", encoding="utf-8", errors="replace")
        p = subprocess.Popen([exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{PORT}"], cwd=HERE,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=NOWIN, text=True, encoding="utf-8", errors="replace")
        _TUN["proc"] = p
        for line in p.stdout:
            log_f.write(line); log_f.flush()
            m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
            if m and m.group(0) != _TUN["url"]:
                _tunnel_url(m.group(0)); log("Tunnel ouvert :", m.group(0))
        p.wait(); log_f.close()
        _tunnel_url(None)
        if _TUN["want"]:
            time.sleep(10)


def tunnel_start():
    if tunnel_on() or _TUN["want"]:
        return
    if not cloudflared_exe():
        raise RuntimeError("cloudflared n'est pas installé : winget install --id Cloudflare.cloudflared")
    _TUN["want"] = True
    threading.Thread(target=_tunnel_run, daemon=True).start()


def tunnel_stop():
    _TUN["want"] = False
    p = _TUN["proc"]
    if p is not None and p.poll() is None:
        p.terminate()
    _tunnel_url(None)


def pc_etat():
    return {"service": True, "relais": relais_on(), "relais_auto": os.path.exists(RELAIS_AUTO), "relais_log": relais_last_log(),
            "relais_config": os.path.exists(os.path.join(HERE, "relais.txt")), "kronos": kronos_etat(),
            "tunnel": tunnel_on(), "tunnel_url": _TUN["url"], "tunnel_auto": os.path.exists(TUNNEL_AUTO), "cloudflared": bool(cloudflared_exe())}


def pc_cmd(cmd):
    if cmd == "relais/demarrer":
        relais_start()
    elif cmd == "relais/arreter":
        relais_stop()
    elif cmd == "relais/auto":
        if os.path.exists(RELAIS_AUTO):
            os.remove(RELAIS_AUTO)
        else:
            open(RELAIS_AUTO, "w").write("le relais démarre avec le service MT5\n")
    elif cmd == "tunnel/demarrer":
        tunnel_start()
        if not os.path.exists(TUNNEL_AUTO):
            open(TUNNEL_AUTO, "w").write("le tunnel démarre avec le service MT5\n")
    elif cmd == "tunnel/arreter":
        tunnel_stop()
        if os.path.exists(TUNNEL_AUTO):
            os.remove(TUNNEL_AUTO)
    elif cmd == "kronos/demarrer":
        kronos_service_start()
        kronos_call("/demarrer", True)
    elif cmd == "kronos/arreter":
        if kronos_etat() != "absent":
            kronos_call("/arreter", True)
    else:
        raise ValueError("commande inconnue")
    return pc_etat()


def main():
    for i, t in enumerate(trouver_terminaux()):
        TERMINAUX.append(Terminal(i, t["nom"], t["chemin"]))
    if not TERMINAUX:
        log("Aucun MetaTrader 5 trouvé sur ce PC (ou indique-les dans terminaux.json).")
    for t in TERMINAUX:
        log("MT5 trouvé :", t.chemin)
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    except OSError:
        log(f"Le port {PORT} est déjà utilisé : le service MT5 tourne sûrement déjà.")
        return
    log(f"Service MT5 : http://127.0.0.1:{PORT}/etat  (Ctrl+C pour arrêter)")
    if os.path.exists(RELAIS_AUTO):   # le relais démarre avec le service (réglable depuis le bouton 🖥️ PC du site)
        try:
            relais_start(); log("Relais MT5 démarré automatiquement.")
        except Exception as e:
            log("Relais non démarré :", e)
    def veille():   # relais automatique tombé (coupure Internet…) : on le relance
        while True:
            time.sleep(30)
            if os.path.exists(RELAIS_AUTO) and not relais_on():
                try:
                    relais_start(); log("Relais relancé.")
                except Exception:
                    pass
    threading.Thread(target=veille, daemon=True).start()
    _tunnel_url(None)
    if os.path.exists(TUNNEL_AUTO):
        try:
            tunnel_start(); log("Tunnel Cloudflare en cours d'ouverture.")
        except Exception as e:
            log("Tunnel non démarré :", e)
    srv.serve_forever()


if __name__ == "__main__":
    mp.freeze_support()
    main()
