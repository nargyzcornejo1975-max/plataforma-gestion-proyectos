"""Personal y existencias: quién hace una orden, cuándo, y qué material tiene apartado.

Orden de bloqueo: activo, orden, persona, existencia. Todas las rutas lo respetan para que dos peticiones nunca se esperen mutuamente.
"""
import uuid
from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Annotated
from zoneinfo import ZoneInfo, available_timezones

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field, StringConstraints
from sqlalchemy import func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as insertar

from . import tables as t
from .errores import ErrorDatos
from .flujo import Motivo, orden_bloqueada
from .plantillas import Corto, Estricto, Nombre
from .proyectos import ConProyectos, Proyecto, Ubicaciones, con_modulo, fecha, numero
from .sesion import registrar

rutas = APIRouter(prefix="/projects")
ConPersonal, ConInventario = con_modulo("personal"), con_modulo("inventario")
CANCELADA, REALIZADA, ACTIVA, LIBERADA, USADA = "Cancelada", "Realizada", "Activa", "Liberada", "Usada"
Hora = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
Cantidad = Annotated[int, Field(ge=1, le=10**6)]
s, pe, n, r = t.assignments.c, t.people.c, t.stock_levels.c, t.stock_reservations.c


def _codigo(prefijo: str) -> str:
    return f"{prefijo}-{uuid.uuid4().hex[:8].upper()}"


# Orden y lugar ---------------------------------------------------------------------------------------------
def _orden(p: Proyecto, clave: str):
    o = p.c.execute(select(t.work_orders).where(t.work_orders.c.project_id == p.id, t.work_orders.c.code == clave)).one_or_none()
    if o is None:
        raise HTTPException(404, "No encontrado.")
    return o


def _abierta(p: Proyecto, clave: str):
    """La orden, bloqueada hasta el final de la petición."""
    o, _ = orden_bloqueada(p, clave)
    if o.closed_on:
        raise HTTPException(409, "La orden está cerrada.")
    return o


def _cadena(p: Proyecto, orden) -> list:
    """Ubicaciones del activo de la orden, de la mayor a la menor. Vacía si la orden no tiene activo."""
    lugar = p.c.scalar(select(t.assets.c.location_id).join(t.project_assets, t.project_assets.c.asset_id == t.assets.c.id).where(t.project_assets.c.id == orden.project_asset_id)) if orden.project_asset_id else None
    return Ubicaciones(p).cadena(lugar)


def _zona(p: Proyecto, cadena: list) -> str | None:
    zonas = dict(p.c.execute(select(t.locations.c.id, t.locations.c.timezone).where(t.locations.c.id.in_([u.id for u in cadena]))).all())
    return next((zonas[u.id] for u in reversed(cadena) if zonas[u.id]), None)


def _raices(p: Proyecto) -> dict:
    """Ubicación raíz de cada ubicación: en el piloto, su país."""
    u = Ubicaciones(p)
    return {i: u.cadena(i)[0].id for i in u.todas}


# Agenda ----------------------------------------------------------------------------------------------------
def _horario(p: Proyecto, dia: date, inicio: str, fin: str, zona: str | None) -> tuple[datetime, datetime]:
    errores = {}
    if dia < p.corte:
        errores["dia"] = f"La fecha no puede ser anterior al {fecha(p.corte)}, la fecha del proyecto."
    if fin <= inicio:
        errores["fin"] = "La hora final debe ser posterior a la inicial."
    if zona not in available_timezones():
        errores["zona"] = "Elige la zona horaria del lugar."
    if errores:
        raise ErrorDatos(errores)
    return tuple(datetime.combine(dia, time.fromisoformat(h), ZoneInfo(zona)) for h in (inicio, fin))


