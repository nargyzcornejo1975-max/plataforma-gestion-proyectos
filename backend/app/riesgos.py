"""Registro de riesgos. El nivel no se guarda: sale siempre de la probabilidad y el impacto."""
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import StringConstraints
from sqlalchemy import insert, select, update

from . import tables as t
from .costos import _raiz
from .flujo import Motivo
from .informes import _csv
from .plantillas import Estricto, Nombre
from .proyectos import Proyecto, Ubicaciones, con_modulo, fecha
from .recursos import _codigo
from .sesion import registrar

rutas = APIRouter(prefix="/projects")
ConRiesgos = con_modulo("riesgos")
PROBABILIDAD, IMPACTO = ["Baja", "Media", "Alta"], ["Bajo", "Medio", "Alto"]
ABIERTO, ATENCION, CERRADO = "Abierto", "En atención", "Cerrado"
ORDEN = {"Alto": 0, "Medio": 1, "Bajo": 2, None: 3}
ri = t.risks.c


def nivel(probabilidad: str, impacto: str) -> str | None:
    """Probabilidad por impacto, de 1 a 9: desde 6 es alto y desde 3, medio. Un valor importado fuera de la escala queda sin nivel."""
    if probabilidad not in PROBABILIDAD or impacto not in IMPACTO:
        return None
    puntos = (PROBABILIDAD.index(probabilidad) + 1) * (IMPACTO.index(impacto) + 1)
    return "Alto" if puntos >= 6 else "Medio" if puntos >= 3 else "Bajo"


def _lista(p: Proyecto) -> list[dict]:
    u = Ubicaciones(p)
    items = [{"id": x.code, "titulo": x.title, "probabilidad": x.probability, "impacto": x.impact, "nivel": nivel(x.probability, x.impact), "mitigacion": x.mitigation, "responsable": x.owner_role, "estado": x.status,
              "lugar": u.cadena(x.location_id)[0].code if x.location_id else None, "nombreLugar": u.todas[x.location_id].name if x.location_id else None,
              "cierre": {"motivo": x.closed_reason, "fecha": fecha(x.closed_on)} if x.status == CERRADO and x.closed_reason else None} for x in p.c.execute(select(t.risks).where(ri.project_id == p.id).order_by(ri.code))]
    return sorted(items, key=lambda x: (x["estado"] == CERRADO, ORDEN[x["nivel"]]))


def _filtrar(items: list[dict], estado: str, lugar: str, probabilidad: str, impacto: str) -> list[dict]:
    return [x for x in items if (x["estado"] != CERRADO if estado == "abiertos" else estado in ("", "todos", x["estado"])) and (not lugar or x["lugar"] == lugar)
            and (not probabilidad or x["probabilidad"] == probabilidad) and (not impacto or x["impacto"] == impacto)]


Texto = Annotated[str, Query(max_length=60)]


@rutas.get("/{codigo}/risks")
def riesgos(p: ConRiesgos, estado: Texto = "abiertos", lugar: Texto = "", probabilidad: Texto = "", impacto: Texto = ""):
    l, todos = t.locations.c, _lista(p)
    vivos = [x for x in todos if x["estado"] != CERRADO and (not lugar or x["lugar"] == lugar)]
    return {
        "total": len(todos), "abiertos": sum(x["estado"] != CERRADO for x in todos), "estados": [ABIERTO, ATENCION, CERRADO], "probabilidades": PROBABILIDAD, "impactos": IMPACTO,
        # La matriz cuenta siempre los que siguen abiertos en el lugar elegido, no lo que se filtró al tocarla.
        "matriz": [{"probabilidad": a, "impacto": i, "nivel": nivel(a, i), "cantidad": sum(x["probabilidad"] == a and x["impacto"] == i for x in vivos)} for a in reversed(PROBABILIDAD) for i in IMPACTO],
        "lugares": [{"id": c, "nombre": n} for c, n in p.c.execute(select(l.code, l.name).where(l.organization_id == p.s.organizacion_id, l.parent_id.is_(None)).order_by(l.name))],
        "items": _filtrar(todos, estado, lugar, probabilidad, impacto),
    }


