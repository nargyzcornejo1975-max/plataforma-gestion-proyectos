"""Costos, presupuesto y riesgos. El piloto se compara con SQL aparte; los cambios usan una organización propia."""
import csv
import io
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import create_engine, insert, select, text

from app import tables as t
from app.cuentas import asegurar_organizacion, crear_usuario
from app.db import transaccion
from app.riesgos import nivel
from conftest import CLAVE, DUENO, entrar

V = "/api/v1"
PILOTO, P = f"{V}/projects/PRG-2027", f"{V}/projects/DIN"


@pytest.fixture(scope="module")
def g(orgs):
    with transaccion() as c:
        org = asegurar_organizacion(c, "Org D")
        for n, rol in [("da", "Administración"), ("dc", "Coordinación"), ("do", "Operación"), ("dl", "Consulta")]:
            usuario = crear_usuario(c, org, f"{n}@example.test", n, CLAVE, rol)
    g = {n: entrar(f"{n}@example.test") for n in ("da", "dc", "do", "dl")}
    r = g["da"].post(f"{V}/projects", json={"nombre": "Dinero", "clave": "DIN", "inicio": "2027-01-01", "fin": "2027-12-31", "moneda": "MXN", "modulos": ["proyectos", "activos", "costos", "riesgos", "reportes"],
                                            "cero": {"sector": "Obra", "unidad": "equipos", "niveles": ["Ciudad", "Local"]}})
    assert r.status_code == 201, r.text
    a = g["da"].post(f"{P}/assets", json={"serie": "Z-1", "fabricante": "Acme", "modelo": "M1", "ubicacion": ["Puebla", "Centro"], "flujo": "General"}).json()["id"]
    g["orden"] = g["da"].post(f"{P}/orders", json={"activo": a, "motivo": "Empieza"}).json()["id"]
    with transaccion(org) as c:
        c.execute(insert(t.project_members).values(organization_id=org, project_id=c.scalar(select(t.projects.c.id).where(t.projects.c.code == "DIN")), user_id=usuario))
    g["org"], g["lugar"] = org, g["da"].get(f"{P}/costs").json()["opciones"][0]["id"]
    return g


def leer(r):
    assert r.status_code == 200, r.text
    return list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))


def costo(q, **x):
    return q.post(f"{P}/costs", json={"concepto": "Materiales", "previsto": "100.50", **x})


