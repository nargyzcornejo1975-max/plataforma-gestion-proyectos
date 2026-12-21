"""Etapa 6: dos sectores distintos del piloto, creados solo con datos y por la API."""
import base64

import pytest
from sqlalchemy import create_engine, select, text

from app import tables as t
from app.cuentas import asegurar_organizacion, crear_usuario
from app.db import transaccion
from conftest import CLAVE, DUENO, entrar
from ejemplos.cargar import cargar, leer

V = "/api/v1"
T, S = f"{V}/projects/TIENDAS-DEMO", f"{V}/projects/SOFTWARE-DEMO"
PDF = base64.b64encode(b"%PDF-1.4 prueba").decode()
COLUMNAS = "SELECT table_name, column_name, data_type, is_nullable FROM information_schema.columns WHERE table_schema = 'public' ORDER BY 1, 2"


@pytest.fixture(scope="module")
def z(orgs):
    with transaccion() as c:
        o = asegurar_organizacion(c, "Org Z")
        ids = {n: crear_usuario(c, o, f"{n}@example.test", n, CLAVE, rol) for n, rol in [("za", "Administración"), ("zb", "Coordinación"), ("zl", "Consulta")]}
    a, motor = entrar("za@example.test"), create_engine(DUENO)
    with motor.connect() as c:
        antes = c.execute(text(COLUMNAS)).all()
    hechos = [cargar(a, leer(n)) for n in ("tiendas", "software")]
    with motor.connect() as c:
        despues = c.execute(text(COLUMNAS)).all()
    motor.dispose()
    return {"a": a, "b": entrar("zb@example.test"), "l": entrar("zl@example.test"), "org": o, "ids": ids, "hechos": hechos, "esquema": (antes, despues)}


def cerrar(z, base, o, pruebas):
    """Desde la fase previa al cierre: una persona prueba y otra cierra."""
    assert z["a"].post(f"{base}/orders/{o}/evidence", json={"tipo": "Informe", "referencia": "Prueba", "nombre": "a.pdf", "contenido": PDF}).status_code == 201
    for n in pruebas:
        assert z["a"].post(f"{base}/orders/{o}/checks", json={"nombre": n, "paso": True}).status_code == 201
    assert z["a"].post(f"{base}/orders/{o}/close", json={"motivo": "Listo"}).status_code == 403
    r = z["b"].post(f"{base}/orders/{o}/close", json={"motivo": "Listo"})
    assert r.status_code == 200, r.text


def mover(z, base, o, hasta):
    r = z["a"].post(f"{base}/orders/{o}/moves", json={"desde": z["a"].get(f"{base}/orders/{o}/flow").json()["fase"], "hasta": hasta, "motivo": "Avance"})
    return r


def test_se_crean_sin_cambiar_el_esquema(z):
    assert z["hechos"] == [{"proyecto": "TIENDAS-DEMO", "activos": 20, "ordenes": 15}, {"proyecto": "SOFTWARE-DEMO", "activos": 0, "ordenes": 9}]
    assert z["esquema"][0] == z["esquema"][1] and cargar(z["a"], leer("software")) is None


# B-19
def test_tiendas_tiene_campos_y_fases_propios(z):
    p = next(x for x in z["a"].get(f"{V}/projects").json()["items"] if x["id"] == "TIENDAS-DEMO")
    assert (p["sector"], p["unidad"], p["total"], p["avanceFisico"]) == ("Comercio", "terminales", 20, 0)
    assert {f["nombre"] for f in z["a"].get(f"{T}/phases").json()["items"]} >= {"Respaldo de datos", "Cambio en tienda"}
    a = z["a"].get(f"{T}/assets/TPV-003").json()
    campos = {c["etiqueta"]: c["valor"] for c in a["campos"]}
    assert (a["estado"]["nombre"], a["tipo"], campos["Lector de tarjetas"], campos["Cifrado vigente"], campos["Cobros por día"]) == ("Por reemplazar", "Terminal de cobro", "Banda y chip", "No", 101)
    assert [c["nombre"] for c in z["a"].get(f"{T}/locations").json()["columnas"]] == ["País", "Ciudad", "Tienda", "Caja"]


