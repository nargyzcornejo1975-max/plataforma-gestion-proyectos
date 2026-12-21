"""Panel, CSV y agenda. Las cifras se comparan con SQL escrito aparte, ejecutado por el dueño de la base."""
import csv
import io
from datetime import date

import pytest
from sqlalchemy import create_engine, select, text, update

from app import tables as t
from app.cuentas import asegurar_organizacion, crear_usuario
from app.db import transaccion
from conftest import CLAVE, DUENO, entrar

V = "/api/v1"
PILOTO, P = f"{V}/projects/PRG-2027", f"{V}/projects/INF"
POR_PAIS = """
WITH RECURSIVE arbol AS (
  SELECT id, id AS raiz FROM locations WHERE parent_id IS NULL UNION ALL SELECT l.id, a.raiz FROM locations l JOIN arbol a ON l.parent_id = a.id),
activos AS (
  SELECT r.raiz, pa.status, CASE WHEN pa.status = 'Transformado' THEN 1 ELSE COALESCE((
    SELECT max(x.progress_on_close) FROM workflow_states x WHERE x.workflow_id = e.workflow_id AND x.position < e.position), 0) END AS peso
  FROM project_assets pa JOIN projects p ON p.id = pa.project_id JOIN assets a ON a.id = pa.asset_id JOIN arbol r ON r.id = a.location_id JOIN workflow_states e ON e.id = pa.state_id WHERE p.code = 'PRG-2027')
SELECT l.code, count(*) AS total, count(*) FILTER (WHERE status = 'Transformado') AS hechos, avg(peso) AS ponderado,
  (SELECT sum(amount) FROM budgets b WHERE b.location_id = l.id) AS asignado, (SELECT sum(actual) FROM cost_entries c WHERE c.location_id = l.id) AS usado
FROM activos JOIN locations l ON l.id = raiz GROUP BY l.id, l.code"""


@pytest.fixture(scope="module")
def sql(orgs):
    motor = create_engine(DUENO)
    with motor.connect() as c:
        yield lambda q: c.execute(text(q)).all()
    motor.dispose()


@pytest.fixture(scope="module")
def g(orgs):
    with transaccion() as c:
        o = asegurar_organizacion(c, "Org H")
        ids = {n: crear_usuario(c, o, f"{n}@example.test", n, CLAVE, rol) for n, rol in [("ha", "Administración"), ("hl", "Consulta")]}
    q = entrar("ha@example.test")
    r = q.post(f"{V}/projects", json={"nombre": "Informe", "clave": "INF", "inicio": "2027-01-01", "fin": "2027-12-31", "moneda": "MXN", "modulos": ["proyectos", "activos", "personal", "agenda", "costos", "reportes"], "cero": {"sector": "Obra", "unidad": "equipos", "niveles": ["Ciudad", "Local"]}})
    assert r.status_code == 201, r.text
    with transaccion(o) as c:
        c.execute(update(t.projects).values(cutoff_on=date(2027, 6, 30)))
    return {"org": o, "a": q, "l": entrar("hl@example.test"), "ids": ids}


def leer(r):
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv") and "attachment" in r.headers["content-disposition"], r.text
    assert r.content.startswith(b"\xef\xbb\xbf")
    return list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))


# B-18
def test_el_panel_es_igual_a_sql(ana, sql):
    esperado = {x.code: x for x in sql(POR_PAIS)}
    resumen, informe = ana.get(f"{PILOTO}/summary").json(), ana.get(f"{PILOTO}/report").json()
    assert len(esperado) == len(resumen["paises"]) == len(informe["filas"]) == 5
    for f in informe["filas"]:
        x = esperado[f["id"]]
        assert (f["total"], f["avanceFisico"], f["avancePonderado"]) == (x.total, pytest.approx(x.hechos / x.total), pytest.approx(float(x.ponderado)))
        assert (f["asignado"], f["usado"], f["uso"]) == (x.asignado, x.usado, pytest.approx(float(x.usado / x.asignado)))
        pais = next(p for p in resumen["paises"] if p["id"] == f["id"])
        assert all(pais[k] == f[k] for k in ("total", "estados", "avanceFisico", "avancePonderado"))
    total = informe["total"]
    assert total["total"] == sum(x.total for x in esperado.values()) and total["avanceFisico"] == 0.6 and round(total["avancePonderado"], 3) == 0.688
    assert total["avancePonderado"] == resumen["avancePonderado"] and (total["asignado"], total["usado"]) == (resumen["presupuesto"]["asignado"], resumen["presupuesto"]["usado"])