def _carga(p: Proyecto, ini: datetime, fin: datetime):
    """Por persona: horas ya ocupadas ese día y si alguna visita choca con el horario."""
    dia = ini.replace(hour=0, minute=0)
    horas, choca = Counter(), set()
    siguiente = datetime.combine(ini.date() + timedelta(days=1), time(), ini.tzinfo)
    # Los horarios se guardan con instante absoluto: dos visitas en zonas distintas se comparan bien.
    for persona, a, b in p.c.execute(select(s.person_id, s.starts_at, s.ends_at).where(s.organization_id == p.s.organizacion_id, s.status != CANCELADA, s.ends_at > dia, s.starts_at < siguiente)):
        horas[persona] += (min(b, siguiente) - max(a, dia)) / timedelta(hours=1)
        if a < fin and b > ini:
            choca.add(persona)
    return horas, choca


def _avisos(p: Proyecto, persona, dia: date, cadena: list, raices: dict) -> list[str]:
    """Cosas que conviene revisar, pero que no impiden asignar."""
    avisos = ["Es fin de semana."] if dia.weekday() >= 5 else []
    if dia > p.fila.ends_on:
        avisos.append("La fecha es posterior al fin del proyecto.")
    if cadena and persona.base_location_id and raices.get(persona.base_location_id) != cadena[0].id:
        avisos.append(f"Su base está fuera de {cadena[0].name}.")
    k = t.person_skills.c
    avisos += [f"{x.skill}: venció el {fecha(x.valid_until)}." for x in p.c.execute(select(t.person_skills).where(k.person_id == persona.id, k.valid_until < dia).order_by(k.skill))]
    return avisos


def _sincronizar(p: Proyecto, orden) -> None:
    """La fecha y el estado de la orden salen de sus visitas pendientes."""
    previsto = p.config.estado_programado
    visita = p.c.execute(select(s.starts_at, s.timezone).where(s.work_order_id == orden.id, s.status == previsto).order_by(s.starts_at).limit(1)).one_or_none()
    p.c.execute(update(t.work_orders).where(t.work_orders.c.id == orden.id).values(
        scheduled_on=visita.starts_at.astimezone(ZoneInfo(visita.timezone)).date() if visita else None, status=previsto if visita else "Pendiente"))


@rutas.get("/{codigo}/orders/{orden}/people")
def disponibles(p: ConPersonal, orden: str, dia: date, inicio: Hora, fin: Hora, zona: Annotated[str | None, Query(max_length=60)] = None):
    """Personal activo con su disponibilidad en un horario. No dice qué otro trabajo la ocupa."""
    cadena = _cadena(p, _orden(p, orden))
    ini, hasta = _horario(p, dia, inicio, fin, _zona(p, cadena) or zona)
    horas, choca = _carga(p, ini, hasta)
    raices, duracion, items = _raices(p), (hasta - ini) / timedelta(hours=1), []
    for x in p.c.execute(select(t.people).where(pe.organization_id == p.s.organizacion_id, pe.active).order_by(pe.name, pe.code)).all():
        impide = "Ocupada en ese horario" if x.id in choca else f"Supera sus {numero(x.max_hours_day)} horas del día" if horas[x.id] + duracion > float(x.max_hours_day) else None
        cerca = not cadena or raices.get(x.base_location_id) == cadena[0].id
        items.append({"id": x.code, "nombre": x.name, "impide": impide, "avisos": _avisos(p, x, dia, cadena, raices), "cerca": cerca})
    return {"items": sorted(items, key=lambda i: (i["impide"] is not None, not i["cerca"]))}


class NuevaVisita(Estricto):
    persona: str
    dia: date
    inicio: Hora
    fin: Hora
    zona: str | None = None


