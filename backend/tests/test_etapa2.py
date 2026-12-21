"""Crear proyectos, editar plantillas y registrar activos. Usa una organización propia para no alterar las demás pruebas."""
import copy
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import func, select

from app import tables as t
from app.cuentas import asegurar_organizacion, crear_usuario
from app.db import transaccion
from conftest import CLAVE, entrar

V = "/api/v1"
CERO = {"nombre": "Terminales", "clave": "pos-1", "inicio": "2027-01-01", "fin": "2027-12-31", "moneda": "MXN", "modulos": ["proyectos", "activos"],
        "cero": {"sector": "Comercio", "unidad": "terminales", "niveles": ["Ciudad", "Tienda"]}}
ACTIVO = {"serie": "S-1", "fabricante": "Acme", "modelo": "T100", "ubicacion": ["Puebla", "Centro"], "flujo": "General"}


@pytest.fixture(scope="module")
def org_c(orgs):
    with transaccion() as c:
        org = asegurar_organizacion(c, "Org C")
        for correo, rol in [("c@example.test", "Administración"), ("coord@example.test", "Coordinación"), ("lector@example.test", "Consulta")]:
            crear_usuario(c, org, correo, correo, CLAVE, rol)
    return org


@pytest.fixture(scope="module")
def eva(org_c):
    cliente = entrar("c@example.test")
    r = cliente.post(f"{V}/projects", json=CERO)
    assert r.status_code == 201 and r.json() == {"id": "POS-1"}, r.text
    return cliente


@pytest.fixture(scope="module")
def con_campos(eva):
    """Plantilla publicada con un campo obligatorio de cada tipo relevante, y un proyecto que la usa."""
    codigo = eva.post(f"{V}/templates", json={"nombre": "Equipos con campos"}).json()["codigo"]
    d = eva.get(f"{V}/templates/{codigo}/versions/1").json()["definicion"]
    propio = lambda e, k, n, tipo, **x: {"entidad": e, "clave": k, "etiqueta": n, "fuente": f"attributes.{k}", "tipo": tipo, **x}
    d["campos"] += [
        propio("asset", "sello", "Número de sello", "text", obligatorio=True), propio("asset", "puertos", "Puertos", "integer"), propio("asset", "revision", "Última revisión", "date"),
        propio("asset", "red", "Red", "choice", opciones=["Cable", "Wifi"]), propio("asset", "activo", "Encendido", "boolean"), propio("project", "contrato", "Contrato", "text", obligatorio=True)]
    assert eva.put(f"{V}/templates/{codigo}/draft", json=d).status_code == 200
    assert eva.post(f"{V}/templates/{codigo}/publish").status_code == 200
    base = {k: v for k, v in CERO.items() if k != "cero"} | {"plantilla": {"codigo": codigo, "version": 1}, "clave": "CAMPOS"}
    r = eva.post(f"{V}/projects", json=base)
    assert r.status_code == 422 and r.json()["campos"] == {"atributos.contrato": "Falta Contrato."}
    assert eva.post(f"{V}/projects", json=base | {"atributos": {"contrato": "C-1"}}).status_code == 201
    return codigo


# Proyectos
def test_proyecto_desde_cero(eva):
    p = next(x for x in eva.get(f"{V}/projects").json()["items"] if x["id"] == "POS-1")
    assert (p["unidad"], p["total"], p["avanceFisico"], p["modulos"]) == ("terminales", 0, None, ["proyectos", "activos"])
    assert [f["nombre"] for f in eva.get(f"{V}/projects/POS-1/phases").json()["items"]] == ["Por hacer", "En curso", "Terminado"]
    assert eva.get(f"{V}/projects/POS-1/summary").json()["estados"][0]["cantidad"] == 0
    assert eva.get(f"{V}/projects/POS-1/locations").json()["total"] == 0
    r = eva.post(f"{V}/projects", json=CERO)
    assert r.status_code == 409 and r.json()["campos"]


