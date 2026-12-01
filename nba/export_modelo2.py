"""Exporta nba/data/modelo2.json para el modelo 2 (dashboard web). Lo lee la página desde GitHub al abrirla."""
import json, datetime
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