@rutas.post("/{codigo}/orders/{orden}/assignments", status_code=201)
def asignar(orden: str, datos: NuevaVisita, p: ConPersonal):
    p.s.exigir("schedule.write")
    o = _abierta(p, orden)
    cadena = _cadena(p, o)
    zona = _zona(p, cadena) or datos.zona
    ini, fin = _horario(p, datos.dia, datos.inicio, datos.fin, zona)
    # El bloqueo ordena las peticiones sobre la misma persona: la segunda ya ve las horas que sumó la primera.
    x = p.c.execute(select(t.people).where(pe.organization_id == p.s.organizacion_id, pe.code == datos.persona).with_for_update()).one_or_none()
    if x is None or not x.active:
        raise ErrorDatos({"persona": "Elige una persona activa."})
    horas, choca = _carga(p, ini, fin)
    # Si el horario choca, quien lo rechaza es la base (`ex_assignments_solape`), aunque otra ruta olvidara el bloqueo.
    if x.id not in choca and horas[x.id] + (fin - ini) / timedelta(hours=1) > float(x.max_hours_day):
        raise HTTPException(409, f"{x.name} superaría sus {numero(x.max_hours_day)} horas de ese día.")
    codigo = _codigo("AS")
    p.c.execute(insert(t.assignments).values(
        organization_id=p.s.organizacion_id, work_order_id=o.id, person_id=x.id, code=codigo, starts_at=ini, ends_at=fin, timezone=zona, status=p.config.estado_programado, created_by=p.s.usuario_id))
    _sincronizar(p, o)
    registrar(p.s, "persona_asignada", proyecto=p.fila.code, orden=orden, asignacion=codigo, persona=x.code, inicio=ini.isoformat(), fin=fin.isoformat())
    return {"id": codigo, "avisos": _avisos(p, x, datos.dia, cadena, _raices(p))}


class ConMotivo(Estricto):
    motivo: Motivo


def _cancelar_visitas(p: Proyecto, o, motivo: str, codigo: str | None = None) -> int:
    q = update(t.assignments).where(s.work_order_id == o.id, s.status == p.config.estado_programado)
    hechas = p.c.execute((q.where(s.code == codigo) if codigo else q).values(status=CANCELADA, cancelled_by=p.s.usuario_id, reason=motivo)).rowcount
    if hechas:
        _sincronizar(p, o)
    return hechas


@rutas.post("/{codigo}/orders/{orden}/assignments/{asignacion}/cancel")
def cancelar_visita(orden: str, asignacion: str, datos: ConMotivo, p: ConPersonal):
    p.s.exigir("schedule.write")
    if not _cancelar_visitas(p, _abierta(p, orden), datos.motivo, asignacion):
        raise HTTPException(409, "Esta visita ya no se puede cancelar.")
    registrar(p.s, "asignacion_cancelada", proyecto=p.fila.code, orden=orden, asignacion=asignacion, motivo=datos.motivo)
    return {"id": asignacion}


@rutas.post("/{codigo}/orders/{orden}/assignments/{asignacion}/done")
def visita_realizada(orden: str, asignacion: str, p: ConPersonal):
    p.s.exigir("orders.write")
    o = _abierta(p, orden)
    if not p.c.execute(update(t.assignments).where(s.work_order_id == o.id, s.code == asignacion, s.status == p.config.estado_programado).values(status=REALIZADA)).rowcount:
        raise HTTPException(409, "Esta visita ya no está pendiente.")
    _sincronizar(p, o)
    registrar(p.s, "visita_realizada", proyecto=p.fila.code, orden=orden, asignacion=asignacion)
    return {"id": asignacion}


# Existencias -----------------------------------------------------------------------------------------------
def _mover(p: Proyecto, nivel_id, tipo: str, motivo: str, fisico: int = 0, apartado: int = 0, reserva_id=None, orden_id=None):
    """Único lugar que cambia una existencia. La condición va en el propio UPDATE: si ya no alcanza, no toca ninguna fila."""
    nivel = p.c.execute(update(t.stock_levels).where(
        n.id == nivel_id, n.organization_id == p.s.organizacion_id, n.reserved + apartado >= 0, n.on_hand + fisico >= n.reserved + apartado,
    ).values(on_hand=n.on_hand + fisico, reserved=n.reserved + apartado).returning(n.on_hand, n.reserved)).one_or_none()
    if nivel is None:
        quedan = p.c.scalar(select(n.available).where(n.id == nivel_id))
        raise HTTPException(409, f"No alcanza: {'queda' if quedan == 1 else 'quedan'} {quedan} disponible{'' if quedan == 1 else 's'}." if quedan else "Ya no queda ninguna unidad disponible.")
    _anotar(p, nivel_id, tipo, motivo, fisico or apartado, nivel, reserva_id, orden_id)


