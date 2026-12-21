"""Cuentas, códigos de acceso y actividad."""
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import func, insert, select, text, update

from app import tables as t
from app.cuentas import asegurar_organizacion, crear_usuario
from app.db import transaccion
from app.seguridad import huella
from conftest import CLAVE, entrar

A, S = "/api/v1/admin", "/api/v1/session"
NUEVA = "otra-clave-de-prueba-456"


@pytest.fixture(scope="module")
def y(orgs):
    with transaccion() as c:
        o = asegurar_organizacion(c, "Org Y")
        for n, rol in [("ya", "Administración"), ("yb", "Administración"), ("yc", "Coordinación"), ("yo", "Operación"), ("yl", "Consulta")]:
            crear_usuario(c, o, f"{n}@example.test", n, CLAVE, rol)
    with transaccion(o) as c:
        v = c.execute(insert(t.template_versions).values(organization_id=o, version=1, status="published", config={"sector": "Prueba", "unidad": "tareas", "tipo_activo": "Ninguno", "modulos": ["proyectos"], "estados": [{"nombre": "Por hacer", "tono": "pendiente"}, {"nombre": "Listo", "tono": "hecho", "terminado": True}], "estado_programado": "Planeada", "dias_por_vencer": 0, "existencia_minima": 0},
                      template_id=c.execute(insert(t.templates).values(organization_id=o, code="y", name="Y")).inserted_primary_key[0])).inserted_primary_key[0]
        for clave in ("Y-1", "Y-2"):
            c.execute(insert(t.projects).values(organization_id=o, code=clave, name=f"Proyecto {clave}", starts_on="2027-01-01", ends_on="2027-12-31", cutoff_on="2027-06-30", currency_label="MXN", template_version_id=v, modules=["proyectos"]))
    return {"a": entrar("ya@example.test"), "org": o}


def cuenta(y, correo):
    return next(x for x in y["a"].get(f"{A}/users").json()["items"] if x["correo"] == correo)


def fijar(cliente, codigo, clave=NUEVA):
    return cliente.post(f"{S}/password", json={"codigo": codigo, "clave": clave})


def iniciar(cliente, correo, clave):
    return cliente.post(S, json={"correo": correo, "clave": clave}).status_code


def test_alta_con_codigo_de_un_solo_uso(y, anonimo):
    r = y["a"].post(f"{A}/users", json={"correo": " Nueva@Example.test ", "nombre": "Nueva", "rol": "Consulta", "proyectos": ["Y-1"]})
    assert r.status_code == 201, r.text
    codigo = r.json()["codigo"]
    with transaccion() as c:
        assert c.scalars(select(t.access_codes.c.token_hash)).all() == [huella(codigo)]
    assert codigo not in y["a"].get(f"{A}/users").text and codigo not in y["a"].get(f"{A}/audit").text
    corta = fijar(anonimo, codigo, "corta")
    assert corta.status_code == 422 and "12 caracteres" in corta.json()["campos"]["clave"]
    with ThreadPoolExecutor(4) as hilos:
        assert sorted(x.status_code for x in hilos.map(lambda _: fijar(anonimo, codigo), range(4))) == [204, 410, 410, 410]
    assert iniciar(anonimo, "nueva@example.test", NUEVA) == 200
    assert [p["id"] for p in anonimo.get("/api/v1/projects").json()["items"]] == ["Y-1"]
    n = cuenta(y, "nueva@example.test")
    assert (n["rol"], n["activa"], n["proyectos"], n["codigoVence"]) == ("Consulta", True, ["Y-1"], None) and n["ultimoAcceso"]


@pytest.mark.parametrize("cambio,campo", [({"correo": "sin-arroba"}, "correo"), ({"correo": "a@example.test"}, "correo"), ({"nombre": " "}, "nombre"), ({"rol": "Jefe"}, "rol"), ({"proyectos": ["PRG-2027"]}, "proyectos"), ({"clave": "x"}, "clave")])
def test_alta_con_datos_invalidos(y, cambio, campo):
    r = y["a"].post(f"{A}/users", json={"correo": "mala@example.test", "nombre": "Mala", "rol": "Consulta", "proyectos": []} | cambio)
    assert r.status_code == 422 and campo in r.json()["campos"], r.text
    with transaccion() as c:
        assert not c.scalar(select(func.count()).select_from(t.users).where(t.users.c.email == "mala@example.test"))


def test_recuperar_el_acceso_cierra_las_sesiones_abiertas(y, anonimo):
    abierta, x = entrar("yo@example.test"), cuenta(y, "yo@example.test")
    viejo, nuevo = [y["a"].post(f"{A}/users/{x['id']}/code").json()["codigo"] for _ in range(2)]
    assert abierta.get(S).status_code == 200  # Pedir un código no cambia nada hasta que se usa.
    assert fijar(anonimo, viejo).status_code == 410 and fijar(anonimo, nuevo).status_code == 204
    assert abierta.get(S).status_code == 401
    assert (iniciar(anonimo, "yo@example.test", CLAVE), iniciar(anonimo, "yo@example.test", NUEVA)) == (401, 200)
    vencido = y["a"].post(f"{A}/users/{x['id']}/code").json()["codigo"]
    with transaccion() as c:
        c.execute(update(t.access_codes).values(expires_at=text("now() - interval '1 second'")))
    assert fijar(anonimo, vencido).status_code == 410


