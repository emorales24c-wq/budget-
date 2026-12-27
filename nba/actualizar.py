"""Descarga los stats NBA y regenera el Excel y el dashboard.

Uso:  python3 nba/actualizar.py
Fuentes: basketball-reference.com (jugadores) y teamrankings.com (equipos).
"""
import datetime, json, os, subprocess, sys, time
import pandas as pd
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import dvp
import modelo
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.comments import Comment

F="Arial"
def font(**k): return Font(name=F, **k)
thin=Side(style="thin",color="999999"); B=Border(left=thin,right=thin,top=thin,bottom=thin)
C=Alignment(horizontal="center",vertical="center")
HDR=PatternFill("solid",fgColor="D9D9D9"); INP=PatternFill("solid",fgColor="FFFF00")
BLUE="0000FF"; GREEN="008000"

TEAM_NAMES=[("ATL","Atlanta Hawks",103.4,.27,.70,119.3,28.0,13.5),("BOS","Boston Celtics",97.0,.28,.74,107.2,24.0,13.0),
("BRK","Brooklyn Nets",97.5,.25,.72,112.2,26.5,13.3),("CHO","Charlotte Hornets",98.3,.29,.72,114.2,27.0,13.7),
("CHI","Chicago Bulls",103.6,.25,.72,119.4,27.5,14.0),("CLE","Cleveland Cavaliers",101.1,.27,.74,112.4,25.5,13.5),
("DAL","Dallas Mavericks",100.8,.27,.73,115.4,25.5,13.4),("DEN","Denver Nuggets",101.0,.30,.73,116.9,27.5,13.2),
("DET","Detroit Pistons",100.5,.30,.73,113.6,25.8,12.9),("GSW","Golden State Warriors",100.4,.30,.71,110.5,26.4,13.1),
("HOU","Houston Rockets",98.0,.35,.73,109.8,24.2,12.5),("IND","Indiana Pacers",100.0,.25,.72,115.1,26.7,12.9),
("LAC","LA Clippers",97.9,.26,.74,108.2,24.6,12.4),("LAL","Los Angeles Lakers",98.8,.25,.73,112.2,26.2,13.6),
("MEM","Memphis Grizzlies",104.9,.30,.73,116.9,26.6,13.8),("MIA","Miami Heat",97.3,.26,.74,110.0,25.4,13.5),
("MIL","Milwaukee Bucks",99.6,.26,.74,111.8,26.0,13.4),("MIN","Minnesota Timberwolves",97.4,.28,.73,109.3,24.9,12.8),
("NOP","New Orleans Pelicans",99.7,.29,.70,119.3,28.5,14.0),("NYK","New York Knicks",97.4,.29,.72,111.7,25.9,13.0),
("OKC","Oklahoma City Thunder",100.9,.28,.72,107.6,24.4,12.9),("ORL","Orlando Magic",96.9,.29,.73,105.5,23.6,11.5),
("PHI","Philadelphia 76ers",98.5,.26,.71,115.8,27.1,13.6),("PHO","Phoenix Suns",98.7,.26,.73,116.6,27.0,13.8),
("POR","Portland Trail Blazers",99.0,.32,.71,113.9,26.4,13.0),("SAC","Sacramento Kings",99.6,.27,.73,115.3,26.6,13.6),
("SAS","San Antonio Spurs",100.7,.27,.73,116.7,27.4,13.8),("TOR","Toronto Raptors",100.3,.29,.71,115.2,26.5,13.2),
("UTA","Utah Jazz",100.6,.30,.69,121.2,29.5,14.4),("WAS","Washington Wizards",100.9,.27,.70,120.4,28.4,14.2)]

SEASON_END=2027  # temporada 2026-27 -> NBA_2027 en basketball-reference
HERE=os.path.dirname(os.path.abspath(__file__))
RAW=os.path.join(HERE,"data","raw")
OUT=os.path.join(HERE,"Modelo_Props_NBA.xlsx")
HTML_TPL=os.path.join(HERE,"plantilla_dashboard.html")
HTML_OUT=os.path.join(HERE,"proyecciones-nba.html")
JSON_OUT=os.path.join(HERE,"data","nba_data.json")
HOY=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(hours=5)).date()  # fecha de Nueva York (el servidor está en UTC)
FECHA=f"{HOY.day}-{['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'][HOY.month-1]}-{HOY.year}"

TR_STATS=[("pace","possessions-per-game"),("orb","offensive-rebounding-pct"),("drb","defensive-rebounding-pct"),
          ("pts","opponent-points-per-game"),("ast","opponent-assists-per-game"),("tpm","opponent-three-pointers-made-per-game"),
          ("ppg","points-per-game"),
          # más stats de equipo de teamrankings (cara a cara y marcador por eficiencia)
          ("oeff","offensive-efficiency"),("deff","defensive-efficiency"),
          ("efg","effective-field-goal-pct"),("oefg","opponent-effective-field-goal-pct"),
          ("tov","turnover-pct"),("otov","opponent-turnover-pct"),
          ("ftr","free-throw-rate"),("oftr","opponent-free-throw-rate"),
          ("tp","three-point-pct"),("otp","opponent-three-point-pct"),
          ("tpa","three-pointers-attempted-per-game"),("otpa","opponent-three-pointers-attempted-per-game"),
          ("astg","assists-per-game"),("trb","total-rebounding-percentage")]
TR_EXTRA=["oeff","deff","efg","oefg","tov","otov","ftr","oftr","tp","otp","tpa","otpa","astg","trb"]

def fetch(url,path):
    for intento in range(4):
        r=subprocess.run(["curl","-sS","-f","-m","60","-A","Mozilla/5.0","-o",path,url])
        if r.returncode==0: return
        time.sleep(2**(intento+1))
    sys.exit(f"No se pudo descargar {url}")

os.makedirs(RAW,exist_ok=True)
for _,slug in TR_STATS:
    fetch(f"https://www.teamrankings.com/nba/stat/{slug}",os.path.join(RAW,slug+".html")); time.sleep(1)
