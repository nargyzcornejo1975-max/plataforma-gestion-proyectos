"""Informe por lugar y exportación a CSV. Lo que se descarga pasa por los mismos filtros y permisos que lo que se ve."""
import csv
import io
from datetime import date
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Query, Response
from sqlalchemy import func, select

from . import tables as t
from .agenda import Mes, visitas
from .constructor import leer_campos
from .proyectos import CANCELADA, ConActivos, ConProyectos, Proyecto, Ubicaciones, con_modulo, numero
from .registro import Orden, ordenados
from .sesion import registrar

rutas = APIRouter(prefix="/projects")
ConReportes, ConAgenda = con_modulo("reportes"), con_modulo("agenda")


def _dinero(p: Proyecto, u: Ubicaciones, columna, tabla) -> dict:
    """Importe por ubicación raíz. Lo que no tiene lugar queda bajo None, para que el total siempre cuadre."""
    r, vivos = {}, [tabla.c.void_reason.is_(None)] if tabla is t.cost_entries else []
    for lugar, suma in p.c.execute(select(tabla.c.location_id, func.coalesce(func.sum(columna), 0)).where(tabla.c.project_id == p.id, *vivos).group_by(tabla.c.location_id)):
        raiz = u.cadena(lugar)[0].id if lugar else None
        r[raiz] = r.get(raiz, 0) + suma
    return r


def informe(p: Proyecto) -> dict:
    u, dinero = Ubicaciones(p), "costos" in p.fila.modules
    nombres, cuentas, pesos = p.grupos(u)
    asignado = _dinero(p, u, t.budgets.c.amount, t.budgets) if dinero else {}
    usado = _dinero(p, u, t.cost_entries.c.actual, t.cost_entries) if dinero else {}

    def fila(id_, nombre, raices):
        cuenta = {}
        for i in raices:
            for estado, n in cuentas.get(i, {}).items():
                cuenta[estado] = cuenta.get(estado, 0) + n
        total, a, g = sum(cuenta.values()), sum(asignado.get(i, 0) for i in raices), sum(usado.get(i, 0) for i in raices)
        # Sin denominador no hay porcentaje: nulo, que la interfaz muestra como «No disponible». Nunca cero.
        return {"id": id_, "nombre": nombre, "total": total, "estados": p.conteos(cuenta), "avanceFisico": p.avance(cuenta), "avancePonderado": float(sum(pesos.get(i, 0) for i in raices)) / total if total else None,
                "asignado": numero(a) if dinero else None, "usado": numero(g) if dinero else None, "uso": float(g / a) if a else None}

    raices = list(dict.fromkeys([*cuentas, *asignado, *usado]))
    sin_grupo = "Sin ubicación" if p.usa_activos else "Sin flujo"
    filas = [fila(*(nombres.get(i) or (u.todas[i].code, u.todas[i].name)), [i]) if i else fila("", sin_grupo, [None]) for i in raices]
    return {"nivel": p.nivel, "unidad": p.config.unidad, "moneda": p.fila.currency_label, "costos": dinero,
            "filas": sorted(filas, key=lambda f: (f["id"] == "", -f["total"], f["nombre"])), "total": fila("", "Total", raices)}


@rutas.get("/{codigo}/report")
def ver_informe(p: ConReportes):
    """El informe y, para el panel, lo que falta por visitar y las piezas en bodega. Solo de los módulos activos y de los lugares del proyecto."""
    r, modulos = informe(p), p.fila.modules
    filas = {f["id"]: f for f in r["filas"]}
    por_visitar, piezas = {i: {} for i in filas}, {i: [0, 0] for i in filas}
    if usa_visitas := p.usa_activos and "agenda" in modulos:
        for v in visitas(p):
            if v["pendiente"] and v["raiz"] in filas:
                ciudad = v["ref"]["zona"] if v["ref"] else v["lugar"]
                por_visitar[v["raiz"]][ciudad] = por_visitar[v["raiz"]].get(ciudad, 0) + 1
    if usa_piezas := p.usa_activos and "inventario" in modulos:
        u, n = Ubicaciones(p), t.stock_levels.c
        for x in p.c.execute(select(n.location_id, n.available, n.reserved).where(n.organization_id == p.s.organizacion_id)):
            if (raiz := u.cadena(x.location_id)[0].code) in filas:
                piezas[raiz][0] += x.available
                piezas[raiz][1] += x.reserved
    for i, f in filas.items():
        f["visitas"] = [{"nombre": k, "cantidad": c} for k, c in sorted(por_visitar[i].items(), key=lambda x: (-x[1], x[0]))] if usa_visitas else None
        f["piezas"] = {"libres": piezas[i][0], "apartadas": piezas[i][1]} if usa_piezas else None
    return r


