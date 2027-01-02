"""Proyección de juegos NBA (ganador y total) con promedio de los últimos 10 partidos de cada equipo (sin mirar el futuro).
Validación previa (239 juegos 2026): acierto de ganador 64.9%, sesgo de total −1.1 pts.
Guarda nba/data/juegos_nba.json: pendientes (próximos juegos) y calificados (con box score)."""
import json, glob, os, datetime
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data", "juegos_nba.json")

def load_games():
    games = []
    for f in sorted(glob.glob(os.path.join(HERE, "data", "boxscores", "*.json"))):
        g = json.load(open(f)); ts = list(g["teams"].keys())
        if len(ts) != 2: continue
        base = os.path.basename(f)
        date = f"{base[:4]}-{base[4:6]}-{base[6:8]}"; local = base[-8:-5]
        vis = [t for t in ts if t != local][0]
        sc = {t: sum(p[3] for p in g["teams"][t]["players"]) for t in ts}
        games.append((date, vis, local, sc[vis], sc[local]))
    return sorted(set(games))

def history(games):
    h = {}
    for date, v, l, sv, sl in games:
        h.setdefault(v, []).append((date, sv, sl)); h.setdefault(l, []).append((date, sl, sv))
    return h

def proj(h, v, l, date):
    pv = [x for x in h.get(v, []) if x[0] < date][-10:]
    pl = [x for x in h.get(l, []) if x[0] < date][-10:]
    if len(pv) < 8 or len(pl) < 8: return None
    fv = np.mean([x[1] for x in pv]); av = np.mean([x[2] for x in pv])
    fl = np.mean([x[1] for x in pl]); al = np.mean([x[2] for x in pl])
    pts_v = (fv + al) / 2; pts_l = (fl + av) / 2
    return {"visita_pts": round(pts_v, 1), "local_pts": round(pts_l, 1), "total": round(pts_v + pts_l, 1),
            "margen_local": round(pts_l - pts_v, 1), "gana": "LOCAL" if pts_l > pts_v else "VISITA"}

if __name__ == "__main__":
    games = load_games(); h = history(games)
    sched = json.load(open(os.path.join(HERE, "data", "nba_data.json")))["sched"]
    hoy = datetime.date.today().isoformat()
    state = json.load(open(OUT)) if os.path.exists(OUT) else {"pendientes": [], "calificados": []}
    ya = {(x["fecha"], x["visita"], x["local"]) for x in state["calificados"] + state["pendientes"]}
    for s in sched:
        date, time_, away, home = s[0], s[1], s[2], s[3]
        if (date, away, home) in ya or date < hoy: continue
        p = proj(h, away, home, date)
        if p: state["pendientes"].append({"fecha": date, "hora": time_, "visita": away, "local": home, **p})
    # calificar los que ya tienen box score
    real = {(d, v, l): (sv, sl) for d, v, l, sv, sl in games}
    nuevos = []
    for x in list(state["pendientes"]):
        k = (x["fecha"], x["visita"], x["local"])
        if k in real:
            sv, sl = real[k]
            nuevos.append({**x, "real_visita": sv, "real_local": sl, "total_real": sv + sl,
                           "gano_modelo": (x["gana"] == "LOCAL") == (sl > sv)})
            state["pendientes"].remove(x)
    state["calificados"] += nuevos
    json.dump(state, open(OUT, "w"), ensure_ascii=False, indent=1)
    w = sum(1 for x in state["calificados"] if x["gano_modelo"])
    n = len(state["calificados"])
    print(f"pendientes {len(state['pendientes'])} | calificados {n} | acierto ganador {round(100*w/n,1) if n else 0}%")