fetch(f"https://www.basketball-reference.com/leagues/NBA_{SEASON_END}_per_game.html",os.path.join(RAW,"per_game.html"))

# Inicio de temporada: mientras algún equipo lleve menos de CORTE partidos, se mezcla con la
# temporada pasada (peso de la actual = partidos/CORTE). Cuando TODOS lleguen a CORTE, solo 2026-27.
CORTE=4
USAR_TEMPORADA_PASADA=False  # apagado a pedido del usuario: solo 2026-27
TRMAP={"Atlanta":"ATL","Boston":"BOS","Brooklyn":"BRK","Charlotte":"CHO","Chicago":"CHI","Cleveland":"CLE","Dallas":"DAL","Denver":"DEN","Detroit":"DET","Golden State":"GSW","Houston":"HOU","Indiana":"IND","LA Clippers":"LAC","LA Lakers":"LAL","Memphis":"MEM","Miami":"MIA","Milwaukee":"MIL","Minnesota":"MIN","New Orleans":"NOP","New York":"NYK","Okla City":"OKC","Orlando":"ORL","Philadelphia":"PHI","Phoenix":"PHO","Portland":"POR","Sacramento":"SAC","San Antonio":"SAS","Toronto":"TOR","Utah":"UTA","Washington":"WAS"}
def num(v):
    v=str(v).strip()
    if v in ("","--","nan"): return None
    return float(v.replace("%",""))/100 if v.endswith("%") else float(v)

def read_per_game(path):
    # basketball-reference mete las tablas dentro de comentarios HTML: se quitan para poder leerlas
    from io import StringIO
    txt=open(path,encoding="utf8",errors="ignore").read().replace("<!--","").replace("-->","")
    try: pg=pd.read_html(StringIO(txt),attrs={"id":"per_game_stats"})[0]
    except ValueError: pg=pd.read_html(StringIO(txt))[0]
    pg=pg[pg.Rk.astype(str)!="Rk"]
    pg=pg[pg.Player.astype(str)!="League Average"]
    return pg.drop(columns=["Awards"],errors="ignore")

def to_row(r,cols):
    row=[]
    for c in cols:
        v=r[c]
        if c in ("Player","Team","Pos"): row.append(None if pd.isna(v) else str(v))
        else:
            try: row.append(None if pd.isna(v) or str(v)=="" else float(v))
            except ValueError: row.append(None)
    return row

cur=read_per_game(os.path.join(RAW,"per_game.html"))
COLS=list(cur.columns)
cur=cur[~cur.Team.astype(str).str.contains("TM")].drop_duplicates("Player",keep="last")
cur=cur.sort_values("Player",key=lambda c:c.str.lower()).reset_index(drop=True)
PROWS=[to_row(r,COLS) for _,r in cur.iterrows()]
IX={c:i for i,c in enumerate(COLS)}

# Defensa por posición desde los box scores (solo 2026-27)
BOX_DIR=os.path.join(HERE,"data","boxscores")
print("Bajando box scores nuevos…")
print(f"  {dvp.update_boxscores(SEASON_END,BOX_DIR)} partidos nuevos")
POSMAP={r[1]:dvp.main_position(r[4]) for r in PROWS}
DVP=dvp.compute_dvp(BOX_DIR,POSMAP)
DVP_GAMES=len(os.listdir(BOX_DIR))
TEAM_GP={a:DVP.get(a,{}).get("n",0) for a,*_ in TEAM_NAMES}
MIN_GP=min(TEAM_GP.values())
MEZCLA=USAR_TEMPORADA_PASADA and MIN_GP<CORTE
print(f"  Mínimo de partidos por equipo: {MIN_GP} -> {'mezcla con 2025-26' if MEZCLA else 'solo 2026-27'}")

# Jugadores
PREV={}
if MEZCLA:
    fetch(f"https://www.basketball-reference.com/leagues/NBA_{SEASON_END-1}_per_game.html",os.path.join(RAW,"per_game_prev.html"))
    prev=read_per_game(os.path.join(RAW,"per_game_prev.html")).drop_duplicates("Player",keep="first")  # la fila 2TM/3TM (total) va primero
    PREV={r.Player:to_row(r,list(prev.columns)) for _,r in prev.iterrows()}
    PIX={c:i for i,c in enumerate(prev.columns)}
BLEND=[c for c in COLS if c not in ("Rk","Player","Age","Team","Pos","G","GS") and not c.endswith("%")]
def ratio(a,b): return round(a/b,3) if a is not None and b else None
for row in PROWS:
    w=1.0
    old=PREV.get(row[IX["Player"]])
    if MEZCLA and old and (old[PIX["G"]] or 0)>0:
        w=min(1.0,(row[IX["G"]] or 0)/CORTE)
        for c in BLEND:
            a,b=row[IX[c]] or 0.0, old[PIX[c]] or 0.0
            row[IX[c]]=round(w*a+(1-w)*b,2)
        row[IX["FG%"]]=ratio(row[IX["FG"]],row[IX["FGA"]]); row[IX["3P%"]]=ratio(row[IX["3P"]],row[IX["3PA"]])
        row[IX["2P%"]]=ratio(row[IX["2P"]],row[IX["2PA"]]); row[IX["FT%"]]=ratio(row[IX["FT"]],row[IX["FTA"]])
        row[IX["eFG%"]]=ratio(row[IX["FG"]]+0.5*row[IX["3P"]],row[IX["FGA"]])
    row.append(round(w,3))

# Equipos (teamrankings trae la temporada pasada en la última columna)
stats={}
for key,f in TR_STATS:
    t=pd.read_html(os.path.join(RAW,f+".html"))[0]
    c_now,c_prev=t.columns[2],t.columns[-1]
    for _,r in t.iterrows():
        a=TRMAP[r.Team]; now,old=num(r[c_now]),num(r[c_prev])
        w=min(1.0,TEAM_GP[a]/CORTE) if MEZCLA else 1.0
        if now is None: v=old
        elif old is None or w>=1: v=now
        else: v=w*now+(1-w)*old
        stats.setdefault(key,{})[a]=round(v,4)