class Riesgo(Estricto):
    titulo: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
    probabilidad: Literal["Baja", "Media", "Alta"]
    impacto: Literal["Bajo", "Medio", "Alto"]
    mitigacion: Motivo
    responsable: Nombre
    lugar: str | None = None


def _valores(p: Proyecto, d: Riesgo) -> dict:
    return {"title": d.titulo, "probability": d.probabilidad, "impact": d.impacto, "mitigation": d.mitigacion, "owner_role": d.responsable, "location_id": _raiz(p, d.lugar)}


@rutas.post("/{codigo}/risks", status_code=201)
def crear(datos: Riesgo, p: ConRiesgos):
    p.s.exigir("risks.write")
    codigo = _codigo("RSG")
    p.c.execute(insert(t.risks).values(organization_id=p.s.organizacion_id, project_id=p.id, code=codigo, status=ABIERTO, **_valores(p, datos)))
    registrar(p.s, "riesgo_registrado", proyecto=p.fila.code, riesgo=codigo, titulo=datos.titulo)
    return {"id": codigo}


def _riesgo(p: Proyecto, clave: str):
    x = p.c.execute(select(t.risks).where(ri.project_id == p.id, ri.code == clave).with_for_update()).one_or_none()
    if x is None:
        raise HTTPException(404, "No encontrado.")
    return x


@rutas.put("/{codigo}/risks/{riesgo}")
def editar(riesgo: str, datos: Riesgo, p: ConRiesgos):
    p.s.exigir("risks.write")
    x, nuevo = _riesgo(p, riesgo), _valores(p, datos)
    if x.status == CERRADO:
        raise HTTPException(409, "Este riesgo está cerrado. Vuelve a abrirlo para editarlo.")
    p.c.execute(update(t.risks).where(ri.id == x.id).values(**nuevo))
    cambio = [k for k, v in nuevo.items() if getattr(x, k) != v]
    nombres = {"title": "titulo", "probability": "probabilidad", "impact": "impacto", "mitigation": "mitigacion", "owner_role": "responsable"}
    registrar(p.s, "riesgo_editado", proyecto=p.fila.code, riesgo=x.code, antes={nombres[k]: getattr(x, k) for k in cambio if k in nombres}, despues={nombres[k]: nuevo[k] for k in cambio if k in nombres})
    return {"id": x.code}


class NuevoEstado(Estricto):
    estado: Literal["Abierto", "En atención", "Cerrado"]
    motivo: Motivo


@rutas.post("/{codigo}/risks/{riesgo}/status")
def cambiar_estado(riesgo: str, datos: NuevoEstado, p: ConRiesgos):
    p.s.exigir("risks.write")
    x = _riesgo(p, riesgo)
    if x.status == datos.estado:
        raise HTTPException(409, f"Este riesgo ya está en «{x.status}».")
    cierra = datos.estado == CERRADO
    p.c.execute(update(t.risks).where(ri.id == x.id).values(status=datos.estado, closed_on=p.corte if cierra else None, closed_reason=datos.motivo if cierra else None))
    registrar(p.s, "riesgo_movido", proyecto=p.fila.code, riesgo=x.code, antes=x.status, despues=datos.estado, motivo=datos.motivo)
    return {"id": x.code}


@rutas.get("/{codigo}/exports/risks")
def exportar(p: ConRiesgos, estado: Texto = "", lugar: Texto = "", probabilidad: Texto = "", impacto: Texto = ""):
    filas = [[x["id"], x["titulo"], x["nombreLugar"], x["probabilidad"], x["impacto"], x["nivel"], x["estado"], x["responsable"], x["mitigacion"], x["cierre"] and x["cierre"]["motivo"]] for x in _filtrar(_lista(p), estado, lugar, probabilidad, impacto)]
    return _csv(p, "riesgos", ["Clave", "Riesgo", "Lugar", "Probabilidad", "Impacto", "Nivel", "Estado", "Responsable", "Mitigación", "Motivo del cierre"], filas, estado=estado, lugar=lugar, probabilidad=probabilidad, impacto=impacto)
