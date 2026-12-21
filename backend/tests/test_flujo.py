"""Evaluar, aprobar, autorizar y mover órdenes. Usa una organización propia."""
import copy
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app import tables as t
from app.cuentas import asegurar_organizacion, crear_usuario
from app.db import transaccion
from conftest import CLAVE, entrar

V = "/api/v1"
P = f"{V}/projects/TALLER"
GENTE = {"jefa": "Administración", "jefe": "Coordinación", "oper": "Operación", "mira": "Consulta"}


@pytest.fixture(scope="module")
def org(orgs):
    with transaccion() as c:
        o = asegurar_organizacion(c, "Org D")
        ids = {n: crear_usuario(c, o, f"{n}@example.test", n.title(), CLAVE, rol) for n, rol in GENTE.items()}
    return {"id": o, **ids}


@pytest.fixture(scope="module")
def g(org):
    """Una sesión por persona y un proyecto cuya plantilla define aprobación, autorización y estado por flujo."""
    g = {n: entrar(f"{n}@example.test") for n in GENTE}
    codigo = g["jefa"].post(f"{V}/templates", json={"nombre": "Taller"}).json()["codigo"]
    d = g["jefa"].get(f"{V}/templates/{codigo}/versions/1").json()["definicion"]
    fase = lambda c, *s, **x: {"codigo": c, "nombre": f"Fase {c}", "siguientes": list(s), **x}
    d["campos"].append({"entidad": "asset", "clave": "firmware", "etiqueta": "Firmware", "fuente": "attributes.firmware", "tipo": "text"})
    d["flujos"] = [
        {"nombre": "Revisar", "fases": [fase("D1")]},
        {"nombre": "Reparar", "estado": "En curso", "fases": [fase("R1", "R2"), fase("R2", "R3", "R1"), fase("R3", "R4", requiere_autorizacion=True), fase("R4")]},
        {"nombre": "Cambiar", "fases": [fase("C1", "C2"), fase("C2", "C3"), fase("C3")]}]
    d["config"]["aprobacion"] = {"fase": "R1", "titulo": "Por aprobar", "detalle": "Esperan."}
    assert g["jefa"].put(f"{V}/templates/{codigo}/draft", json=d).status_code == 200
    malo = copy.deepcopy(d)
    malo["flujos"][1]["estado"] = "Terminado"
    assert g["jefa"].put(f"{V}/templates/{codigo}/draft", json=malo).status_code == 422
    assert g["jefa"].post(f"{V}/templates/{codigo}/publish").status_code == 200
    leida = g["jefa"].get(f"{V}/templates/{codigo}/versions/1").json()["definicion"]["flujos"]
    assert leida[1]["estado"] == "En curso" and leida[1]["fases"][2]["requiere_autorizacion"] is True
    r = g["jefa"].post(f"{V}/projects", json={"nombre": "Taller", "clave": "TALLER", "inicio": "2027-01-01", "fin": "2027-12-31", "moneda": "MXN", "modulos": ["proyectos", "activos"], "plantilla": {"codigo": codigo, "version": 1}})
    assert r.status_code == 201, r.text
    return g


@pytest.fixture
def crear(g, request):
    n = iter(range(99))

    def _crear(modelo="Con regla", flujo="Revisar", firmware="2.10"):
        serie = f"{request.node.name[:40]}-{next(n)}"
        r = g["jefa"].post(f"{P}/assets", json={"serie": serie, "fabricante": "Acme", "modelo": modelo, "ubicacion": ["Centro"], "flujo": flujo, "atributos": {"firmware": firmware} if firmware else {}})
        assert r.status_code == 201, r.text
        return r.json()["id"]
    return _crear


@pytest.fixture
def con_regla(g, org, crear):
    """Un activo cuyo modelo tiene regla: recomienda Reparar desde la versión 2.9 y pide inspección."""
    a = crear()
    g["jefa"].post(f"{P}/assets/{a}/rule", json={"decision": "Reparar", "fuente": "Manual interno"})  # 409 si ya existe.
    with transaccion(org["id"]) as c:
        c.execute(update(t.assessment_rules).values(conditions=[{"campo": "firmware", "minimo": "2.9"}]).where(t.assessment_rules.c.decision == "Reparar"))
    return a


def evaluar(quien, a, **x):
    return quien.post(f"{P}/assets/{a}/assessments", json={"inspeccion": True, "motivo": "Revisado en sitio", **x})


def aprobar(quien, a, ev, si=True):
    return quien.post(f"{P}/assets/{a}/assessments/{ev}/approval", json={"aprobar": si, "motivo": "Conforme"})


def abrir(quien, a):
    r = quien.post(f"{P}/orders", json={"activo": a, "motivo": "Empieza el trabajo"})
    return r.json()["id"] if r.status_code == 201 else r


def mover(quien, o, desde, hasta, motivo="Trabajo terminado"):
    return quien.post(f"{P}/orders/{o}/moves", json={"desde": desde, "hasta": hasta, "motivo": motivo})