def test_sin_denominador_no_hay_porcentaje(g):
    r, s = g["a"].get(f"{P}/report").json(), g["a"].get(f"{P}/summary").json()
    assert r["filas"] == [] and r["total"]["total"] == 0
    assert [r["total"][k] for k in ("avanceFisico", "avancePonderado", "uso")] == [None] * 3 and s["avancePonderado"] is None
    assert leer(g["a"].get(f"{P}/exports/report"))[0]["Avance físico"] == ""


# B-21
def test_csv_de_activos_respeta_los_filtros(ana):
    for f in ({}, {"estado": "Por sustituir"}, {"estado": "En proceso", "q": "santiago"}, {"q": "no-existe"}, {"orden": "serie", "desc": "true", "q": "guadalajara 002"}):
        filas, lista = leer(ana.get(f"{PILOTO}/exports/assets", params=f)), ana.get(f"{PILOTO}/assets", params=f).json()
        assert len(filas) == lista["total"] and [x["Clave"] for x in filas[:20]] == [x["id"] for x in lista["items"]], f
        assert not f.get("estado") or {x["Estado"] for x in filas} == {f["estado"]}
    x = leer(ana.get(f"{PILOTO}/exports/assets", params={"q": "PRJ-MX-00014"}))[0]
    assert (x["Serie"], x["País"], x["Ciudad"], x["Orden"], x["Instalación"]) == ("SIM-00000014", "México", "Guadalajara", "OT-00014", "2022-07-17")


def test_csv_de_ordenes_y_visitas(ana):
    fases = {f["id"]: f["cantidad"] for f in ana.get(f"{PILOTO}/phases").json()["items"]}
    assert len(leer(ana.get(f"{PILOTO}/exports/orders"))) == sum(fases.values()) and len(leer(ana.get(f"{PILOTO}/exports/orders?fase=T05"))) == fases["T05"]
    agenda = ana.get(f"{PILOTO}/agenda?mes=2027-07&lugar=BR").json()
    filas = leer(ana.get(f"{PILOTO}/exports/agenda?mes=2027-07&lugar=BR"))
    assert [x["Orden"] for x in filas] == [x["orden"] for x in agenda["items"]] and 0 < len(filas) < 102
    assert len(leer(ana.get(f"{PILOTO}/exports/agenda?dia=2027-07-01"))) == 31


def test_csv_no_lleva_formulas_y_queda_auditado(g):
    r = g["a"].post(f"{P}/assets", json={"serie": "=1+1", "fabricante": "Acme", "modelo": "@SUMA(A1)", "ubicacion": ["-2+3", "Norte, \"2\""], "flujo": "General"})
    assert r.status_code == 201, r.text
    x = leer(g["a"].get(f"{P}/exports/assets"))[0]
    assert (x["Serie"], x["Modelo"], x["Ciudad"], x["Local"]) == ("'=1+1", "'@SUMA(A1)", "'-2+3", 'Norte, "2"')
    with transaccion(g["org"]) as c:
        d = c.scalars(select(t.audit_log.c.detail).where(t.audit_log.c.action == "datos_exportados").order_by(t.audit_log.c.created_at.desc()).limit(1)).one()
    assert (d["datos"], d["filas"], d["proyecto"]) == ("activos", 1, "INF")


def test_permisos_modulos_y_aislamiento(g, ana):
    rutas = ["report", "agenda", "exports/assets", "exports/orders", "exports/agenda", "exports/report"]
    estados = lambda q: {q.get(f"{P}/{r}").status_code for r in rutas}
    assert estados(g["a"]) == {200} and estados(ana) == {404}
    assert estados(g["l"]) == {404}  # Consulta, sin ser miembro del proyecto.
    with transaccion(g["org"]) as c:
        c.execute(t.project_members.insert().values(organization_id=g["org"], project_id=c.scalar(select(t.projects.c.id)), user_id=g["ids"]["hl"]))
    assert estados(g["l"]) == {200}
    assert {entrar("nadie@example.test").get(f"{V}/projects/SW-1/{r}").status_code for r in rutas} == {403}
    with transaccion(g["org"]) as c:
        c.execute(update(t.projects).values(modules=["proyectos", "costos"]))
    try:
        assert [g["a"].get(f"{P}/{r}").status_code for r in rutas] == [404, 404, 404, 200, 404, 404]
    finally:
        with transaccion(g["org"]) as c:
            c.execute(update(t.projects).values(modules=["proyectos", "activos", "personal", "agenda", "costos", "reportes"]))


