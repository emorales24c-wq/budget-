"""Picks de spread y moneyline (NFL) con el marcador del modelo de partido (mismas fórmulas que la página).
- Margen del modelo (local − visita) = (pa·ppp_local·(oppp_visita/liga) + ventaja) − (pb·ppp_visita·(oppp_local/liga) − ventaja)
- Pick de spread: si el modelo difiere de la línea por 2+ puntos, se juega el lado que el modelo ve mejor.
- Moneyline: probabilidad local = Φ(margen/13). Local si > 55%, visita si < 45%.
Guarda nfl/data/juegos_picks.json. Califica con games.csv (marcadores reales y spread de cierre)."""
import json, math, os, datetime
import pandas as pd

D = json.load(open("nfl/data/nfl_data.json"))
TR = D["tr"]
LG = {k: sum(v[k] for v in TR.values()) / len(TR) for k in ("oppp",)}
HOME_PTS, SD = 1.0, 13.0
EDGE_MIN, ML_HI, ML_LO = 2.0, 0.55, 0.45
OUT = "nfl/data/juegos_picks.json"

def margen(local, visita):
    A, B = TR[local], TR[visita]  # A = local
    pa = (A["plays"] + B["oplays"]) / 2
    pb = (B["plays"] + A["oplays"]) / 2
    h = pa * A["ppp"] * (B["oppp"] / LG["oppp"]) + HOME_PTS
    a = pb * B["ppp"] * (A["oppp"] / LG["oppp"]) - HOME_PTS
    return h - a

def phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))

def pick_de(m, linea_local):
    """linea_local: spread de cierre desde la perspectiva del local (positivo = local favorito)."""
    edge = m - linea_local
    if edge >= EDGE_MIN: spread = "LOCAL"
    elif edge <= -EDGE_MIN: spread = "VISITA"
    else: spread = None
    p = phi(m / SD)
    ml = "LOCAL" if p > ML_HI else "VISITA" if p < ML_LO else None
    return {"margen_modelo": round(m, 2), "linea_local": linea_local, "ventaja": round(edge, 2),
            "spread": spread, "p_local": round(p, 3), "ml": ml}

hist = json.load(open(OUT)) if os.path.exists(OUT) else {"pendientes": [], "calificados": []}
# 1) juegos que faltan: nuevos picks
for g in D["next"]:
    wk, day, hora, away, home, spr, tot = g
    if spr is None: continue
    pk = pick_de(margen(home, away), spr)
    rec = {"fecha": day, "hora": hora, "visita": away, "local": home, **pk}
    if not any(x["fecha"] == day and x["visita"] == away and x["local"] == home for x in hist["pendientes"]):
        hist["pendientes"].append(rec)

# 2) calificar juegos ya jugados (games.csv: marcadores y spread de cierre)
gm = pd.read_csv("nfl/data/raw/games.csv", low_memory=False)
gm = gm[(gm.season == 2026) & (gm.game_type == "REG") & gm.home_score.notna() & gm.spread_line.notna()]
ya = {(x["fecha"], x["visita"], x["local"]) for x in hist["calificados"]}
nuevos = []
for x in list(hist["pendientes"]):
    row = gm[(gm.gameday == x["fecha"]) & (gm.away_team == x["visita"]) & (gm.home_team == x["local"])]
    if row.empty: continue
    r = row.iloc[0]
    margen_real = float(r.home_score - r.away_score)
    res = {}
    if x["spread"]:
        cover = (margen_real - float(r.spread_line)) if x["spread"] == "LOCAL" else -(margen_real - float(r.spread_line))
        res["spread"] = "W" if cover > 0 else "L" if cover < 0 else "P"
    if x["ml"]:
        gana_local = margen_real > 0
        res["ml"] = "W" if (x["ml"] == "LOCAL") == gana_local else "L"
    nuevos.append({**x, "resultado": res, "marcador": f"{int(r.away_score)}-{int(r.home_score)}"})
    hist["pendientes"].remove(x)
hist["calificados"] += nuevos
json.dump(hist, open(OUT, "w"), ensure_ascii=False, indent=1)

def record(lst, key):
    w = sum(1 for x in lst if x.get("resultado", {}).get(key) == "W")
    l = sum(1 for x in lst if x.get("resultado", {}).get(key) == "L")
    return w, l
print("pendientes:", len(hist["pendientes"]), "| calificados:", len(hist["calificados"]))
for key in ("spread", "ml"):
    w, l = record(hist["calificados"], key)
    print(f"{key}: {w} ganados, {l} perdidos, {round(100*w/(w+l),1) if w+l else 0}%")
