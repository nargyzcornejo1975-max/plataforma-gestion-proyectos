"""Trabajo en el sitio: qué órdenes tocan cada día, a quién y dónde. Solo lee; las acciones viven en flujo, recursos y cierre."""
from datetime import date
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from . import tables as t
from .proyectos import CANCELADA, ConProyectos, Ubicaciones

rutas = APIRouter(prefix="/projects")
LIMITE = 30
Texto = Annotated[str, Query(max_length=120)]


def _visitas(p, persona: str) -> list[dict]:
    """Visitas de órdenes abiertas. El día es el del lugar, no el del servidor ni el del teléfono."""
    s, pe, o = t.assignments.c, t.people.c, t.work_orders.c
    q = (select(s.work_order_id, s.starts_at, s.ends_at, s.timezone, s.status, pe.code, pe.name).join(t.people, pe.id == s.person_id).join(t.work_orders, o.id == s.work_order_id)
         .where(o.project_id == p.id, o.closed_on.is_(None), s.status != CANCELADA).order_by(s.starts_at, s.code))
    filas = []
    for x in p.c.execute(q.where(pe.code == persona) if persona else q):
        ini, fin = (h.astimezone(ZoneInfo(x.timezone)) for h in (x.starts_at, x.ends_at))
        filas.append({"orden": x.work_order_id, "dia": ini.date(), "horario": f"{ini:%H:%M} a {fin:%H:%M}", "persona": x.name, "pendiente": x.status == p.config.estado_programado})
    return filas


def _personas(p) -> list[dict]:
    s, pe, o = t.assignments.c, t.people.c, t.work_orders.c
    q = select(pe.code, pe.name).join(t.assignments, s.person_id == pe.id).join(t.work_orders, o.id == s.work_order_id).where(o.project_id == p.id, o.closed_on.is_(None), s.status != CANCELADA).distinct().order_by(pe.name, pe.code)
    return [{"id": x.code, "nombre": x.name} for x in p.c.execute(q)]


def _ordenes(p, texto: str = "", ids=None) -> list[dict]:
    o, e, pa, a = t.work_orders.c, t.workflow_states.c, t.project_assets.c, t.assets.c
    q = (select(o.id, o.code, o.title, e.name.label("fase"), e.position, t.workflows.c.asset_status, func.coalesce(pa.priority, o.priority).label("priority"), pa.status, a.code.label("activo"), a.serial, a.location_id).join(t.workflow_states, e.id == o.state_id).join(t.workflows, t.workflows.c.id == e.workflow_id)
         .outerjoin(t.project_assets, pa.id == o.project_asset_id).outerjoin(t.assets, a.id == pa.asset_id).where(o.project_id == p.id, o.closed_on.is_(None)).order_by(o.code))
    u, filas = Ubicaciones(p), []
    for x in p.c.execute(q if ids is None else q.where(o.id.in_(ids))):
        cadena = u.cadena(x.location_id)
        lugar = u.lugar(cadena) if cadena else x.title
        if texto and not any(texto in (y or "").lower() for y in (x.code, x.activo, x.serial, lugar)):
            continue
        sitio = cadena.index(u.sitio(cadena)) if cadena else 0
        filas.append({"clave": x.id, "id": x.code, "lugar": lugar, "zona": ", ".join(y.name for y in reversed(cadena[:sitio])), "fase": x.fase, "prioridad": x.priority or "", "estado": p.estado(x.status or p.estado_orden(x, False))})
    return filas


@rutas.get("/{codigo}/worklist")
def trabajo(p: ConProyectos, dia: date | None = None, persona: Texto = "", q: Texto = ""):
    """Visitas de un día o, si se busca, órdenes abiertas. Sin visitas en el proyecto, muestra las órdenes abiertas."""
    texto, personal = q.strip().lower(), "personal" in p.fila.modules
    visitas, personas = (_visitas(p, persona), _personas(p)) if personal else ([], [])
    # Los días anteriores al corte solo importan si alguna visita quedó sin marcar.
    dias = {}
    for v in visitas:
        if v["pendiente"] or v["dia"] >= p.corte:
            dias[v["dia"]] = dias.get(v["dia"], 0) + v["pendiente"]
    dias = dict(sorted(dias.items()))
    atrasados = [d for d in dias if d < p.corte]
    elegido = dia or next((d for d in dias if d >= p.corte), None) or next(iter(dias), None)
    if texto or not personas:
        filas, elegido = _ordenes(p, texto), None
        items = [{**x, "visita": None} for x in filas[:LIMITE]]
        total = len(filas)
    else:
        hoy = [v for v in visitas if v["dia"] == elegido]
        ordenes = {x["clave"]: x for x in _ordenes(p, ids=[v["orden"] for v in hoy])}
        items = [{**ordenes[v["orden"]], "visita": {k: v[k] for k in ("horario", "persona", "pendiente")}} for v in hoy]
        total = len(items)
    return {
        "dia": elegido.isoformat() if elegido else None, "dias": [{"dia": d.isoformat(), "pendientes": n} for d, n in dias.items()], "personas": personas,
        "atrasadas": {"cantidad": sum(dias[d] for d in atrasados), "dia": atrasados[0].isoformat()} if atrasados else None,
        "total": total, "items": [{k: v for k, v in x.items() if k != "clave"} for x in items],
    }
