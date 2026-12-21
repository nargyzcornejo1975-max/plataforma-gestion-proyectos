"""Agenda del proyecto por mes, con la posición de referencia de cada lugar. No calcula distancias ni rutas."""
from datetime import date
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query
from pydantic import StringConstraints
from sqlalchemy import select

from . import tables as t
from .proyectos import CANCELADA, Proyecto, Ubicaciones, con_modulo

rutas = APIRouter(prefix="/projects")
Mes = Annotated[str, StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]


def visitas(p: Proyecto, persona: str = "", lugar: str = "") -> list[dict]:
    """Visitas no canceladas, en la fecha y la hora de su lugar. `lugar` es la clave de una ubicación raíz."""
    s, pe, o, pa, a, l = t.assignments.c, t.people.c, t.work_orders.c, t.project_assets.c, t.assets.c, t.locations.c
    q = (select(t.assignments, pe.name.label("persona"), o.code.label("orden"), o.title.label("titulo"), a.location_id).join(t.people, pe.id == s.person_id).join(t.work_orders, o.id == s.work_order_id)
         .outerjoin(t.project_assets, pa.id == o.project_asset_id).outerjoin(t.assets, a.id == pa.asset_id).where(o.project_id == p.id, s.status != CANCELADA).order_by(s.starts_at, s.code))
    u, filas = Ubicaciones(p), []
    donde = {x.id: (x.latitude, x.longitude) for x in p.c.execute(select(l.id, l.latitude, l.longitude).where(l.organization_id == p.s.organizacion_id, l.latitude.is_not(None), l.longitude.is_not(None)))}
    for x in p.c.execute(q.where(pe.code == persona) if persona else q):
        cadena = u.cadena(x.location_id)
        if lugar and (not cadena or cadena[0].code != lugar):
            continue
        ini, fin = (h.astimezone(ZoneInfo(x.timezone)) for h in (x.starts_at, x.ends_at))
        sitio = u.sitio(cadena) if cadena else None
        ref = next((y for y in reversed(cadena) if y.id in donde), None)  # La posición más precisa que exista: sitio, ciudad o país.
        filas.append({"id": x.code, "orden": x.orden, "dia": ini.date(), "mes": f"{ini:%Y-%m}", "horario": f"{ini:%H:%M} a {fin:%H:%M}", "persona": x.persona, "estado": x.status, "pendiente": x.status == p.config.estado_programado,
                      "lugar": u.lugar(cadena) if cadena else x.titulo, "zona": ", ".join(y.name for y in reversed(cadena[:cadena.index(sitio)])) if cadena else "",
                      "raiz": cadena[0].code if cadena else "", "punto": ref.code if ref else None, "ref": ref and {"id": ref.code, "nombre": u.nombre(ref), "zona": next((y.name for y in reversed(cadena[:cadena.index(ref)])), ref.name), "lat": donde[ref.id][0], "lon": donde[ref.id][1]}})
    return filas


@rutas.get("/{codigo}/agenda")
def ver_agenda(p: con_modulo("agenda"), mes: Mes | None = None, persona: Annotated[str, Query(max_length=60)] = "", lugar: Annotated[str, Query(max_length=60)] = ""):
    s, pe, o = t.assignments.c, t.people.c, t.work_orders.c
    todas = visitas(p)
    filas = visitas(p, persona, lugar) if persona or lugar else todas
    meses = {}
    for v in filas:
        meses[v["mes"]] = meses.get(v["mes"], 0) + 1
    actual = f"{p.corte:%Y-%m}"
    # Se abre donde hay trabajo por hacer; si no lo hay, en el último mes con visitas.
    elegido = mes or next((v["mes"] for v in filas if v["pendiente"] and v["mes"] >= actual), None) or max(meses, default=actual)
    items, dias, puntos = [v for v in filas if v["mes"] == elegido], {}, {}
    for v in items:
        d = dias.setdefault(v["dia"], {"dia": v["dia"].isoformat(), "pendientes": 0, "hechas": 0})
        d["pendientes" if v["pendiente"] else "hechas"] += 1
        if v["ref"]:
            puntos[v["punto"]] = v["ref"]
    personas = p.c.execute(select(pe.code, pe.name).join(t.assignments, s.person_id == pe.id).join(t.work_orders, o.id == s.work_order_id).where(o.project_id == p.id, s.status != CANCELADA).distinct().order_by(pe.name, pe.code))
    raices = {}
    u = Ubicaciones(p)
    for r in p.c.execute(select(t.assets.c.location_id).join(t.project_assets, t.project_assets.c.asset_id == t.assets.c.id).where(t.project_assets.c.project_id == p.id).distinct()):
        x = u.cadena(r.location_id)[0]
        raices[x.code] = x.name
    return {
        "mes": elegido, "corte": p.corte.isoformat(), "meses": [{"mes": m, "visitas": n} for m, n in sorted(meses.items())], "dias": list(dias.values()), "hay": bool(todas),
        "nivel": p.nivel if p.usa_activos else "Lugar", "lugares": [{"id": k, "nombre": n} for k, n in sorted(raices.items(), key=lambda x: x[1])], "personas": [{"id": x.code, "nombre": x.name} for x in personas],
        "puntos": list(puntos.values()), "items": [{k: v for k, v in x.items() if k not in ("ref", "mes", "raiz")} | {"dia": x["dia"].isoformat()} for x in items],
    }
