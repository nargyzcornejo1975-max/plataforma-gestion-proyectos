"""Evaluar un activo, aprobar la evaluación, autorizar la intervención y mover su orden de fase.

La fecha de cada movimiento es la del proyecto (`corte`); `created_at` guarda además el instante real.
"""
import re
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import StringConstraints
from sqlalchemy import func, insert, select, update

from . import tables as t
from .constructor import leer_campos
from .errores import ErrorDatos
from .plantillas import Estricto, Nombre, validar_atributos
from .proyectos import ConActivos, ConProyectos, Proyecto, fecha
from .registro import Atributos
from .sesion import registrar

rutas = APIRouter(prefix="/projects")
Motivo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
SIN_DECISION = "Pendiente"
w, e = t.workflows.c, t.workflow_states.c


# Fases -----------------------------------------------------------------------------------------------------
def _fase(p: Proyecto, filtro):
    return p.c.execute(select(t.workflow_states, w.name.label("flujo"), w.asset_status, w.replaces_asset).join(t.workflows, w.id == e.workflow_id)
                       .where(w.template_version_id == p.fila.template_version_id, filtro).order_by(e.position).limit(1)).one_or_none()


def fase_de(p: Proyecto, estado_id):
    return _fase(p, e.id == estado_id)


def _flujos(p: Proyecto) -> dict[str, int]:
    """Flujos de la plantilla del proyecto, cada uno con su número de fases."""
    return dict(p.c.execute(select(w.name, func.count()).join(t.workflow_states, e.workflow_id == w.id).where(w.template_version_id == p.fila.template_version_id).group_by(w.name, w.position).order_by(w.position)).all())


def _mover(p: Proyecto, alcance, orden, destino, motivo: str) -> None:
    """Cambia la fase de la orden y del activo y agrega el hecho al historial. El llamador ya bloqueó las filas."""
    if orden:
        p.c.execute(update(t.work_orders).where(t.work_orders.c.id == orden.id).values(workflow_id=destino.workflow_id, state_id=destino.id))
        anotar_fase(p, orden.id, destino.id, motivo, orden.state_id)
    if alcance:
        p.c.execute(update(t.project_assets).where(t.project_assets.c.id == alcance.id).values(state_id=destino.id, status=p.estado_en(destino, alcance.status)))


def anotar_fase(p: Proyecto, orden_id, fase_id, motivo: str, desde_id=None, estado: str = "En curso") -> None:
    p.c.execute(insert(t.state_events).values(
        organization_id=p.s.organizacion_id, work_order_id=orden_id, state_id=fase_id, from_state_id=desde_id, code=f"FH-{uuid.uuid4().hex[:12].upper()}", status=estado,
        occurred_on=p.corte, actor_role=p.s.rol, actor_id=p.s.usuario_id, reason=motivo))


# Filas bloqueadas ------------------------------------------------------------------------------------------
# Siempre en el mismo orden, primero el activo y después la orden: así dos peticiones nunca se esperan mutuamente.
def _alcance(p: Proyecto, filtro):
    return p.c.execute(select(t.project_assets).where(t.project_assets.c.project_id == p.id, filtro).with_for_update()).one_or_none()


def _activo(p: Proyecto, clave: str):
    fila = _alcance(p, t.project_assets.c.asset_id.in_(select(t.assets.c.id).where(t.assets.c.organization_id == p.s.organizacion_id, t.assets.c.code == clave)))
    if fila is None:
        raise HTTPException(404, "No encontrado.")
    return fila


def orden_bloqueada(p: Proyecto, clave: str):
    o = t.work_orders.c
    previa = p.c.execute(select(o.id, o.project_asset_id).where(o.project_id == p.id, o.code == clave)).one_or_none()
    if previa is None:
        raise HTTPException(404, "No encontrado.")
    alcance = _alcance(p, t.project_assets.c.id == previa.project_asset_id) if previa.project_asset_id else None
    return p.c.execute(select(t.work_orders).where(o.id == previa.id).with_for_update()).one(), alcance


def _abierta(p: Proyecto, alcance):
    o = t.work_orders.c
    return p.c.execute(select(t.work_orders).where(o.project_asset_id == alcance.id, o.closed_on.is_(None)).with_for_update()).one_or_none()


