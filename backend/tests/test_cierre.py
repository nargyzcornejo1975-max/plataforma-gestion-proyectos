"""Evidencias con archivo, sustitución y cierre. Usa una organización propia."""
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError

from app import cierre
from app import tables as t
from app.cuentas import asegurar_organizacion, crear_usuario
from app.db import transaccion
from conftest import CLAVE, entrar

V = "/api/v1"
P = f"{V}/projects/CIERRE"
PNG, PDF = b"\x89PNG\r\n\x1a\n" + b"0" * 40, b"%PDF-1.7 prueba"
PRUEBAS = ["Enciende", "Imagen"]


@pytest.fixture(scope="module")
def org(orgs):
    with transaccion() as c:
        o = asegurar_organizacion(c, "Org F")
        ids = {n: crear_usuario(c, o, f"{n}@example.test", n, CLAVE, rol) for n, rol in [("fa", "Administración"), ("fc", "Coordinación"), ("fo", "Operación"), ("fl", "Consulta")]}
    return {"id": o, **ids}


@pytest.fixture(scope="module")
def g(org):
    g = {n: entrar(f"{n}@example.test") for n in ("fa", "fc", "fo", "fl")}
    codigo = g["fa"].post(f"{V}/templates", json={"nombre": "Cierre"}).json()["codigo"]
    d = g["fa"].get(f"{V}/templates/{codigo}/versions/1").json()["definicion"]
    fase = lambda c, *s, **x: {"codigo": c, "nombre": f"Fase {c}", "siguientes": list(s), **x}
    d["flujos"] = [
        {"nombre": "Reparar", "fases": [fase("R1", "R2"), fase("R2", "R3", requiere_autorizacion=True), fase("R3", "R4", "R2"), fase("R4")]},
        {"nombre": "Cambiar", "sustituye": True, "fases": [fase("C1", "C2"), fase("C2", "C3", requiere_autorizacion=True), fase("C3", "C4"), fase("C4")]}]
    d["config"] |= {"modulos": ["proyectos", "activos", "personal", "inventario"], "aprobacion": {"fase": "R1", "titulo": "Por aprobar", "detalle": "Esperan."}, "cierre": {"pruebas": PRUEBAS, "evidencias": 1}}
    r = g["fa"].put(f"{V}/templates/{codigo}/draft", json=d)
    assert r.status_code == 200, r.text
    assert g["fa"].post(f"{V}/templates/{codigo}/publish").status_code == 200
    leida = g["fa"].get(f"{V}/templates/{codigo}/versions/1").json()["definicion"]
    assert [f["sustituye"] for f in leida["flujos"]] == [False, True] and leida["config"]["cierre"]["pruebas"] == PRUEBAS
    r = g["fa"].post(f"{V}/projects", json={"nombre": "Cierre", "clave": "CIERRE", "inicio": "2027-01-01", "fin": "2027-12-31", "moneda": "MXN", "modulos": ["proyectos", "activos", "personal", "inventario"], "plantilla": {"codigo": codigo, "version": 1}})
    assert r.status_code == 201, r.text
    with transaccion(org["id"]) as c:
        c.execute(update(t.projects).values(cutoff_on=date(2027, 6, 30)))
    return g