def test_un_modulo_inactivo_no_responde(eva):
    assert eva.post(f"{V}/projects", json=CERO | {"clave": "SOLO-TAREAS", "modulos": ["proyectos"]}).status_code == 201
    assert eva.get(f"{V}/projects/SOLO-TAREAS/phases").status_code == 200
    for r in ["locations", "assets", "asset-form", "places"]:
        assert eva.get(f"{V}/projects/SOLO-TAREAS/{r}").status_code == 404, r
    assert eva.post(f"{V}/projects/SOLO-TAREAS/assets", json=ACTIVO).status_code == 404


@pytest.mark.parametrize("cambio,mensaje", [
    ({"fin": "2026-01-01"}, "anterior a la de inicio"), ({"cero": None}, "Elige una plantilla"), ({"modulos": ["inventado"]}, "módulos"),
    ({"cero": {"sector": "x", "unidad": "x", "niveles": []}}, "al menos un nivel"), ({"clave": "con espacio"}, "clave"), ({"cero": None, "plantilla": {"codigo": "no-existe", "version": 1}}, "no está publicada"),
])
def test_datos_de_proyecto_invalidos(eva, cambio, mensaje):
    r = eva.post(f"{V}/projects", json=CERO | {"clave": "MALO"} | cambio)
    assert r.status_code == 422 and mensaje in r.json()["detalle"], r.text
    assert eva.get(f"{V}/projects/MALO/summary").status_code == 404  # Un intento fallido no deja nada a medias.


# Plantillas
def test_publicar_crea_version_y_no_cambia_la_anterior(eva, con_campos):
    u = f"{V}/templates/{con_campos}"
    v1 = eva.get(f"{u}/versions/1").json()
    assert v1["publicada"] and eva.put(f"{u}/draft", json=v1["definicion"]).status_code == 409 and eva.post(f"{u}/publish").status_code == 409
    assert eva.post(f"{u}/draft").json()["version"] == 2
    assert eva.post(f"{u}/draft").status_code == 409
    d = copy.deepcopy(v1["definicion"])
    d["flujos"][0]["fases"][1]["nombre"] = "Instalando"
    d["flujos"][0]["fases"][1]["siguientes"].append("F1")
    assert eva.put(f"{u}/draft", json=d).status_code == 200
    nuevo = {k: v for k, v in CERO.items() if k != "cero"} | {"clave": "CON-V2", "plantilla": {"codigo": con_campos, "version": 2}, "atributos": {"contrato": "x"}}
    assert eva.post(f"{V}/projects", json=nuevo).status_code == 422  # Un borrador no se puede usar.
    assert eva.post(f"{u}/publish").json()["version"] == 2
    assert eva.post(f"{V}/projects", json=nuevo).status_code == 201
    assert eva.get(f"{u}/versions/1").json() == v1
    fases = lambda p: [f["nombre"] for f in eva.get(f"{V}/projects/{p}/phases").json()["items"]]
    assert fases("CAMPOS")[1] == "En curso" and fases("CON-V2")[1] == "Instalando"
    assert eva.get(f"{u}/versions/2").json()["definicion"]["flujos"][0]["fases"][1]["siguientes"] == ["F1", "F3"]


def test_definiciones_invalidas(eva):
    codigo = eva.post(f"{V}/templates", json={"nombre": "Para romper"}).json()["codigo"]
    buena = eva.get(f"{V}/templates/{codigo}/versions/1").json()["definicion"]

    def probar(cambio, mensaje):
        d = copy.deepcopy(buena)
        cambio(d)
        r = eva.put(f"{V}/templates/{codigo}/draft", json=d)
        assert r.status_code == 422 and mensaje in r.json()["detalle"], r.text

    probar(lambda d: d["config"]["estados"].pop(), "uno sin terminar")
    probar(lambda d: d["config"].update(niveles=[], nivel_sitio=None), "al menos un nivel")
    probar(lambda d: d["flujos"][0]["fases"][0].update(siguientes=["F9"]), "no está en su flujo")
    probar(lambda d: d["flujos"][0]["fases"][0].update(codigo="F2", siguientes=[]), "mismo código")
    probar(lambda d: d["campos"].append({"entidad": "asset", "clave": "x", "etiqueta": "X", "fuente": "users.password_hash", "tipo": "text"}), "no existe")
    probar(lambda d: d["campos"].append({"entidad": "asset", "clave": "x", "etiqueta": "X", "fuente": "attributes.x", "tipo": "choice"}), "opciones")
    assert eva.get(f"{V}/templates/{codigo}/versions/1").json()["definicion"] == buena