full={a:n for a,n,*_ in TEAM_NAMES}
T=[(a,full[a],stats["pace"][a],stats["orb"][a],stats["drb"][a],stats["pts"][a],stats["ast"][a],stats["tpm"][a],stats["ppg"][a])+tuple(stats[k][a] for k in TR_EXTRA) for a in sorted(full)]
# Calendario: próximos partidos (hasta 3 días con juegos), del calendario de basketball-reference
MESES=["january","february","march","april","may","june","july","august","september","october","november","december"]
FULL2AB={n:a for a,n,*_ in TEAM_NAMES}; FULL2AB["Los Angeles Clippers"]="LAC"
SCHED=[]
for k in range(2):
    m=(HOY.month-1+k)%12
    path=os.path.join(RAW,f"sched_{MESES[m]}.html")
    r=subprocess.run(["curl","-sS","-f","-m","60","-A","Mozilla/5.0","-o",path,f"https://www.basketball-reference.com/leagues/NBA_{SEASON_END}_games-{MESES[m]}.html"])
    time.sleep(3.5)
    if r.returncode: continue
    sc=pd.read_html(path)[0]
    sc=sc[sc.Date.astype(str)!="Date"]
    for _,g in sc.iterrows():
        if not pd.isna(g["PTS"]): continue
        d=datetime.datetime.strptime(str(g.Date),"%a, %b %d, %Y").date()
        if d<HOY: continue
        a,h=FULL2AB.get(g["Visitor/Neutral"]),FULL2AB.get(g["Home/Neutral"])
        if a and h: SCHED.append([d.isoformat(),str(g["Start (ET)"]),a,h])
DIAS=sorted({g[0] for g in SCHED})[:3]
SCHED=[g for g in SCHED if g[0] in DIAS]
print(f"  Calendario: {len(SCHED)} partidos en {len(DIAS)} días")

# Modelo calibrado con los partidos ya jugados (backtest)
GAMES=dvp.load_games(BOX_DIR)
MODEL,LOGS,TEAM_GAMES=modelo.run(GAMES,POSMAP)
MP=MODEL["params"] if MODEL else {"a_min":0.5,"b":0.0,"mode":"team"}
CUR=modelo.current(LOGS,MP["a_min"],MP["b"],MP.get("h"))
if MODEL: print(f"  Backtest: {MODEL['report']['n']} casos · ajuste por rival elegido: {MP['mode']} · peso reciente minutos {MP['a_min']}, producción {MP['b']}")
# back-to-back: el equipo jugó el día anterior (según los partidos jugados o el mismo calendario)
LAST_DATES={t:{d for d,_ in v} for t,v in TEAM_GAMES.items()}
for g in SCHED:
    prev=(datetime.date.fromisoformat(g[0])-datetime.timedelta(days=1)).isoformat()
    for tm in (g[2],g[3]):
        played=prev in LAST_DATES.get(tm,set()) or any(x[0]==prev and tm in (x[2],x[3]) for x in SCHED)
        g.append(1 if played else 0)
# historial compacto por jugador (últimos 15 partidos): fecha, rival, local, titular, min, pts, reb, ast, 3pm, stl, blk
LOGS_JSON={n:[[e["d"],e["opp"],1 if e["home"] else 0,1 if e["role"]=="S" else 0,round(e["mp"],1)]+[round(v) for v in e["s"]] for e in ent[-15:]] for n,ent in LOGS.items()}
TEAM_DATES={t:sorted({d for d,_ in v}) for t,v in TEAM_GAMES.items()}

# Lesiones (basketball-reference): Out = OUT automático; Day To Day = en duda
INJ={}
try:
    ipath=os.path.join(RAW,"injuries.html")
    fetch("https://www.basketball-reference.com/friv/injuries.fcgi",ipath)
    it=pd.read_html(ipath)[0]
    for _,r in it.iterrows():
        desc=str(r["Description"]); low=desc.lower()
        if low.startswith("out"): st="out"
        elif " as out" in low: st="out"
        elif "doubtful" in low: st="dudoso"
        elif "questionable" in low: st="duda"
        elif "probable" in low: st="probable"
        else: st="duda"
        name=str(r["Player"]); tm=FULL2AB.get(str(r["Team"]),"")
        last_team=TEAM_DATES.get(tm,[])
        nuevo=bool(last_team) and any(e["d"]==last_team[-1] for e in LOGS.get(name,[]))  # jugó el último partido: su baja es nueva
        INJ[name]={"st":st,"d":desc[:220],"u":str(r["Update"]),"tm":tm,"nuevo":nuevo}
    print(f"  Lesiones: {sum(1 for v in INJ.values() if v['st']=='out')} OUT, {sum(1 for v in INJ.values() if v['st']!='out')} en duda")
except SystemExit:
    print("  aviso: no se pudo bajar la página de lesiones")
# Un OUT del reporte es viejo si el jugador ya jugó después de esa fecha: se quita (no sirve un reporte desactualizado)
import datetime as _dt
for _n in list(INJ):
    _v = INJ[_n]
    if _v.get("st") != "out" or _v.get("manual") or not LOGS.get(_n): continue
    try:
        _rep = _dt.datetime.strptime(_v["u"], "%a, %b %d, %Y").date()
    except ValueError:
        continue
    _last = max(e["d"] for e in LOGS[_n])
    if str(_last) > _rep.isoformat():
        print(f"  OUT descartado (ya jugó el {_last}): {_n}")
        del INJ[_n]
# OUT a mano: nba/data/out_manual.json = {"Jugador": "AAAA-MM-DD"} (vale hasta ese día inclusive).
# Sirve cuando el usuario sabe de una baja antes que basketball-reference.
MAN=os.path.join(HERE,"data","out_manual.json")
if os.path.exists(MAN):
    for name,hasta in json.load(open(MAN)).items():
        if hasta>=HOY.isoformat():
            prev=INJ.get(name,{})
            INJ[name]={"st":"out","d":"OUT (marcado a mano: aviso de última hora)","u":HOY.isoformat(),"tm":prev.get("tm") or (LOGS[name][-1]["tm"] if LOGS.get(name) else ""),"nuevo":True,"manual":True}
            print(f"  OUT a mano: {name}")