def _pendiente_de_cerrar(p: Proyecto, alcance) -> None:
    if alcance.status in p.config.terminados:
        raise HTTPException(409, "El trabajo de este activo ya terminó en el proyecto.")


# Evaluación ------------------------------------------------------------------------------------------------
def _version(v) -> tuple[int, ...] | None:
    """«2.10» → (2, 10). Comparar como texto diría que 2.10 es menor que 2.9."""
    return tuple(map(int, str(v).split("."))) if re.fullmatch(r"\d{1,9}(\.\d{1,9}){0,4}", str(v)) else None


def recomendar(p: Proyecto, activo, inspeccion: bool) -> dict:
    """Aplica la regla del modelo. Si falta la regla o un dato, no recomienda nada: dice qué falta."""
    r = t.assessment_rules.c
    reglas, faltan = p.c.execute(select(t.assessment_rules).where(r.asset_model_id == activo.asset_model_id).order_by(r.code)).all(), []
    if len(reglas) != 1:
        return {"regla": None, "decision": None, "faltan": ["No hay una regla para este modelo." if not reglas else "Este modelo tiene más de una regla."]}
    regla, nombres = reglas[0], {c.clave: c.etiqueta for c in leer_campos(p.c, p.fila.template_version_id, "asset")}
    if regla.decision not in _flujos(p):
        faltan.append("La regla no indica un flujo de este proyecto.")
    for c in regla.conditions:
        nombre, valor = nombres.get(c["campo"], c["campo"]), activo.attributes.get(c["campo"])
        if valor in (None, ""):
            faltan.append(f"Falta el dato {nombre}.")
        elif (v := _version(valor)) is None:
            faltan.append(f"{nombre}: «{valor}» no se puede comparar con {c['minimo']}.")
        elif v < _version(c["minimo"]):
            faltan.append(f"{nombre} {valor} es menor que el mínimo, {c['minimo']}.")
    if regla.requires_inspection and not inspeccion:
        faltan.append("Falta confirmar la inspección.")
    return {"regla": regla, "decision": None if faltan else regla.decision, "faltan": faltan}


def _ultima(p: Proyecto, activo_id):
    """Evaluación más reciente con su aprobación. Las que traen una decisión de flujo son las que cuentan para avanzar."""
    a, ap = t.assessments.c, t.approvals.c
    return p.c.execute(select(t.assessments, ap.id.label("aprobacion_id"), ap.approved).outerjoin(t.approvals, ap.assessment_id == a.id).where(a.asset_id == activo_id)
                       .order_by(a.assessed_on.desc().nulls_last(), a.created_at.desc(), a.code.desc()).limit(1)).one_or_none()


def _por_decidir(p: Proyecto, u) -> bool:
    return u is not None and u.approved is None and u.decision in _flujos(p)


def _ver_activo(p: Proyecto, alcance_activo):
    return p.c.execute(select(t.assets).where(t.assets.c.id == alcance_activo)).one()


class NuevaEvaluacion(Estricto):
    inspeccion: bool = False
    motivo: Motivo
    decision: Nombre | None = None