def test_el_piloto_es_igual_a_sql(ana):
    motor = create_engine(DUENO)
    with motor.connect() as c:
        asignado = c.scalar(text("SELECT sum(amount) FROM budgets b JOIN projects p ON p.id = b.project_id WHERE p.code = 'PRG-2027'"))
        por = {x.concept: x for x in c.execute(text("SELECT concept, sum(estimated) AS e, sum(actual) AS r, count(*) AS n FROM cost_entries x JOIN projects p ON p.id = x.project_id WHERE p.code = 'PRG-2027' GROUP BY 1"))}
        riesgos = c.scalar(text("SELECT count(*) FROM risks r JOIN projects p ON p.id = r.project_id WHERE p.code = 'PRG-2027'"))
    motor.dispose()
    d, resumen, informe = ana.get(f"{PILOTO}/costs").json(), ana.get(f"{PILOTO}/summary").json(), ana.get(f"{PILOTO}/report").json()
    assert {x["nombre"]: (x["previsto"], x["usado"], x["cantidad"]) for x in d["conceptos"]} == {k: (x.e, x.r, x.n) for k, x in por.items()} and len(por) == 3
    assert (d["total"]["asignado"], d["total"]["usado"]) == (asignado, sum(x.r for x in por.values())) == (resumen["presupuesto"]["asignado"], resumen["presupuesto"]["usado"])
    assert {x["id"]: (x["asignado"], x["usado"], x["uso"]) for x in d["lugares"]} == {f["id"]: (f["asignado"], f["usado"], f["uso"]) for f in informe["filas"]}
    assert d["filtrados"] == sum(x.n for x in por.values()) and d["paginas"] == -(-d["filtrados"] // 20)
    r = ana.get(f"{PILOTO}/risks").json()
    assert r["abiertos"] == riesgos == len(r["items"]) == sum(x["cantidad"] for x in r["matriz"]) == resumen["riesgos"]


def test_filtros_paginas_y_csv(ana):
    for f in ({"orden": "ot-00014"}, {"lugar": "BR", "concepto": "Logística"}, {"concepto": "no existe"}):
        d = ana.get(f"{PILOTO}/costs", params=f).json()
        assert len(leer(ana.get(f"{PILOTO}/exports/costs", params=f))) == d["filtrados"], f
    assert ana.get(f"{PILOTO}/costs?orden=ot-00014").json()["filtrados"] == 3
    una, dos = (ana.get(f"{PILOTO}/costs?pagina={n}").json()["items"] for n in (1, 2))
    assert len(una) == len(dos) == 20 and not {x["id"] for x in una} & {x["id"] for x in dos}
    assert ana.get(f"{PILOTO}/costs?pagina=99999").json()["pagina"] == ana.get(f"{PILOTO}/costs").json()["paginas"]
    assert len(leer(ana.get(f"{PILOTO}/exports/risks?lugar=BR"))) == len(ana.get(f"{PILOTO}/risks?lugar=BR").json()["items"]) > 0


def test_costo_presupuesto_y_anulacion(g):
    q, ver = g["dc"], lambda: g["dc"].get(f"{P}/costs").json()
    assert ver()["total"] == {"asignado": 0, "previsto": 0, "usado": 0, "disponible": 0, "uso": None}
    assert q.put(f"{P}/budget", json={"lugar": g["lugar"], "importe": "1000", "motivo": "Aprobado"}).status_code == 200
    assert q.put(f"{P}/budget", json={"importe": "500", "motivo": "Gastos generales"}).status_code == 200
    r = costo(q, orden=g["orden"].lower(), nota=" factura 7 ")
    assert r.status_code == 201, r.text
    d = ver()
    assert d["items"][0] | {"id": 0} == {"id": 0, "concepto": "Materiales", "orden": g["orden"], "lugar": d["items"][0]["lugar"], "previsto": 100.5, "usado": None, "fecha": d["items"][0]["fecha"], "nota": "factura 7", "anulado": None}
    assert "Centro" in d["items"][0]["lugar"] and (d["total"]["previsto"], d["total"]["usado"]) == (100.5, 0)  # Sin importe real todavía no hay gasto.
    real = f"{P}/costs/{r.json()['id']}/actual"
    assert q.put(real, json={"real": "1200", "motivo": "Factura"}).status_code == 200
    d = ver()
    puebla = next(x for x in d["lugares"] if x["id"] == g["lugar"])
    assert (puebla["asignado"], puebla["usado"], puebla["uso"]) == (1000, 1200, 1.2) and d["total"]["disponible"] == 300  # Pasarse del presupuesto se ve; no se oculta ni se impide.
    assert costo(q, concepto="MATERIALES", previsto="1", real="1").status_code == 201 and [x["nombre"] for x in ver()["conceptos"]] == ["Materiales"]
    # Al anular, deja de sumar en todas las pantallas, pero sigue en la lista con su motivo.
    assert q.post(f"{P}/costs/{r.json()['id']}/void", json={"motivo": "Duplicado"}).status_code == 200
    d = ver()
    assert d["total"]["usado"] == 1 == q.get(f"{P}/summary").json()["presupuesto"]["usado"] == q.get(f"{P}/report").json()["total"]["usado"]
    assert d["conceptos"][0]["cantidad"] == 1 and {x["anulado"] for x in d["items"]} == {None, "Duplicado"}
    assert not any(c["valor"] == 100.5 for c in q.get(f"{P}/orders/{g['orden']}").json()["campos"])
    assert q.put(real, json={"real": "5", "motivo": "Tarde"}).status_code == 409 == q.post(f"{P}/costs/{r.json()['id']}/void", json={"motivo": "Otra vez"}).status_code
    with transaccion(g["org"]) as c:
        assert {"costo_registrado", "costo_actualizado", "costo_anulado", "presupuesto_cambiado"} <= set(c.scalars(select(t.audit_log.c.action)))


def test_costos_rechaza_datos_malos(g):
    q = g["dc"]
    for malo, campo in [({"previsto": "-1"}, "previsto"), ({"previsto": "1.234"}, "previsto"), ({"previsto": "NaN"}, "previsto"), ({"concepto": " "}, "concepto"), ({"orden": "NO-1"}, "orden"), ({"lugar": "NO-1"}, "lugar")]:
        r = costo(q, **malo)
        assert r.status_code == 422 and campo in r.json()["campos"], (malo, r.text)
    assert q.put(f"{P}/budget", json={"importe": "1"}).status_code == 422


def test_un_presupuesto_por_lugar_con_dos_a_la_vez(g):
    with ThreadPoolExecutor(4) as e:
        assert {r.status_code for r in e.map(lambda n: g["dc"].put(f"{P}/budget", json={"importe": str(n), "motivo": "A la vez"}), range(1, 9))} == {200}
    with transaccion(g["org"]) as c:
        assert len(c.execute(select(t.budgets).where(t.budgets.c.location_id.is_(None))).all()) == 1


def test_nivel():
    assert [nivel(p, i) for p in ("Baja", "Media", "Alta") for i in ("Bajo", "Medio", "Alto")] == ["Bajo", "Bajo", "Medio", "Bajo", "Medio", "Alto", "Medio", "Alto", "Alto"]
    assert nivel("Rara", "Alto") is None


def test_ciclo_de_un_riesgo(g):
    q = g["do"]  # Quien trabaja en el sitio también puede avisar de un riesgo.
    base = {"titulo": "Retraso de material", "probabilidad": "Media", "impacto": "Alto", "mitigacion": "Pedir antes", "responsable": "Compras", "lugar": g["lugar"]}
    r = q.post(f"{P}/risks", json=base)
    assert r.status_code == 201, r.text
    ruta, ver = f"{P}/risks/{r.json()['id']}", lambda **f: q.get(f"{P}/risks", params=f).json()
    assert (ver()["items"][0]["nivel"], ver()["items"][0]["estado"], ver()["abiertos"]) == ("Alto", "Abierto", 1)
    assert q.put(ruta, json={**base, "impacto": "Bajo"}).status_code == 200 and ver()["items"][0]["nivel"] == "Bajo"
    assert ver(probabilidad="Media", impacto="Bajo")["items"] and not ver(probabilidad="Alta")["items"]
    mover = lambda e: q.post(ruta + "/status", json={"estado": e, "motivo": "Ya llegó"}).status_code
    assert [mover("En atención"), mover("En atención"), mover("Cerrado")] == [200, 409, 200]
    d = ver(estado="Cerrado")
    assert d["items"][0]["cierre"]["motivo"] == "Ya llegó" and d["abiertos"] == 0 == sum(x["cantidad"] for x in d["matriz"]) and ver()["items"] == []
    assert q.get(f"{P}/summary").json()["riesgos"] == 0 and q.put(ruta, json=base).status_code == 409
    assert mover("Abierto") == 200 and ver()["items"][0]["cierre"] is None
    for malo, campo in [({"impacto": "Enorme"}, "impacto"), ({"titulo": "x"}, "titulo"), ({"lugar": "NO"}, "lugar")]:
        x = q.post(f"{P}/risks", json={**base, **malo})
        assert x.status_code == 422 and campo in x.json()["campos"]


def test_permisos_modulos_y_aislamiento(g, ana, beto):
    id_ = costo(g["da"]).json()["id"]
    riesgo = g["da"].post(f"{P}/risks", json={"titulo": "Otro", "probabilidad": "Baja", "impacto": "Bajo", "mitigacion": "Vigilar", "responsable": "x"}).json()["id"]
    dinero = [("POST", "/costs", {"concepto": "x", "previsto": "1"}), ("PUT", f"/costs/{id_}/actual", {"real": "1", "motivo": "Prueba"}), ("POST", f"/costs/{id_}/void", {"motivo": "Prueba"}), ("PUT", "/budget", {"importe": "1", "motivo": "Prueba"})]
    riesgos = [("POST", "/risks", {"titulo": "Uno", "probabilidad": "Baja", "impacto": "Bajo", "mitigacion": "Vigilar", "responsable": "x"}), ("POST", f"/risks/{riesgo}/status", {"estado": "Cerrado", "motivo": "Prueba"}),
               ("PUT", f"/risks/{riesgo}", {"titulo": "Uno", "probabilidad": "Baja", "impacto": "Bajo", "mitigacion": "Vigilar", "responsable": "x"})]
    leer_ = ["/costs", "/risks", "/exports/costs", "/exports/risks"]
    usar = lambda q, lista, base=P: {q.request(m, base + r, json=c).status_code for m, r, c in lista}
    assert usar(g["do"], dinero) == usar(g["dl"], [*dinero, *riesgos]) == {403}
    assert {g["dl"].get(P + r).status_code for r in leer_} == {200}
    assert usar(ana, [*dinero, *riesgos]) == {404} == {ana.get(P + r).status_code for r in leer_}
    # Con permiso en su propio proyecto, pero con la clave de un registro ajeno.
    assert usar(ana, [dinero[1], dinero[2], riesgos[1], riesgos[2]], PILOTO) == {404}
    assert usar(beto, dinero, f"{V}/projects/SW-1") == {404}  # Ese proyecto no usa Costos.
    assert beto.get(f"{V}/projects/SW-1/risks").status_code == 200


def test_el_cruce_suma_lo_mismo_que_los_totales(ana):
    d = ana.get("/api/v1/projects/PRG-2027/costs").json()
    for k in ("previsto", "usado"):
        for l in d["lugares"]:
            assert sum(x[k] for x in d["cruce"] if x["lugar"] == l["id"]) == l[k]
        for c in d["conceptos"]:
            assert sum(x[k] for x in d["cruce"] if x["concepto"] == c["nombre"]) == c[k]