NOTA_MEZCLA=(f"Mezclado con 2025-26 hasta que todos los equipos lleven {CORTE} partidos (hoy el mínimo es {MIN_GP}). Peso de 2026-27 = partidos/{CORTE}."
             if MEZCLA else "Solo temporada 2026-27 (todos los equipos llevan al menos "+str(CORTE)+" partidos).")

wb=Workbook()
R=wb.active; R.title="Resultado"
SJ=wb.create_sheet("Stats Jugadores"); SE=wb.create_sheet("Stats Equipos")
PA=wb.create_sheet("Parametros"); IN=wb.create_sheet("Instrucciones")

# ---- Stats Jugadores (same column order as Basketball-Reference per game table)
h=["Rk","Player","Age","Team","Pos","G","GS","MP","FG","FGA","FG%","3P","3PA","3P%","2P","2PA","2P%","eFG%","FT","FTA","FT%","ORB","DRB","TRB","AST","STL","BLK","TOV","PF","PTS","Peso 2026-27"]
for j,x in enumerate(h,1):
    c=SJ.cell(1,j,x); c.font=font(bold=True); c.fill=HDR; c.alignment=C; c.border=B
for i,row in enumerate(PROWS,2):
    for j,x in enumerate(row,1):
        c=SJ.cell(i,j,x); c.font=font(color=BLUE); c.border=B
        if h[j-1].endswith("%"): c.number_format="0.000"
        if h[j-1]=="Peso 2026-27": c.number_format="0%"
SJ.column_dimensions["B"].width=26
for col in "ACDEFGHIJKLMNOPQRSTUVWXYZ": SJ.column_dimensions[col].width=7
SJ.freeze_panes="C2"
SJ["B1"].comment=Comment("Fuente: basketball-reference.com, NBA 2026-27 Per Game Stats, descargado "+FECHA+". "+NOTA_MEZCLA+" G y GS son de 2026-27. Jugadores traspasados: solo su equipo actual. Para actualizar, pega la tabla Per Game desde A1.","Modelo")

# ---- Stats Equipos
h2=["Abrev","Equipo","Pace","ORB%","DRB%","Pts permitidos","Ast permitidas","3PM permitidos","Pts anotados",
    "Ef. ofensiva (pts/pos)","Ef. defensiva (pts/pos)","eFG%","eFG% rival","Pérdidas %","Pérdidas % rival","FT rate","FT rate rival",
    "3P%","3P% rival","3PA","3PA rival","Ast/partido","Rebote total %"]
for j,x in enumerate(h2,1):
    c=SE.cell(1,j,x); c.font=font(bold=True); c.fill=HDR; c.alignment=C; c.border=B
for i,t in enumerate(T,2):
    for j,x in enumerate(t,1):
        c=SE.cell(i,j,x); c.font=font(color=BLUE); c.border=B
        if j in (4,5,12,13,14,15,16,17,18,19,23): c.number_format="0.0%"
        if j in (3,6,7,8,9,20,21,22): c.number_format="0.0"
        if j in (10,11): c.number_format="0.000"
SE.column_dimensions["B"].width=26
for col in "CDEFGHIJKLMNOPQRSTUVW": SE.column_dimensions[col].width=14
SE.row_dimensions[1].height=30
for c in SE[1]: c.alignment=Alignment(horizontal="center",vertical="center",wrap_text=True)
SE.freeze_panes="C2"
SE["A33"]="Fuente: teamrankings.com (Possessions per Game, Offensive/Defensive Rebounding %, Opponent Points/Assists/3PM per Game, Points per Game, Offensive/Defensive Efficiency, eFG%, Turnover %, Free Throw Rate, 3P%, 3PA, Assists, Total Rebounding %). "+NOTA_MEZCLA+" Descargados "+FECHA+"."
SE["A33"].font=font(italic=True,size=9)

# ---- Parametros
PA.column_dimensions["A"].width=38; PA.column_dimensions["B"].width=14; PA.column_dimensions["C"].width=60
prm=[("Ventaja de local (±)",0.01,"0.0%","Supuesto: +1% local / -1% visitante"),
("Edge mínimo para apostar",0.05,"0.0%","Supuesto: prob. modelo − prob. implícita"),
("CV Puntos",0.25,"0.00","Desv. estándar = proyección × CV (supuesto)"),
("CV Rebotes",0.35,"0.00",""),("CV Asistencias",0.40,"0.00",""),("CV Triples",0.60,"0.00",""),
("CV PRA",0.20,"0.00",""),("CV Pts+Reb",0.23,"0.00",""),("CV Pts+Ast",0.23,"0.00",""),
("CV Reb+Ast",0.30,"0.00",""),("CV Robos",0.80,"0.00",""),("CV Tapones",0.80,"0.00",""),
("Desv. estándar total del partido",12,"0.0","Supuesto: puntos"),
("Usar ajuste por posición","Sí","@","Sí = usa lo que el rival permite por minuto a la posición y rol (titular/suplente) del jugador (hoja Defensa x Posicion). No = defensa general del equipo.")]
PA["A1"]="Parámetro"; PA["B1"]="Valor"; PA["C1"]="Nota"
for c in PA[1]: c.font=font(bold=True); c.fill=HDR; c.border=B
for i,(a,v,f,nt) in enumerate(prm,2):
    PA.cell(i,1,a).font=font(); c=PA.cell(i,2,v); c.font=font(color=BLUE); c.fill=INP; c.number_format=f
    PA.cell(i,3,nt).font=font(italic=True,size=9)