@pytest.fixture
def orden(g, request):
    """Orden con evaluación aprobada y autorización, en la fase previa al cierre. Devuelve orden y activo."""
    k = iter(range(99))

    def _orden(flujo="Reparar", hasta=3):
        i = "R" if flujo == "Reparar" else "C"
        r = g["fa"].post(f"{P}/assets", json={"serie": f"{request.node.name[:60]}-{next(k)}", "fabricante": "Acme", "modelo": flujo, "ubicacion": ["Centro"] * len(g["fa"].get(f"{P}/asset-form").json()["niveles"]), "flujo": flujo})
        assert r.status_code == 201, r.text
        a = r.json()["id"]
        g["fa"].post(f"{P}/assets/{a}/rule", json={"decision": flujo, "fuente": "Manual"})  # 409 si el modelo ya tiene una.
        ev = g["fo"].post(f"{P}/assets/{a}/assessments", json={"inspeccion": True, "motivo": "Revisado"}).json()["id"]
        assert g["fc"].post(f"{P}/assets/{a}/assessments/{ev}/approval", json={"aprobar": True, "motivo": "De acuerdo"}).status_code == 200
        o = g["fo"].post(f"{P}/orders", json={"activo": a, "motivo": "Empieza"}).json()["id"]
        r = g["fc"].post(f"{P}/orders/{o}/authorizations", json={"conceder": True, "motivo": "Permitido", "referencia": "AUT-1"})
        assert r.status_code == 201, r.text
        for n in range(1, hasta):
            assert mover(g["fo"], o, f"{i}{n}", f"{i}{n + 1}").status_code == 201
        return o, a
    return _orden


def mover(q, o, desde, hasta):
    return q.post(f"{P}/orders/{o}/moves", json={"desde": desde, "hasta": hasta, "motivo": "Listo"})


def subir(q, o, contenido=PNG, nombre="foto.png", tipo="Foto"):
    return q.post(f"{P}/orders/{o}/evidence", json={"tipo": tipo, "referencia": "Trabajo terminado", "nombre": nombre, "contenido": base64.b64encode(contenido).decode()})


def probar(q, o, nombre, paso=True, nota=""):
    return q.post(f"{P}/orders/{o}/checks", json={"nombre": nombre, "paso": paso, "nota": nota})


def cerrar(q, o, **x):
    return q.post(f"{P}/orders/{o}/close", json={"motivo": "Trabajo aceptado", **x})


def sustituir(q, o, serie, **x):
    return q.post(f"{P}/orders/{o}/replacement", json={"serie": serie, "fabricante": "Acme", "modelo": "Nuevo", "instalado": "2027-06-30", "motivo": "Equipo sin reparación", **x})


def ver(g, o):
    return g["fa"].get(f"{P}/orders/{o}/closing").json()


def completar(g, o):
    assert subir(g["fo"], o).status_code == 201
    for x in PRUEBAS:
        assert probar(g["fo"], o, x).status_code == 201


# B-23
def test_tipo_y_tamano(g, orden, monkeypatch):
    o, _ = orden()
    for contenido, nombre in [(b"MZ" + b"0" * 50, "foto.png"), (b"<svg onload=alert(1)>", "dibujo.svg"), (b"", "vacio.pdf"), (PDF, "informe.png"), (PNG, "foto.png.exe")]:
        r = subir(g["fo"], o, contenido, nombre)
        assert r.status_code == 422 and "archivo" in r.json()["campos"], nombre
    r = g["fo"].post(f"{P}/orders/{o}/evidence", json={"tipo": "Foto", "referencia": "Prueba", "nombre": "a.png", "contenido": "%%%"})
    assert r.status_code == 422 and "archivo" in r.json()["campos"]
    assert ver(g, o)["evidencias"] == []
    monkeypatch.setattr(cierre, "MAXIMO", 48)
    assert subir(g["fo"], o).status_code == 201  # Justo en el límite.
    assert subir(g["fo"], o, PNG + b"1").status_code == 422
    assert subir(g["fo"], o, PNG + b"1" * 9000).status_code == 413  # Se rechaza sin leerlo.


def test_descarga_exige_permiso(g, ana, anonimo, orden, org):
    o, _ = orden()
    e = subir(g["fo"], o, PDF, "../../Informe final ñ.pdf").json()["id"]
    ruta = f"{P}/orders/{o}/evidence/{e}/file"
    r = g["fc"].get(ruta)
    assert r.status_code == 200 and r.content == PDF
    assert r.headers["content-type"] == "application/pdf" and r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["content-disposition"] == "attachment; filename*=UTF-8''Informe%20final%20%C3%B1.pdf"
    assert (anonimo.get(ruta).status_code, ana.get(ruta).status_code, g["fl"].get(ruta).status_code) == (401, 404, 404)  # Consulta aún no es miembro.
    otra, _ = orden()
    assert g["fc"].get(f"{P}/orders/{otra}/evidence/{e}/file").status_code == 404
    with transaccion(org["id"]) as c:
        assert c.scalar(select(func.count()).select_from(t.audit_log).where(t.audit_log.c.action == "evidencia_descargada", t.audit_log.c.detail["evidencia"].astext == e)) == 1