# B-22
def test_agenda_igual_a_sql(ana, sql):
    esperado = {(d.isoformat(), e): n for d, e, n in sql("""SELECT (starts_at AT TIME ZONE s.timezone)::date, s.status, count(*) FROM assignments s JOIN work_orders o ON o.id = s.work_order_id
        JOIN projects p ON p.id = o.project_id WHERE p.code = 'PRG-2027' AND s.status <> 'Cancelada' GROUP BY 1, 2""")}
    abierta = ana.get(f"{PILOTO}/agenda").json()
    assert abierta["mes"] == "2027-07" and sum(m["visitas"] for m in abierta["meses"]) == sum(esperado.values())
    real = {}
    for m in abierta["meses"]:
        v = ana.get(f"{PILOTO}/agenda?mes={m['mes']}").json()
        assert len(v["items"]) == m["visitas"]
        for d in v["dias"]:
            real |= {(d["dia"], e): d[k] for k, e in (("pendientes", "Programada"), ("hechas", "Realizada")) if d[k]}
    assert real == esperado


def test_posiciones_de_referencia(ana, sql):
    v = ana.get(f"{PILOTO}/agenda").json()
    reales = {x.code: (x.latitude, x.longitude) for x in sql("SELECT l.code, l.latitude, l.longitude FROM locations l JOIN organizations o ON o.id = l.organization_id WHERE o.name = 'Org A' AND l.latitude IS NOT NULL")}
    assert {x["punto"] for x in v["items"]} == {p["id"] for p in v["puntos"]} and all(reales[p["id"]] == (p["lat"], p["lon"]) for p in v["puntos"])
    assert {x["zona"].split(", ")[-1] for x in ana.get(f"{PILOTO}/agenda?lugar=CL").json()["items"]} == {"Chile"}


def test_agenda_vacia_sin_posicion_y_datos_invalidos(g):
    v = g["a"].get(f"{P}/agenda").json()
    assert (v["mes"], v["hay"], v["items"], v["puntos"]) == ("2027-06", False, [], [])
    o = g["a"].post(f"{P}/orders", json={"activo": g["a"].get(f"{P}/assets").json()["items"][0]["id"], "motivo": "Empieza"}).json()["id"]
    per = g["a"].post(f"{P}/people", json={"nombre": "Iris", "nivel": "Especialista", "horas": 8}).json()["id"]
    r = g["a"].post(f"{P}/orders/{o}/assignments", json={"persona": per, "dia": "2027-08-02", "inicio": "08:00", "fin": "10:00", "zona": "America/Mexico_City"})
    assert r.status_code == 201, r.text
    v = g["a"].get(f"{P}/agenda").json()
    # Un lugar sin coordenadas sale en la lista, no en el mapa: no se inventa su posición.
    assert v["mes"] == "2027-08" and v["items"][0]["punto"] is None and v["puntos"] == []
    for r in ("mes=2027-13", "mes=julio"):
        assert g["a"].get(f"{P}/agenda?{r}").status_code == 422


def test_el_panel_cuenta_visitas_y_piezas(ana, g, sql):
    r = ana.get(f"{PILOTO}/report").json()
    visitas = dict(sql("""WITH RECURSIVE arbol AS (SELECT id, id AS raiz FROM locations WHERE parent_id IS NULL UNION ALL SELECT l.id, a.raiz FROM locations l JOIN arbol a ON l.parent_id = a.id)
      SELECT l.code, count(*) FROM assignments s JOIN work_orders o ON o.id = s.work_order_id JOIN projects p ON p.id = o.project_id JOIN project_assets pa ON pa.id = o.project_asset_id JOIN assets a ON a.id = pa.asset_id
      JOIN arbol r ON r.id = a.location_id JOIN locations l ON l.id = r.raiz WHERE p.code = 'PRG-2027' AND s.status = 'Programada' GROUP BY l.code"""))
    piezas = {x.code: (x.libres, x.apartadas) for x in sql("SELECT l.code, sum(on_hand - reserved) libres, sum(reserved) apartadas FROM stock_levels s JOIN locations l ON l.id = s.location_id WHERE l.organization_id = (SELECT organization_id FROM projects WHERE code = 'PRG-2027' LIMIT 1) GROUP BY l.code")}
    assert len(r["filas"]) == 5 and sum(visitas.values()) > 0
    for f in r["filas"]:
        assert sum(v["cantidad"] for v in f["visitas"]) == visitas[f["id"]] and (f["piezas"]["libres"], f["piezas"]["apartadas"]) == piezas[f["id"]]
    assert "raiz" not in ana.get(f"{PILOTO}/agenda").json()["items"][0]


def test_el_panel_no_muestra_modulos_apagados(g):
    lugar = {"serie": "PANEL-1", "fabricante": "F", "modelo": "M", "ubicacion": ["Puebla", "Local 1"], "prioridad": "Media", "instalado": None, "objetivo": None, "atributos": {}}
    if not g["a"].get(f"{P}/report").json()["filas"]:
        r = g["a"].post(f"{P}/assets", json=lugar)
        assert r.status_code == 201, r.text
    f = g["a"].get(f"{P}/report").json()["filas"][0]
    assert f["piezas"] is None and f["visitas"] is not None