def test_reemplazar_una_terminal_hasta_cerrar(z):
    a, o = z["a"], z["a"].get(f"{T}/assets/TPV-003").json()["orden"]
    assert mover(z, T, o, "C02").status_code == 201 and mover(z, T, o, "C03").status_code == 409
    assert a.post(f"{T}/orders/{o}/authorizations", json={"conceder": True, "referencia": "Permiso 1", "motivo": "Tienda cerrada"}).status_code == 201
    assert mover(z, T, o, "C03").status_code == 201
    r = a.post(f"{T}/orders/{o}/replacement", json={"serie": "DEMO-N1", "fabricante": "Fabricante ficticio", "modelo": "Cobro 300", "clave": "TPV-N1", "instalado": "2027-07-01", "motivo": "Renovación", "atributos": {"sistema": "Android 13", "lector": "Chip y sin contacto"}})
    assert r.status_code == 201, r.text
    assert mover(z, T, o, "C04").status_code == 201
    cerrar(z, T, o, ["Cobro de prueba", "Impresión del comprobante", "Sincronización con la tienda"])
    p = next(x for x in a.get(f"{V}/projects").json()["items"] if x["id"] == "TIENDAS-DEMO")
    assert (p["total"], p["avanceFisico"]) == (20, 0.05) and a.get(f"{T}/assets/TPV-N1").json()["estado"]["nombre"] == "En operación"


# B-20
def test_software_no_tiene_activos_ni_rutas(z):
    a, p = z["a"], next(x for x in z["a"].get(f"{V}/projects").json()["items"] if x["id"] == "SOFTWARE-DEMO")
    assert p["modulos"] == ["proyectos", "ordenes", "reportes"]
    assert [a.get(f"{S}/{r}").status_code for r in ("assets", "locations", "asset-form", "inventory", "agenda", "people", "exports/assets", "exports/agenda")] == [404] * 8
    assert (p["total"], p["unidad"], p["avanceFisico"]) == (9, "tareas", 0)
    r = a.get(f"{S}/summary").json()
    assert r["nivel"] == "Flujo" and [(x["nombre"], x["total"]) for x in r["paises"]] == [("Función nueva", 6), ("Corrección", 3)]
    assert {e["nombre"]: e["cantidad"] for e in r["estados"]} == {"Por hacer": 4, "En curso": 5, "Publicada": 0}
    # Ponderado: fases cerradas entre las de cada flujo. Dos tareas en la fase 2 y una en la 3 de cinco; una en la 2 y otra en la 3 de cuatro.
    assert r["avancePonderado"] == pytest.approx((2 * .2 + .4 + .25 + .5) / 9, abs=1e-4)


def test_crear_editar_y_publicar_una_tarea(z):
    a = z["a"]
    f = a.get(f"{S}/order-form").json()
    assert f["flujos"] == ["Función nueva", "Corrección"] and [c["clave"] for c in f["campos"]] == ["area", "horas", "limite", "criterio"]
    base = {"titulo": "Filtrar pedidos", "flujo": "Corrección", "motivo": "Lo pidió soporte", "atributos": {"area": "Interfaz", "criterio": "Filtra por fecha"}}
    for cambio, campo in [({"titulo": None}, "titulo"), ({"flujo": "Otro"}, "flujo"), ({"atributos": {"area": "Ventas", "criterio": "x"}}, "atributos.area"), ({"atributos": {"area": "Interfaz"}}, "atributos.criterio")]:
        r = a.post(f"{S}/orders", json=base | cambio)
        assert r.status_code == 422 and campo in r.json()["campos"], r.text
    o = a.post(f"{S}/orders", json=base).json()["id"]
    assert a.put(f"{S}/orders/{o}", json={"titulo": "Filtrar por fecha", "prioridad": "Alta", "atributos": {"area": "Servidor", "criterio": "Incluye hoy", "horas": 2.5}}).status_code == 200
    v = a.get(f"{S}/orders/{o}").json()
    assert (v["lugar"], v["prioridad"], v["activo"], v["estado"]["nombre"]) == ("Filtrar por fecha", "Alta", None, "Por hacer")
    assert {c["etiqueta"]: c["valor"] for c in v["campos"]}["Horas estimadas"] == 2.5
    assert a.get(f"{S}/order-form?orden={o}").json()["valores"]["titulo"] == "Filtrar por fecha"
    assert [x["id"] for x in a.get(f"{S}/worklist?q=por fecha").json()["items"]] == [o]
    assert mover(z, S, o, "E02").status_code == 201 and mover(z, S, o, "E03").status_code == 201 and mover(z, S, o, "E04").status_code == 409
    cerrar(z, S, o, ["Pruebas automáticas", "Revisión de otra persona"])
    v, p = a.get(f"{S}/orders/{o}").json(), next(x for x in a.get(f"{V}/projects").json()["items"] if x["id"] == "SOFTWARE-DEMO")
    assert v["estado"] == {"nombre": "Publicada", "tono": "hecho"} and (p["total"], p["avanceFisico"]) == (10, 0.1)
    assert a.put(f"{S}/orders/{o}", json={"titulo": "Tarde", "prioridad": "Alta", "atributos": {"area": "Servidor", "criterio": "x"}}).status_code == 409
    informe = a.get(f"{S}/report").json()
    assert (informe["nivel"], informe["total"]["total"], informe["total"]["avanceFisico"]) == ("Flujo", 10, 0.1)
    csv = a.get(f"{S}/exports/orders").content.decode("utf-8-sig").splitlines()
    assert csv[0].endswith("Área,Horas estimadas,Fecha límite,Criterio de aceptación") and len(csv) == 11 and any("Filtrar por fecha" in x for x in csv)