def test_archivo_repetido_e_inmutable(g, orden, org):
    o, _ = orden()
    with ThreadPoolExecutor(2) as x:
        assert sorted(r.status_code for r in x.map(lambda _: subir(g["fo"], o), range(2))) == [201, 409]
    for q in ("UPDATE evidence_files SET name = 'x'", "DELETE FROM evidence_files", "DELETE FROM order_checks", "UPDATE asset_replacements SET reason = 'x'"):
        with pytest.raises(DBAPIError), transaccion(org["id"]) as c:
            c.execute(text(q))


# B-14
def test_no_cierra_sin_requisitos_y_al_cerrar_cambia_el_avance(g, orden):
    o, a = orden(hasta=2)
    avance = lambda: g["fa"].get(f"{P}/summary").json()["estados"]
    hechos = lambda: sum(e["cantidad"] for e in avance() if e["tono"] == "hecho")
    antes = hechos()
    assert probar(g["fo"], o, "Enciende").status_code == 409  # Todavía no es la fase previa al cierre.
    assert mover(g["fo"], o, "R2", "R3").status_code == 201
    assert mover(g["fo"], o, "R3", "R4").status_code == 409  # La fase final solo se alcanza cerrando.
    assert ver(g, o)["faltan"] == ["Falta la prueba: Enciende.", "Falta la prueba: Imagen.", "Falta 1 evidencia con archivo."]
    assert cerrar(g["fc"], o).status_code == 409
    completar(g, o)
    assert ver(g, o)["faltan"] == [] and hechos() == antes
    assert cerrar(g["fo"], o).status_code == 403  # Operación no cierra.
    r = cerrar(g["fc"], o, horas="3.5")
    assert r.status_code == 200, r.text
    assert hechos() == antes + 1
    v = g["fa"].get(f"{P}/orders/{o}").json()
    assert v["fases"]["actual"] == "Fase R4" and {x["estado"] for x in v["fases"]["pasos"]} == {"hecho"} and v["historial"][-1]["estado"] == "completada"
    assert g["fa"].get(f"{P}/assets/{a}").json()["estado"]["tono"] == "hecho"
    for r in (cerrar(g["fc"], o), subir(g["fo"], o, PDF, "a.pdf"), probar(g["fo"], o, "Imagen"), mover(g["fo"], o, "R4", "R3")):
        assert r.status_code == 409
    assert g["fo"].post(f"{P}/orders", json={"activo": a, "motivo": "Otra vez"}).status_code == 409


def test_una_prueba_fallida_bloquea_hasta_repetirla(g, orden):
    o, _ = orden()
    completar(g, o)
    assert probar(g["fo"], o, "Imagen", False).status_code == 422  # Hay que explicar qué falló.
    assert probar(g["fo"], o, "Imagen", False, "Sale oscura").status_code == 201
    assert ver(g, o)["faltan"] == ["No pasó la prueba: Imagen."]
    assert probar(g["fo"], o, "Imagen").status_code == 201
    assert ver(g, o)["faltan"] == []
    assert probar(g["fo"], o, "Otra").status_code == 422


def test_volver_de_fase_obliga_a_repetir_las_pruebas(g, orden):
    o, _ = orden()
    completar(g, o)
    assert mover(g["fo"], o, "R3", "R2").status_code == mover(g["fo"], o, "R2", "R3").status_code == 201
    assert ver(g, o)["faltan"] == ["Falta la prueba: Enciende.", "Falta la prueba: Imagen."]