def test_desactivar_y_cambiar_de_rol(y, anonimo):
    sesion, x = entrar("yl@example.test"), cuenta(y, "yl@example.test")
    u = f"{A}/users/{x['id']}"
    assert sesion.get("/api/v1/projects").json()["items"] == []
    assert y["a"].put(u, json={"rol": "Consulta", "activa": True, "proyectos": ["Y-2"]}).status_code == 200
    assert [p["id"] for p in sesion.get("/api/v1/projects").json()["items"]] == ["Y-2"]
    codigo = y["a"].post(u + "/code").json()["codigo"]
    assert y["a"].put(u, json={"rol": "Consulta", "activa": False, "proyectos": ["Y-2"]}).status_code == 200
    assert sesion.get(S).status_code == 401 and iniciar(anonimo, "yl@example.test", CLAVE) == 401 and fijar(anonimo, codigo).status_code == 410
    assert y["a"].post(u + "/code").status_code == 409
    assert y["a"].put(u, json={"rol": "Coordinación", "activa": True}).status_code == 200
    assert iniciar(anonimo, "yl@example.test", CLAVE) == 200 and len(anonimo.get("/api/v1/projects").json()["items"]) == 2
    assert cuenta(y, "yl@example.test")["proyectos"] == ["Y-2"]  # Se conserva por si vuelve a Consulta.


def test_siempre_queda_quien_administre(y):
    yo, otra = cuenta(y, "ya@example.test"), cuenta(y, "yb@example.test")
    assert yo["propia"] and not otra["propia"]
    for datos in ({"rol": "Consulta", "activa": True}, {"rol": "Administración", "activa": False}):
        assert y["a"].put(f"{A}/users/{yo['id']}", json=datos).status_code == 409
    # Dos personas se quitan el rol a la vez: la segunda ya no puede.
    b = entrar("yb@example.test")
    with ThreadPoolExecutor(2) as hilos:
        r = list(hilos.map(lambda x: x[0].put(f"{A}/users/{x[1]['id']}", json={"rol": "Consulta", "activa": True}).status_code, [(y["a"], otra), (b, yo)]))
    assert sorted(r) == [200, 403]
    with transaccion() as c:
        rol = c.scalar(select(t.roles.c.id).where(t.roles.c.organization_id == y["org"], t.roles.c.name == "Administración"))
        assert c.scalar(select(func.count()).select_from(t.memberships).where(t.memberships.c.role_id == rol)) == 1
        c.execute(update(t.memberships).where(t.memberships.c.user_id.in_([uuid.UUID(yo["id"]), uuid.UUID(otra["id"])])).values(role_id=rol))


def test_solo_administracion_y_solo_su_organizacion(y, ana, anonimo):
    x = cuenta(y, "yc@example.test")
    rutas = [("GET", "/users", None), ("GET", "/audit", None), ("POST", "/users", {"correo": "q@example.test", "nombre": "Quique", "rol": "Consulta"}),
             ("PUT", f"/users/{x['id']}", {"rol": "Consulta", "activa": True}), ("POST", f"/users/{x['id']}/code", None)]
    c = entrar("yc@example.test")
    for metodo, ruta, cuerpo in rutas:
        assert anonimo.request(metodo, A + ruta, json=cuerpo).status_code == 401, ruta
        assert c.request(metodo, A + ruta, json=cuerpo).status_code == 403, ruta
    for metodo, ruta, cuerpo in rutas[3:]:
        assert ana.request(metodo, A + ruta, json=cuerpo).status_code == 404, ruta
    assert not {"yc@example.test", "b@example.test"} & {i["correo"] for i in ana.get(f"{A}/users").json()["items"]}
    assert "Y-1" not in {i["id"] for i in ana.get(f"{A}/users").json()["proyectos"]}
    assert all(i["persona"] != "ya" for i in ana.get(f"{A}/audit").json()["items"])
    assert ana.get(f"{A}/audit?persona={cuenta(y, 'ya@example.test')['id']}").json()["total"] == 0


def test_quien_esta_en_dos_organizaciones(y, orgs, ana, anonimo):
    """Una organización no puede cambiar la contraseña de otra ni cerrarle el acceso a la otra."""
    with transaccion() as c:
        x = crear_usuario(c, y["org"], "doble@example.test", "Doble", CLAVE, "Operación")
        rol = c.scalar(select(t.roles.c.id).where(t.roles.c.organization_id == orgs["a"], t.roles.c.name == "Consulta"))
        c.execute(insert(t.memberships).values(organization_id=orgs["a"], user_id=x, role_id=rol))
    assert ana.post(f"{A}/users/{x}/code").status_code == y["a"].post(f"{A}/users/{x}/code").status_code == 409
    assert ana.put(f"{A}/users/{x}", json={"rol": "Consulta", "activa": False}).status_code == 200
    r = anonimo.post(S, json={"correo": "doble@example.test", "clave": CLAVE})
    assert r.status_code == 200 and r.json()["organizacion"] == "Org Y"


def test_actividad_con_filtros(y):
    d = y["a"].get(f"{A}/audit").json()
    assert [i["fecha"] for i in d["items"]] == sorted((i["fecha"] for i in d["items"]), reverse=True)
    x = cuenta(y, "ya@example.test")["id"]
    f = y["a"].get(f"{A}/audit?accion=cuenta_creada&persona={x}").json()
    assert f["total"] == len(f["items"]) == 1 and f["items"][0]["accion"] == "Cuenta creada" and {"etiqueta": "Rol", "valor": "Consulta"} in f["items"][0]["detalle"]
    assert {"id": "contrasena_cambiada", "nombre": "Contraseña cambiada"} in d["acciones"]
    assert y["a"].get(f"{A}/audit?pagina=99").json()["pagina"] == d["paginas"]
