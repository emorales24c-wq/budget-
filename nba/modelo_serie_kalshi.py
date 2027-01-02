"""Modelo de la serie Excel LADZ (rebotes, asistencias, puntos) contra precios de cierre de Kalshi (NBA, partidos ya jugados).
Proyección: promedio de temporada (partidos anteriores) × local × minutos × ritmo (raíz de ritmo propio·rival / ritmo propio)
× ajuste del rival (rebote ofensivo/defensivo para rebotes; asistencias permitidas para asistencias; puntos permitidos para puntos).
Probabilidad: Poisson para rebotes y asistencias; para puntos, normal con varianza igual a la media × 1.5.
Apuesta: el lado con más ventaja (prob − precio − comisión), solo si la ventaja es > 0.
"""
import json, math, re, time, calendar, datetime, subprocess, unicodedata, collections
import numpy as np
import pandas as pd

def _pois_cdf(k,mu):
    t=math.exp(-mu); s=t
    for i in range(1,int(k)+1):
        t*=mu/i; s+=t
    return s

def _norm_cdf(x,mu,sd):
    return 0.5*(1+math.erf((x-mu)/(sd*math.sqrt(2))))

API = "https://api.elections.kalshi.com/trade-api/v2"
SER = {"KXNBAREB": "reb", "KXNBAAST": "ast", "KXNBAPTS": "pts"}
MES = {m: i+1 for i, m in enumerate(["JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC"])}

def get(url):
    for i in range(4):
        r = subprocess.run(["curl","-sS","-m","30",url], capture_output=True, text=True)
        try:
            d = json.loads(r.stdout)
            if "markets" in d or "candlesticks" in d: return d
        except ValueError: pass
        time.sleep(2*(i+1))
    return None

def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii","ignore").decode().lower()
    s = re.sub(r"[.'’\-]","",s); s = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b","",s)
    return re.sub(r"\s+"," ",s).strip()

def settled(series):
    out, cur = [], ""
    while True:
        d = get(f"{API}/markets?limit=1000&status=settled&series_ticker={series}" + (f"&cursor={cur}" if cur else ""))
        time.sleep(1.0)
        if not d: break
        out += d["markets"]; cur = d.get("cursor") or ""
        if not cur: break
    return out

def close_yes(ticker, start):
    s = ticker.split("-")[0]; end = calendar.timegm(start.timetuple())
    d = get(f"{API}/series/{s}/markets/{ticker}/candlesticks?start_ts={end-3600}&end_ts={end}&period_interval=1")
    time.sleep(0.4)
    if not d: return None
    for c in reversed(d.get("candlesticks", [])):
        try:
            b = float(c["yes_bid"]["close_dollars"]); a = float(c["yes_ask"]["close_dollars"])
        except (KeyError, TypeError, ValueError): continue
        if 0 < a < 1 and b > 0: return b, a
    return None

def fee(c): return math.ceil(0.07*c*(1-c)*100)/100

