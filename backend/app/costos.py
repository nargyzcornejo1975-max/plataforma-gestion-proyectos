"""Presupuesto y costos. Un costo tiene un importe previsto y, cuando se conoce, uno real.

No se borra dinero: un costo equivocado se anula con su motivo, deja de sumar y sigue a la vista.
"""
import re
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import HTTPException, APIRouter, Query
from pydantic import Field
from sqlalchemy import func, insert, select, update

from . import tables as t
from .errores import ErrorDatos
from .flujo import Motivo
from .informes import _csv, _dinero
from .plantillas import Estricto, Nombre
from .proyectos import CANCELADA, Proyecto, Ubicaciones, con_modulo, fecha, numero
from .sesion import registrar

rutas = APIRouter(prefix="/projects")
ConCostos = con_modulo("costos")
POR_PAGINA = 20
Importe = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
ce, b, o = t.cost_entries.c, t.budgets.c, t.work_orders.c


def _moneda(p: Proyecto) -> str:
    """La del proyecto. «MXN equivalentes» se guarda como MXN, igual que los datos importados."""
    codigo = re.match(r"[A-Za-z]{3}(?![A-Za-z])", p.fila.currency_label)
    return codigo[0].upper() if codigo else p.fila.currency_label


def _raiz(p: Proyecto, clave: str | None):
    """Lugar principal elegido, o None si el importe es de todo el proyecto."""
    if not clave:
        return None
    l = t.locations.c
    x = p.c.execute(select(l.id).where(l.organization_id == p.s.organizacion_id, l.code == clave, l.parent_id.is_(None))).one_or_none()
    if x is None:
        raise ErrorDatos({"lugar": "Elige un lugar de la lista."})
    return x.id


def _consulta(p: Proyecto, u: Ubicaciones, concepto: str, lugar: str, orden: str):
    q = select(t.cost_entries, o.code.label("orden")).outerjoin(t.work_orders, o.id == ce.work_order_id).where(ce.project_id == p.id)
    if concepto:
        q = q.where(ce.concept == concepto)
    if lugar:
        q = q.where(ce.location_id.in_([i for i in u.todas if u.cadena(i)[0].code == lugar]))
    if orden.strip():
        q = q.where(func.strpos(func.lower(o.code), orden.strip().lower()) > 0)
    return q


def _uso(asignado, usado):
    return float(usado / asignado) if asignado else None


Texto = Annotated[str, Query(max_length=160)]