@rutas.get("/{codigo}/assets/{activo}/assessment")
def ver_evaluacion(p: ConActivos, activo: str):
    alcance = p.c.execute(select(t.project_assets, t.assets.c.code.label("clave")).join(t.assets, t.assets.c.id == t.project_assets.c.asset_id)
                          .where(t.project_assets.c.project_id == p.id, t.assets.c.code == activo)).one_or_none()
    if alcance is None:
        raise HTTPException(404, "No encontrado.")
    a, ap, hizo, decidio = t.assessments.c, t.approvals.c, t.users.alias("hizo"), t.users.alias("decidio")
    filas = p.c.execute(
        select(t.assessments, ap.approved, ap.status.label("aprobacion"), ap.reason.label("respuesta"), ap.approver_role, hizo.c.name.label("por"), decidio.c.name.label("decidio"))
        .outerjoin(t.approvals, ap.assessment_id == a.id).outerjoin(hizo, hizo.c.id == a.assessed_by).outerjoin(decidio, decidio.c.id == ap.approved_by)
        .where(a.asset_id == alcance.asset_id).order_by(a.assessed_on.desc().nulls_last(), a.created_at.desc(), a.code.desc())).all()
    r, flujos, ultima = recomendar(p, _ver_activo(p, alcance.asset_id), True), _flujos(p), _ultima(p, alcance.asset_id)
    regla, espera = r["regla"], _por_decidir(p, ultima)
    terminado = alcance.status in p.config.terminados
    return {
        "evaluable": not terminado and not espera, "porDecidir": ultima.code if espera and not terminado else None, "propia": espera and ultima.assessed_by == p.s.usuario_id,
        "recomendacion": r["decision"], "faltan": r["faltan"], "pideInspeccion": bool(regla and regla.requires_inspection),
        "regla": {"resultado": regla.result, "fuente": regla.source, "ficticia": regla.fictional} if regla else None,
        # Un flujo de una sola fase es una espera, no una decisión.
        "decisiones": [n for n, fases in flujos.items() if fases > 1 or n == r["decision"]],
        "evaluaciones": [{"id": x.code, "decision": x.decision, "motivo": x.reason, "fecha": fecha(x.assessed_on), "por": x.por, "faltan": x.detail.get("faltan", []),
                          "aprobacion": x.aprobacion, "decidio": x.decidio or (x.approver_role if x.approved is not None else None), "respuesta": x.respuesta} for x in filas],
    }


@rutas.post("/{codigo}/assets/{activo}/assessments", status_code=201)
def evaluar(activo: str, datos: NuevaEvaluacion, p: ConActivos):
    p.s.exigir("assessments.write")
    alcance = _activo(p, activo)
    _pendiente_de_cerrar(p, alcance)
    if _por_decidir(p, _ultima(p, alcance.asset_id)):
        raise HTTPException(409, "Ya hay una evaluación en espera de aprobación.")
    r = recomendar(p, _ver_activo(p, alcance.asset_id), datos.inspeccion)
    if datos.decision and datos.decision not in _flujos(p):
        raise ErrorDatos({"decision": "Esa decisión no existe en el proyecto."})
    # Sin regla o sin dato queda pendiente, aunque la persona proponga una decisión.
    decision, codigo, org = SIN_DECISION if r["faltan"] else datos.decision or r["decision"], f"EV-{uuid.uuid4().hex[:8].upper()}", p.s.organizacion_id
    detalle = {"faltan": r["faltan"], "recomendacion": r["decision"], "inspeccion": datos.inspeccion}
    nueva = p.c.execute(insert(t.assessments).values(
        organization_id=org, asset_id=alcance.asset_id, rule_id=r["regla"].id if r["regla"] else None, code=codigo, assessed_on=p.corte, decision=decision,
        reason=datos.motivo, assessed_by=p.s.usuario_id, detail=detalle)).inserted_primary_key[0]
    if not r["faltan"]:
        p.c.execute(insert(t.approvals).values(organization_id=org, assessment_id=nueva, status=SIN_DECISION, approver_role="", requested_by=p.s.usuario_id))
    registrar(p.s, "activo_evaluado", proyecto=p.fila.code, activo=activo, evaluacion=codigo, decision=decision, **detalle)
    return {"id": codigo, "decision": decision, "faltan": r["faltan"]}


class Respuesta(Estricto):
    aprobar: bool
    motivo: Motivo