def test_quien_prueba_no_cierra(g, orden):
    o, _ = orden()
    completar(g, o)
    assert probar(g["fc"], o, "Imagen").status_code == 201
    assert g["fc"].get(f"{P}/orders/{o}/closing").json()["propia"] is True
    assert cerrar(g["fc"], o).status_code == 403
    assert cerrar(g["fa"], o).status_code == 200


def test_autorizacion_retirada_impide_cerrar(g, orden):
    o, _ = orden()
    completar(g, o)
    assert g["fc"].post(f"{P}/orders/{o}/authorizations", json={"conceder": False, "motivo": "Se retira", "referencia": "AUT-1"}).status_code == 201
    assert cerrar(g["fc"], o).json()["detalle"] == "Falta la autorización para intervenir."


def test_dos_cierres_a_la_vez(g, orden):
    o, _ = orden()
    completar(g, o)
    with ThreadPoolExecutor(2) as x:
        assert sorted(r.status_code for r in x.map(lambda n: cerrar(g[n], o), ("fa", "fc"))) == [200, 409]


def test_cerrar_consume_el_material_y_pide_resolver_las_visitas(g, orden, org):
    o, _ = orden()
    completar(g, o)
    lugar = g["fa"].get(f"{P}/stock").json()["lugares"][0]["id"]
    r = g["fa"].post(f"{P}/stock-entries", json={"nuevo": {"nombre": "Lámpara", "categoria": "Pieza", "costo": "1", "moneda": "MXN"}, "lugar": lugar, "cantidad": 5, "motivo": "Compra"})
    assert r.status_code == 201, r.text
    nivel = lambda: next(x for x in g["fa"].get(f"{P}/stock").json()["items"] if x["articulo"] == "Lámpara")
    assert g["fo"].post(f"{P}/orders/{o}/reservations", json={"material": nivel()["id"], "cantidad": 2}).status_code == 201
    per = g["fa"].post(f"{P}/people", json={"nombre": "Persona", "nivel": "Técnico", "horas": 8}).json()["id"]
    visita = g["fc"].post(f"{P}/orders/{o}/assignments", json={"persona": per, "dia": "2027-07-05", "inicio": "09:00", "fin": "10:00", "zona": "America/Lima"}).json()["id"]
    assert cerrar(g["fc"], o).json()["detalle"] == "Hay una visita pendiente: márcala como realizada o cancélala."
    ruta = f"{P}/orders/{o}/assignments/{visita}/done"
    assert (g["fo"].post(ruta).status_code, g["fo"].post(ruta).status_code) == (200, 409)
    assert cerrar(g["fc"], o).json()["unidades"] == 2
    n = nivel()
    assert (n["fisico"], n["apartado"], n["disponible"]) == (3, 0, 3)
    assert g["fa"].get(f"{P}/stock").json()["movimientos"][0]["tipo"] == "Salida"
    rec = g["fa"].get(f"{P}/orders/{o}/resources").json()
    assert rec["reservas"][0]["estado"] == "Usado" and rec["visitas"][0]["estado"] == "Realizada"