@rutas.get("/{codigo}/costs")
def costos(p: ConCostos, concepto: Texto = "", lugar: Texto = "", orden: Texto = "", pagina: Annotated[int, Query(ge=1, le=10**6)] = 1):
    u = Ubicaciones(p)
    asignado, previsto, real = _dinero(p, u, b.amount, t.budgets), _dinero(p, u, ce.estimated, t.cost_entries), _dinero(p, u, ce.actual, t.cost_entries)
    raices = sorted((x for x in u.todas.values() if x.parent_id is None), key=lambda x: x.name)
    fila = lambda id_, nombre, i: {"id": id_, "nombre": nombre, "asignado": numero(asignado.get(i, 0)), "previsto": numero(previsto.get(i, 0)), "usado": numero(real.get(i, 0)), "uso": _uso(asignado.get(i), real.get(i, 0))}
    con_dinero = {*asignado, *previsto, *real}
    lugares = [fila(x.code, x.name, x.id) for x in raices if x.id in con_dinero] + ([fila("", "Todo el proyecto", None)] if None in con_dinero else [])
    suma = lambda d: sum(d.values(), Decimal(0))
    q = _consulta(p, u, concepto, lugar, orden)
    total = p.c.scalar(select(func.count()).select_from(q.subquery()))
    paginas = max(1, -(-total // POR_PAGINA))
    pagina = min(pagina, paginas)
    items = p.c.execute(q.order_by(ce.created_at.desc(), o.code, ce.concept, ce.id).limit(POR_PAGINA).offset((pagina - 1) * POR_PAGINA)).all()
    vivos = [ce.project_id == p.id, ce.void_reason.is_(None)]
    cruce = {}
    for lugar_id, nombre, e, r in p.c.execute(select(ce.location_id, ce.concept, func.sum(ce.estimated), func.coalesce(func.sum(ce.actual), 0)).where(*vivos).group_by(ce.location_id, ce.concept)):
        x = cruce.setdefault((u.cadena(lugar_id)[0].code if lugar_id else "", nombre), [Decimal(0), Decimal(0)])
        x[0] += e
        x[1] += r
    return {
        "moneda": p.fila.currency_label, "lugares": lugares,
        "total": {"asignado": numero(suma(asignado)), "previsto": numero(suma(previsto)), "usado": numero(suma(real)), "disponible": numero(suma(asignado) - suma(real)), "uso": _uso(suma(asignado), suma(real))},
        "conceptos": [{"nombre": n, "previsto": numero(e), "usado": numero(r), "cantidad": k} for n, e, r, k in p.c.execute(
            select(ce.concept, func.sum(ce.estimated), func.coalesce(func.sum(ce.actual), 0), func.count()).where(*vivos).group_by(ce.concept).order_by(func.sum(ce.estimated).desc(), ce.concept))],
        "cruce": [{"lugar": k[0], "concepto": k[1], "previsto": numero(e), "usado": numero(r)} for k, (e, r) in cruce.items()],
        "opciones": [{"id": x.code, "nombre": x.name} for x in raices],
        "filtrados": total, "pagina": pagina, "paginas": paginas,
        "items": [{"id": str(x.id), "concepto": x.concept, "orden": x.orden, "lugar": u.lugar(u.cadena(x.location_id)) if x.location_id else None, "previsto": numero(x.estimated), "usado": numero(x.actual),
                   "fecha": fecha(x.as_of), "nota": x.note, "anulado": x.void_reason} for x in items],
    }


class NuevoCosto(Estricto):
    concepto: Nombre
    previsto: Importe
    real: Importe | None = None
    orden: str | None = None
    lugar: str | None = None
    nota: Annotated[str, Field(max_length=500)] | None = None


@rutas.post("/{codigo}/costs", status_code=201)
def registrar_costo(datos: NuevoCosto, p: ConCostos):
    p.s.exigir("costs.write")
    orden_id, lugar = None, None
    if datos.orden:
        x = p.c.execute(select(o.id, o.status, t.assets.c.location_id).outerjoin(t.project_assets, t.project_assets.c.id == o.project_asset_id).outerjoin(t.assets, t.assets.c.id == t.project_assets.c.asset_id)
                        .where(o.project_id == p.id, func.lower(o.code) == datos.orden.strip().lower())).one_or_none()
        if x is None:
            raise ErrorDatos({"orden": "No existe una orden con esa clave en este proyecto."})
        if x.status == CANCELADA and datos.real is None:
            raise ErrorDatos({"orden": "Esa orden está cancelada: solo admite un costo que ya se pagó."})
        # El lugar de una orden es el de su activo: pedirlo aparte permitiría contradecirlo.
        orden_id, lugar = x.id, x.location_id
    lugar = lugar or _raiz(p, datos.lugar)
    # Un mismo concepto escrito con otras mayúsculas partiría los totales en dos.
    concepto = p.c.scalar(select(ce.concept).where(ce.project_id == p.id, func.lower(ce.concept) == datos.concepto.lower()).limit(1)) or datos.concepto
    nuevo = p.c.execute(insert(t.cost_entries).values(
        organization_id=p.s.organizacion_id, project_id=p.id, work_order_id=orden_id, location_id=lugar, concept=concepto, estimated=datos.previsto, actual=datos.real,
        currency=_moneda(p), as_of=p.corte, note=(datos.nota or "").strip() or None)).inserted_primary_key[0]
    registrar(p.s, "costo_registrado", proyecto=p.fila.code, concepto=concepto, previsto=str(datos.previsto), real=None if datos.real is None else str(datos.real), orden=datos.orden)
    return {"id": str(nuevo)}


def _costo(p: Proyecto, id_: UUID):
    """El costo, bloqueado hasta el final de la petición."""
    x = p.c.execute(select(t.cost_entries).where(ce.project_id == p.id, ce.id == id_).with_for_update()).one_or_none()
    if x is None:
        raise HTTPException(404, "No encontrado.")
    if x.void_reason:
        raise HTTPException(409, "Este costo está anulado.")
    return x


class ImporteReal(Estricto):
    real: Importe
    motivo: Motivo


@rutas.put("/{codigo}/costs/{costo}/actual")
def fijar_real(costo: UUID, datos: ImporteReal, p: ConCostos):
    p.s.exigir("costs.write")
    x = _costo(p, costo)
    p.c.execute(update(t.cost_entries).where(ce.id == x.id).values(actual=datos.real, as_of=p.corte))
    registrar(p.s, "costo_actualizado", proyecto=p.fila.code, concepto=x.concept, antes=None if x.actual is None else str(x.actual), despues=str(datos.real), motivo=datos.motivo)
    return {"id": str(x.id)}


class Anulacion(Estricto):
    motivo: Motivo


@rutas.post("/{codigo}/costs/{costo}/void")
def anular(costo: UUID, datos: Anulacion, p: ConCostos):
    p.s.exigir("costs.write")
    x = _costo(p, costo)
    p.c.execute(update(t.cost_entries).where(ce.id == x.id).values(void_reason=datos.motivo))
    registrar(p.s, "costo_anulado", proyecto=p.fila.code, concepto=x.concept, previsto=str(x.estimated), real=None if x.actual is None else str(x.actual), motivo=datos.motivo)
    return {"id": str(x.id)}


class Presupuesto(Estricto):
    lugar: str | None = None
    importe: Importe
    motivo: Motivo


@rutas.put("/{codigo}/budget")
def fijar_presupuesto(datos: Presupuesto, p: ConCostos):
    """Un solo presupuesto por lugar: se crea o se reemplaza, y la auditoría guarda el importe anterior."""
    p.s.exigir("costs.write")
    lugar = _raiz(p, datos.lugar)
    p.c.execute(select(t.projects.c.id).where(t.projects.c.id == p.id).with_for_update())  # Dos personas a la vez: la segunda ve el importe de la primera.
    x = p.c.execute(select(t.budgets).where(b.project_id == p.id, b.location_id.is_not_distinct_from(lugar))).one_or_none()
    if x:
        p.c.execute(update(t.budgets).where(b.id == x.id).values(amount=datos.importe, based_on=p.corte))
    else:
        p.c.execute(insert(t.budgets).values(organization_id=p.s.organizacion_id, project_id=p.id, location_id=lugar, amount=datos.importe, currency=_moneda(p), based_on=p.corte))
    registrar(p.s, "presupuesto_cambiado", proyecto=p.fila.code, lugar=datos.lugar or "Todo el proyecto", antes=str(x.amount) if x else None, despues=str(datos.importe), motivo=datos.motivo)
    return {"importe": numero(datos.importe)}


@rutas.get("/{codigo}/exports/costs")
def exportar(p: ConCostos, concepto: Texto = "", lugar: Texto = "", orden: Texto = ""):
    u = Ubicaciones(p)
    filas = [[x.concept, x.orden, u.lugar(u.cadena(x.location_id)) if x.location_id else None, numero(x.estimated), numero(x.actual), x.currency, x.as_of, x.note, x.void_reason]
             for x in p.c.execute(_consulta(p, u, concepto, lugar, orden).order_by(ce.created_at.desc(), o.code, ce.concept, ce.id))]
    return _csv(p, "costos", ["Concepto", "Orden", "Lugar", "Previsto", "Real", "Moneda", "Fecha", "Nota", "Anulado por"], filas, concepto=concepto, lugar=lugar, orden=orden)