PA["A16"]="Promedios de liga (calculados)"; PA["A16"].font=font(bold=True)
lg=[("Pace promedio","=AVERAGE('Stats Equipos'!C2:C31)","0.0"),
("ORB% promedio","=AVERAGE('Stats Equipos'!D2:D31)","0.0%"),
("DRB% promedio","=AVERAGE('Stats Equipos'!E2:E31)","0.0%"),
("Pts permitidos por posesión","=SUMPRODUCT('Stats Equipos'!F2:F31/'Stats Equipos'!C2:C31)/30","0.000"),
("Ast permitidas por posesión","=SUMPRODUCT('Stats Equipos'!G2:G31/'Stats Equipos'!C2:C31)/30","0.000"),
("3PM permitidos por posesión","=SUMPRODUCT('Stats Equipos'!H2:H31/'Stats Equipos'!C2:C31)/30","0.000"),
("Pts anotados por posesión","=SUMPRODUCT('Stats Equipos'!I2:I31/'Stats Equipos'!C2:C31)/30","0.000"),
("Eficiencia defensiva promedio","=AVERAGE('Stats Equipos'!K2:K31)","0.000")]
for i,(a,f,nf) in enumerate(lg,17):
    PA.cell(i,1,a).font=font(); c=PA.cell(i,2,f); c.font=font(); c.number_format=nf
# names for clarity
HOME,EDGE="Parametros!$B$2","Parametros!$B$3"
CV={k:f"Parametros!$B${r}" for k,r in zip(["PTS","REB","AST","3PM","PRA","PR","PA","RA","STL","BLK"],range(4,14))}
LPACE,LORB,LDRB,LPTS,LAST,L3PM,LOFF,LDEF=[f"Parametros!$B${r}" for r in range(17,25)]

# ---- Resultado
for col,w in zip("ABCDEFGHIJKLMNOP",[2,14,14,14,14,14,14,14,14,14,14,14,14,14,14,14]): R.column_dimensions[col].width=w
R.sheet_view.showGridLines=False
def box(rng,val,fill,size=16,bold=True,color="000000"):
    R.merge_cells(rng); a=R[rng.split(":")[0]]; a.value=val
    a.font=font(bold=bold,size=size,color=color); a.fill=PatternFill("solid",fgColor=fill); a.alignment=C
    for row in R[rng]:
        for c in row: c.border=B; c.fill=PatternFill("solid",fgColor=fill)
box("B2:C3","Jugador:","FFF2CC"); box("D2:J3","LaMelo Ball","FFFF00",color=BLUE)
box("K2:L3","xMP:","FCE4D6"); box("M2:N3",34,"FFFF00",color=BLUE)
box("B4:C5","Rival:","FFD966"); box("D4:J5","Washington Wizards","FFFF00",color=BLUE)
box("K4:L5","Local:","F4B183"); box("M4:N5","Sí","FFFF00",color=BLUE)
R["M2"].number_format="0.0"

dv1=DataValidation(type="list",formula1="='Stats Jugadores'!$B$2:$B$1000",allow_blank=False); R.add_data_validation(dv1); dv1.add("D2")
dv2=DataValidation(type="list",formula1="='Stats Equipos'!$B$2:$B$31"); R.add_data_validation(dv2); dv2.add("D4")
dv3=DataValidation(type="list",formula1='"Sí,No"'); R.add_data_validation(dv3); dv3.add("M4")

SJr="'Stats Jugadores'!"; SEr="'Stats Equipos'!"
def pj(col): return f"INDEX({SJr}${col}:${col},$P$8)"
def te(col,row): return f"INDEX({SEr}${col}:${col},{row})"
# helper rows (hidden-ish column P)
R["P7"]="Fila jugador"; R["P8"]=f"=MATCH($D$2,{SJr}$B:$B,0)"
R["P9"]="Fila equipo"; R["P10"]=f"=MATCH($F$8,{SEr}$A:$A,0)"
R["P11"]="Fila rival"; R["P12"]=f"=MATCH($D$4,{SEr}$B:$B,0)"
for a in ("P7","P9","P11"): R[a].font=font(size=8,color="808080")
R["P13"]="Posición"; R["P14"]=f'=IFERROR(LEFT({pj("E")},FIND("-",{pj("E")})-1),{pj("E")})'
for a in ("P8","P10","P12","P14"): R[a].font=font(size=8,color="808080")
R["P15"]="Rol (S=titular, B=suplente)"; R["P16"]=f'=IF(IFERROR({pj("G")}/{pj("F")},0)>=0.5,"S","B")'
for a in ("P7","P13","P15","P16"): R[a].font=font(size=8,color="808080")
DXP="'Defensa x Posicion'!"
USEPOS='Parametros!$B$15="Sí"'
def fx(stat): return f'IFERROR(INDEX({DXP}$C:$BJ,$P$12,MATCH($P$16&" "&$P$14&" {stat}",{DXP}$C$1:$BJ$1,0)),1)'

def table(row,headers,formulas,fmts):
    for j,(hd,f,nf) in enumerate(zip(headers,formulas,fmts)):
        c=R.cell(row,3+j,hd); c.font=font(bold=True,size=9); c.fill=HDR; c.alignment=Alignment(horizontal="center",vertical="center",wrap_text=True); c.border=B
        c=R.cell(row+1,3+j,f); c.font=font(color=GREEN if "!" in f and "Parametros" not in f else "000000"); c.number_format=nf; c.alignment=C; c.border=B