def autorizar(quien, o, conceder=True):
    return quien.post(f"{P}/orders/{o}/authorizations", json={"conceder": conceder, "referencia": "Oficio 15", "motivo": "Revisado con el cliente"})


# B-09 Evaluación
def test_sin_regla_queda_pendiente(g, crear):
    a = crear("Sin regla")
    v = g["oper"].get(f"{P}/assets/{a}/assessment").json()
    assert v["regla"] is None and v["recomendacion"] is None and v["faltan"] == ["No hay una regla para este modelo."]
    r = evaluar(g["oper"], a, decision="Reparar")  # Proponer una decisión no suple a la regla.
    assert r.status_code == 201 and r.json()["decision"] == "Pendiente" and r.json()["faltan"]
    assert aprobar(g["jefe"], a, r.json()["id"]).status_code == 409


@pytest.mark.parametrize("firmware,falta", [(None, "Falta el dato Firmware."), ("2.3", "menor que el mínimo"), ("beta", "no se puede comparar"), ("2.10", None), ("2.9", None)])
def test_cada_dato_se_comprueba(g, con_regla, crear, firmware, falta):
    r = evaluar(g["oper"], crear(firmware=firmware)).json()
    assert (r["decision"], len(r["faltan"])) == (("Pendiente", 1) if falta else ("Reparar", 0))
    assert falta is None or falta in r["faltan"][0]


def test_sin_inspeccion_queda_pendiente(g, con_regla):
    r = evaluar(g["oper"], con_regla, inspeccion=False).json()
    assert r["decision"] == "Pendiente" and r["faltan"] == ["Falta confirmar la inspección."]
    assert evaluar(g["oper"], con_regla).json()["decision"] == "Reparar"  # Pendiente no impide volver a evaluar.


def test_nadie_aprueba_su_propia_evaluacion(g, org, con_regla):
    ev = evaluar(g["jefe"], con_regla).json()["id"]
    assert evaluar(g["oper"], con_regla).status_code == 409  # Ya hay una en espera.
    assert aprobar(g["jefe"], con_regla, ev).status_code == 403
    assert aprobar(g["oper"], con_regla, ev).status_code == 403
    assert g["jefe"].get(f"{P}/assets/{con_regla}/assessment").json()["propia"] is True
    # Aunque fallara el código, la base tampoco lo admite.
    with pytest.raises(IntegrityError, match="otra_persona"), transaccion(org["id"]) as c:
        c.execute(update(t.approvals).where(t.approvals.c.requested_by == org["jefe"]).values(approved=True, approved_by=org["jefe"]))
    assert aprobar(g["jefa"], con_regla, ev).status_code == 200
    assert aprobar(g["jefa"], con_regla, ev).status_code == 409
    v = g["mira"].get(f"{P}/assets/{con_regla}/assessment")
    assert v.status_code == 404  # Consulta solo ve proyectos donde es miembro.
    e = g["jefa"].get(f"{P}/assets/{con_regla}/assessment").json()["evaluaciones"][0]
    assert (e["por"], e["decidio"], e["aprobacion"]) == ("Jefe", "Jefa", "Aprobada")


def test_aprobar_cambia_de_flujo_y_rechazar_no(g, con_regla):
    ver = lambda: g["jefa"].get(f"{P}/assets/{con_regla}").json()
    o, antes = abrir(g["oper"], con_regla), ver()
    assert aprobar(g["jefa"], con_regla, evaluar(g["oper"], con_regla).json()["id"], si=False).status_code == 200
    assert ver()["fases"] == antes["fases"]
    assert aprobar(g["jefa"], con_regla, evaluar(g["oper"], con_regla).json()["id"]).status_code == 200
    d = ver()
    assert (d["fases"]["actual"], d["estado"]["nombre"]) == ("Fase R1", "En curso")
    h = g["jefa"].get(f"{P}/orders/{o}").json()
    assert h["fases"]["actual"] == "Fase R1" and [x["fase"] for x in h["historial"]] == ["Fase D1", "Fase R1"] and h["historial"][1]["por"] == "Jefa"


# B-11 Movimiento
def test_mover_solo_por_el_flujo_y_con_historial(g, con_regla, crear):
    o = abrir(g["oper"], a := crear(flujo="Cambiar"))
    assert mover(g["oper"], o, "C1", "C3").status_code == 409
    assert mover(g["oper"], o, "C1", "R1").status_code == 409
    assert mover(g["oper"], o, "C1", "C2", motivo=" ").status_code == 422
    assert mover(g["oper"], o, "C1", "C2", motivo="Piezas revisadas").status_code == 201
    r = mover(g["oper"], o, "C1", "C2")
    assert r.status_code == 409 and "ya movió" in r.json()["detalle"]
    assert "cerrar" in mover(g["oper"], o, "C2", "C3").json()["detalle"]  # La fase final solo se alcanza al cerrar.
    h = g["oper"].get(f"{P}/orders/{o}").json()["historial"]
    assert len(h) == 2 and (h[1]["fase"], h[1]["por"], h[1]["motivo"]) == ("Fase C2", "Oper", "Piezas revisadas") and h[1]["fecha"]
    activo = g["jefa"].get(f"{P}/assets/{a}").json()
    assert (activo["fases"]["actual"], activo["estado"]["nombre"]) == ("Fase C2", "En curso")