@rutas.post("/{codigo}/assets/{activo}/assessments/{evaluacion}/approval")
def decidir(activo: str, evaluacion: str, datos: Respuesta, p: ConActivos):
    p.s.exigir("assessments.approve")
    alcance = _activo(p, activo)
    _pendiente_de_cerrar(p, alcance)
    u = _ultima(p, alcance.asset_id)
    if u is None or u.code != evaluacion or not _por_decidir(p, u):
        raise HTTPException(409, "Esta evaluación ya no espera una decisión.")
    if u.assessed_by == p.s.usuario_id:
        raise HTTPException(403, "No puedes aprobar tu propia evaluación. Debe hacerlo otra persona.")
    ap = t.approvals
    valores = {"approved": datos.aprobar, "status": "Aprobada" if datos.aprobar else "Rechazada", "approver_role": p.s.rol, "approved_by": p.s.usuario_id, "requested_by": u.assessed_by,
               "reason": datos.motivo, "decided_on": p.corte}
    if u.aprobacion_id:
        p.c.execute(update(ap).where(ap.c.id == u.aprobacion_id).values(**valores))
    else:
        p.c.execute(insert(ap).values(organization_id=p.s.organizacion_id, assessment_id=u.id, **valores))
    if datos.aprobar:
        orden, destino = _abierta(p, alcance), _fase(p, w.name == u.decision)
        if orden:
            p.c.execute(update(t.work_orders).where(t.work_orders.c.id == orden.id).values(assessment_id=u.id))
        if _fase(p, e.id == alcance.state_id).workflow_id != destino.workflow_id:
            _mover(p, alcance, orden, destino, f"Evaluación aprobada: {u.decision}.")
    registrar(p.s, "evaluacion_aprobada" if datos.aprobar else "evaluacion_rechazada", proyecto=p.fila.code, activo=activo, evaluacion=evaluacion, motivo=datos.motivo)
    return {"id": evaluacion, "aprobacion": valores["status"]}


class NuevaRegla(Estricto):
    decision: Nombre
    fuente: Nombre
    inspeccion: bool = True


@rutas.post("/{codigo}/assets/{activo}/rule", status_code=201)
def definir_regla(activo: str, datos: NuevaRegla, p: ConActivos):
    """Primera regla de un modelo. Vale para todos los activos de ese modelo en la organización."""
    p.s.exigir("templates.write")
    a = _ver_activo(p, _activo(p, activo).asset_id)
    m = p.c.execute(select(t.asset_models).where(t.asset_models.c.id == a.asset_model_id).with_for_update()).one()
    if p.c.scalar(select(func.count()).select_from(t.assessment_rules).where(t.assessment_rules.c.asset_model_id == m.id)):
        raise HTTPException(409, "Este modelo ya tiene una regla.")
    if datos.decision not in _flujos(p):
        raise ErrorDatos({"decision": "Esa decisión no existe en el proyecto."})
    codigo = f"RG-{uuid.uuid4().hex[:8].upper()}"
    p.c.execute(insert(t.assessment_rules).values(
        organization_id=p.s.organizacion_id, asset_model_id=m.id, code=codigo, result=datos.decision, source=datos.fuente, fictional=False, decision=datos.decision, requires_inspection=datos.inspeccion))
    registrar(p.s, "regla_creada", proyecto=p.fila.code, modelo=m.name, regla=codigo, **datos.model_dump())
    return {"id": codigo}


# Órdenes ---------------------------------------------------------------------------------------------------
Titulo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
Prioridad = Literal["Alta", "Media", "Baja"]


class NuevaOrden(Estricto):
    """Sobre un activo o, en un proyecto que no los usa, sobre un trabajo con título propio."""
    activo: str | None = None
    titulo: Titulo | None = None
    flujo: str | None = None
    prioridad: Prioridad = "Media"
    atributos: Atributos = {}
    motivo: Motivo


class DatosOrden(Estricto):
    titulo: Titulo
    prioridad: Prioridad
    atributos: Atributos = {}


def _propios(p: Proyecto, valores: dict) -> dict:
    atributos, errores = validar_atributos(leer_campos(p.c, p.fila.template_version_id, "order"), valores)
    if errores:
        raise ErrorDatos({f"atributos.{k}": v for k, v in errores.items()})
    return atributos


def _sin_activos(p: Proyecto) -> None:
    if p.usa_activos:
        raise HTTPException(409, "En este proyecto los datos de una orden son los de su activo.")


def _insertar_orden(p: Proyecto, fase, motivo: str, activo: str | None = None, **valores) -> str:
    codigo = f"OT-{uuid.uuid4().hex[:8].upper()}"
    orden = p.c.execute(insert(t.work_orders).values(
        organization_id=p.s.organizacion_id, project_id=p.id, workflow_id=fase.workflow_id, state_id=fase.id, code=codigo, status="Pendiente", opened_on=p.corte, **valores)).inserted_primary_key[0]
    anotar_fase(p, orden, fase.id, motivo)
    registrar(p.s, "orden_abierta", proyecto=p.fila.code, orden=codigo, motivo=motivo, **({"titulo": valores["title"]} if "title" in valores else {"activo": activo}))
    return codigo