def _anotar(p: Proyecto, nivel_id, tipo: str, motivo: str, cantidad: int, saldo, reserva_id=None, orden_id=None) -> None:
    p.c.execute(insert(t.stock_movements).values(
        organization_id=p.s.organizacion_id, stock_level_id=nivel_id, reservation_id=reserva_id, work_order_id=orden_id, kind=tipo, quantity=cantidad, on_hand_after=saldo.on_hand, reserved_after=saldo.reserved,
        occurred_on=p.corte, reason=motivo, user_id=p.s.usuario_id))


def _niveles(p: Proyecto, filtro=True):
    """Existencias con lo apartado que todavía no está a nombre de ninguna orden."""
    con_orden = select(func.coalesce(func.sum(r.quantity), 0)).where(r.stock_level_id == n.id, r.status == ACTIVA).correlate(t.stock_levels).scalar_subquery()
    return p.c.execute(select(t.stock_levels, t.stock_items.c.code, t.stock_items.c.name, t.stock_items.c.category, t.locations.c.name.label("lugar"), t.locations.c.code.label("lugar_id"), (n.reserved - con_orden).label("sin_orden"))
                       .join(t.stock_items, t.stock_items.c.id == n.stock_item_id).join(t.locations, t.locations.c.id == n.location_id)
                       .where(n.organization_id == p.s.organizacion_id, filtro).order_by(t.stock_items.c.code, t.locations.c.name)).all()


def _a_mano(cadena: list):
    """Una orden usa el material guardado donde está su activo o en un lugar que lo contiene. Sin activo, cualquiera."""
    return n.location_id.in_([u.id for u in cadena]) if cadena else True


class NuevaReserva(Estricto):
    material: uuid.UUID
    cantidad: Cantidad
    ya_apartada: bool = False


@rutas.post("/{codigo}/orders/{orden}/reservations", status_code=201)
def reservar(orden: str, datos: NuevaReserva, p: ConInventario):
    p.s.exigir("stock.reserve")
    o = _abierta(p, orden)
    nivel = p.c.execute(select(t.stock_levels).where(n.id == datos.material, n.organization_id == p.s.organizacion_id, _a_mano(_cadena(p, o))).with_for_update()).one_or_none()
    if nivel is None:
        raise ErrorDatos({"material": "Elige un material disponible para esta orden."})
    if p.c.scalar(select(r.id).where(r.stock_level_id == nivel.id, r.work_order_id == o.id, r.status == ACTIVA)):
        raise HTTPException(409, "Esta orden ya tiene una reserva de ese material. Libérala para cambiar la cantidad.")
    codigo = _codigo("RS")
    sin_orden = _niveles(p, n.id == nivel.id)[0].sin_orden
    reserva = p.c.execute(insert(t.stock_reservations).values(
        organization_id=p.s.organizacion_id, stock_level_id=nivel.id, work_order_id=o.id, code=codigo, quantity=datos.cantidad, status=ACTIVA, created_by=p.s.usuario_id)).inserted_primary_key[0]
    if datos.ya_apartada:
        # Estas unidades ya restan del disponible. Solo se les pone la orden que faltaba.
        if datos.cantidad > sin_orden:
            raise HTTPException(409, f"Solo hay {max(sin_orden, 0)} unidades apartadas sin orden.")
        _anotar(p, nivel.id, "Asignación a orden", f"Orden {orden}", datos.cantidad, nivel, reserva, o.id)
    else:
        _mover(p, nivel.id, "Reserva", f"Orden {orden}", apartado=datos.cantidad, reserva_id=reserva, orden_id=o.id)
    registrar(p.s, "material_reservado", proyecto=p.fila.code, orden=orden, reserva=codigo, cantidad=datos.cantidad, ya_apartada=datos.ya_apartada)
    return {"id": codigo}


