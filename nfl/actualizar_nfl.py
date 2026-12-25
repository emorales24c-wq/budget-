"""Descarga los stats NFL (nflverse) y regenera el dashboard de props NFL.

Uso:  python3 nfl/actualizar_nfl.py
Fuentes (datos abiertos de nflverse en GitHub):
  - stats por jugador y semana: nflverse-data, release "stats_player"
  - calendario, marcadores y líneas: nfldata/data/games.csv
"""
import datetime, json, os, subprocess, sys, time
import pandas as pd

SEASON = 2026
HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "data", "raw")
JSON_OUT = os.path.join(HERE, "data", "nfl_data.json")
HTML_TPL = os.path.join(HERE, "plantilla_nfl.html")
HTML_OUT = os.path.join(HERE, "proyecciones-nfl.html")
HOY = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date()  # fecha de Nueva York (el servidor está en UTC)
FECHA = f"{HOY.day}-{['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'][HOY.month-1]}-{HOY.year}"

URL_STATS = f"https://github.com/nflverse/nflverse-data/releases/download/stats_player/stats_player_week_{SEASON}.csv"
URL_GAMES = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"
URL_SNAPS = f"https://github.com/nflverse/nflverse-data/releases/download/snap_counts/snap_counts_{SEASON}.csv"
URL_INJ = f"https://github.com/nflverse/nflverse-data/releases/download/injuries/injuries_{SEASON}.csv"
URL_PLAYERS = "https://github.com/nflverse/nflverse-data/releases/download/players/players.csv"  # une IDs de snaps (pfr) y stats (gsis)
# stats de equipo de teamrankings.com (temporada actual)
TR_STATS = [("plays", "plays-per-game"), ("oplays", "opponent-plays-per-game"),
            ("ppp", "points-per-play"), ("oppp", "opponent-points-per-play"),
            ("ypp", "yards-per-play"), ("oypp", "opponent-yards-per-play"),
            ("pass", "passing-yards-per-game"), ("opass", "opponent-passing-yards-per-game"),
            ("rush", "rushing-yards-per-game"), ("orush", "opponent-rushing-yards-per-game"),
            ("third", "third-down-conversion-pct"), ("othird", "opponent-third-down-conversion-pct"),
            ("rz", "red-zone-scoring-pct"), ("orz", "opponent-red-zone-scoring-pct"),
            ("pts", "points-per-game"), ("opts", "opponent-points-per-game")]
TRMAP = {"Arizona": "ARI", "Atlanta": "ATL", "Baltimore": "BAL", "Buffalo": "BUF", "Carolina": "CAR", "Chicago": "CHI",
         "Cincinnati": "CIN", "Cleveland": "CLE", "Dallas": "DAL", "Denver": "DEN", "Detroit": "DET", "Green Bay": "GB",
         "Houston": "HOU", "Indianapolis": "IND", "Jacksonville": "JAX", "Kansas City": "KC", "LA Chargers": "LAC",
         "LA Rams": "LA", "Las Vegas": "LV", "Miami": "MIA", "Minnesota": "MIN", "NY Giants": "NYG", "NY Jets": "NYJ",
         "New England": "NE", "New Orleans": "NO", "Philadelphia": "PHI", "Pittsburgh": "PIT", "San Francisco": "SF",
         "Seattle": "SEA", "Tampa Bay": "TB", "Tennessee": "TEN", "Washington": "WAS"}

SHRINK_GAMES = 3  # con pocos partidos, el factor de defensa se acerca a 1.00
SHRINK_RARE = 8   # touchdowns e intercepciones son raros: se encogen más
RARE = {"ptd", "int", "rtd", "rectd"}
POS = ["QB", "RB", "WR", "TE"]
# stats por partido que usa el modelo (columnas de nflverse)
STATS = [("cmp", "completions"), ("att", "attempts"), ("pyd", "passing_yards"), ("ptd", "passing_tds"),
         ("int", "passing_interceptions"), ("car", "carries"), ("ryd", "rushing_yards"), ("rtd", "rushing_tds"),
         ("tgt", "targets"), ("rec", "receptions"), ("recyd", "receiving_yards"), ("rectd", "receiving_tds")]
