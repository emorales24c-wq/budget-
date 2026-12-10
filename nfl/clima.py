"""Clima de estadios NFL (Open-Meteo, sin clave): histórico 60 días + pronóstico 7 días, por equipo local.
Guarda nfl/data/clima.json. Los estadios cerrados (dome o roof cerrado) no se usan para el efecto del clima."""
import json, subprocess, time, sys
STAD = {  # equipo local: (lat, lon, techo) ; techo: outdoors | dome | retractable
 "BUF":(42.774,-78.787,"outdoors"),"MIA":(25.958,-80.239,"outdoors"),"NE":(42.091,-71.264,"outdoors"),
 "NYJ":(40.8135,-74.0745,"outdoors"),"BAL":(39.278,-76.623,"outdoors"),"CIN":(39.095,-84.516,"outdoors"),
 "CLE":(41.506,-81.699,"outdoors"),"PIT":(40.447,-80.016,"outdoors"),"HOU":(29.685,-95.411,"retractable"),
 "IND":(39.760,-86.164,"retractable"),"JAX":(30.324,-81.637,"outdoors"),"TEN":(36.166,-86.771,"outdoors"),
 "DEN":(39.744,-105.020,"outdoors"),"KC":(39.049,-94.484,"outdoors"),"LV":(36.091,-115.183,"dome"),
 "LAC":(33.953,-118.339,"outdoors"),"DAL":(32.747,-97.093,"retractable"),"NYG":(40.8135,-74.0745,"outdoors"),
 "PHI":(39.901,-75.168,"outdoors"),"WAS":(38.908,-76.864,"outdoors"),"CHI":(41.862,-87.617,"outdoors"),
 "DET":(42.340,-83.046,"dome"),"GB":(44.501,-88.062,"outdoors"),"MIN":(44.974,-93.258,"dome"),
 "ATL":(33.755,-84.401,"retractable"),"CAR":(35.226,-80.853,"outdoors"),"NO":(29.951,-90.081,"dome"),
 "TB":(27.976,-82.503,"outdoors"),"ARI":(33.528,-112.262,"retractable"),"LA":(33.953,-118.339,"outdoors"),
 "SF":(37.403,-121.970,"outdoors"),"SEA":(47.595,-122.332,"outdoors")}
def get(url):
    for i in range(3):
        r = subprocess.run(["curl","-sS","-m","30",url], capture_output=True, text=True)
        try: return json.loads(r.stdout)
        except ValueError: time.sleep(2*(i+1))
    return None
out = {}
for tm,(lat,lon,techo) in STAD.items():
    url = (f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
           "&hourly=temperature_2m,wind_speed_10m,precipitation,precipitation_probability"
           "&past_days=60&forecast_days=7&timezone=America%2FNew_York&wind_speed_unit=mph&temperature_unit=fahrenheit")
    d = None
    for intento in range(6):
        d = get(url)
        if d and "hourly" in d: break
        time.sleep(10 * (intento + 1))
    if not d or "hourly" not in d:
        print("sin datos", tm, flush=True); continue
    h = d["hourly"]
    out[tm] = {"techo": techo, "hora": h["time"], "temp": h["temperature_2m"], "viento": h["wind_speed_10m"],
               "lluvia": h["precipitation"], "prob_lluvia": h["precipitation_probability"]}
    time.sleep(3)
json.dump(out, open("nfl/data/clima.json", "w"))
print("estadios con clima:", len(out))
