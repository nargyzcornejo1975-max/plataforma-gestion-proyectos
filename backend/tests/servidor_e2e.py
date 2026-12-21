"""API para las pruebas de la interfaz. Trabaja solo en la base de pruebas, con una organización nueva en cada ejecución.

La arranca `frontend/e2e/recorrido.mjs`. No la ejecutes a la vez que pytest: los dos usan la misma base, y pytest la vacía.
"""
import json
import sys
import time

from conftest import CLAVE, DUENO, RAIZ, entrar  # conftest apunta la aplicación a la base de pruebas antes de cargarla.
import uvicorn
from alembic import command
from alembic.config import Config

from app.cuentas import asegurar_organizacion, crear_usuario
from app.db import transaccion
from app.main import app
from ejemplos.cargar import cargar, leer

cfg = Config(RAIZ / "alembic.ini")
cfg.attributes["url"] = DUENO
command.upgrade(cfg, "head")

marca = str(time.time_ns())
correos = {}
with transaccion() as c:
    org = asegurar_organizacion(c, f"Recorrido {marca}")
    for nombre, rol in [("Administra", "Administración"), ("Coordina", "Coordinación"), ("Opera", "Operación"), ("Consulta", "Consulta")]:
        correos[nombre] = f"{nombre.lower()}-{marca}@example.test"
        crear_usuario(c, org, correos[nombre], nombre, CLAVE, rol)
datos = leer("software")
datos["plantilla"]["config"]["modulos"] += ["costos", "riesgos"]
datos["ordenes"] = []
datos["proyecto"]["nombre"] = "Recorrido"
cargar(entrar(correos["Administra"]), datos)

# Un proyecto con lugares y bodegas, para Reportes, Inventario y Agenda.
tiendas = leer("tiendas")
tiendas["plantilla"]["config"]["modulos"] += ["inventario", "costos"]
cargar(api := entrar(correos["Administra"]), tiendas)
base = f"/api/v1/projects/{tiendas['proyecto']['clave']}"
# El ejemplo no trae coordenadas. Para probar el mapa, cada ciudad recibe una posición de referencia ficticia.
from sqlalchemy import text  # noqa: E402
with transaccion(org) as c:  # Con la organización fijada: el aislamiento por organización oculta las filas de las demás.
    for nombre, lat, lon in [("Ciudad de México", 19.43, -99.13), ("Guadalajara", 20.67, -103.35), ("Ciudad de Guatemala", 14.63, -90.51), ("San José", 9.93, -84.08)]:
        r = c.execute(text("UPDATE locations SET latitude = :lat, longitude = :lon WHERE organization_id = :o AND level = 'ciudad' AND name = :n"), {"o": org, "n": nombre, "lat": lat, "lon": lon})
        assert r.rowcount == 1, nombre
persona = api.post(f"{base}/people", json={"nombre": "Persona de campo", "nivel": "Técnico", "horas": 8}).json()["id"]
for orden, (dia, hora) in zip(api.get(f"{base}/orders").json()["items"], [("05", 9), ("05", 12), ("06", 9)]):
    r = api.post(f"{base}/orders/{orden['id']}/assignments", json={"persona": persona, "dia": f"2030-03-{dia}", "inicio": f"{hora:02}:00", "fin": f"{hora + 1:02}:00", "zona": "America/Mexico_City"})
    assert r.status_code == 201, r.text

print("DATOS " + json.dumps({"correos": correos, "clave": CLAVE, "proyecto": datos["proyecto"]["clave"], "tiendas": tiendas["proyecto"]["clave"]}), flush=True)
uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