R["B7"]="Ajustes"; R["B7"].font=font(bold=True)
# row 7/8: C..N
table(7,["Local adj.","Min. prom.","Minuto %","Equipo jugador","PACE adj.","Defensa adj.","Off Reb adj.","Def Reb adj.","Ast adj.","3PM adj.","Factor base"],
 [f'=IF($M$4="Sí",1+{HOME},1-{HOME})', f"={pj('H')}", "=IFERROR($M$2/D8,0)", f"={pj('D')}",
  f"=(({te('C','$P$10')}+{te('C','$P$12')})/2)/{te('C','$P$10')}",
  f"=IF({USEPOS},{fx('PTS')},({te('F','$P$12')}/{te('C','$P$12')})/{LPTS})",
  f"=IF({USEPOS},{fx('REB')},(1-{te('E','$P$12')})/(1-{LDRB}))", f"=IF({USEPOS},{fx('REB')},(1-{te('D','$P$12')})/(1-{LORB}))",
  f"=IF({USEPOS},{fx('AST')},({te('G','$P$12')}/{te('C','$P$12')})/{LAST})", f"=IF({USEPOS},{fx('3PM')},({te('H','$P$12')}/{te('C','$P$12')})/{L3PM})",
  "=E8*G8*C8"],
 ["0.0%","0.0","0.0%","@","0.00","0.00","0.00","0.00","0.00","0.00","0.000"])
R["B10"]="Tiro"; R["B10"].font=font(bold=True)
table(10,["2PA proy.","2P%","3PA proy.","3P%","FTA proy.","FT%","ORB proy.","DRB proy.","Ast proy.","3PM proy.","Puntos adj."],
 [f"={pj('P')}*$M$8", f"=IFERROR({pj('O')}/{pj('P')},0)", f"={pj('M')}*$M$8", f"=IFERROR({pj('L')}/{pj('M')},0)",
  f"={pj('T')}*$M$8", f"=IFERROR({pj('S')}/{pj('T')},0)", f"={pj('V')}*$M$8*I8", f"={pj('W')}*$M$8*J8",
  f"={pj('Y')}*$M$8*K8", "=E11*F11*L8", "=(C11*D11*2+E11*F11*3+G11*H11)*H8"],
 ["0.0","0.0%","0.0","0.0%","0.0","0.0%","0.0","0.0","0.0","0.0","0.0"])

# Props table
R["B13"]="Props"; R["B13"].font=font(bold=True,size=12)
ph=["Mercado","Proyección","Promedio temporada","Línea","Cuota Over (US)","Cuota Under (US)","Prob. Over","Prob. Under","Prob. implícita Over","Prob. implícita Under","Edge Over","Edge Under","Pick"]
for j,hd in enumerate(ph,2):
    c=R.cell(14,j,hd); c.font=font(bold=True,size=9,color="FFFFFF"); c.fill=PatternFill("solid",fgColor="1F4E78")
    c.alignment=Alignment(horizontal="center",vertical="center",wrap_text=True); c.border=B
R.row_dimensions[14].height=30
mk=[("Puntos","=M11",f"={pj('AD')}","PTS",26.5,-115,-105),
("Rebotes","=I11+J11",f"={pj('X')}","REB",5.5,-110,-110),
("Asistencias","=K11",f"={pj('Y')}","AST",7.5,-120,100),
("Triples","=L11",f"={pj('L')}","3PM",4.5,110,-130),
("PRA","=C15+C16+C17",f"=D15+D16+D17","PRA",39.5,-110,-110),
("Pts+Reb","=C15+C16","=D15+D16","PR",None,None,None),
("Pts+Ast","=C15+C17","=D15+D17","PA",None,None,None),
("Reb+Ast","=C16+C17","=D16+D17","RA",None,None,None),
("Robos",f"={pj('Z')}*$M$8*IF({USEPOS},{fx('STL')},1)",f"={pj('Z')}","STL",None,None,None),
("Tapones",f"={pj('AA')}*$M$8*IF({USEPOS},{fx('BLK')},1)",f"={pj('AA')}","BLK",None,None,None)]
for i,(m,pf,avg,k,ln,oo,ou) in enumerate(mk,15):
    r=i
    vals=[m,pf,avg,ln,oo,ou,
      f'=IF(E{r}="","",1-NORMDIST(E{r},C{r},MAX(0.5,C{r}*{CV[k]}),TRUE))',
      f'=IF(E{r}="","",1-H{r})',
      f'=IF(F{r}="","",IF(F{r}<0,-F{r}/(-F{r}+100),100/(F{r}+100)))',
      f'=IF(G{r}="","",IF(G{r}<0,-G{r}/(-G{r}+100),100/(G{r}+100)))',
      f'=IF(OR(H{r}="",J{r}=""),"",H{r}-J{r})',
      f'=IF(OR(I{r}="",K{r}=""),"",I{r}-K{r})',
      f'=IF(E{r}="","",IF(AND(L{r}<>"",L{r}>={EDGE}),"OVER",IF(AND(M{r}<>"",M{r}>={EDGE}),"UNDER","PASS")))']
    fm=["@","0.0","0.0","0.0","+0;-0","+0;-0","0.0%","0.0%","0.0%","0.0%","+0.0%;-0.0%","+0.0%;-0.0%","@"]
    for j,(v,f_) in enumerate(zip(vals,fm),2):
        c=R.cell(r,j,v); c.number_format=f_; c.border=B; c.alignment=C
        if j in (5,6,7): c.font=font(color=BLUE); c.fill=INP
        elif j==4: c.font=font(color=GREEN)
        else: c.font=font(bold=(j in (2,3,14)))
from openpyxl.formatting.rule import CellIsRule
R.conditional_formatting.add("N15:N24",CellIsRule(operator="equal",formula=['"OVER"'],fill=PatternFill("solid",fgColor="C6EFCE"),font=Font(name=F,bold=True,color="006100")))
R.conditional_formatting.add("N15:N24",CellIsRule(operator="equal",formula=['"UNDER"'],fill=PatternFill("solid",fgColor="FFC7CE"),font=Font(name=F,bold=True,color="9C0006")))

R["B26"]="Leyenda: celdas AMARILLAS con texto azul = entradas que tú llenas (jugador, rival, minutos, local, línea y cuotas). Verde = datos jalados de otras hojas. Negro = fórmulas."
R["B28"]=NOTA_MEZCLA; R["B28"].font=font(italic=True,size=9,bold=MEZCLA)
R["B27"]="Datos reales 2026-27 (basketball-reference.com y teamrankings.com, "+FECHA+"). Las líneas y cuotas de ejemplo son ficticias: pon las de tu casa de apuestas."
for a in ("B26","B27"): R[a].font=font(italic=True,size=9)
R.freeze_panes="A6"