def test_la_plantilla_importada_se_puede_copiar(ana):
    codigo = next(x["codigo"] for x in ana.get(f"{V}/templates").json()["items"])
    original = ana.get(f"{V}/templates/{codigo}/versions/1").json()["definicion"]
    assert ana.post(f"{V}/templates/{codigo}/draft").status_code == 201
    assert ana.get(f"{V}/templates/{codigo}/versions/2").json()["definicion"] == original
    assert ana.put(f"{V}/templates/{codigo}/draft", json=original).status_code == 200


# Activos
def test_registrar_y_editar_un_activo(eva):
    u = f"{V}/projects/POS-1"
    r = eva.post(f"{u}/assets", json=ACTIVO | {"clave": "pos-001"})
    assert r.status_code == 201 and r.json() == {"id": "POS-001"}, r.text
    a = eva.get(f"{u}/assets/POS-001").json()
    assert (a["estado"]["nombre"], a["fases"]["actual"], a["orden"]) == ("Pendiente", "Por hacer", None)
    r = eva.post(f"{u}/assets", json=ACTIVO)
    assert r.status_code == 409 and r.json()["campos"] == {"serie": "Ya existe un activo con esa serie."}
    # Mismo lugar y modelo con otras mayúsculas: se reutilizan.
    assert eva.post(f"{u}/assets", json=ACTIVO | {"serie": "S-2", "modelo": "t100", "ubicacion": ["PUEBLA", "centro"]}).status_code == 201
    assert eva.get(f"{u}/places").json()["items"] == ["Puebla"] and eva.get(f"{u}/places", params={"ruta": "puebla"}).json()["items"] == ["Centro"]
    f = eva.get(f"{u}/asset-form", params={"activo": "POS-001"}).json()
    assert len(f["modelos"]) == 1 and f["valores"]["ubicacion"] == ["Puebla", "Centro"]
    assert eva.put(f"{u}/assets/POS-001", json=f["valores"] | {"ubicacion": ["Puebla", "Sur"], "objetivo": "2027-05-01"}).status_code == 200
    a = eva.get(f"{u}/assets/POS-001").json()
    assert a["objetivo"] == "1 may 2027" and {"etiqueta": "Ubicación", "valor": "Sur"} in a["campos"]
    assert eva.put(f"{u}/assets/POS-001", json=f["valores"] | {"serie": "S-2"}).status_code == 409
    assert eva.put(f"{u}/assets/NO-ES", json=f["valores"]).status_code == 404


def test_campos_propios_se_validan_y_se_muestran(eva, con_campos):
    u, activo = f"{V}/projects/CAMPOS", ACTIVO | {"serie": "C-1", "ubicacion": ["Bodega"], "clave": "C1"}
    r = eva.post(f"{u}/assets", json=activo)
    assert r.status_code == 422 and r.json() == {"detalle": "Falta Número de sello.", "campos": {"atributos.sello": "Falta Número de sello."}}
    malos = {"sello": "  ", "puertos": 1.5, "revision": "2027-02-30", "red": "Fibra", "activo": "sí", "otro": 1}
    r = eva.post(f"{u}/assets", json=activo | {"atributos": malos})
    assert r.status_code == 422 and set(r.json()["campos"]) == {f"atributos.{k}" for k in malos}
    r = eva.post(f"{u}/assets", json=activo | {"atributos": {"sello": " A9 ", "puertos": 4, "revision": "2027-02-28", "red": "Wifi", "activo": False}})
    assert r.status_code == 201, r.text
    vistos = {c["etiqueta"]: c["valor"] for c in eva.get(f"{u}/assets/C1").json()["campos"]}
    assert (vistos["Número de sello"], vistos["Puertos"], vistos["Última revisión"], vistos["Red"], vistos["Encendido"]) == ("A9", 4, "28 feb 2027", "Wifi", "No")