@rutas.get("/{codigo}/order-form")
def formulario_orden(p: ConProyectos, orden: str | None = None):
    """Lo que hace falta para crear o editar una orden sin activo, según la plantilla."""
    p.s.exigir("orders.write")
    _sin_activos(p)
    campos, valores = [c for c in leer_campos(p.c, p.fila.template_version_id, "order") if c.propio], None
    if orden:
        o = p.c.execute(select(t.work_orders).where(t.work_orders.c.project_id == p.id, t.work_orders.c.code == orden)).one_or_none()
        if o is None:
            raise HTTPException(404, "No encontrado.")
        valores = {"titulo": o.title, "prioridad": o.priority or "Media", "atributos": {c.clave: o.attributes.get(c.clave) for c in campos}}
    return {"flujos": list(_flujos(p)), "campos": [c.model_dump() for c in campos], "valores": valores}


def _abrir_sin_activo(p: Proyecto, datos: NuevaOrden) -> str:
    fase = _fase(p, w.name == datos.flujo)
    errores = {**({} if datos.titulo else {"titulo": "Escribe un título."}), **({} if fase else {"flujo": "Elige un flujo del proyecto."})}
    if errores:
        raise ErrorDatos(errores)
    return _insertar_orden(p, fase, datos.motivo, title=datos.titulo, priority=datos.prioridad, attributes=_propios(p, datos.atributos))


@rutas.put("/{codigo}/orders/{orden}")
def editar_orden(orden: str, datos: DatosOrden, p: ConProyectos):
    p.s.exigir("orders.write")
    _sin_activos(p)
    o, _ = orden_bloqueada(p, orden)
    if o.closed_on:
        raise HTTPException(409, "La orden está cerrada.")
    antes = {"titulo": o.title, "prioridad": o.priority, "atributos": o.attributes}
    p.c.execute(update(t.work_orders).where(t.work_orders.c.id == o.id).values(title=datos.titulo, priority=datos.prioridad, attributes=_propios(p, datos.atributos)))
    registrar(p.s, "orden_editada", proyecto=p.fila.code, orden=orden, antes=antes, despues=datos.model_dump(mode="json"))
    return {"id": orden}


@rutas.post("/{codigo}/orders", status_code=201)
def abrir_orden(datos: NuevaOrden, p: ConProyectos):
    p.s.exigir("orders.write")
    if not p.usa_activos and datos.activo is None:
        return {"id": _abrir_sin_activo(p, datos)}
    if datos.activo is None:
        raise ErrorDatos({"activo": "Elige el activo de la orden."})
    if datos.titulo or datos.flujo or datos.atributos:
        raise ErrorDatos({"activo": "Una orden sobre un activo toma de él su título, su flujo y sus datos."})
    alcance = _activo(p, datos.activo)
    _pendiente_de_cerrar(p, alcance)
    if _abierta(p, alcance):
        raise HTTPException(409, "Este activo ya tiene una orden abierta.")
    fase, u = _fase(p, e.id == alcance.state_id), _ultima(p, alcance.asset_id)
    return {"id": _insertar_orden(p, fase, datos.motivo, datos.activo, project_asset_id=alcance.id, assessment_id=u.id if u else None)}


def autorizacion(p: Proyecto, orden_id):
    a = t.authorizations.c
    return p.c.execute(select(t.authorizations, t.users.c.name).join(t.users, t.users.c.id == a.user_id).where(a.work_order_id == orden_id).order_by(a.created_at.desc()).limit(1)).one_or_none()


def _bloqueo(p: Proyecto, orden, alcance, desde, hasta) -> str | None:
    """Motivo por el que la orden todavía no puede pasar a una fase permitida por su flujo."""
    if hasta.progress_on_close == 1:
        # Entrar aquí sin cerrar haría pasar por terminada una orden que no tiene pruebas, evidencia ni aceptación.
        return "Es la fase final: se llega al cerrar la orden."
    ap = p.config.aprobacion
    if ap and alcance and desde.code == ap.fase and hasta.position > desde.position:
        u = _ultima(p, alcance.asset_id)
        if not (u and u.approved and u.decision == desde.flujo):
            return "Falta una evaluación aprobada."
    if hasta.requires_authorization and not ((a := autorizacion(p, orden.id)) and a.granted):
        # La garantía no cuenta aquí: vigente o no, hace falta una autorización registrada.
        return "Falta la autorización para intervenir."
    return None


