"""Prueba de proyecciones NBA contra el promedio de temporada, usando solo partidos ANTERIORES a cada partido.
Variantes: promedio de temporada (base), promedio × defensa del rival (con y sin encoger hacia 1).
Resultado (2,279 casos): ninguna variante mejora de forma consistente al promedio simple."""
import json, numpy as np, collections, bisect
D=json.load(open('nba/data/nba_data.json')); L=D['logs']
IX={"pts":5,"reb":6,"ast":7,"tpm":8,"stl":9,"blk":10}; STATS=list(IX)
allowed={k:collections.defaultdict(list) for k in STATS}
for pid,rows in L.items():
    for r in rows:
        for k in STATS: allowed[k][r[1]].append((r[0],r[IX[k]]))
for k in STATS:
    for t in allowed[k]: allowed[k][t].sort()
def def_factor(k,team,date):
    lg_sum=0.0; lg_n=0
    for t,lst in allowed[k].items():
        i=bisect.bisect_left(lst,(date,-1e9)); vals=[v for _,v in lst[:i]]
        lg_sum+=sum(vals); lg_n+=len(vals)
    lg=lg_sum/lg_n if lg_n else 1
    lst=allowed[k].get(team,[]); i=bisect.bisect_left(lst,(date,-1e9)); vals=[v for _,v in lst[:i]]
    if len(vals)<10: return 1.0
    return np.mean(vals)/lg
errs={k:collections.defaultdict(list) for k in STATS}; n=0
for pid,rows in L.items():
    rows=sorted(rows,key=lambda r:r[0])
    for i in range(8,len(rows)):
        r=rows[i]; hist=rows[:i]; n+=1
        for k in STATS:
            base=np.mean([x[IX[k]] for x in hist]); d=def_factor(k,r[1],r[0]); act=r[IX[k]]
            errs[k]['base_temp'].append(abs(base-act))
            errs[k]['base_def'].append(abs(base*d-act))
            errs[k]['base_def_shrink'].append(abs(base*(1+(d-1)*0.5)-act))
print('casos',n)
for k in STATS:
    print(k, *[round(np.mean(errs[k][c]),3) for c in ['base_temp','base_def','base_def_shrink']])