def _liberar(p: Proyecto, o, motivo: str, codigo: str | None = None) -> int:
    q = select(t.stock_reservations).where(r.work_order_id == o.id, r.status == ACTIVA).order_by(r.stock_level_id)
    filas = p.c.execute(q.where(r.code == codigo) if codigo else q).all()
    for x in filas:
        p.c.execute(update(t.stock_reservations).where(r.id == x.id).values(status=LIBERADA, released_by=p.s.usuario_id, reason=motivo))
        _mover(p, x.stock_level_id, "Liberación", motivo, apartado=-x.quantity, reserva_id=x.id, orden_id=o.id)
    return len(filas)


def consumir(p: Proyecto, o) -> int:
    """Al cerrar, el material reservado sale del almacén: baja lo físico y lo apartado a la vez."""
    filas = p.c.execute(select(t.stock_reservations).where(r.work_order_id == o.id, r.status == ACTIVA).order_by(r.stock_level_id)).all()
    for x in filas:
        p.c.execute(update(t.stock_reservations).where(r.id == x.id).values(status=USADA))
        _mover(p, x.stock_level_id, "Salida", f"Orden {o.code} cerrada", fisico=-x.quantity, apartado=-x.quantity, reserva_id=x.id, orden_id=o.id)
    return sum(x.quantity for x in filas)


@rutas.post("/{codigo}/orders/{orden}/reservations/{reserva}/release")
def liberar(orden: str, reserva: str, datos: ConMotivo, p: ConInventario):
    p.s.exigir("stock.reserve")
    if not _liberar(p, _abierta(p, orden), datos.motivo, reserva):
        raise HTTPException(409, "Esta reserva ya no está activa.")
    registrar(p.s, "reserva_liberada", proyecto=p.fila.code, orden=orden, reserva=reserva, motivo=datos.motivo)
    return {"id": reserva}


# Orden -----------------------------------------------------------------------------------------------------
@rutas.get("/{codigo}/orders/{orden}/resources")
def recursos(p: ConProyectos, orden: str):
    o = _orden(p, orden)
    cadena, usa = _cadena(p, o), {m: m in p.fila.modules for m in ("personal", "inventario")}
    visitas, reservas, materiales = [], [], []
    if usa["personal"]:
        for x in p.c.execute(select(t.assignments, pe.code.label("persona"), pe.name).join(t.people, pe.id == s.person_id).where(s.work_order_id == o.id).order_by(s.starts_at, s.created_at)):
            ini, fin = (h.astimezone(ZoneInfo(x.timezone)) for h in (x.starts_at, x.ends_at))
            visitas.append({"id": x.code, "persona": x.persona, "nombre": x.name, "fecha": fecha(ini.date()), "horario": f"{ini:%H:%M} a {fin:%H:%M}", "estado": x.status, "pendiente": x.status == p.config.estado_programado, "motivo": x.reason})
    if usa["inventario"]:
        propio = p.c.scalar(select(t.asset_models.c.stock_item_id).join(t.assets, t.assets.c.asset_model_id == t.asset_models.c.id).join(t.project_assets, t.project_assets.c.asset_id == t.assets.c.id).where(t.project_assets.c.id == o.project_asset_id)) if o.project_asset_id else None
        q = select(t.stock_reservations, t.stock_items.c.name, t.locations.c.name.label("lugar")).join(t.stock_levels, n.id == r.stock_level_id).join(t.stock_items, t.stock_items.c.id == n.stock_item_id).join(t.locations, t.locations.c.id == n.location_id)
        reservas = [{"id": x.code, "nombre": x.name, "lugar": x.lugar, "cantidad": x.quantity, "estado": {ACTIVA: "Reservado", LIBERADA: "Liberado", USADA: "Usado"}[x.status], "activa": x.status == ACTIVA, "motivo": x.reason} for x in p.c.execute(q.where(r.work_order_id == o.id).order_by(r.created_at))]
        materiales = sorted(({"id": str(x.id), "nombre": x.name, "lugar": x.lugar, "disponible": x.available, "sinOrden": max(x.sin_orden, 0), "sugerido": x.stock_item_id == propio} for x in _niveles(p, _a_mano(cadena))), key=lambda m: not m["sugerido"])
    return {"cerrada": o.closed_on is not None, "cancelada": o.status == CANCELADA, "usa": usa, "zona": _zona(p, cadena), "desde": p.corte.isoformat(), "visitas": visitas, "reservas": reservas, "materiales": materiales}