# Marcador proyectado del partido
R["B29"]="Marcador proyectado"; R["B29"].font=font(bold=True,size=12)
sh=["Posesiones","Pts equipo jugador","Pts rival","Total","Spread (equipo)","Línea total","Prob. Over total"]
for j,hd in enumerate(sh,2):
    c=R.cell(30,j,hd); c.font=font(bold=True,size=9,color="FFFFFF"); c.fill=PatternFill("solid",fgColor="1F4E78")
    c.alignment=Alignment(horizontal="center",vertical="center",wrap_text=True); c.border=B
R.row_dimensions[30].height=30
sv=[f"=({te('C','$P$10')}+{te('C','$P$12')})/2",
    f"=B31*{te('J','$P$10')}*({te('K','$P$12')}/{LDEF})*C8",
    f"=B31*{te('J','$P$12')}*({te('K','$P$10')}/{LDEF})*(2-C8)",
    "=C31+D31","=D31-C31",225.5,
    f'=IF(G31="","",1-NORMDIST(G31,E31,Parametros!$B$14,TRUE))']
for j,(v,nf) in enumerate(zip(sv,["0.0","0.0","0.0","0.0","+0.0;-0.0","0.0","0.0%"]),2):
    c=R.cell(31,j,v); c.number_format=nf; c.border=B; c.alignment=C; c.font=font(bold=j in (3,4,5))
    if j==7: c.font=font(color=BLUE); c.fill=INP
R["B32"]="Pts = posesiones × eficiencia ofensiva del equipo (pts por posesión, teamrankings) × (eficiencia defensiva del rival ÷ promedio de liga) × local. Spread negativo = favorito."
R["B32"].font=font(italic=True,size=9)

# ---- Defensa x Posicion
DX=wb.create_sheet("Defensa x Posicion")
SLAB={"pts":"PTS","reb":"REB","ast":"AST","tpm":"3PM","stl":"STL","blk":"BLK"}
DX["A1"]="Abrev"; DX["B1"]="Equipo"
keys=[f"{ro} {p} {SLAB[s_]}" for ro in dvp.ROLES for p in dvp.POS for s_ in dvp.STATS]
NK=len(keys)  # 60 factores: C..BJ
for j,k in enumerate(keys):
    DX.cell(1,3+j,k); DX.cell(1,4+NK+j,k+" /36 min")
minkeys=[f"{ro} {p}" for ro in dvp.ROLES for p in dvp.POS]
for j,k in enumerate(minkeys): DX.cell(1,4+2*NK+j,k+" min/partido")
DX.cell(1,3+NK,"Partidos")
for c in DX[1]:
    if c.value: c.font=font(bold=True,size=9); c.fill=HDR; c.alignment=Alignment(horizontal="center",wrap_text=True); c.border=B
for i,t in enumerate(T,2):
    DX.cell(i,1,t[0]).font=font(); DX.cell(i,2,t[1]).font=font()
    d=DVP.get(t[0],{})
    DX.cell(i,3+NK,d.get("n",0)).font=font(color=BLUE)
    j=0
    for ro in dvp.ROLES:
        for pi,p in enumerate(dvp.POS):
            vals=d.get(ro,{}).get(p,[0]*6+[1]*6+[0])
            for k in range(6):
                c=DX.cell(i,3+j,vals[6+k]); c.number_format="0.00"; c.font=font(color=BLUE); c.border=B
                c=DX.cell(i,4+NK+j,vals[k]); c.number_format="0.0"; c.font=font(color=BLUE); c.border=B
                j+=1
            c=DX.cell(i,4+2*NK+dvp.ROLES.index(ro)*5+pi,vals[12]); c.number_format="0.0"; c.font=font(color=BLUE); c.border=B
from openpyxl.formatting.rule import ColorScaleRule
DX.conditional_formatting.add("C2:BJ31",ColorScaleRule(start_type="num",start_value=0.8,start_color="F8696B",mid_type="num",mid_value=1,mid_color="FFFFFF",end_type="num",end_value=1.2,end_color="63BE7B"))
DX.column_dimensions["B"].width=24; DX.freeze_panes="C2"
DX.row_dimensions[1].height=30
DX["A33"]=("S = titulares, B = suplentes. Factor = lo que el equipo permite por minuto a esa posición y rol ÷ promedio de liga (1.20 = permite 20% más; verde = bueno para el Over). "
  "Se mide por minuto porque lo que se permite a una posición se reparte entre todos los que la juegan. "
  f"Con pocos minutos se acerca a 1.00 (se mezcla con {dvp.SHRINK_GAMES} partidos de promedio de liga). Calculado con {DVP_GAMES} box scores de basketball-reference.com, {FECHA}. "
  "Posición de basketball-reference (la primera si tiene dos); el rol del jugador es titular si fue titular en al menos la mitad de sus partidos.")
DX["A33"].font=font(italic=True,size=9)
dvpar=DataValidation(type="list",formula1='"Sí,No"'); PA.add_data_validation(dvpar); dvpar.add("B15")