# CSV -------------------------------------------------------------------------------------------------------
def _celda(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Sí" if v else "No"
    if isinstance(v, date):
        return v.isoformat()
    # Una hoja de cálculo ejecuta como fórmula el texto que empieza así. El apóstrofo lo deja en texto.
    return "'" + v if isinstance(v, str) and v.lstrip(" ").startswith(("=", "+", "-", "@", "\t", "\r")) else v


def _csv(p: Proyecto, nombre: str, columnas: list[str], filas: list[list], **filtros) -> Response:
    salida = io.StringIO()
    w = csv.writer(salida, lineterminator="\r\n")
    w.writerows([_celda(v) for v in fila] for fila in [columnas, *filas])
    registrar(p.s, "datos_exportados", proyecto=p.fila.code, datos=nombre, filas=len(filas), filtros={k: v for k, v in filtros.items() if v})
    # La marca inicial hace que Excel lea bien los acentos.
    return Response(salida.getvalue().encode("utf-8-sig"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(f'{p.fila.code}-{nombre}-{p.corte.isoformat()}.csv')}"})


@rutas.get("/{codigo}/exports/assets")
def activos(p: ConActivos, estado: str = "", q: Annotated[str, Query(max_length=120)] = "", desc: bool = False, orden: Orden = "clave"):
    propios = [c for c in leer_campos(p.c, p.fila.template_version_id, "asset") if c.propio]
    fases = {x.id: x.name for x in p.c.execute(select(t.workflow_states.c.id, t.workflow_states.c.name).join(t.workflows, t.workflows.c.id == t.workflow_states.c.workflow_id).where(t.workflows.c.template_version_id == p.fila.template_version_id))}
    niveles, filas = p.config.niveles, []
    for _, a, cadena in ordenados(p, estado, q, orden, desc):
        lugar = {x.level: x.name for x in cadena}
        filas.append([a.code, a.serial, a.modelo, *(lugar.get(n.clave) for n in niveles), a.status, a.priority, fases.get(a.state_id), a.orden, a.installed_on, a.target_on, *(a.attributes.get(c.clave) for c in propios)])
    return _csv(p, "activos", ["Clave", "Serie", "Modelo", *(n.nombre for n in niveles), "Estado", "Prioridad", "Fase", "Orden", "Instalación", "Fecha objetivo", *(c.etiqueta for c in propios)], filas, estado=estado, q=q)


@rutas.get("/{codigo}/exports/orders")
def ordenes(p: ConProyectos, fase: str = ""):
    o, e, w, pa, a = t.work_orders.c, t.workflow_states.c, t.workflows.c, t.project_assets.c, t.assets.c
    q = (select(t.work_orders, e.name.label("fase"), w.name.label("flujo"), func.coalesce(pa.priority, o.priority).label("prioridad"), a.code.label("activo"), a.location_id).join(t.workflow_states, e.id == o.state_id).join(t.workflows, w.id == e.workflow_id)
         .outerjoin(t.project_assets, pa.id == o.project_asset_id).outerjoin(t.assets, a.id == pa.asset_id).where(o.project_id == p.id, o.status != CANCELADA).order_by(o.code))
    u, propios = Ubicaciones(p), [c for c in leer_campos(p.c, p.fila.template_version_id, "order") if c.propio and not p.usa_activos]
    filas = [[x.code, x.title, x.flujo, x.fase, x.status, x.activo, u.lugar(u.cadena(x.location_id)) if x.location_id else None, x.prioridad, x.opened_on, x.scheduled_on, x.closed_on, numero(x.actual_hours), *(x.attributes.get(c.clave) for c in propios)] for x in p.c.execute(q.where(e.code == fase) if fase else q)]
    return _csv(p, "ordenes", ["Orden", "Título", "Flujo", "Fase", "Estado", "Activo", "Lugar", "Prioridad", "Apertura", "Visita programada", "Cierre", "Horas", *(c.etiqueta for c in propios)], filas, fase=fase)


@rutas.get("/{codigo}/exports/agenda")
def agenda(p: ConAgenda, mes: Mes | None = None, dia: date | None = None, persona: str = "", lugar: str = ""):
    filas = [[v["dia"], v["horario"], v["persona"], v["orden"], v["lugar"], v["zona"], v["estado"]] for v in visitas(p, persona, lugar) if (not mes or v["mes"] == mes) and (not dia or v["dia"] == dia)]
    return _csv(p, "visitas", ["Fecha", "Horario", "Persona", "Orden", "Lugar", "Zona", "Estado"], filas, mes=mes, dia=dia and dia.isoformat(), persona=persona, lugar=lugar)


@rutas.get("/{codigo}/exports/report")
def exportar_informe(p: ConReportes):
    r = informe(p)
    dinero = [f"Presupuesto ({r['moneda']})", f"Usado ({r['moneda']})", "Presupuesto usado"] if r["costos"] else []
    filas = [[f["nombre"], f["total"], *(e["cantidad"] for e in f["estados"]), f["avanceFisico"], f["avancePonderado"], *([f["asignado"], f["usado"], f["uso"]] if dinero else [])] for f in [*r["filas"], r["total"]]]
    return _csv(p, "informe", [r["nivel"], "Total", *(e["nombre"] for e in r["total"]["estados"]), "Avance físico", "Avance ponderado", *dinero], filas)