def test_lista_con_filtros_orden_y_paginacion(ana, libro):
    u = f"{V}/projects/PRG-2027/assets"
    ver = lambda **q: ana.get(u, params=q).json()
    vistos, n = [], ver()["paginas"]
    for i in range(1, n + 1):
        vistos += [x["id"] for x in ver(orden="modelo", pagina=i)["items"]]
    assert len(vistos) == len(set(vistos)) == len(libro["Proyectores"])
    series = sorted(r["serie_demo"] for r in libro["Proyectores"])
    assert ver(orden="serie", desc=True)["items"][0]["serie"] == series[-1]
    assert ver(estado="Por sustituir")["total"] == sum(r["estado"] == "Por sustituir" for r in libro["Proyecto_activos"])
    assert ver(q=series[0])["total"] == 1 and ana.get(u, params={"orden": "password"}).status_code == 422


def test_peticiones_simultaneas(eva, org_c):
    u = f"{V}/projects/POS-1/assets"
    with ThreadPoolExecutor(8) as hilos:
        misma = list(hilos.map(lambda _: eva.post(u, json=ACTIVO | {"serie": "IGUAL"}).status_code, range(6)))
        nuevas = list(hilos.map(lambda i: eva.post(u, json=ACTIVO | {"serie": f"N-{i}", "ubicacion": ["Lugar nuevo", "Tienda nueva"]}).status_code, range(6)))
    assert sorted(misma) == [201] + [409] * 5 and nuevas == [201] * 6
    with transaccion(org_c) as c:
        assert c.scalar(select(func.count()).where(t.locations.c.label == "Lugar nuevo")) == 1


# Permisos, aislamiento y auditoría
def test_permisos_de_escritura(eva):
    coord, lector = entrar("coord@example.test"), entrar("lector@example.test")
    assert coord.post(f"{V}/projects", json=CERO | {"clave": "DE-COORD"}).status_code == 201
    assert coord.post(f"{V}/templates", json={"nombre": "No"}).status_code == 403
    assert lector.post(f"{V}/projects", json=CERO | {"clave": "DE-LECTOR"}).status_code == 403
    assert lector.get(f"{V}/templates").status_code == 403
    assert lector.post(f"{V}/projects/POS-1/assets", json=ACTIVO).status_code == 404  # No es miembro: para esa persona no existe.


def test_no_se_escribe_en_otra_organizacion(eva, beto, con_campos, anonimo):
    valores = eva.get(f"{V}/projects/CAMPOS/asset-form").json()
    assert valores["valores"] is None
    cuerpo = {k: v for k, v in ACTIVO.items() if k != "flujo"}
    intentos = [("post", "/projects/POS-1/assets", ACTIVO), ("put", "/projects/POS-1/assets/POS-001", cuerpo), ("get", "/projects/POS-1/asset-form", None), ("get", "/projects/POS-1/places", None),
                ("get", "/projects/POS-1/assets", None), ("get", f"/templates/{con_campos}/versions/1", None), ("post", f"/templates/{con_campos}/draft", None), ("post", f"/templates/{con_campos}/publish", None)]
    for metodo, ruta, json in intentos:
        assert beto.request(metodo, V + ruta, json=json).status_code == 404, ruta
        assert anonimo.request(metodo, V + ruta, json=json).status_code == 401, ruta
    ajena = {k: v for k, v in CERO.items() if k != "cero"} | {"clave": "ROBO", "plantilla": {"codigo": con_campos, "version": 1}}
    assert beto.post(f"{V}/projects", json=ajena).status_code == 422
    # La misma clave y la misma serie son válidas en otra organización.
    assert beto.post(f"{V}/projects", json=CERO).status_code == 201
    assert beto.post(f"{V}/projects/POS-1/assets", json=ACTIVO).status_code == 201
    assert beto.get(f"{V}/projects/POS-1/places").json()["items"] == ["Puebla"]


def test_cada_cambio_queda_registrado(eva, org_c):
    with transaccion(org_c) as c:
        acciones = set(c.scalars(select(t.audit_log.c.action)))
        edicion = c.scalars(select(t.audit_log.c.detail).where(t.audit_log.c.action == "activo_editado")).first()
    assert {"proyecto_creado", "plantilla_creada", "plantilla_publicada", "activo_registrado", "activo_editado"} <= acciones
    assert edicion["antes"]["ubicacion"] == ["Puebla", "Centro"] and edicion["despues"]["ubicacion"] == ["Puebla", "Sur"]
