"""Relais MT5 -> site en ligne : envoie tes prix MT5 dans une base Upstash (Redis) que le site Vercel lit.

Les visiteurs voient alors tes prix MT5 (or, forex, indices) au lieu de Binance / Yahoo. Si ce relais s'arrête
plus de 3 minutes (PC éteint, MT5 fermé), le site repasse tout seul sur les prix web.

Il faut :
  - le service MT5 qui tourne (lancer_mt5.bat) avec un compte connecté ;
  - un fichier relais.txt à côté de ce script, 2 lignes :
        https://xxxx.upstash.io          (UPSTASH_REDIS_REST_URL ou KV_REST_API_URL)
        le_token_d_ecriture              (UPSTASH_REDIS_REST_TOKEN ou KV_REST_API_TOKEN)

Budget (gratuit Upstash ~500 000 commandes / mois) : 1 commande par minute (nouvelles bougies)
+ 1 commande par marché et par unité de temps chaque heure (historique) ≈ 45 000 + 40 000 / mois.
Lecture seule : aucun ordre n'est passé, rien n'est modifié dans MT5.
"""
import json
import os
import re
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE = "http://127.0.0.1:8766"
MARKETS = ["gold", "silver", "oil", "eurusd", "gbpusd", "audusd", "usdjpy", "nas100", "sp500", "us30", "btc", "eth"]
TFS = ["1m", "5m", "15m", "1h", "4h", "1d"]
LIVE_EVERY, HIST_EVERY, HIST_BARS, LIVE_BARS = 60, 3600, 1500, 3   # nouvelles bougies chaque minute, historique complet chaque heure


def log(*a):
    try:
        print(time.strftime("%H:%M:%S"), *a, flush=True)
    except Exception:
        pass


def config():
    url, tok = os.environ.get("UPSTASH_REDIS_REST_URL") or os.environ.get("KV_REST_API_URL"), os.environ.get("UPSTASH_REDIS_REST_TOKEN") or os.environ.get("KV_REST_API_TOKEN")
    p = os.path.join(HERE, "relais.txt")
    if (not url or not tok) and os.path.exists(p):
        lines = [l.strip() for l in open(p, encoding="utf-8") if l.strip() and not l.startswith("#")]
        if len(lines) >= 2:
            url, tok = lines[0], lines[1]
    if not url or not tok:
        sys.exit("relais.txt manquant : 1re ligne = adresse REST Upstash, 2e ligne = token (voir l'en-tête de relais.py).")
    return url.rstrip("/"), tok


def redis(url, tok, cmd):
    req = urllib.request.Request(url, data=json.dumps(cmd).encode(), headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def bars(market, tf, n):
    with urllib.request.urlopen(f"{SERVICE}/bougies?market={market}&tf={tf}&limit={n}", timeout=60) as r:
        d = json.loads(r.read())
    dec = max(2, d.get("digits") or 5)
    return d.get("symbol"), [[c["time"], round(c["open"], dec), round(c["high"], dec), round(c["low"], dec), round(c["close"], dec), c.get("volume", 0)] for c in d.get("candles", [])]


def tunnel():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tunnel.txt"), encoding="utf-8") as f:
            u = f.read().strip()
        return u if re.match(r"^https://[a-z0-9-]+\.trycloudflare\.com$", u) else None
    except OSError:
        return None


def main():
    url, tok = config()
    while True:   # Internet pas encore prêt (démarrage du PC, partage de connexion…) : on réessaie
        try:
            redis(url, tok, ["PING"]); break
        except Exception as e:
            log("Upstash injoignable, nouvel essai dans 15 s :", e); time.sleep(15)
    log("Upstash joignable. Relais MT5 démarré (Ctrl+C pour arrêter).")
    ok_markets, last_hist, sent_tun = None, 0, None
    while True:
        t0 = time.time()
        try:
            if ok_markets is None or t0 - last_hist >= HIST_EVERY:   # historique complet (1 commande par marché / UT)
                found = []
                for m in MARKETS:
                    try:
                        sym, b = bars(m, "15m", 5)
                    except Exception:
                        continue
                    if not b:
                        continue
                    found.append(m)
                    for tf in TFS:
                        try:
                            _, h = bars(m, tf, HIST_BARS)
                            redis(url, tok, ["SET", f"gf:mt5:{m}:{tf}:h", json.dumps(h, separators=(",", ":")), "EX", 3 * 86400])
                        except Exception as e:
                            log(f"{m} {tf} : {e}")
                ok_markets, last_hist = found, t0
                log("Historique envoyé :", ", ".join(found) or "aucun marché (MT5 connecté ?)")
            live, sec = {}, {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
            for m in ok_markets:
                live[m] = {}
                for tf in TFS:
                    try:   # assez de bougies pour couvrir tout le temps écoulé depuis le dernier historique (pas de trou)
                        live[m][tf] = bars(m, tf, max(LIVE_BARS, int((time.time() - last_hist) / sec[tf]) + 3))[1]
                    except Exception:
                        pass
            pay = {"ts": int(time.time()), "markets": live}
            tun = tunnel()
            if tun:
                pay["tunnel"] = tun   # adresse du tunnel Cloudflare : l'admin y prend les ticks en direct
                try:
                    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tunnel_cle.txt"), encoding="utf-8") as f:
                        pay["tunnel_key"] = f.read().strip()
                except OSError:
                    pass
            redis(url, tok, ["SET", "gf:mt5:live", json.dumps(pay, separators=(",", ":")), "EX", 3600])
            sent_tun = tun
        except Exception as e:
            log("erreur :", e)
        while time.time() - t0 < LIVE_EVERY:   # nouvelle adresse de tunnel : on la publie tout de suite
            time.sleep(1)
            if tunnel() != sent_tun:
                break


if __name__ == "__main__":
    main()