TEAMS = {"ARI": "Arizona Cardinals", "ATL": "Atlanta Falcons", "BAL": "Baltimore Ravens", "BUF": "Buffalo Bills",
         "CAR": "Carolina Panthers", "CHI": "Chicago Bears", "CIN": "Cincinnati Bengals", "CLE": "Cleveland Browns",
         "DAL": "Dallas Cowboys", "DEN": "Denver Broncos", "DET": "Detroit Lions", "GB": "Green Bay Packers",
         "HOU": "Houston Texans", "IND": "Indianapolis Colts", "JAX": "Jacksonville Jaguars", "KC": "Kansas City Chiefs",
         "LA": "Los Angeles Rams", "LAC": "Los Angeles Chargers", "LV": "Las Vegas Raiders", "MIA": "Miami Dolphins",
         "MIN": "Minnesota Vikings", "NE": "New England Patriots", "NO": "New Orleans Saints", "NYG": "New York Giants",
         "NYJ": "New York Jets", "PHI": "Philadelphia Eagles", "PIT": "Pittsburgh Steelers", "SEA": "Seattle Seahawks",
         "SF": "San Francisco 49ers", "TB": "Tampa Bay Buccaneers", "TEN": "Tennessee Titans", "WAS": "Washington Commanders"}


def fetch(url, path):
    for intento in range(4):
        r = subprocess.run(["curl", "-sSL", "-f", "-m", "120", "-o", path, url])
        if r.returncode == 0:
            return
        time.sleep(2 ** (intento + 1))
    sys.exit(f"No se pudo descargar {url}")


os.makedirs(RAW, exist_ok=True)
fetch(URL_STATS, os.path.join(RAW, f"stats_player_week_{SEASON}.csv"))
fetch(URL_GAMES, os.path.join(RAW, "games.csv"))
fetch(URL_SNAPS, os.path.join(RAW, f"snap_counts_{SEASON}.csv"))
fetch(URL_PLAYERS, os.path.join(RAW, "players.csv"))
try:
    fetch(URL_INJ, os.path.join(RAW, f"injuries_{SEASON}.csv"))
except SystemExit:
    print("  aviso: no se pudo bajar el reporte de lesiones")
for _, slug in TR_STATS:
    r = subprocess.run(["curl", "-sS", "-f", "-m", "60", "-A", "Mozilla/5.0", "-o", os.path.join(RAW, "tr_" + slug + ".html"),
                        f"https://www.teamrankings.com/nfl/stat/{slug}"])
    if r.returncode:
        sys.exit(f"No se pudo descargar teamrankings {slug}")
    time.sleep(1)


def num(v):
    v = str(v).strip()
    if v in ("", "--", "nan"):
        return None
    return float(v.replace("%", "")) / 100 if v.endswith("%") else float(v)


TR = {a: {} for a in TEAMS}
for key, slug in TR_STATS:
    t = pd.read_html(os.path.join(RAW, "tr_" + slug + ".html"))[0]
    col = t.columns[2]
    for _, r in t.iterrows():
        TR[TRMAP[r.Team]][key] = num(r[col])

st = pd.read_csv(os.path.join(RAW, f"stats_player_week_{SEASON}.csv"), low_memory=False)
st = st[st.season_type == "REG"].copy()
st["pos"] = st.position.replace({"FB": "RB"})
st = st[st.pos.isin(POS)]
for _, col in STATS:
    st[col] = pd.to_numeric(st[col], errors="coerce").fillna(0)

games = pd.read_csv(os.path.join(RAW, "games.csv"), low_memory=False)
games = games[(games.season == SEASON) & (games.game_type == "REG")]
done = games[games.home_score.notna()]

# Equipos: puntos anotados y permitidos por partido
team = {a: {"pf": 0.0, "pa": 0.0, "n": 0} for a in TEAMS}
for _, g in done.iterrows():
    for me, op, pf, pa in ((g.home_team, g.away_team, g.home_score, g.away_score), (g.away_team, g.home_team, g.away_score, g.home_score)):
        team[me]["pf"] += pf; team[me]["pa"] += pa; team[me]["n"] += 1
# Intentos de pase del equipo por partido, solo con sus propias filas (un QB que cambió de equipo no cuenta en el otro)
_qb = st[(st.season_type == "REG") & (st.position == "QB")]
_att = _qb.groupby(["team", "week"]).attempts.sum().groupby(level=0).sum()
T = [[a, TEAMS[a], round(v["pf"] / v["n"], 2) if v["n"] else 0, round(v["pa"] / v["n"], 2) if v["n"] else 0, v["n"],
      round(float(_att.get(a, 0)) / v["n"], 2) if v["n"] else 0] for a, v in sorted(team.items())]

