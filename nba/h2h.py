"""Head to head de la temporada 2026-27 para cada partido del calendario de NBA.

Lee los box scores de nba/data/boxscores y el calendario de nba/data/nba_data.json,
y escribe una sección "Head to head" dentro de nba/proyecciones-nba.html.
La sección va entre los marcadores <!--H2H--> y <!--/H2H-->, así que se reemplaza en cada corrida.
Solo hay datos de esta temporada: los enfrentamientos de la temporada pasada no están en el repo.
"""
import glob
import json
import os
import re

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOX = os.path.join(RAIZ, "nba", "data", "boxscores")
DATA = os.path.join(RAIZ, "nba", "data", "nba_data.json")
HTML = os.path.join(RAIZ, "nba", "proyecciones-nba.html")
OUT_JSON = os.path.join(RAIZ, "nba", "data", "h2h.json")


def juegos_temporada():
    """Lista (fecha, {equipo: puntos}) de todos los box scores de la temporada."""
    res = []
    for f in sorted(glob.glob(os.path.join(BOX, "*.json"))):
        x = json.load(open(f, encoding="utf8"))
        t = x.get("teams", {})
        if len(t) != 2:
            continue
        nombre = os.path.basename(f)
        fecha = f"{nombre[:4]}-{nombre[4:6]}-{nombre[6:8]}"
        pts = {k: sum((p[3] or 0) for p in v["players"]) for k, v in t.items()}
        res.append((fecha, pts))
    return sorted(res, key=lambda g: g[0])


def h2h(a, b, juegos):
    """Enfrentamientos entre a y b esta temporada, del más reciente al más antiguo."""
    out = []
    for fecha, pts in juegos:
        if set(pts) == {a, b}:
            out.append({"fecha": fecha, a: pts[a], b: pts[b], "ganador": a if pts[a] > pts[b] else b})
    return list(reversed(out))


def render(filas):
    cards = []
    for g in filas:
        a, b = g["visita"], g["local"]
        if not g["h2h"]:
            detalle = '<span class="h2h-vacio">sin enfrentamientos esta temporada</span>'
        else:
            items = []
            for m in g["h2h"][:5]:
                items.append(f'<li>{m["fecha"]}: {a} {m[a]:.0f} - {b} {m[b]:.0f} '
                             f'(gana {m["ganador"]})</li>')
            detalle = "<ul>" + "".join(items) + "</ul>"
        cards.append(f'<div class="h2h-card"><div class="h2h-title">{g["fecha"]} · {a} @ {b}</div>{detalle}</div>')
    css = ("<style>.h2h-wrap{margin:24px 16px;font:14px -apple-system,BlinkMacSystemFont,sans-serif}"
           ".h2h-wrap h2{font-size:18px;margin:0 0 12px}"
           ".h2h-card{border:1px solid #ddd;border-radius:8px;padding:10px 12px;margin-bottom:10px}"
           ".h2h-title{font-weight:600;margin-bottom:6px}.h2h-card ul{margin:0;padding-left:18px}"
           ".h2h-vacio{color:#777}</style>")
    return ("<!--H2H-->" + css + '<section class="h2h-wrap"><h2>Head to head · temporada 2026-27</h2>'
            + "".join(cards) + "</section><!--/H2H-->")


def main():
    juegos = juegos_temporada()
    cal = json.load(open(DATA, encoding="utf8")).get("sched", [])
    filas = []
    for g in cal:
        fecha, _hora, visita, local = g[0], g[1], g[2], g[3]
        filas.append({"fecha": fecha, "visita": visita, "local": local,
                      "h2h": h2h(visita, local, juegos)})
    with open(OUT_JSON, "w", encoding="utf8") as f:
        json.dump(filas, f, ensure_ascii=False, indent=1)
    bloque = render(filas)
    html = open(HTML, encoding="utf8").read()
    if "<!--H2H-->" in html:
        html = re.sub(r"<!--H2H-->.*?<!--/H2H-->", lambda _: bloque, html, flags=re.S)
    else:
        html = html.replace("</body>", bloque + "</body>")
    with open(HTML, "w", encoding="utf8") as f:
        f.write(html)
    con = sum(1 for r in filas if r["h2h"])
    print(f"  H2H: {con} de {len(filas)} partidos con enfrentamientos esta temporada")


if __name__ == "__main__":
    main()