if __name__ == "__main__":
    import sys
    D = json.load(open("nba/data/nba_data.json")); L = D["logs"]
    T = {r[0]: r for r in D["t"]}
    team_of = {norm(r[0]): r[1] for r in D["p"]}
    pace_lg = np.mean([r[2] for r in D["t"]]); orb_lg = np.mean([r[3] for r in D["t"]])
    drb_lg = np.mean([r[4] for r in D["t"]]); ast_lg = np.mean([r[6] for r in D["t"]]); pts_lg = np.mean([r[5] for r in D["t"]])
    logs = {norm(k): sorted(v, key=lambda r: r[0]) for k, v in L.items()}
    IX = {"pts":5,"reb":6,"ast":7}
    import os
    CACHE = "/tmp/claude-0/-home-user-budget-/d0a99350-63fe-5aee-a3c5-cee0e014777d/scratchpad/serie_rows.json"
    rows = []
    for ser, stat in SER.items():
        if os.path.exists(CACHE): break
        print("descargando", ser, flush=True)
        for m in settled(ser):
            title = m.get("title") or ""
            mm = re.match(r"(.+?):\s*(\d+)\+", title)
            if not mm or m.get("floor_strike") is None: continue
            name = norm(mm.group(1)); line = float(m["floor_strike"])
            ev = re.search(r"-(\d\d)([A-Z]{3})(\d\d)", m.get("event_ticker",""))
            if not ev: continue
            date = f"20{ev.group(1)}-{MES[ev.group(2)]:02d}-{int(ev.group(3)):02d}"
            g = logs.get(name)
            if not g: continue
            idx = [i for i, r in enumerate(g) if r[0] == date]
            if not idx: continue
            i = idx[0]; r = g[i]; hist = g[:i]
            if len(hist) < 8: continue
            tm = team_of.get(name); mt = T.get(tm); opp = T.get(r[1])
            if mt is None or opp is None: continue
            base = np.mean([x[IX[stat]] for x in hist])
            mpct = 1.0  # minutos esperados = promedio de temporada (como en la serie)
            home = math.sqrt(1.01) if r[2] else 1/math.sqrt(1.01)
            pace = math.sqrt(mt[2]*opp[2])/mt[2]
            if stat == "reb":
                adj = ((1-opp[4])/orb_lg + (1-opp[3])/drb_lg)/2
            elif stat == "ast":
                adj = opp[6]/ast_lg
            else:
                adj = opp[5]/pts_lg
            mu = base*home*mpct*pace*adj
            if stat == "pts":
                sd = max(1.0, math.sqrt(mu)*1.5); p_over = 1 - _norm_cdf(line, mu, sd)
            else:
                p_over = 1 - _pois_cdf(math.floor(line), max(mu, 0.01))
            start = datetime.datetime.strptime(m["close_time"][:19], "%Y-%m-%dT%H:%M:%S") - datetime.timedelta(hours=3)
            rows.append(dict(t=m["ticker"], stat=stat, line=line, date=date, mu=mu, p_over=p_over, start=start,
                             result=m.get("result")))
    if os.path.exists(CACHE):
        rows = json.load(open(CACHE))
        for x in rows: x["start"] = datetime.datetime.fromisoformat(x["start"])
    else:
        json.dump([dict(x, start=x["start"].isoformat()) for x in rows], open(CACHE, "w"))
    print("mercados con modelo:", len(rows), flush=True)
    # solo se consulta precio si el modelo tiene una opinión clara (prob. de algún lado >= 55%)
    cand = [x for x in rows if max(x["p_over"], 1-x["p_over"]) >= 0.55]
    print("candidatos con precio:", len(cand), flush=True)
    res = []
    for i, x in enumerate(cand):
        if i % 100 == 0: print("precio", i, "de", len(cand), flush=True)
        q = close_yes(x["t"], x["start"])
        if not q: continue
        b, a = q
        sides = {"O": (x["p_over"], a, x["result"] == "yes"), "U": (1-x["p_over"], 1-b, x["result"] == "no")}
        best = None
        for s, (p, c, win) in sides.items():
            if not (0 < c < 1): continue
            cost = c + fee(c); edge = p - cost
            if best is None or edge > best[0]: best = (edge, s, p, c, win, cost)
        if best is None or best[0] <= 0: continue
        edge, s, p, c, win, cost = best
        pnl = ((1-cost)/cost) if win else -1
        res.append(dict(stat=x["stat"], side=s, p=p, c=c, win=win, pnl=pnl, date=x["date"]))
    df = pd.DataFrame(res)
    df.to_csv("/tmp/claude-0/-home-user-budget-/d0a99350-63fe-5aee-a3c5-cee0e014777d/scratchpad/serie_nba_kalshi.csv", index=False)
    if df.empty:
        print("sin apuestas con ventaja"); sys.exit()
    print("apuestas con ventaja > 0:", len(df), "acierto", round(df.win.mean()*100,1), "ROI", round(df.pnl.mean()*100,1))
    tr = df[df.date < "2026-11-19"]; te = df[df.date >= "2026-11-19"]
    if len(tr): print("antes 19-nov: n", len(tr), "acierto", round(tr.win.mean()*100,1), "ROI", round(tr.pnl.mean()*100,1))
    if len(te): print("desde 19-nov: n", len(te), "acierto", round(te.win.mean()*100,1), "ROI", round(te.pnl.mean()*100,1))
    print(df.groupby(["stat","side"]).agg(n=("win","size"), acierto=("win","mean"), roi=("pnl","mean")).round(3).to_string())
