"""Cada respuesta debe ser igual a la que calcula, por otro camino, el código JavaScript que lee el Excel."""
import json
import subprocess
from pathlib import Path

from app.config import obligatorio

AQUI = Path(__file__).parent


def en_js(rutas):
    r = subprocess.run(["node", AQUI / "contrato.mjs", obligatorio("LIBRO_XLSX")], input=json.dumps(rutas), capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(r.stdout)


def sin_ids(x):
    """Los ID de país, ciudad y sitio tienen otro formato en cada lado; los de activo son iguales."""
    for i in x["ruta"][:-1] + [i for col in x["columnas"][:-1] for i in col["items"]]:
        i.pop("id")
    return x


def test_respuestas_iguales(ana, libro):
    b, muestra = "/projects/PRG-2027", slice(None, None, 25)
    rutas = [f"{b}/summary", f"{b}/phases", f"{b}/orders"]
    rutas += [f"{b}/orders?fase={f['fase_id']}&pagina={n}" for f in libro["Fases"] for n in (1, 2, 999)]
    rutas += [f"{b}/orders?orden={o['orden_id']}" for o in libro["Ordenes"][muestra]]
    rutas += [f"{b}/orders/{o['orden_id']}" for o in libro["Ordenes"][muestra]]
    rutas += [f"{b}/assets/{a['proyector_id']}" for a in libro["Proyectores"][muestra]]
    rutas += [f"{b}/locations" + x for x in ["", "?estado=Por sustituir", "?q=sim-00000777", "?q=no-existe", "?nodo=BR", "?estado=En proceso&q=santiago"]]
    rutas += [f"{b}/locations?nodo={a['proyector_id']}" for a in libro["Proyectores"][::250]]
    for ruta, esperado in zip(rutas, en_js(rutas), strict=True):
        r = ana.get("/api/v1" + ruta)
        assert r.status_code == 200, (ruta, r.text)
        real = r.json()
        if "/locations" in ruta:
            real, esperado = sin_ids(real), sin_ids(esperado)
        assert real == esperado, ruta


def test_lista_de_proyectos(ana):
    real, esperado = ana.get("/api/v1/projects").json()["items"], en_js(["/projects"])[0]["items"]
    assert real == esperado