def test_cancelar_una_tarea_la_saca_del_avance(z):
    a = z["a"]
    antes = a.get(f"{S}/summary").json()["paises"][0]["total"]
    o = a.post(f"{S}/orders", json={"titulo": "Descartada", "flujo": "Función nueva", "motivo": "Idea", "atributos": {"area": "Calidad", "criterio": "Ninguno"}}).json()["id"]
    assert a.get(f"{S}/summary").json()["paises"][0]["total"] == antes + 1
    assert a.post(f"{S}/orders/{o}/cancel", json={"motivo": "Ya no hace falta"}).status_code == 200
    assert a.get(f"{S}/summary").json()["paises"][0]["total"] == antes and a.get(f"{S}/orders/{o}").json()["estado"]["nombre"] == "Cancelada"


def test_permisos_y_aislamiento_de_tareas(z, ana):
    cuerpo = {"titulo": "No debe existir", "flujo": "Corrección", "motivo": "Intento", "atributos": {"area": "Calidad", "criterio": "x"}}
    o = z["a"].get(f"{S}/orders").json()["items"][0]["id"]
    editar = {"titulo": "Ajeno", "prioridad": "Alta", "atributos": {"area": "Calidad", "criterio": "x"}}
    assert ana.post(f"{S}/orders", json=cuerpo).status_code == ana.put(f"{S}/orders/{o}", json=editar).status_code == ana.get(f"{S}/order-form").status_code == 404
    with transaccion(z["org"]) as c:
        c.execute(t.project_members.insert().values(organization_id=z["org"], project_id=c.scalar(select(t.projects.c.id).where(t.projects.c.code == "SOFTWARE-DEMO")), user_id=z["ids"]["zl"]))
    assert z["l"].get(f"{S}/orders/{o}").status_code == 200
    assert z["l"].post(f"{S}/orders", json=cuerpo).status_code == z["l"].put(f"{S}/orders/{o}", json=editar).status_code == z["l"].get(f"{S}/order-form").status_code == 403


def test_con_activos_la_orden_sale_de_un_activo(z):
    a, o = z["a"], z["a"].get(f"{T}/assets/TPV-001").json()["orden"]
    assert a.post(f"{T}/orders", json={"titulo": "Suelta", "flujo": "Actualizar", "motivo": "Intento"}).status_code == 422
    assert a.post(f"{T}/orders", json={"activo": "TPV-004", "titulo": "Otro", "motivo": "Intento"}).status_code == 422
    assert a.put(f"{T}/orders/{o}", json={"titulo": "Otro", "prioridad": "Alta"}).status_code == a.get(f"{T}/order-form").status_code == 409


def test_la_plantilla_sin_activos_no_admite_reglas_de_activos(z):
    a, codigo = z["a"], z["a"].post(f"{V}/templates", json={"nombre": "Prueba de reglas"}).json()["codigo"]
    d = leer("software")["plantilla"]
    d["flujos"][0]["sustituye"] = True
    r = a.put(f"{V}/templates/{codigo}/draft", json=d)
    assert r.status_code == 422 and "módulo Activos" in r.json()["detalle"]