# ---- Instrucciones
lines=["CÓMO USAR EL MODELO DE PROPS NBA","",
"1. Actualiza 'Stats Jugadores': en basketball-reference.com > Season > Per Game Stats, copia la tabla y pégala en A1 (mismo orden de columnas: Rk, Player, Age, Team, Pos, G, GS, MP, FG ... PTS).",
"   Si un jugador fue traspasado aparece varias veces (2TM, 3TM): borra esas filas y deja la de su equipo actual.",
"• Defensa por posición: la hoja 'Defensa x Posicion' se calcula sola con nba/actualizar.py a partir de los box scores. Actívala o apágala en Parametros (Usar ajuste por posición).",
"2. Actualiza 'Stats Equipos' con teamrankings.com: Pace = Possessions per Game; ORB% = Offensive Rebounding %; DRB% = Defensive Rebounding %;",
"   Pts/Ast/3PM permitidos = Opponent Points / Opponent Assists / Opponent Three Pointers Made per Game. La columna Abrev debe coincidir con 'Team' de basketball-reference (CHO, PHO, BRK...).",
"3. En 'Resultado' elige jugador y rival (listas desplegables), escribe minutos esperados (xMP) y si juega de local (Sí/No).",
"4. Escribe la línea de la casa de apuestas y las cuotas americanas (ej. -115, +105). El modelo calcula probabilidad, edge y pick (OVER / UNDER / PASS).",
"","CÓMO CALCULA",
"• Minuto % = xMP / minutos promedio.   • PACE adj. = pace promedio de ambos equipos / pace del equipo del jugador.",
"• Defensa adj. = puntos permitidos por posesión del rival / promedio de liga (igual para asistencias y triples).",
"• Off Reb adj. = (1 − DRB% rival) / (1 − DRB% liga).   Def Reb adj. = (1 − ORB% rival) / (1 − ORB% liga).",
"• Factor base = Minuto % × PACE adj. × Local adj.  Cada estadística por partido se multiplica por el factor base y su ajuste.",
"• Puntos = (2PA×2P%×2 + 3PA×3P%×3 + FTA×FT%) × Defensa adj.",
"• Probabilidad Over = 1 − Normal(línea; proyección; proyección×CV). Los CV están en 'Parametros' y son supuestos editables.",
"• Prob. implícita: cuota negativa → −c/(−c+100); positiva → 100/(c+100). Edge = prob. modelo − prob. implícita.",
"","Herramienta educativa: no garantiza resultados. Apuesta con responsabilidad."]
IN.column_dimensions["A"].width=150
for i,l in enumerate(lines,1):
    c=IN.cell(i,1,l); c.font=font(bold=(i in (1,10)),size=14 if i==1 else 10)
wb.move_sheet("Instrucciones",offset=-3)
wb.active=0
wb.save(OUT)

# ---- Datos y dashboard
P_JSON=[]
for row in PROWS:
    d=dict(zip(h,row)); g=lambda k: round(float(d[k] or 0),2)
    P_JSON.append([d["Player"],d["Team"],d["Pos"] or "",int(d["G"] or 0),g("MP"),g("2P"),g("2PA"),g("3P"),g("3PA"),g("FT"),g("FTA"),g("ORB"),g("DRB"),g("AST"),g("STL"),g("BLK"),g("PTS"),int(d["GS"] or 0),d["Peso 2026-27"]])
import kalshi
try:
    KP,KN,KF=kalshi.fetch(kalshi.NBA)
    _mine={kalshi.norm(r[0]) for r in P_JSON}
    KP={k:v for k,v in KP.items() if k in _mine}
    _et=datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(hours=5)
    KALSHI={"t":f"{_et.day}-{['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'][_et.month-1]} {_et.strftime('%H:%M')} ET","p":KP}
    print(f"  Kalshi: {KN} precios de {len(KP)} jugadores"+(f" (fallaron: {', '.join(KF)})" if KF else ""))
except Exception as e:
    KALSHI=None; print(f"  aviso: no se pudieron bajar los precios de Kalshi ({e})")
import picks
PKCAL=picks.fit_shrink(picks.load())
print(f"  Corrección de optimismo (con {PKCAL['n']} picks calificados): b = {PKCAL['b']}")
data={"fecha":FECHA,"pkcal":PKCAL,"kalshi":KALSHI,"p":P_JSON,"t":[list(t) for t in T],"dvp":DVP,"dvpGames":DVP_GAMES,"mezcla":{"activa":MEZCLA,"minPJ":MIN_GP,"corte":CORTE},"shrink":dvp.SHRINK_GAMES,"sched":SCHED,
      "mdl":MODEL,"pl":CUR,"logs":LOGS_JSON,"inj":INJ}
with open(JSON_OUT,"w") as f: json.dump(data,f,ensure_ascii=False,separators=(",",":"))
with open(HTML_TPL) as f: tpl=f.read()
with open(HTML_OUT,"w") as f: f.write(tpl.replace("__DATA__",json.dumps(data,ensure_ascii=False,separators=(",",":"))).replace("__FECHA__",FECHA).replace("__DVPGAMES__",str(DVP_GAMES)))
# ---- Registro de los Mejores props: guarda los de hoy y califica los de días pasados
PDB=picks.load()
try:
    n_new=picks.merge(PDB,picks.snapshot(HTML_OUT),datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),cal=1 if MODEL else 0)
except Exception as e:
    n_new=0; print(f"  aviso: no se pudieron guardar los Mejores props de hoy ({e})")
n_gr=picks.grade(PDB,BOX_DIR)
try: n_clv=kalshi.add_clv(PDB["picks"],picks.start_of,datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None))
except Exception as e: n_clv=0; print(f"  aviso: no se pudo medir el CLV ({e})")
picks.save(PDB)
if n_clv: print(f"  CLV: precio de cierre de Kalshi para {n_clv} picks")
data["pk"]=picks.compact(PDB)
with open(JSON_OUT,"w") as f: json.dump(data,f,ensure_ascii=False,separators=(",",":"))
with open(HTML_OUT,"w") as f: f.write(tpl.replace("__DATA__",json.dumps(data,ensure_ascii=False,separators=(",",":"))).replace("__FECHA__",FECHA).replace("__DVPGAMES__",str(DVP_GAMES)))
print(f"  Mejores props: {n_new} guardados para los próximos partidos, {n_gr} calificados ahora, {len(data['pk'])} con resultado, {picks.pending(PDB)} pendientes")
print(f"Listo ({FECHA}): {len(PROWS)} jugadores, {len(T)} equipos")
print(" ", OUT); print(" ", HTML_OUT)

# Datos del modelo 2 (dashboard web): se regeneran con cada actualización
import subprocess as _sp, os as _os
_sp.run(["python3", _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "export_modelo2.py")], check=False)
_sp.run(["python3", _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "h2h.py")], check=False)
