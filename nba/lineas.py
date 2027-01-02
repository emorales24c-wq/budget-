"""Calcula la probabilidad del modelo (mismo motor JS de la página) para líneas elegidas a mano.
Uso: python3 lineas.py   -> lee data/lineas.json, escribe data/lineas_out.json e imprime la tabla."""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
IN = os.path.join(HERE, "data", "lineas.json")
OUT = os.path.join(HERE, "data", "lineas_out.json")
JS = r"""
const { chromium } = require('playwright');
const lines = JSON.parse(process.argv[2]);
const path = process.argv[3];
(async () => {
  const b = await chromium.launch({ args: ['--no-sandbox'] });
  const pg = await b.newPage();
  await pg.goto('file://' + path);
  await pg.waitForTimeout(1500);
  const res = await pg.evaluate((lines) => { return lines.map(({name, k, side, line}) => {
    const p = P.find(x => x.name === name);
    if (!p) return {name, k, side, line, err: 'no está en la página'};
    const pr = project(p);
    if (!pr || !pr.ok) return {name, k, side, line, err: 'sin proyección'};
    const m = k === 'pr' ? (pr.pts + pr.reb) : pr[k];
    const over = probOver(k, m, line);
    return {name, k, side, line, tm: p.tm, mean: +m.toFixed(2), prob: +((side === 'O' ? over : 1 - over) * 100).toFixed(1)};
  }); }, lines);
  console.log(JSON.stringify(res));
  await b.close();
})().catch(e => { console.error('ERR', e.message); process.exit(1); });
"""
def main():
    lines = json.load(open(IN, encoding="utf-8"))
    tmp = os.path.join(HERE, "data", "_lineas_tmp.js")
    open(tmp, "w").write(JS)
    try:
        out = subprocess.run(["node", tmp, json.dumps(lines), os.path.join(HERE, "proyecciones-nba.html")],
                             capture_output=True, text=True, timeout=180)
    finally:
        os.remove(tmp)
    if out.returncode != 0:
        sys.exit(out.stderr)
    res = json.loads(out.stdout)
    json.dump(res, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for r in res:
        if "err" in r:
            print(f"{r['name']}: {r['err']}")
        else:
            print(f"{r['name']:20} {r['k']} {'Over' if r['side']=='O' else 'Under'} {r['line']:<5} media {r['mean']:<6} prob {r['prob']}%")
if __name__ == "__main__":
    main()
