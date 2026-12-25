"""Exporta nba/data/modelo2.json para el modelo 2 (dashboard web). Lo lee la página desde GitHub al abrirla."""
import json, datetime, os
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # rutas relativas a la raíz del repositorio
D = json.load(open("nba/data/nba_data.json"))
L = D["logs"]; team_of = {r[0]: r[1] for r in D["p"]}
players = []
for name, rows in sorted(L.items()):
    if name not in team_of or not rows: continue
    rows = sorted(rows, key=lambda r: r[0]); n = len(rows)
    a = lambda i: round(sum(r[i] for r in rows) / n, 2)
    players.append({"n": name, "tm": team_of[name], "g": n, "min": a(4), "pts": a(5), "reb": a(6),
                    "ast": a(7), "tpm": a(8), "pra": round(a(5) + a(6) + a(7), 2)})
teams = [{"ab": t[0], "name": t[1], "pace": t[2], "orb": t[3], "drb": t[4], "opp_pts": t[5], "opp_ast": t[6], "opp_tpm": t[7]} for t in D["t"]]
sched = [{"d": g[0], "time": g[1], "away": g[2], "home": g[3]} for g in D["sched"]]
inj = {k: {"st": v.get("st"), "tm": v.get("tm")} for k, v in (D.get("inj") or {}).items()}
out = {"fecha": datetime.date.today().isoformat(), "actualizado": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%MZ"),
       "players": players, "teams": teams, "sched": sched, "inj": inj}
json.dump(out, open("nba/data/modelo2.json", "w"), ensure_ascii=False)
print("modelo2.json:", len(players), "jugadores,", len(sched), "partidos")

# Guardar proyecciones por fecha de juego para comparar después con los resultados reales
import os
PROY = "nba/data/modelo2_proy.json"
hist = json.load(open(PROY)) if os.path.exists(PROY) else {}
LG = {"orb": sum(t["orb"] for t in teams) / len(teams), "drb": sum(t["drb"] for t in teams) / len(teams),
      "pts": sum(t["opp_pts"] for t in teams) / len(teams), "ast": sum(t["opp_ast"] for t in teams) / len(teams),
      "tpm": sum(t["opp_tpm"] for t in teams) / len(teams)}
T = {t["ab"]: t for t in teams}
for g in sched:
    day = g["d"]; rows = []
    for tm, rv, home in ((g["away"], g["home"], False), (g["home"], g["away"], True)):
        if tm not in T or rv not in T: continue
        mt, ot = T[tm], T[rv]
        hm = (1.01 ** 0.5) if home else 1 / (1.01 ** 0.5)
        pace = (mt["pace"] * ot["pace"]) ** 0.5 / mt["pace"]
        offadj = (1 - ot["drb"]) / LG["orb"]; defadj = (1 - ot["orb"]) / LG["drb"]
        for p in [x for x in players if x["tm"] == tm]:
            pr = {"pts": hm * pace * p["pts"] * ot["opp_pts"] / LG["pts"],
                  "reb": hm * pace * p["reb"] * (0.27 * offadj + 0.73 * defadj),
                  "ast": hm * pace * p["ast"] * ot["opp_ast"] / LG["ast"],
                  "tpm": hm * pace * p["tpm"] * ot["opp_tpm"] / LG["tpm"]}
            rows.append({"n": p["n"], "tm": tm, "rival": rv, "home": home,
                         "pts": round(pr["pts"], 2), "reb": round(pr["reb"], 2), "ast": round(pr["ast"], 2),
                         "tpm": round(pr["tpm"], 2), "pra": round(pr["pts"] + pr["reb"] + pr["ast"], 2)})
    if rows:
        hist.setdefault(day, {"generado": out["actualizado"], "filas": []})
        hist[day]["filas"] = rows
        hist[day]["generado"] = out["actualizado"]
json.dump(hist, open(PROY, "w"), ensure_ascii=False)
print("proyecciones guardadas por fecha:", sorted(hist.keys()))