# B-15
def test_sustituir_conserva_el_anterior_y_lo_enlaza(g, orden, org):
    o, a = orden("Cambiar")
    total = g["fa"].get(f"{V}/projects").json()["items"][0]["total"]
    serie = g["fa"].get(f"{P}/asset-form?activo={a}").json()["valores"]["serie"]
    completar(g, o)
    assert ver(g, o)["faltan"] == ["Falta registrar el equipo que sustituye al anterior."]
    assert sustituir(g["fo"], o, serie).json()["campos"] == {"serie": "Ya existe un activo con esa serie."}
    assert sustituir(g["fl"], o, "X").status_code in (403, 404)
    r = sustituir(g["fo"], o, "NUEVA-1")
    assert r.status_code == 201, r.text
    nuevo = r.json()["id"]
    assert r.json()["anterior"] == a and sustituir(g["fo"], o, "NUEVA-2").status_code == 409
    # Las pruebas del equipo retirado no sirven para el nuevo.
    assert ver(g, o)["faltan"] == ["Falta la prueba: Enciende.", "Falta la prueba: Imagen."]
    for x in PRUEBAS:
        probar(g["fo"], o, x)
    assert cerrar(g["fc"], o).status_code == 200
    assert g["fa"].get(f"{P}/orders/{o}").json()["activo"] == nuevo and g["fa"].get(f"{P}/assets/{a}").status_code == 404
    ant = g["fa"].get(f"{P}/assets/{nuevo}/previous").json()["items"]
    assert [(x["id"], x["serie"], x["orden"], x["baja"]) for x in ant] == [(a, serie, o, "30 jun 2027")]
    assert g["fa"].get(f"{V}/projects").json()["items"][0]["total"] == total
    with transaccion(org["id"]) as c:
        x = c.execute(select(t.assets).where(t.assets.c.code == a)).one()
        assert x.retired_on == date(2027, 6, 30) and x.serial == serie
        assert c.scalar(select(func.count()).select_from(t.assessments).where(t.assessments.c.asset_id == x.id)) == 1


def test_sustituir_solo_en_su_flujo_y_fase(g, orden):
    o, _ = orden("Reparar")
    assert sustituir(g["fo"], o, "Z-1").json()["detalle"] == "El flujo de esta orden no sustituye el activo."
    o, _ = orden("Cambiar", hasta=1)
    assert sustituir(g["fo"], o, "Z-2").json()["detalle"] == "Se registra desde la fase Fase C2."


def test_editar_y_sustituir_a_la_vez_no_se_bloquean(g, orden):
    o, a = orden("Cambiar")
    v = g["fa"].get(f"{P}/asset-form?activo={a}").json()["valores"]
    with ThreadPoolExecutor(2) as x:
        e, s = x.submit(g["fa"].put, f"{P}/assets/{a}", json=v), x.submit(sustituir, g["fo"], o, "SIM-1")
    assert s.result().status_code == 201 and e.result().status_code in (200, 404)


def test_permisos_y_aislamiento(g, ana, org, orden):
    o, a = orden()
    e = subir(g["fo"], o).json()["id"]
    with transaccion(org["id"]) as c:
        c.execute(t.project_members.insert().values(organization_id=org["id"], project_id=c.scalar(select(t.projects.c.id)), user_id=org["fl"]))
    intentos = lambda q: {r.status_code for r in (subir(q, o, PDF, "a.pdf"), probar(q, o, "Imagen"), cerrar(q, o), sustituir(q, o, "Q-1"), q.post(f"{P}/orders/{o}/assignments/AS-1/done"))}
    assert intentos(g["fl"]) == {403} and intentos(ana) == {404}
    assert g["fl"].get(f"{P}/orders/{o}/evidence/{e}/file").status_code == 200
    assert ana.get(f"{P}/orders/{o}/closing").status_code == ana.get(f"{P}/assets/{a}/previous").status_code == 404


def test_piloto_dice_lo_que_falta(ana):
    """Las órdenes importadas que ya estaban cerradas siguen así; a las demás les falta lo que el libro no trae."""
    ver = lambda fase: ana.get(f"{V}/projects/PRG-2027/orders/{ana.get(f'{V}/projects/PRG-2027/orders?fase={fase}').json()['items'][0]['id']}/closing").json()
    hecha, programada, cambio = ver("T08"), ver("T05"), ver("S02")
    assert hecha["cerrada"] and hecha["faltan"] == [] and hecha["evidencias"][0]["archivo"] is None
    assert not programada["enPruebas"] and "Falta 1 evidencia con archivo." in programada["faltan"] and programada["sustitucion"] is None
    assert "Falta registrar el equipo que sustituye al anterior." in cambio["faltan"] and cambio["sustitucion"]["bloqueo"]