# Próxima semana: partidos sin marcador
pend = games[games.home_score.isna()]
NEXT = []
if len(pend):
    # todos los partidos pendientes de los próximos 7 días (pueden cruzar de una semana a otra)
    hoy, fin = HOY.isoformat(), (HOY + datetime.timedelta(days=7)).isoformat()
    prox = pend[(pend.gameday >= hoy) & (pend.gameday <= fin)]
    if not len(prox):
        prox = pend[pend.week == pend.week.min()]
    for _, g in prox.sort_values(["gameday", "gametime"]).iterrows():
        wk = int(g.week)
        f = lambda v: None if pd.isna(v) else float(v)
        NEXT.append([wk, g.gameday, g.gametime, g.away_team, g.home_team, f(g.spread_line), f(g.total_line)])

# Clima de los próximos partidos (nfl/clima.py): viento y lluvia a la hora de salida, por equipo local
import json as _json
WX = {}
_CLM = os.path.join(HERE, "data", "clima_manual.json")
_manual = _json.load(open(_CLM)) if os.path.exists(_CLM) else {}
_CL = os.path.join(HERE, "data", "clima.json")
if os.path.exists(_CL):
    _cl = _json.load(open(_CL))
    for g in NEXT:
        c = _cl.get(g[4])
        if not c: continue
        key = f"{g[1]}T{str(g[2] or '13:00')[:2]}:00"
        if key in c["hora"]:
            i = c["hora"].index(key)
            WX[g[4]] = {"techo": c["techo"], "mph": round(c["viento"][i], 1), "lluvia": round(c["lluvia"][i], 2), "f": round(c["temp"][i]), "gameday": g[1]}
for _tm, _w in _manual.items():
    if _tm.startswith("_"): continue
    WX[_tm] = {"techo": _w["techo"], "mph": _w["mph"], "lluvia": _w.get("lluvia_prob", 0), "f": _w["f"], "gameday": _w["gameday"], "fuente": "RotoWire"}
# Snaps: % de snaps ofensivos por partido, y snaps del equipo por partido
ids = pd.read_csv(os.path.join(RAW, "players.csv"), low_memory=False, usecols=["gsis_id", "pfr_id"]).dropna()
sn = pd.read_csv(os.path.join(RAW, f"snap_counts_{SEASON}.csv"), low_memory=False)
sn = sn[sn.game_type == "REG"].copy()
sn["gsis"] = sn.pfr_player_id.map(dict(zip(ids.pfr_id, ids.gsis_id)))
TEAM_SNAPS = {tm: round(g.groupby("game_id").offense_snaps.max().mean(), 1) for tm, g in sn.groupby("team")}
SNAP = {}
for gid, d in sn[sn.offense_snaps > 0].sort_values("week").groupby("gsis"):
    SNAP[gid] = {"pct": d.offense_pct.mean(), "pct3": d.offense_pct.tail(3).mean(), "snaps": d.offense_snaps.sum()}
# Rol actual de los QB: % de los snaps del EQUIPO en sus últimas 3 partidas (no el promedio de sus partidas jugadas:
# un suplente que jugó cuando el titular se lesionó no debe aparecer como titular)
RECENT_QB = {}
_tg = sn.groupby(["team", "game_id"]).agg(week=("week", "first"), tsn=("offense_snaps", "max")).reset_index()
for tm, g in _tg.groupby("team"):
    last = g.sort_values("week").tail(3)
    tot = last.tsn.sum()
    if not tot:
        continue
    pl = sn[(sn.team == tm) & sn.game_id.isin(last.game_id)].groupby("gsis").offense_snaps.sum()
    for gsis, s in pl.items():
        RECENT_QB[(tm, gsis)] = round(float(s) / tot, 3)

# Jugadores: promedio por partido jugado; equipo = el de su último partido.
# Con snaps: producción por snap (total del stat ÷ snaps ofensivos jugados).
PL = []
TOT = {}
for pid, d in st.sort_values("week").groupby("player_id"):
    last = d.iloc[-1]
    n = len(d)
    avg = [round(d[col].sum() / n, 2) for _, col in STATS]
    sp = SNAP.get(pid)
    if sp and sp["snaps"]:
        pct = round(sp["pct"], 3)
        # rol actual para todos (QB, RB, WR, TE): % de snaps del equipo en sus últimas 3 partidas
        pct = RECENT_QB.get((last.team, pid), 0.0)
        snap = [pct, round(sp["pct3"], 3)] + [round(d[col].sum() / sp["snaps"], 5) for _, col in STATS] + [int(sp["snaps"])]
        TOT.setdefault(last.pos, [0.0] * (len(STATS) + 1))
        TOT[last.pos] = [a + b for a, b in zip(TOT[last.pos], [d[col].sum() for _, col in STATS] + [sp["snaps"]])]
    else:
        snap = [None, None] + [None] * len(STATS) + [0]
    PL.append([last.player_display_name, last.team, last.pos, n, int(last.week)] + avg + snap)