@rutas.post("/{codigo}/orders/{orden}/cancel")
def cancelar_orden(orden: str, datos: ConMotivo, p: ConProyectos):
    """Cancela la orden con sus visitas pendientes y devuelve el material. El activo conserva su fase y puede abrir otra orden."""
    p.s.exigir("schedule.write")
    o = _abierta(p, orden)
    visitas, reservas = _cancelar_visitas(p, o, datos.motivo), _liberar(p, o, datos.motivo)
    p.c.execute(update(t.work_orders).where(t.work_orders.c.id == o.id).values(status=CANCELADA, closed_on=p.corte, scheduled_on=None))
    p.c.execute(insert(t.state_events).values(
        organization_id=p.s.organizacion_id, work_order_id=o.id, state_id=o.state_id, code=f"FH-{uuid.uuid4().hex[:12].upper()}", status=CANCELADA, occurred_on=p.corte, actor_role=p.s.rol, actor_id=p.s.usuario_id, reason=datos.motivo))
    registrar(p.s, "orden_cancelada", proyecto=p.fila.code, orden=orden, motivo=datos.motivo, visitas=visitas, reservas=reservas)
    return {"id": orden, "visitas": visitas, "reservas": reservas}


# Catálogos de la organización ------------------------------------------------------------------------------
@rutas.get("/{codigo}/people")
def personal(p: ConPersonal):
    k, u = t.person_skills.c, Ubicaciones(p)
    competencias, pendientes = {}, dict(p.c.execute(select(s.person_id, func.count()).where(s.organization_id == p.s.organizacion_id, s.status == p.config.estado_programado).group_by(s.person_id)).all())
    for x in p.c.execute(select(t.person_skills).where(k.organization_id == p.s.organizacion_id).order_by(k.skill)):
        competencias.setdefault(x.person_id, []).append({"nombre": x.skill, "vence": fecha(x.valid_until) if x.valid_until else None, "vigente": x.valid_until is None or x.valid_until >= p.corte})
    filas = p.c.execute(select(t.people).where(pe.organization_id == p.s.organizacion_id).order_by(pe.name, pe.code)).all()
    # Una base se elige entre los lugares amplios, no entre cada puesto de trabajo.
    bases = [{"id": x.code, "nombre": ", ".join(y.name for y in reversed(u.cadena(i)))} for i, x in u.todas.items() if len(u.cadena(i)) <= 2]
    return {"items": [{"id": x.code, "nombre": x.name, "nivel": x.level, "activa": x.active, "horas": numero(x.max_hours_day), "base": ", ".join(y.name for y in reversed(u.cadena(x.base_location_id))) or None,
                       "competencias": competencias.get(x.id, []), "visitas": pendientes.get(x.id, 0)} for x in filas], "bases": sorted(bases, key=lambda b: b["nombre"])}


class NuevaPersona(Estricto):
    nombre: Nombre
    nivel: Corto
    horas: Annotated[Decimal, Field(gt=0, le=24, max_digits=4, decimal_places=2)]
    base: str | None = None


def _lugar(p: Proyecto, clave: str, campo: str):
    lugar = p.c.execute(select(t.locations).where(t.locations.c.organization_id == p.s.organizacion_id, t.locations.c.code == clave)).one_or_none()
    if lugar is None:
        raise ErrorDatos({campo: "Elige un lugar de la lista."})
    return lugar


@rutas.post("/{codigo}/people", status_code=201)
def registrar_persona(datos: NuevaPersona, p: ConPersonal):
    p.s.exigir("people.write")
    codigo = _codigo("PER")
    p.c.execute(insert(t.people).values(
        organization_id=p.s.organizacion_id, code=codigo, name=datos.nombre, level=datos.nivel, active=True, max_hours_day=datos.horas, base_location_id=_lugar(p, datos.base, "base").id if datos.base else None))
    registrar(p.s, "persona_registrada", persona=codigo)
    return {"id": codigo}


