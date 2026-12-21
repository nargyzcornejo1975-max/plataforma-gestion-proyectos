"""Evidencias, pruebas, sustitución de un activo y cierre de la orden."""
import base64
import binascii
import hashlib
import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Response
from pydantic import Field, StringConstraints
from sqlalchemy import Date, func, insert, literal, select, update

from . import tables as t
from .errores import ErrorDatos
from .flujo import Motivo, anotar_fase, autorizacion, fase_de, orden_bloqueada, salidas
from .plantillas import Estricto, Nombre
from .proyectos import ConActivos, ConProyectos, Proyecto, _campos, _datos_activo, fecha
from .recursos import REALIZADA, consumir
from .registro import Atributos, Clave, Serie, valores_activo
from .sesion import registrar

rutas = APIRouter(prefix="/projects")
MAXIMO = 10 * 1024 * 1024
# El tipo se decide por los primeros bytes: la extensión y lo que declare el navegador se pueden falsificar.
TIPOS = {
    "application/pdf": ((".pdf",), lambda b: b[:5] == b"%PDF-"),
    "image/jpeg": ((".jpg", ".jpeg"), lambda b: b[:3] == b"\xff\xd8\xff"),
    "image/png": ((".png",), lambda b: b[:8] == b"\x89PNG\r\n\x1a\n"),
    "image/webp": ((".webp",), lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP"),
}
ev, ar, ch, re_ = t.evidence.c, t.evidence_files.c, t.order_checks.c, t.asset_replacements.c


def _orden(p: Proyecto, clave: str):
    o = p.c.execute(select(t.work_orders).where(t.work_orders.c.project_id == p.id, t.work_orders.c.code == clave)).one_or_none()
    if o is None:
        raise HTTPException(404, "No encontrado.")
    return o


def _abierta(p: Proyecto, clave: str):
    o, alcance = orden_bloqueada(p, clave)
    if o.closed_on:
        raise HTTPException(409, "La orden está cerrada.")
    return o, alcance


# Evidencias ------------------------------------------------------------------------------------------------
class NuevaEvidencia(Estricto):
    tipo: Nombre
    referencia: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
    nombre: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    contenido: str  # Base64.


def _archivo(datos: NuevaEvidencia) -> tuple[bytes, str]:
    try:
        contenido = base64.b64decode(datos.contenido, validate=True)
    except (binascii.Error, ValueError):
        raise ErrorDatos({"archivo": "El archivo llegó dañado. Vuelve a elegirlo."}) from None
    if not contenido:
        raise ErrorDatos({"archivo": "El archivo está vacío."})
    if len(contenido) > MAXIMO:
        raise ErrorDatos({"archivo": f"El archivo supera el máximo de {MAXIMO // 1024**2} MB."})
    for tipo, (extensiones, reconoce) in TIPOS.items():
        if reconoce(contenido):
            if not datos.nombre.lower().endswith(extensiones):
                raise ErrorDatos({"archivo": "La extensión del archivo no corresponde a su contenido."})
            return contenido, tipo
    raise ErrorDatos({"archivo": "Solo se aceptan archivos PDF, JPG, PNG o WebP."})


@rutas.post("/{codigo}/orders/{orden}/evidence", status_code=201)
def subir_evidencia(orden: str, datos: NuevaEvidencia, p: ConProyectos):
    p.s.exigir("orders.write")
    contenido, tipo = _archivo(datos)
    o, _ = _abierta(p, orden)
    org, codigo, huella = p.s.organizacion_id, f"EVI-{uuid.uuid4().hex[:8].upper()}", hashlib.sha256(contenido).hexdigest()
    if p.c.scalar(select(ar.id).join(t.evidence, ev.id == ar.evidence_id).where(ev.work_order_id == o.id, ar.sha256 == huella).limit(1)):
        raise HTTPException(409, "Ese archivo ya está en esta orden.")
    nueva = p.c.execute(insert(t.evidence).values(
        organization_id=org, work_order_id=o.id, code=codigo, kind=datos.tipo, registered_on=p.corte, reference=datos.referencia, has_file=True, created_by=p.s.usuario_id)).inserted_primary_key[0]
    # Sin rutas ni caracteres de control: el nombre solo se muestra y se ofrece al descargar.
    nombre = "".join(c for c in datos.nombre.replace("\\", "/").split("/")[-1] if c.isprintable())
    p.c.execute(insert(t.evidence_files).values(organization_id=org, evidence_id=nueva, name=nombre, media_type=tipo, size=len(contenido), sha256=huella, content=contenido))
    registrar(p.s, "evidencia_agregada", proyecto=p.fila.code, orden=orden, evidencia=codigo, sha256=huella)
    return {"id": codigo}


@rutas.get("/{codigo}/orders/{orden}/evidence/{evidencia}/file")
def descargar(orden: str, evidencia: str, p: ConProyectos):
    f = p.c.execute(select(t.evidence_files).join(t.evidence, ev.id == ar.evidence_id).where(ev.work_order_id == _orden(p, orden).id, ev.code == evidencia)).one_or_none()
    if f is None:
        raise HTTPException(404, "No encontrado.")
    registrar(p.s, "evidencia_descargada", proyecto=p.fila.code, orden=orden, evidencia=evidencia)
    # Siempre como descarga: el navegador no lo abre dentro de la aplicación.
    return Response(f.content, media_type=f.media_type, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(f.name)}", "Content-Security-Policy": "default-src 'none'; sandbox"})


# Requisitos ------------------------------------------------------------------------------------------------
def _final(p: Proyecto, o):
    """Fase final, si desde la actual se puede llegar a ella en un paso."""
    return next((x for x in salidas(p, o.state_id) if x.progress_on_close == 1), None)


def _sustitucion(p: Proyecto, o):
    return p.c.execute(select(t.asset_replacements).where(re_.work_order_id == o.id)).one_or_none()


def _pruebas(p: Proyecto, o, cambio) -> list[dict]:
    """Último resultado de cada prueba que pide la plantilla. Volver a una fase o cambiar el equipo obliga a repetirlas."""
    desde = p.c.scalar(select(func.max(t.state_events.c.created_at)).where(t.state_events.c.work_order_id == o.id))
    limites = [x for x in (desde, cambio.created_at if cambio else None) if x]
    q = select(t.order_checks, t.users.c.name.label("por")).join(t.users, t.users.c.id == ch.user_id).where(ch.work_order_id == o.id).order_by(ch.created_at)
    ultimas = {x.name: x for x in p.c.execute(q.where(ch.created_at > max(limites)) if limites and not o.closed_on else q)}
    return [{"nombre": n, "paso": x.passed if (x := ultimas.get(n)) else None, "por": x.por if x else None, "por_id": x.user_id if x else None, "nota": x.note if x else None} for n in p.config.cierre.pruebas]


def _con_archivo(p: Proyecto, o) -> int:
    return p.c.scalar(select(func.count()).select_from(t.evidence_files).join(t.evidence, ev.id == ar.evidence_id).where(ev.work_order_id == o.id))


def _falta_para_sustituir(p: Proyecto, o, alcance, fase, cambio) -> str | None:
    if cambio:
        return "Esta orden ya registró su sustitución."
    previa = p.c.scalar(select(func.min(t.workflow_states.c.position)).where(t.workflow_states.c.workflow_id == o.workflow_id, t.workflow_states.c.requires_authorization))
    if previa and fase.position < previa:
        return f"Se registra desde la fase {p.c.scalar(select(t.workflow_states.c.name).where(t.workflow_states.c.workflow_id == o.workflow_id, t.workflow_states.c.position == previa))}."
    if previa and not _autorizada(p, o):
        return "Falta la autorización para intervenir."
    return None


def _autorizada(p: Proyecto, o) -> bool:
    a = autorizacion(p, o.id)
    return bool(a and a.granted)


def _requisitos(p: Proyecto, o, alcance, fase, pruebas, cambio) -> list[dict]:
    """Todo lo que pide el cierre, cumplido o no. `falta` explica lo que impide cerrar; vacío significa cumplido."""
    s, x = t.assignments.c, t.workflow_states.c
    r = []
    pedir = lambda tema, nombre, cumple, falta: r.append({"tema": tema, "nombre": nombre, "falta": None if cumple else falta})
    if p.config.aprobacion and alcance:
        # La evaluación de la orden, no la última del activo: tras una sustitución, el activo ya es otro.
        ok = p.c.scalar(select(t.approvals.c.id).join(t.assessments, t.assessments.c.id == t.approvals.c.assessment_id).where(t.assessments.c.id == o.assessment_id, t.approvals.c.approved, t.assessments.c.decision == fase.flujo).limit(1))
        pedir("evaluacion", "Evaluación aprobada", ok is not None, "Falta una evaluación aprobada.")
    if p.c.scalar(select(func.count()).where(x.workflow_id == o.workflow_id, x.requires_authorization)):
        pedir("autorizacion", "Autorización para intervenir", _autorizada(p, o), "Falta la autorización para intervenir.")
    pedir("fase", "Fase previa al cierre", _final(p, o) is not None, f"La orden está en {fase.name}: todavía no llega a la fase previa al cierre.")
    if fase.replaces_asset and alcance:
        pedir("equipo", "Equipo nuevo registrado", cambio, "Falta registrar el equipo que sustituye al anterior.")
    for c in pruebas:
        pedir("prueba", f"Prueba: {c['nombre']}", c["paso"], f"{'Falta la prueba' if c['paso'] is None else 'No pasó la prueba'}: {c['nombre']}.")
    if minimo := p.config.cierre.evidencias:
        n = minimo - _con_archivo(p, o)
        pedir("evidencia", "Evidencia con archivo", n <= 0, f"{'Falta 1 evidencia' if n == 1 else f'Faltan {n} evidencias'} con archivo.")
    estados = p.c.scalars(select(s.status).where(s.work_order_id == o.id, s.status.in_([p.config.estado_programado, REALIZADA]))).all()
    if estados:
        pedir("visita", "Visitas realizadas", p.config.estado_programado not in estados, "Hay una visita pendiente: márcala como realizada o cancélala.")
    return r


def _faltan(*datos) -> list[str]:
    """Lo que impide cerrar. Se muestra completo, para no descubrirlo de uno en uno."""
    return [x["falta"] for x in _requisitos(*datos) if x["falta"]]


def _es_suya(p: Proyecto, pruebas) -> bool:
    return any(c["por_id"] == p.s.usuario_id for c in pruebas)


@rutas.get("/{codigo}/orders/{orden}/closing")
def ver_cierre(p: ConProyectos, orden: str):
    o = _orden(p, orden)
    alcance = p.c.execute(select(t.project_assets).where(t.project_assets.c.id == o.project_asset_id)).one_or_none() if o.project_asset_id else None
    fase, cambio = fase_de(p, o.state_id), _sustitucion(p, o)
    pruebas, cerrada = _pruebas(p, o, cambio), o.closed_on is not None
    filas = p.c.execute(select(t.evidence, ar.name, ar.size, t.users.c.name.label("por")).outerjoin(t.evidence_files, ar.evidence_id == ev.id).outerjoin(t.users, t.users.c.id == ev.created_by)
                        .where(ev.work_order_id == o.id).order_by(ev.registered_on, ev.created_at))
    lista = [] if cerrada else _requisitos(p, o, alcance, fase, pruebas, cambio)
    return {
        "cerrada": cerrada, "enPruebas": not cerrada and _final(p, o) is not None, "faltan": [x["falta"] for x in lista if x["falta"]],
        "lista": [{"tema": x["tema"], "nombre": x["nombre"], "hecho": x["falta"] is None} for x in lista], "propia": _es_suya(p, pruebas),
        "pruebas": [{k: v for k, v in c.items() if k != "por_id"} for c in pruebas], "evidenciasMinimas": p.config.cierre.evidencias, "archivoMaximo": MAXIMO,
        "evidencias": [{"id": x.code, "tipo": x.kind, "referencia": x.reference, "fecha": fecha(x.registered_on), "por": x.por, "archivo": {"nombre": x.name, "bytes": x.size} if x.name else None} for x in filas],
        "sustitucion": {"bloqueo": _falta_para_sustituir(p, o, alcance, fase, cambio), "hecha": cambio is not None} if fase.replaces_asset and alcance and "activos" in p.fila.modules else None,
    }


class Prueba(Estricto):
    nombre: Nombre
    paso: bool
    nota: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""


@rutas.post("/{codigo}/orders/{orden}/checks", status_code=201)
def registrar_prueba(orden: str, datos: Prueba, p: ConProyectos):
    p.s.exigir("orders.write")
    o, _ = _abierta(p, orden)
    if datos.nombre not in p.config.cierre.pruebas:
        raise ErrorDatos({"nombre": "Esa prueba no existe en la plantilla."})
    if not datos.paso and len(datos.nota) < 3:
        raise ErrorDatos({"nota": "Explica qué falló."})
    if _final(p, o) is None:
        raise HTTPException(409, "Las pruebas se registran en la fase previa al cierre.")
    p.c.execute(insert(t.order_checks).values(organization_id=p.s.organizacion_id, work_order_id=o.id, name=datos.nombre, passed=datos.paso, note=datos.nota or None, occurred_on=p.corte, user_id=p.s.usuario_id))
    registrar(p.s, "prueba_registrada", proyecto=p.fila.code, orden=orden, **datos.model_dump())
    return {"nombre": datos.nombre}


# Sustitución -----------------------------------------------------------------------------------------------
class Sustituto(Estricto):
    serie: Serie
    fabricante: Nombre
    modelo: Nombre
    clave: Clave | None = None
    instalado: date
    atributos: Atributos = {}
    motivo: Motivo


@rutas.post("/{codigo}/orders/{orden}/replacement", status_code=201)
def sustituir(orden: str, datos: Sustituto, p: ConActivos):
    """Da de baja el activo actual y pone uno nuevo en su lugar. El anterior conserva su ficha, garantía y evaluaciones."""
    p.s.exigir("orders.write")
    o, alcance = _abierta(p, orden)
    fase = fase_de(p, o.state_id)
    if not fase.replaces_asset or alcance is None:
        raise HTTPException(409, "El flujo de esta orden no sustituye el activo.")
    if motivo := _falta_para_sustituir(p, o, alcance, fase, _sustitucion(p, o)):
        raise HTTPException(409, motivo)
    viejo = p.c.execute(select(t.assets).where(t.assets.c.id == alcance.asset_id).with_for_update()).one()
    org, clave = p.s.organizacion_id, datos.clave or f"ACT-{uuid.uuid4().hex[:8].upper()}"
    nuevo = p.c.execute(insert(t.assets).values(organization_id=org, code=clave, **valores_activo(p, datos, viejo.location_id))).inserted_primary_key[0]
    p.c.execute(update(t.assets).where(t.assets.c.id == viejo.id).values(retired_on=p.corte))
    # El lugar en el proyecto es el mismo, por eso el total no cambia: solo apunta al equipo nuevo.
    p.c.execute(update(t.project_assets).where(t.project_assets.c.id == alcance.id).values(asset_id=nuevo))
    p.c.execute(insert(t.asset_replacements).values(organization_id=org, work_order_id=o.id, old_asset_id=viejo.id, new_asset_id=nuevo, occurred_on=p.corte, reason=datos.motivo, user_id=p.s.usuario_id))
    registrar(p.s, "activo_sustituido", proyecto=p.fila.code, orden=orden, anterior=viejo.code, nuevo=clave, motivo=datos.motivo)
    return {"id": clave, "anterior": viejo.code}


@rutas.get("/{codigo}/assets/{activo}/previous")
def anteriores(p: ConActivos, activo: str):
    """Equipos que ocuparon antes este lugar, del más reciente al más antiguo."""
    pa, a = t.project_assets.c, t.assets.c
    actual = p.c.execute(select(pa.asset_id, pa.target_on).join(t.assets, a.id == pa.asset_id).where(pa.project_id == p.id, a.code == activo)).one_or_none()
    if actual is None:
        raise HTTPException(404, "No encontrado.")
    items, id_ = [], actual.asset_id
    while x := p.c.execute(select(t.assets, re_.occurred_on, re_.reason, t.work_orders.c.code.label("orden"), t.users.c.name.label("por"), literal(actual.target_on, Date).label("target_on"))
                           .join(t.asset_replacements, re_.old_asset_id == a.id).join(t.work_orders, t.work_orders.c.id == re_.work_order_id).join(t.users, t.users.c.id == re_.user_id).where(re_.new_asset_id == id_)).one_or_none():
        datos, garantia, _, _ = _datos_activo(p, x)
        items.append({"id": x.code, "serie": x.serial, "modelo": datos["model.name"], "baja": fecha(x.occurred_on), "motivo": x.reason, "orden": x.orden, "por": x.por, "campos": _campos(p, "asset", datos), "garantia": garantia})
        id_ = x.id
    return {"items": items}


# Cierre ----------------------------------------------------------------------------------------------------
class Cierre(Estricto):
    motivo: Motivo
    horas: Annotated[Decimal, Field(gt=0, le=9999, decimal_places=2)] | None = None


@rutas.post("/{codigo}/orders/{orden}/close")
def cerrar(orden: str, datos: Cierre, p: ConProyectos):
    p.s.exigir("orders.close")
    o, alcance = _abierta(p, orden)
    fase, cambio = fase_de(p, o.state_id), _sustitucion(p, o)
    pruebas = _pruebas(p, o, cambio)
    if faltan := _faltan(p, o, alcance, fase, pruebas, cambio):
        raise HTTPException(409, " ".join(faltan))
    if _es_suya(p, pruebas):
        raise HTTPException(403, "Registraste las pruebas de esta orden. Debe cerrarla otra persona.")
    final, terminado = _final(p, o), p.config.terminados[0]
    ultima = p.c.scalar(select(ev.code).join(t.evidence_files, ar.evidence_id == ev.id).where(ev.work_order_id == o.id).order_by(ev.created_at.desc()).limit(1))
    p.c.execute(update(t.work_orders).where(t.work_orders.c.id == o.id).values(state_id=final.id, status="Cerrada", closed_on=p.corte, closing_evidence=ultima, actual_hours=datos.horas))
    if alcance:
        p.c.execute(update(t.project_assets).where(t.project_assets.c.id == alcance.id).values(state_id=final.id, status=terminado))
    unidades = consumir(p, o)
    anotar_fase(p, o.id, final.id, datos.motivo, o.state_id, "Completada")
    registrar(p.s, "orden_cerrada", proyecto=p.fila.code, orden=orden, motivo=datos.motivo, evidencia=ultima, unidades=unidades)
    return {"id": orden, "unidades": unidades}