# Cambios de equipo que aún no están en los datos (traspasos recientes): nfl/data/team_manual.json
TM = os.path.join(HERE, "data", "team_manual.json")
if os.path.exists(TM):
    _tm = json.load(open(TM))
    for r in PL:
        if r[0] in _tm:
            print(f"  equipo a mano: {r[0]} {r[1]} -> {_tm[r[0]]}")
            r[1] = _tm[r[0]]
PL.sort(key=lambda r: (r[1], POS.index(r[2]), -r[5 + 2] - r[5 + 6] - r[5 + 10]))

# Defensa por posición: lo que cada defensa permite por partido a QB/RB/WR/TE del rival
allowed = {a: {"n": 0, **{p: [0.0] * len(STATS) for p in POS}} for a in TEAMS}
for gid, d in st.groupby("game_id"):
    for de, offd in d.groupby("opponent_team"):
        if de not in allowed:
            continue
        allowed[de]["n"] += 1
        for p, dp in offd.groupby("pos"):
            allowed[de][p] = [a + b for a, b in zip(allowed[de][p], [dp[col].sum() for _, col in STATS])]
tg = sum(v["n"] for v in allowed.values())
league = {p: [sum(v[p][k] for v in allowed.values()) / tg for k in range(len(STATS))] for p in POS}
DVP = {}
for a, v in allowed.items():
    n = v["n"]; row = {"n": n}
    for p in POS:
        pg = [round(x / n, 2) if n else 0 for x in v[p]]
        fac = []
        for k in range(len(STATS)):
            raw = (pg[k] / league[p][k]) if league[p][k] and n else 1.0
            k_sh = SHRINK_RARE if STATS[k][0] in RARE else SHRINK_GAMES
            fac.append(round((n * raw + k_sh) / (n + k_sh), 3))
        row[p] = pg + fac
    DVP[a] = row

# Error real por stat (semana a semana): cada partido contra el promedio del jugador en sus OTROS partidos.
# Desviación = c0 + c1 × proyección, ajustada con |error| (en una normal E|e| = sd·√(2/π)).
import math
SDK = [k for k, _ in STATS if k not in ("ptd", "int", "rtd", "rectd")] + ["rr"]
SD = {}
st["rr_"] = st["rushing_yards"] + st["receiving_yards"]
colmap = dict(STATS); colmap["rr"] = "rr_"
for k in SDK:
    col = colmap[k]
    mus, res = [], []
    for pid, d in st.groupby("player_id"):
        if len(d) < 4:
            continue
        vals = d[col].tolist(); tot = sum(vals)
        for v in vals:
            mu = (tot - v) / (len(vals) - 1)
            if mu > 0:
                mus.append(mu); res.append(abs(v - mu))
    if len(mus) < 100:
        continue
    n = len(mus); mx = sum(mus) / n; my = sum(res) / n
    vxx = sum((m - mx) ** 2 for m in mus) or 1
    c1 = sum((m - mx) * (r - my) for m, r in zip(mus, res)) / vxx
    c0 = my - c1 * mx
    kn = math.sqrt(math.pi / 2)
    SD[k] = [round(max(0.0, c0) * kn, 3), round(max(0.0, c1) * kn, 4), n]
print("  Error real por stat:", {k: v[:2] for k, v in SD.items()})