def salidas(p: Proyecto, desde_id):
    x = t.workflow_transitions.c
    return p.c.execute(select(t.workflow_states).join(t.workflow_transitions, x.to_state_id == e.id).where(x.from_state_id == desde_id).order_by(e.position.desc())).all()


@rutas.get("/{codigo}/orders/{orden}/flow")
def ver_flujo(p: ConProyectos, orden: str):
    o = p.c.execute(select(t.work_orders).where(t.work_orders.c.project_id == p.id, t.work_orders.c.code == orden)).one_or_none()
    if o is None:
        raise HTTPException(404, "No encontrado.")
    alcance = p.c.execute(select(t.project_assets).where(t.project_assets.c.id == o.project_asset_id)).one_or_none() if o.project_asset_id else None
    desde, a, cerrada = _fase(p, e.id == o.state_id), autorizacion(p, o.id), o.closed_on is not None
    pide = p.c.scalars(select(e.name).where(e.workflow_id == o.workflow_id, e.requires_authorization).order_by(e.position)).all()
    return {
        "fase": desde.code, "cerrada": cerrada,
        "salidas": [] if cerrada else [{"id": h.code, "nombre": h.name, "atras": h.position < desde.position, "bloqueo": _bloqueo(p, o, alcance, desde, h)} for h in salidas(p, o.state_id)],
        "autorizacion": {"fases": pide, "concedida": bool(a and a.granted),
                         "ultima": {"concedida": a.granted, "por": a.name, "fecha": fecha(a.occurred_on), "referencia": a.reference, "motivo": a.reason} if a else None},
    }


class Movimiento(Estricto):
    desde: str
    hasta: str
    motivo: Motivo


@rutas.post("/{codigo}/orders/{orden}/moves", status_code=201)
def mover_orden(orden: str, datos: Movimiento, p: ConProyectos):
    p.s.exigir("orders.write")
    o, alcance = orden_bloqueada(p, orden)
    if o.closed_on:
        raise HTTPException(409, "La orden está cerrada.")
    desde = _fase(p, e.id == o.state_id)
    if desde.code != datos.desde:
        raise HTTPException(409, f"Alguien ya movió esta orden. Ahora está en {desde.name}.")
    destino = next((h for h in salidas(p, o.state_id) if h.code == datos.hasta), None)
    if destino is None:
        raise HTTPException(409, f"Desde {desde.name} no se puede pasar a esa fase.")
    if motivo := _bloqueo(p, o, alcance, desde, destino):
        raise HTTPException(409, motivo)
    _mover(p, alcance, o, _fase(p, e.id == destino.id), datos.motivo)
    registrar(p.s, "orden_movida", proyecto=p.fila.code, orden=orden, desde=desde.code, hasta=destino.code, motivo=datos.motivo)
    return {"id": orden, "fase": destino.code}


class NuevaAutorizacion(Estricto):
    conceder: bool
    referencia: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
    motivo: Motivo


@rutas.post("/{codigo}/orders/{orden}/authorizations", status_code=201)
def autorizar(orden: str, datos: NuevaAutorizacion, p: ConProyectos):
    p.s.exigir("interventions.authorize")
    o, _ = orden_bloqueada(p, orden)
    if o.closed_on:
        raise HTTPException(409, "La orden está cerrada.")
    previa = autorizacion(p, o.id)
    if bool(previa and previa.granted) == datos.conceder:
        raise HTTPException(409, "La intervención ya está autorizada." if datos.conceder else "La intervención no está autorizada.")
    p.c.execute(insert(t.authorizations).values(
        organization_id=p.s.organizacion_id, work_order_id=o.id, granted=datos.conceder, occurred_on=p.corte, reference=datos.referencia, reason=datos.motivo, user_id=p.s.usuario_id))
    registrar(p.s, "intervencion_autorizada" if datos.conceder else "autorizacion_retirada", proyecto=p.fila.code, orden=orden, referencia=datos.referencia, motivo=datos.motivo)
    return {"id": orden, "concedida": datos.conceder}