def test_una_sola_orden_abierta_aunque_lleguen_dos(g, crear):
    a = crear()
    with ThreadPoolExecutor(2) as x:
        rs = list(x.map(lambda q: q.post(f"{P}/orders", json={"activo": a, "motivo": "A la vez"}).status_code, [g["jefa"], g["oper"]]))
    assert sorted(rs) == [201, 409]


def test_dos_movimientos_a_la_vez(g, crear):
    o = abrir(g["oper"], crear(flujo="Cambiar"))
    with ThreadPoolExecutor(2) as x:
        rs = list(x.map(lambda q: mover(q, o, "C1", "C2").status_code, [g["jefa"], g["oper"]]))
    assert sorted(rs) == [201, 409]
    assert len(g["jefa"].get(f"{P}/orders/{o}").json()["historial"]) == 2


# B-10 Autorización
def test_garantia_vigente_no_autoriza(g, org, con_regla):
    with transaccion(org["id"]) as c:
        activo = c.scalar(select(t.assets.c.id).where(t.assets.c.code == con_regla))
        dia = __import__("datetime").date
        c.execute(t.warranties.insert().values(organization_id=org["id"], asset_id=activo, starts_on=dia(2026, 1, 1), ends_on=dia(2030, 1, 1), coverage="Total", authorization="Sí", reference="G-1"))
    assert g["jefa"].get(f"{P}/assets/{con_regla}").json()["garantia"]["vigencia"] == "Vigente"
    o = abrir(g["oper"], con_regla)
    assert aprobar(g["jefa"], con_regla, evaluar(g["oper"], con_regla).json()["id"]).status_code == 200
    assert mover(g["oper"], o, "R1", "R2").status_code == 201
    r = mover(g["oper"], o, "R2", "R3")
    assert r.status_code == 409 and r.json()["detalle"] == "Falta la autorización para intervenir."
    assert [s["bloqueo"] for s in g["oper"].get(f"{P}/orders/{o}/flow").json()["salidas"]] == ["Falta la autorización para intervenir.", None]
    assert autorizar(g["oper"], o).status_code == 403
    assert autorizar(g["jefa"], o).status_code == 201 and autorizar(g["jefa"], o).status_code == 409
    assert autorizar(g["jefa"], o, False).status_code == 201  # Se puede retirar, y vuelve a bloquear.
    assert mover(g["oper"], o, "R2", "R3").status_code == 409
    assert autorizar(g["jefa"], o).status_code == 201
    assert mover(g["oper"], o, "R2", "R3").status_code == 201
    assert g["jefa"].get(f"{P}/assets/{con_regla}").json()["garantia"]["autorizacion"] == "Sí"  # El dato original no cambia.


def test_la_fase_de_aprobacion_exige_una_evaluacion_aprobada(g, crear):
    o = abrir(g["oper"], crear("Otro modelo", flujo="Reparar"))
    r = mover(g["oper"], o, "R1", "R2")
    assert r.status_code == 409 and r.json()["detalle"] == "Falta una evaluación aprobada."


# Permisos y aislamiento
def test_permisos_y_aislamiento(g, ana, org, crear):
    a = crear(flujo="Cambiar")
    o = abrir(g["oper"], a)
    assert g["oper"].post(f"{P}/assets/{a}/rule", json={"decision": "Reparar", "fuente": "Manual"}).status_code == 403
    with transaccion(org["id"]) as c:  # La hace miembro: puede ver, pero no escribir.
        c.execute(t.project_members.insert().values(organization_id=org["id"], project_id=c.scalar(select(t.projects.c.id)), user_id=org["mira"]))
    mira = g["mira"]
    assert mira.get(f"{P}/orders/{o}/flow").status_code == 200
    intentos = lambda q: [mover(q, o, "C1", "C2"), q.post(f"{P}/orders", json={"activo": a, "motivo": "Probar"}), evaluar(q, a), aprobar(q, a, "EV-1"), autorizar(q, o)]
    assert {r.status_code for r in intentos(mira)} == {403}
    assert {r.status_code for r in intentos(ana)} == {404}
    assert ana.get(f"{P}/orders/{o}/flow").status_code == ana.get(f"{P}/assets/{a}/assessment").status_code == 404
    assert g["jefa"].get(f"{P}/orders/{o}").json()["fases"]["actual"] == "Fase C1"


def test_todo_queda_auditado(org, g):
    with transaccion(org["id"]) as c:
        n = dict(c.execute(select(t.audit_log.c.action, func.count()).group_by(t.audit_log.c.action)).all())
    assert {"activo_evaluado", "evaluacion_aprobada", "evaluacion_rechazada", "orden_abierta", "orden_movida", "intervencion_autorizada", "autorizacion_retirada", "regla_creada"} <= set(n)