# Reporte oficial de lesiones (nflverse): la semana más reciente de cada equipo
INJ = {}
ipath = os.path.join(RAW, f"injuries_{SEASON}.csv")
if os.path.exists(ipath):
    inj = pd.read_csv(ipath, low_memory=False)
    inj = inj[inj.season_type == "REG"] if "season_type" in inj else inj
    names = {r.player_id: r.player_display_name for r in st[["player_id", "player_display_name"]].drop_duplicates().itertuples()}
    next_wk = {}
    for g in NEXT:
        for tm_ in (g[3], g[4]):
            next_wk.setdefault(tm_, g[0])
    for tm, d in inj.groupby("team"):
        wk = d.week.max()
        if tm not in next_wk or wk < next_wk[tm]:
            continue  # sin partido pronto, o todavía no sale el reporte de su próximo partido: el anterior ya no sirve
        for r in d[d.week == wk].itertuples():
            stt = str(r.report_status) if not pd.isna(r.report_status) else ""
            if stt not in ("Out", "Doubtful", "Questionable"):
                continue
            nm = names.get(r.gsis_id, r.full_name)
            INJ[nm] = {"st": {"Out": "out", "Doubtful": "dudoso", "Questionable": "duda"}[stt], "les": "" if pd.isna(r.report_primary_injury) else str(r.report_primary_injury),
                       "tm": tm, "wk": int(wk), "pr": "" if pd.isna(r.practice_status) else str(r.practice_status)}
    print(f"  Lesiones: {sum(1 for v in INJ.values() if v['st']=='out')} OUT, {sum(1 for v in INJ.values() if v['st']!='out')} en duda")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import picks_nfl
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "nba"))
import kalshi
try:
    KP, KN, KF = kalshi.fetch(kalshi.NFL)
    _mine = {kalshi.norm(r[0]) for r in PL}
    KP = {k: v for k, v in KP.items() if k in _mine}
    _et = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)
    KALSHI = {"t": f"{_et.day}-{['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'][_et.month-1]} {_et.strftime('%H:%M')} ET", "p": KP}
    print(f"  Kalshi: {KN} precios de {len(KP)} jugadores" + (f" (fallaron: {', '.join(KF)})" if KF else ""))
except Exception as e:
    KALSHI = None
    print(f"  aviso: no se pudieron bajar los precios de Kalshi ({e})")
PKCAL = picks_nfl.fit_shrink(picks_nfl.load())
print(f"  Corrección de optimismo (con {PKCAL['n']} picks calificados): b = {PKCAL['b']}")
data = {"fecha": FECHA, "pkcal": PKCAL, "kalshi": KALSHI, "sd": SD, "inj": INJ, "season": SEASON, "semanas": int(st.week.max()), "stats": [k for k, _ in STATS],
        "t": T, "tr": TR, "p": PL, "teamSnaps": TEAM_SNAPS,
        "posRate": {k: [round(x / v[-1], 5) for x in v[:-1]] for k, v in TOT.items()}, "dvp": DVP, "next": NEXT, "wx": WX, "shrink": SHRINK_GAMES}
with open(JSON_OUT, "w") as f:
    json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
with open(HTML_TPL) as f:
    tpl = f.read()
with open(HTML_OUT, "w") as f:
    f.write(tpl.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":"))).replace("__FECHA__", FECHA).replace("__SEMANAS__", str(data["semanas"])).replace("__SHRINK__", f"{SHRINK_GAMES} ({SHRINK_RARE} para touchdowns e intercepciones)"))
# ---- Registro de los Mejores props: guarda los de esta semana y califica los ya jugados
PDB = picks_nfl.load()
try:
    n_new = picks_nfl.merge(PDB, picks_nfl.snapshot(HTML_OUT), datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None))
except Exception as e:
    n_new = 0
    print(f"  aviso: no se pudieron guardar los Mejores props ({e})")
n_gr = picks_nfl.grade(PDB, os.path.join(RAW, f"stats_player_week_{SEASON}.csv"), os.path.join(RAW, f"snap_counts_{SEASON}.csv"))
try:
    n_clv = kalshi.add_clv(PDB["picks"], picks_nfl.start_of, datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None))
except Exception as e:
    n_clv = 0
    print(f"  aviso: no se pudo medir el CLV ({e})")
if n_clv:
    print(f"  CLV: precio de cierre de Kalshi para {n_clv} picks")
picks_nfl.save(PDB)
data["pk"] = picks_nfl.compact(PDB)
with open(JSON_OUT, "w") as f:
    json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
with open(HTML_OUT, "w") as f:
    f.write(tpl.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":"))).replace("__FECHA__", FECHA).replace("__SEMANAS__", str(data["semanas"])).replace("__SHRINK__", f"{SHRINK_GAMES} ({SHRINK_RARE} para touchdowns e intercepciones)"))
print(f"  Mejores props: {n_new} guardados para los próximos partidos, {n_gr} calificados ahora, {len(data['pk'])} con resultado, {picks_nfl.pending(PDB)} pendientes")
print(f"Listo ({FECHA}): semanas 1-{data['semanas']}, {len(PL)} jugadores, {len(done)} partidos, {len(NEXT)} partidos próximos")
print(" ", HTML_OUT)
