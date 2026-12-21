"""Trabajo del día. Usa una organización propia y, para las cifras, el piloto importado."""
from collections import Counter
from datetime import date

import pytest
from sqlalchemy import select, update

from app import tables as t
from app.cuentas import asegurar_organizacion, crear_usuario
from app.db import transaccion
from conftest import CLAVE, entrar

V = "/api/v1"
P = f"{V}/projects/CAMPO"


@pytest.fixture(scope="module")
def org(orgs):
    with transaccion() as c:
        o = asegurar_organizacion(c, "Org G")
        for n, rol in [("ga", "Administración"), ("go", "Operación")]:
            crear_usuario(c, o, f"{n}@example.test", n, CLAVE, rol)
    return o


@pytest.fixture(scope="module")
def g(org):
    """Dos órdenes en Puebla y Tokio, y una persona con una visita en cada una."""
    q = entrar("ga@example.test")
    r = q.post(f"{V}/projects", json={"nombre": "Campo", "clave": "CAMPO", "inicio": "2027-01-01", "fin": "2027-12-31", "moneda": "MXN", "modulos": ["ordenes", "activos", "personal"], "cero": {"sector": "Obra", "unidad": "equipos", "niveles": ["Ciudad", "Local"]}})
    assert r.status_code == 201, r.text
    with transaccion(org) as c:
        c.execute(update(t.projects).values(cutoff_on=date(2027, 6, 30)))
    g = {"a": q, "o": entrar("go@example.test")}
    g["per"], g["otra"] = (q.post(f"{P}/people", json={"nombre": n, "nivel": "Especialista", "horas": 8}).json()["id"] for n in ("Iris", "Juan"))
    for clave, ciudad, zona in (("mx", "Puebla", "America/Mexico_City"), ("jp", "Tokio", "Asia/Tokyo")):
        a = q.post(f"{P}/assets", json={"serie": f"SER-{clave}", "fabricante": "Acme", "modelo": "M1", "ubicacion": [ciudad, "Centro"], "flujo": "General"}).json()["id"]
        with transaccion(org) as c:
            c.execute(update(t.locations).where(t.locations.c.name == ciudad).values(timezone=zona))
        g[clave] = q.post(f"{P}/orders", json={"activo": a, "motivo": "Empieza"}).json()["id"]
    return g


def ver(g, **x):
    r = g["o"].get(f"{P}/worklist", params=x)
    assert r.status_code == 200, r.text
    return r.json()


def visitar(g, orden, persona, dia, inicio="08:00", fin="10:00"):
    r = g["a"].post(f"{P}/orders/{orden}/assignments", json={"persona": persona, "dia": dia, "inicio": inicio, "fin": fin})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_recorrido_del_dia(g, org):
    # Sin visitas se ven las órdenes abiertas, aunque el proyecto no use el módulo Proyectos.
    v = ver(g)
    assert v["dia"] is None and v["dias"] == v["personas"] == [] and {x["id"] for x in v["items"]} == {g["mx"], g["jp"]}
    visita = visitar(g, g["mx"], g["per"], "2027-07-05")
    visitar(g, g["jp"], g["otra"], "2027-07-06", "00:30", "02:00")
    # Cada visita cae en el día de su lugar: en Tokio ya es 6 cuando en UTC sigue siendo 5.
    v = ver(g)
    assert v["dia"] == "2027-07-05" and v["dias"] == [{"dia": "2027-07-05", "pendientes": 1}, {"dia": "2027-07-06", "pendientes": 1}]
    assert [x["nombre"] for x in v["personas"]] == ["Iris", "Juan"]
    v = ver(g, dia="2027-07-05")
    assert [(x["id"], x["lugar"], x["zona"], x["visita"]) for x in v["items"]] == [(g["mx"], "Centro", "Puebla", {"horario": "08:00 a 10:00", "persona": "Iris", "pendiente": True})]
    assert [x["id"] for x in ver(g, persona=g["otra"])["items"]] == [g["jp"]]
    # La visita hecha sigue en el día mientras la orden esté abierta, y ya no cuenta como pendiente.
    assert g["o"].post(f"{P}/orders/{g['mx']}/assignments/{visita}/done").status_code == 200
    v = ver(g, dia="2027-07-05")
    assert v["items"][0]["visita"]["pendiente"] is False and {d["dia"]: d["pendientes"] for d in v["dias"]}["2027-07-05"] == 0
    assert ver(g, dia="2027-08-01")["items"] == []
    # Búsqueda por serie, orden y lugar.
    assert [x["id"] for x in ver(g, q="ser-JP")["items"]] == [x["id"] for x in ver(g, q=g["jp"].lower())["items"]] == [g["jp"]]
    assert ver(g, q="nada")["total"] == 0
    # Una visita sin marcar de un día anterior al corte se avisa, pero no desplaza al día que toca.
    with transaccion(org) as c:
        c.execute(update(t.projects).values(cutoff_on=date(2027, 7, 7)))
    visitar(g, g["mx"], g["per"], "2027-07-08")
    v = ver(g)
    assert v["dia"] == "2027-07-08" and v["atrasadas"] == {"cantidad": 1, "dia": "2027-07-06"}
    # Al cancelar la orden desaparece de la lista.
    assert g["a"].post(f"{P}/orders/{g['mx']}/cancel", json={"motivo": "Ya no hace falta"}).status_code == 200
    assert [x["id"] for x in ver(g, q="ot-")["items"]] == [g["jp"]]


def test_lista_de_verificacion(g):
    c = g["o"].get(f"{P}/orders/{g['jp']}/closing").json()
    assert [x["tema"] for x in c["lista"]][-2:] == ["evidencia", "visita"] and not c["lista"][-1]["hecho"]
    assert len(c["faltan"]) == sum(not x["hecho"] for x in c["lista"])


def test_datos_y_aislamiento(g, ana):
    for r in ("dia=ayer", "q=" + "x" * 121):
        assert g["o"].get(f"{P}/worklist?{r}").status_code == 422
    assert ana.get(f"{P}/worklist").status_code == 404
    assert entrar("nadie@example.test").get(f"{V}/projects/SW-1/worklist").status_code == 403
    assert ana.get(f"{V}/projects/PRG-2027/worklist", params={"persona": g["per"]}).json()["items"] == []


def test_piloto_igual_que_la_base(ana, orgs):
    """Los pendientes por día salen de las asignaciones abiertas, contadas aparte en hora local."""
    from zoneinfo import ZoneInfo
    s, o = t.assignments.c, t.work_orders.c
    with transaccion(orgs["a"]) as c:
        esperado = Counter(x.starts_at.astimezone(ZoneInfo(x.timezone)).date().isoformat() for x in c.execute(select(s.starts_at, s.timezone).join(t.work_orders, o.id == s.work_order_id).where(o.closed_on.is_(None), s.status == "Programada")))
    v = ana.get(f"{V}/projects/PRG-2027/worklist").json()
    assert {d["dia"]: d["pendientes"] for d in v["dias"] if d["pendientes"]} == dict(esperado) and sum(esperado.values()) > 0
    assert len(v["items"]) == v["total"] >= 1 and all(x["lugar"] and x["zona"] for x in v["items"])


def test_proyecto_sin_activos(beto):
    v = beto.get(f"{V}/projects/SW-1/worklist").json()
    assert [(x["id"], x["lugar"], x["zona"]) for x in v["items"]] == [("SW-OT-1", "Publicar", "")] and v["personas"] == []