@rutas.get("/{codigo}/stock")
def inventario(p: ConInventario):
    m, i = t.stock_movements.c, t.stock_items.c
    movimientos = p.c.execute(
        select(t.stock_movements, i.name, t.locations.c.name.label("lugar"), t.users.c.name.label("por")).join(t.stock_levels, n.id == m.stock_level_id).join(t.stock_items, i.id == n.stock_item_id)
        .join(t.locations, t.locations.c.id == n.location_id).join(t.users, t.users.c.id == m.user_id).where(m.organization_id == p.s.organizacion_id).order_by(m.created_at.desc()).limit(20)).all()
    lugares = p.c.execute(select(t.locations.c.code, t.locations.c.name).where(t.locations.c.organization_id == p.s.organizacion_id, t.locations.c.parent_id.is_(None)).order_by(t.locations.c.name)).all()
    articulos = p.c.execute(select(i.code, i.name).where(i.organization_id == p.s.organizacion_id).order_by(i.name)).all()
    return {
        "items": [{"id": str(x.id), "clave": x.code, "lugarId": x.lugar_id, "articulo": x.name, "categoria": x.category, "lugar": x.lugar, "fisico": x.on_hand, "apartado": x.reserved, "sinOrden": max(x.sin_orden, 0), "disponible": x.available, "bajo": x.available <= p.config.existencia_minima} for x in _niveles(p)],
        "minimo": p.config.existencia_minima, "lugares": [{"id": x.code, "nombre": x.name} for x in lugares], "articulos": [{"id": x.code, "nombre": x.name} for x in articulos],
        "movimientos": [{"id": str(x.id), "tipo": x.kind, "articulo": x.name, "lugar": x.lugar, "cantidad": x.quantity, "disponible": x.on_hand_after - x.reserved_after, "por": x.por, "fecha": fecha(x.occurred_on), "motivo": x.reason} for x in movimientos],
    }


class ArticuloNuevo(Estricto):
    nombre: Nombre
    categoria: Corto
    costo: Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=2)]
    moneda: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{3}$")]


class Entrada(Estricto):
    articulo: str | None = None
    nuevo: ArticuloNuevo | None = None
    lugar: str
    cantidad: Cantidad
    motivo: Motivo


@rutas.post("/{codigo}/stock-entries", status_code=201)
def entrada(datos: Entrada, p: ConInventario):
    """Suma unidades. Si el artículo o su existencia en ese lugar no existen, los crea."""
    p.s.exigir("stock.write")
    org, i = p.s.organizacion_id, t.stock_items.c
    lugar = _lugar(p, datos.lugar, "lugar")
    if datos.nuevo:
        x = datos.nuevo
        if p.c.scalar(select(i.id).where(i.organization_id == org, func.lower(i.name) == x.nombre.lower())):
            raise ErrorDatos({"nuevo.nombre": "Ya existe un artículo con ese nombre. Elígelo en la lista."})
        articulo = p.c.execute(insert(t.stock_items).values(organization_id=org, code=_codigo("ART"), name=x.nombre, category=x.categoria, unit_cost=x.costo, currency=x.moneda)).inserted_primary_key[0]
    else:
        articulo = p.c.scalar(select(i.id).where(i.organization_id == org, i.code == datos.articulo))
        if articulo is None:
            raise ErrorDatos({"articulo": "Elige un artículo de la lista."})
    # Dos primeras entradas a la vez: la segunda espera y usa la fila que creó la primera.
    p.c.execute(insertar(t.stock_levels).values(id=uuid.uuid4(), organization_id=org, location_id=lugar.id, stock_item_id=articulo, on_hand=0, reserved=0, as_of=p.corte).on_conflict_do_nothing())
    _mover(p, p.c.scalar(select(n.id).where(n.location_id == lugar.id, n.stock_item_id == articulo)), "Entrada", datos.motivo, fisico=datos.cantidad)
    registrar(p.s, "existencia_agregada", articulo=str(articulo), lugar=datos.lugar, cantidad=datos.cantidad, motivo=datos.motivo)
    return {"cantidad": datos.cantidad}
