"""Asignar personal y reservar material. Usa una organización propia."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, insert, select, update
from sqlalchemy.exc import IntegrityError

from app import tables as t
from app.cuentas import asegurar_organizacion, crear_usuario
from app.db import transaccion
from conftest import CLAVE, entrar

V = "/api/v1"
P = f"{V}/projects/OBRA"
DIA = "2027-07-05"  # Lunes.


@pytest.fixture(scope="module")
def org(orgs):
    with transaccion() as c:
        o = asegurar_organizacion(c, "Org E")
        for n, rol in [("ea", "Administración"), ("ec", "Coordinación"), ("eo", "Operación"), ("el", "Consulta")]:
            crear_usuario(c, o, f"{n}@example.test", n, CLAVE, rol)
    return o


@pytest.fixture(scope="module")
def g(org):
    g = {n: entrar(f"{n}@example.test") for n in ("ea", "ec", "eo", "el")}
    r = g["ea"].post(f"{V}/projects", json={"nombre": "Obra", "clave": "OBRA", "inicio": "2027-01-01", "fin": "2027-12-31", "moneda": "MXN", "modulos": ["proyectos", "activos", "personal", "inventario"], "cero": {"sector": "Obra", "unidad": "equipos", "niveles": ["Ciudad", "Local"]}})
    assert r.status_code == 201, r.text
    with transaccion(org) as c:
        c.execute(update(t.projects).values(cutoff_on=datetime(2027, 6, 30).date()))
    return g


@pytest.fixture
def orden(g, org, request):
    k = iter(range(99))

    def _orden(ciudad="Puebla", zona="America/Mexico_City"):
        a = g["ea"].post(f"{P}/assets", json={"serie": f"{request.node.name[:50]}-{next(k)}", "fabricante": "Acme", "modelo": "M1", "ubicacion": [ciudad, "Centro"], "flujo": "General"}).json()["id"]
        with transaccion(org) as c:
            c.execute(update(t.locations).where(t.locations.c.name == ciudad).values(timezone=zona))
        return g["eo"].post(f"{P}/orders", json={"activo": a, "motivo": "Empieza"}).json()["id"]
    return _orden


@pytest.fixture
def persona(g):
    return lambda horas=8, base=None: g["ea"].post(f"{P}/people", json={"nombre": "Persona", "nivel": "Especialista", "horas": horas, "base": base}).json()["id"]


@pytest.fixture
def material(g, org, orden):
    """Existencia nueva en Puebla. Devuelve su id y una función que lee físico, apartado y disponible."""
    orden()  # Asegura que el lugar exista.
    nombre = f"Pieza {datetime.now().timestamp()}"
    lugar = next(x["id"] for x in g["ea"].get(f"{P}/stock").json()["lugares"] if x["nombre"] == "Puebla")
    r = g["ea"].post(f"{P}/stock-entries", json={"nuevo": {"nombre": nombre, "categoria": "Pieza", "costo": "10.50", "moneda": "mxn"}, "lugar": lugar, "cantidad": 5, "motivo": "Compra inicial"})
    assert r.status_code == 201, r.text
    ver = lambda: next(x for x in g["ea"].get(f"{P}/stock").json()["items"] if x["articulo"] == nombre)
    return ver()["id"], lambda: tuple(ver()[k] for k in ("fisico", "apartado", "disponible"))


def asignar(q, o, per, ini="09:00", fin="12:00", dia=DIA, **x):
    return q.post(f"{P}/orders/{o}/assignments", json={"persona": per, "dia": dia, "inicio": ini, "fin": fin, **x})


def reservar(q, o, m, n=1, **x):
    return q.post(f"{P}/orders/{o}/reservations", json={"material": m, "cantidad": n, **x})


def recursos(g, o):
    return g["ea"].get(f"{P}/orders/{o}/resources").json()


# B-12
def test_dos_solicitudes_simultaneas_para_el_mismo_horario(g, orden, persona):
    per, o1, o2 = persona(), orden(), orden()
    with ThreadPoolExecutor(2) as x:
        rs = list(x.map(lambda a: asignar(a[0], a[1], per), [(g["ea"], o1), (g["ec"], o2)]))
    assert sorted(r.status_code for r in rs) == [201, 409]
    assert next(r for r in rs if r.status_code == 409).json()["detalle"] == "Esa persona ya tiene otra visita en ese horario."
    assert sorted(len(recursos(g, o)["visitas"]) for o in (o1, o2)) == [0, 1]


def test_el_choque_se_mide_en_tiempo_real_y_no_en_hora_local(g, orden, persona):
    per = persona()
    mx, br = orden(), orden("Salvador", "America/Sao_Paulo")  # Tres horas de diferencia.
    assert asignar(g["ec"], mx, per, "09:00", "11:00").status_code == 201
    assert asignar(g["ec"], br, per, "13:00", "14:00").status_code == 409  # 13:00 allá son 10:00 aquí.
    assert asignar(g["ec"], br, per, "09:00", "11:00").status_code == 201  # Misma hora local, sin choque.
    assert asignar(g["ec"], mx, per, "11:00", "12:00").status_code == 201  # Seguidas sí se puede.


def test_horas_maximas_del_dia_aun_con_dos_a_la_vez(g, orden, persona):
    per, o1, o2 = persona(4), orden(), orden()
    with ThreadPoolExecutor(2) as x:
        rs = list(x.map(lambda a: asignar(g["ec"], a[0], per, a[1], a[2]).status_code, [(o1, "08:00", "11:00"), (o2, "12:00", "15:00")]))
    assert sorted(rs) == [201, 409]
    assert asignar(g["ec"], o1, per, "08:00", "12:00", dia="2027-07-06").status_code == 201


def test_datos_de_la_visita(g, orden, persona):
    o, per = orden(), persona()
    for x, campo in [({"dia": "2027-06-01"}, "dia"), ({"ini": "12:00", "fin": "09:00"}, "fin")]:
        r = asignar(g["ec"], o, per, **x)
        assert r.status_code == 422 and campo in r.json()["campos"]
    assert asignar(g["ec"], o, "NADIE").json()["campos"] == {"persona": "Elige una persona activa."}
    assert asignar(g["ec"], o, per, ini="9:00").status_code == 422
    sin_zona = orden("Sin zona", None)
    assert "zona" in asignar(g["ec"], sin_zona, per).json()["campos"]
    assert asignar(g["ec"], sin_zona, per, zona="America/Lima").status_code == 201


def test_disponibilidad_y_avisos(g, org, orden, persona):
    o, o2, libre, ocupada = orden(), orden(), persona(), persona()
    asignar(g["ec"], o2, ocupada)
    with transaccion(org) as c:
        i = c.scalar(select(t.people.c.id).where(t.people.c.code == libre))
        c.execute(insert(t.person_skills).values(organization_id=org, person_id=i, skill="Altura", valid_until=datetime(2027, 7, 1).date()))
    ver = lambda dia: {x["id"]: x for x in g["ec"].get(f"{P}/orders/{o}/people?dia={dia}&inicio=10:00&fin=11:00").json()["items"]}
    v = ver(DIA)
    assert v[libre]["impide"] is None and v[ocupada]["impide"] == "Ocupada en ese horario"
    assert v[libre]["avisos"] == ["Altura: venció el 1 jul 2027."]
    sabado = ver("2027-07-10")
    assert "Es fin de semana." in sabado[libre]["avisos"] and sabado[ocupada]["impide"] is None
    assert asignar(g["ec"], o, libre, dia="2027-07-10").status_code == 201  # Avisa, no bloquea.


def test_cancelar_visita_libera_el_horario(g, orden, persona):
    per, o, o2 = persona(), orden(), orden()
    a = asignar(g["ec"], o, per).json()["id"]
    assert g["ea"].get(f"{P}/summary").json()["visitas"]["dias"]
    ruta = f"{P}/orders/{o}/assignments/{a}/cancel"
    assert g["ec"].post(f"{P}/orders/{o2}/assignments/{a}/cancel", json={"motivo": "Otra orden"}).status_code == 409
    assert g["ec"].post(ruta, json={"motivo": "Cambio de fecha"}).status_code == 200
    assert g["ec"].post(ruta, json={"motivo": "Otra vez"}).status_code == 409
    assert asignar(g["ec"], o2, per).status_code == 201
    assert recursos(g, o)["visitas"][0]["estado"] == "Cancelada"


# B-13
def test_el_stock_nunca_queda_negativo(g, org, orden, material):
    m, ver = material
    os_ = [orden() for _ in range(8)]
    with ThreadPoolExecutor(8) as x:
        rs = list(x.map(lambda o: reservar(g["eo"], o, m).status_code, os_))
    assert sorted(rs) == [201] * 5 + [409] * 3 and ver() == (5, 5, 0)
    with pytest.raises(IntegrityError, match="existencias"), transaccion(org) as c:
        c.execute(update(t.stock_levels).where(t.stock_levels.c.id == m).values(reserved=6))


def test_reservar_liberar_y_repetir(g, orden, material):
    m, ver = material
    o = orden()
    r = reservar(g["eo"], o, m, 6)
    assert r.status_code == 409 and r.json()["detalle"] == "No alcanza: quedan 5 disponibles."
    assert recursos(g, o)["reservas"] == [] and ver() == (5, 0, 5)  # El rechazo no deja rastro.
    rs = reservar(g["eo"], o, m, 3).json()["id"]
    assert ver() == (5, 3, 2) and reservar(g["eo"], o, m).status_code == 409
    with ThreadPoolExecutor(2) as x:  # Liberar dos veces a la vez no devuelve el doble.
        c = list(x.map(lambda q: q.post(f"{P}/orders/{o}/reservations/{rs}/release", json={"motivo": "No hizo falta"}).status_code, [g["ea"], g["eo"]]))
    assert sorted(c) == [200, 409] and ver() == (5, 0, 5)
    assert [x["tipo"] for x in g["ea"].get(f"{P}/stock").json()["movimientos"][:3]] == ["Liberación", "Reserva", "Entrada"]


def test_tomar_unidades_que_el_origen_ya_aparto(g, org, orden, material):
    m, ver = material
    with transaccion(org) as c:
        c.execute(update(t.stock_levels).where(t.stock_levels.c.id == m).values(reserved=2))
    o = orden()
    assert reservar(g["eo"], o, m, 3, ya_apartada=True).status_code == 409
    rs = reservar(g["eo"], o, m, 2, ya_apartada=True)
    assert rs.status_code == 201 and ver() == (5, 2, 3)  # No se cuenta dos veces.
    assert reservar(g["eo"], orden(), m, 1, ya_apartada=True).status_code == 409
    assert g["eo"].post(f"{P}/orders/{o}/reservations/{rs.json()['id']}/release", json={"motivo": "Cancelado"}).status_code == 200
    assert ver() == (5, 0, 5)


def test_material_de_otro_lugar_no_se_puede_reservar(g, orden, material):
    o = orden("Mérida")
    assert all(x["id"] != material[0] for x in recursos(g, o)["materiales"])
    assert reservar(g["eo"], o, material[0]).status_code == 422


def test_cancelar_la_orden_libera_todo(g, orden, persona, material):
    m, ver = material
    per, o, otra = persona(), orden(), orden()
    asignar(g["ec"], o, per), reservar(g["ec"], o, m, 4)
    activo = g["ea"].get(f"{P}/orders/{o}").json()["activo"]
    assert g["eo"].post(f"{P}/orders/{o}/cancel", json={"motivo": "El cliente desistió"}).status_code == 403
    r = g["ec"].post(f"{P}/orders/{o}/cancel", json={"motivo": "El cliente desistió"})
    assert r.json() == {"id": o, "visitas": 1, "reservas": 1} and ver() == (5, 0, 5)
    assert asignar(g["ec"], otra, per).status_code == 201
    for x in (asignar(g["ec"], o, per, "15:00", "16:00"), reservar(g["ec"], o, m), g["ec"].post(f"{P}/orders/{o}/cancel", json={"motivo": "De nuevo"}), g["eo"].post(f"{P}/orders/{o}/moves", json={"desde": "F1", "hasta": "F2", "motivo": "Seguir"})):
        assert x.status_code == 409, x.text
    v = g["ea"].get(f"{P}/orders/{o}").json()
    assert v["estado"]["nombre"] == "Cancelada" and all(f["estado"] != "hecho" for f in v["fases"]["pasos"]) and v["historial"][-1]["motivo"] == "El cliente desistió"
    assert g["ea"].get(f"{P}/assets/{activo}").json()["orden"] is None
    assert g["eo"].post(f"{P}/orders", json={"activo": activo, "motivo": "Se retoma"}).status_code == 201


def test_entradas_simultaneas_se_suman(g, material):
    _, ver = material
    d = g["ea"].get(f"{P}/stock").json()
    art, lugar = d["articulos"][0]["id"], next(x["id"] for x in d["lugares"] if x["nombre"] != "Puebla")  # Existencia nueva.
    with ThreadPoolExecutor(4) as x:
        rs = list(x.map(lambda _: g["ea"].post(f"{P}/stock-entries", json={"articulo": art, "lugar": lugar, "cantidad": 2, "motivo": "Compra"}).status_code, range(4)))
    assert rs == [201] * 4
    assert 8 in [x["fisico"] for x in g["ea"].get(f"{P}/stock").json()["items"]]


# Permisos, módulos y aislamiento
def test_permisos_modulos_y_aislamiento(g, org, ana, orden, persona, material):
    o, per, m = orden(), persona(), material[0]
    with transaccion(org) as c:
        c.execute(insert(t.project_members).values(organization_id=org, project_id=c.scalar(select(t.projects.c.id)), user_id=c.scalar(select(t.users.c.id).where(t.users.c.email == "el@example.test"))))
    entrada = {"articulo": "x", "lugar": "x", "cantidad": 1, "motivo": "Compra"}
    intentos = lambda q: [asignar(q, o, per), reservar(q, o, m), q.post(f"{P}/stock-entries", json=entrada), q.post(f"{P}/people", json={"nombre": "X", "nivel": "X", "horas": 8}), q.post(f"{P}/orders/{o}/cancel", json={"motivo": "Probar"})]
    assert {r.status_code for r in intentos(g["el"])} == {403}
    assert {r.status_code for r in intentos(ana)} == {404}
    assert [r.status_code for r in intentos(g["eo"])] == [403, 201, 403, 403, 403]
    for ruta in ("people", "stock", f"orders/{o}/resources"):
        assert g["el"].get(f"{P}/{ruta}").status_code == 200 and ana.get(f"{P}/{ruta}").status_code == 404
    # Persona y material de otra organización, aunque se conozca su clave.
    with transaccion(org) as c:
        c.execute(update(t.projects).values(modules=["proyectos", "activos"]))
    try:
        assert {g["ea"].get(f"{P}/{x}").status_code for x in ("people", "stock")} == {404}
        assert asignar(g["ea"], o, per).status_code == 404 and reservar(g["ea"], o, m).status_code == 404
        assert recursos(g, o)["usa"] == {"personal": False, "inventario": False}
    finally:
        with transaccion(org) as c:
            c.execute(update(t.projects).values(modules=["proyectos", "activos", "personal", "inventario"]))


def test_persona_y_material_de_otra_organizacion(g, orgs, orden):
    with transaccion(orgs["a"]) as c:
        per, m = c.scalar(select(t.people.c.code).limit(1)), str(c.scalar(select(t.stock_levels.c.id).limit(1)))
    o = orden()
    assert asignar(g["ea"], o, per).status_code == 422 and reservar(g["ea"], o, m).status_code == 422


def test_el_libro_de_movimientos_cuadra(org, g):
    """El último saldo de cada existencia es el que tiene la tabla, y todo quedó auditado."""
    mv, n = t.stock_movements.c, t.stock_levels.c
    with transaccion(org) as c:
        for x in c.execute(select(t.stock_levels)).all():
            entradas = c.scalar(select(func.sum(mv.quantity)).where(mv.stock_level_id == x.id, mv.kind == "Entrada"))
            assert entradas == x.on_hand
        acciones = set(c.scalars(select(t.audit_log.c.action)))
    assert {"persona_asignada", "asignacion_cancelada", "material_reservado", "reserva_liberada", "orden_cancelada", "existencia_agregada", "persona_registrada"} <= acciones
