"""Consultas de proyectos, ubicaciones, activos y órdenes. Todo se calcula en la base; aquí no hay cifras fijas."""
from collections import Counter
from datetime import date
from decimal import Decimal
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func, select

from .plantillas import Config, vigencia
from .sesion import ConSesion, Sesion
from . import tables as t

rutas = APIRouter(prefix="/projects")
POR_PAGINA = 12
CANCELADA = "Cancelada"  # Una orden cancelada conserva su historial, pero no cuenta en fases ni listas.
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def fecha(d: date | None) -> str:
    return f"{d.day} {MESES[d.month - 1][:3]} {d.year}" if d else "sin fecha"


def numero(v):
    return None if v is None else int(v) if v == int(v) else float(v)


class Proyecto:
    """Un proyecto que la sesión sí puede ver, con la configuración de su versión de plantilla."""

    def __init__(self, s: Sesion, fila):
        self.s, self.c, self.fila, self.id = s, s.c, fila, fila.id
        self.config = Config.model_validate(fila.config)
        self.corte = fila.cutoff_on or date.today()  # Sin fecha de corte, el proyecto se mira al día de hoy.

    def estado(self, nombre):
        return {"nombre": nombre, "tono": self.config.tono(nombre)}

    @property
    def usa_activos(self) -> bool:
        """Con activos, el avance cuenta activos. Sin ellos, cuenta órdenes: cada una es una unidad de trabajo."""
        return "activos" in self.fila.modules

    def estado_en(self, fase, actual: str | None = None) -> str:
        """Estado al entrar en una fase: el que fija su flujo o, si no fija ninguno, pendiente en la primera fase y en curso después."""
        if fase.asset_status:
            return fase.asset_status
        if fase.position == 1:
            return self.config.estado_inicial
        return next((x.nombre for x in self.config.estados if x.tono == "curso" and not x.terminado), actual or self.config.estado_inicial)

    def estado_orden(self, fase, cerrada: bool) -> str:
        """Estado de una orden sin activo. No se guarda: sale de su fase."""
        return self.config.terminados[0] if cerrada else self.estado_en(fase)

    def conteos(self, cuenta):
        return [{**self.estado(e.nombre), "cantidad": cuenta.get(e.nombre, 0)} for e in self.config.estados]

    def avance(self, cuenta):
        # Avance físico: terminados entre total. Sin activos no hay avance que mostrar.
        total = sum(cuenta.values())
        return sum(cuenta.get(e, 0) for e in self.config.terminados) / total if total else None

    def grupos(self, u):
        """Nombre de cada grupo, unidades en cada estado y suma de su avance ponderado. Agrupa por ubicación raíz o, sin activos, por flujo.

        El ponderado cuenta solo fases cerradas: un terminado vale 1 y los demás, lo acumulado en la fase anterior a la suya.
        """
        pa, e, lugar, o, w = t.project_assets.c, t.workflow_states.c, t.assets.c.location_id, t.work_orders.c, t.workflows.c
        previo = select(e.id, func.lag(e.progress_on_close, 1, 0).over(partition_by=e.workflow_id, order_by=e.position).label("avance")).subquery()
        peso = func.sum(case((pa.status.in_(self.config.terminados), 1), else_=previo.c.avance))
        nombres, cuentas, pesos = {}, {}, {}
        if not self.usa_activos:
            cerrada = o.closed_on.is_not(None)
            for x in self.c.execute(select(w.id, w.name, w.asset_status, e.position, cerrada.label("cerrada"), func.count().label("n"), previo.c.avance).join(t.workflow_states, e.id == o.state_id).join(t.workflows, w.id == e.workflow_id)
                                    .join(previo, previo.c.id == e.id).where(o.project_id == self.id, o.status != CANCELADA).group_by(w.id, w.name, w.position, w.asset_status, e.position, cerrada, previo.c.avance).order_by(w.position, e.position)):
                nombres[x.id] = (x.name, x.name)
                cuentas.setdefault(x.id, Counter())[self.estado_orden(x, x.cerrada)] += x.n
                pesos[x.id] = pesos.get(x.id, 0) + x.n * (1 if x.cerrada else x.avance)
            return nombres, cuentas, pesos
        for ubicacion, estado, n, suma in self.c.execute(select(lugar, pa.status, func.count(), peso).join(t.assets, t.assets.c.id == pa.asset_id).join(previo, previo.c.id == pa.state_id)
                                                         .where(pa.project_id == self.id).group_by(lugar, pa.status).order_by(func.min(pa.code))):
            raiz = u.cadena(ubicacion)[0].id
            nombres[raiz] = (u.todas[raiz].code, u.todas[raiz].name)
            cuentas.setdefault(raiz, Counter())[estado] += n
            pesos[raiz] = pesos.get(raiz, 0) + suma
        return nombres, cuentas, pesos

    @property
    def nivel(self) -> str:
        """Cómo se llama lo que agrupa el avance."""
        return "Flujo" if not self.usa_activos else self.config.niveles[0].nombre if self.config.niveles else "Lugar"

    def vista(self):
        if self.usa_activos:
            cuenta = dict(self.c.execute(select(t.project_assets.c.status, func.count()).where(t.project_assets.c.project_id == self.id).group_by(t.project_assets.c.status)).all())
        else:
            cuenta = sum(self.grupos(None)[1].values(), Counter())
        return {"id": self.fila.code, "nombre": self.fila.name, "sector": self.config.sector, "modulos": self.fila.modules, "corte": fecha(self.corte), "origen": self.fila.origin_note,
                "total": sum(cuenta.values()), "unidad": self.config.unidad, "avanceFisico": self.avance(cuenta)}


def _visibles(s: Sesion):
    s.exigir("projects.read")
    p = t.projects.c
    q = select(t.projects, t.template_versions.c.config).join(t.template_versions, t.template_versions.c.id == p.template_version_id).where(p.organization_id == s.organizacion_id).order_by(p.code)
    if "projects.read_all" not in s.permisos:
        q = q.where(p.id.in_(select(t.project_members.c.project_id).where(t.project_members.c.user_id == s.usuario_id)))
    return q


def proyecto(codigo: str, s: ConSesion) -> Proyecto:
    fila = s.c.execute(_visibles(s).where(t.projects.c.code == codigo)).one_or_none()
    if fila is None:  # Igual si no existe o si es ajeno: no se revela cuál de los dos es.
        raise HTTPException(404, "No encontrado.")
    return Proyecto(s, fila)


def con_modulo(*modulos: str):
    """Basta con que el proyecto use uno de los módulos indicados."""
    def revisar(p: Annotated[Proyecto, Depends(proyecto)]) -> Proyecto:
        if not set(modulos) & set(p.fila.modules):
            raise HTTPException(404, "Este proyecto no usa ese módulo.")
        return p
    return Annotated[Proyecto, Depends(revisar)]


ConProyecto = Annotated[Proyecto, Depends(proyecto)]
ConProyectos, ConActivos = con_modulo("proyectos", "ordenes"), con_modulo("activos")


class Ubicaciones:
    """Árbol de ubicaciones de la organización. `cadena` va de la raíz a la ubicación pedida."""

    def __init__(self, p: Proyecto):
        l = t.locations.c
        self.todas = {r.id: r for r in p.c.execute(select(l.id, l.parent_id, l.code, l.level, l.name, l.label).where(l.organization_id == p.s.organizacion_id))}
        self.p = p

    def cadena(self, id_):
        r = []
        while id_:
            r.append(self.todas[id_])
            id_ = self.todas[id_].parent_id
        return r[::-1]

    def sitio(self, cadena):
        return next((u for u in cadena if u.level == self.p.config.nivel_sitio), cadena[-1])

    def nombre(self, u):
        return u.name.removeprefix(self.p.config.prefijo_nombre)

    def lugar(self, cadena):
        """Sitio y posición exacta: lo que necesita quien va a llegar."""
        sitio, hoja = self.sitio(cadena), cadena[-1]
        return self.nombre(sitio) + (f", {hoja.label[0].lower()}{hoja.label[1:]}" if hoja is not sitio else "")


def alcance(p: Proyecto):
    """Activos del proyecto con su orden más reciente."""
    pa, a, o = t.project_assets, t.assets, t.work_orders
    ultima = select(o.c.code, o.c.id).where(o.c.project_asset_id == pa.c.id, o.c.status != CANCELADA).order_by(o.c.opened_on.desc(), o.c.code.desc()).limit(1).correlate(pa).lateral("ultima")
    return (select(a.c.id, a.c.code, a.c.serial, a.c.location_id, a.c.installed_on, a.c.attributes, a.c.asset_model_id, t.asset_models.c.name.label("modelo"), pa.c.status, pa.c.priority, pa.c.target_on, pa.c.state_id, ultima.c.code.label("orden"), ultima.c.id.label("orden_id"))
            .join(a, a.c.id == pa.c.asset_id).join(t.asset_models, t.asset_models.c.id == a.c.asset_model_id).outerjoin(ultima, ultima.c.id.is_not(None)).where(pa.c.project_id == p.id).order_by(pa.c.code))


@rutas.get("")
def listar(s: ConSesion):
    return {"items": [Proyecto(s, f).vista() for f in s.c.execute(_visibles(s)).all()]}


@rutas.get("/{codigo}/summary")
def resumen(p: ConProyecto):
    c, f, cfg, corte = p.c, p.fila, p.config, p.corte
    u = Ubicaciones(p)
    nombres, por_grupo, pesos = p.grupos(u)
    total = sum(por_grupo.values(), Counter())
    suma = lambda col, tabla, *vivos: numero(c.scalar(select(func.coalesce(func.sum(col), 0)).where(tabla.c.project_id == p.id, *vivos)))
    o, w, sl = t.work_orders.c, t.warranties.c, t.stock_levels.c
    dias = c.execute(select(o.scheduled_on, func.count()).where(o.project_id == p.id, o.status == cfg.estado_programado, o.scheduled_on > corte).group_by(o.scheduled_on).order_by(o.scheduled_on)).all()
    # El panel muestra el primer mes con visitas después del corte.
    mes = [(d, n) for d, n in dias if (d.year, d.month) == (dias[0][0].year, dias[0][0].month)]
    vencen = [vigencia(d, corte, cfg.dias_por_vencer) for d in c.scalars(select(func.max(w.ends_on)).join(t.project_assets, t.project_assets.c.asset_id == w.asset_id).where(t.project_assets.c.project_id == p.id).group_by(w.asset_id))]
    ap = cfg.aprobacion
    ponderado = lambda suma, cuenta: float(suma) / n if (n := sum(cuenta.values())) else None
    return {
        "avancePonderado": ponderado(sum(pesos.values()), total),
        "estados": p.conteos(total),
        "nivel": p.nivel,
        "paises": [{"id": clave, "nombre": nombre, "total": sum(por_grupo[i].values()), "avanceFisico": p.avance(por_grupo[i]), "avancePonderado": ponderado(pesos[i], por_grupo[i]), "estados": p.conteos(por_grupo[i])} for i, (clave, nombre) in nombres.items()],
        "presupuesto": {"asignado": suma(t.budgets.c.amount, t.budgets), "usado": suma(t.cost_entries.c.actual, t.cost_entries, t.cost_entries.c.void_reason.is_(None)), "moneda": f.currency_label},
        "visitas": {"periodo": MESES[mes[0][0].month - 1] if mes else "", "dias": [{"dia": d.day, "cantidad": n} for d, n in mes]},
        "porAprobar": {
            "cantidad": c.scalar(select(func.count()).select_from(t.work_orders).join(t.workflow_states, t.workflow_states.c.id == o.state_id).where(o.project_id == p.id, o.closed_on.is_(None), t.workflow_states.c.code == ap.fase)) if ap else 0,
            "titulo": ap.titulo if ap else "Por aprobar", "detalle": ap.detalle if ap else "", "fase": ap.fase if ap else "",
        },
        "garantiasPorVencer": vencen.count("Por vencer"),
        "existenciasBajas": c.scalar(select(func.count()).select_from(t.stock_levels).where(sl.location_id.in_(nombres), sl.available <= cfg.existencia_minima)) if "inventario" in f.modules and p.usa_activos else 0,
        "riesgos": c.scalar(select(func.count()).select_from(t.risks).where(t.risks.c.project_id == p.id, t.risks.c.status != "Cerrado")),
        "umbrales": {"diasPorVencer": cfg.dias_por_vencer, "existenciaMinima": cfg.existencia_minima},
    }


@rutas.get("/{codigo}/phases")
def fases(p: ConProyectos):
    s, w, o = t.workflow_states.c, t.workflows.c, t.work_orders.c
    q = (select(s.code, s.name, w.name.label("flujo"), func.count(o.id).label("n")).join(t.workflows, w.id == s.workflow_id)
         .outerjoin(t.work_orders, (o.state_id == s.id) & (o.project_id == p.id) & (o.status != CANCELADA)).where(w.template_version_id == p.fila.template_version_id)
         .group_by(s.id, s.code, s.name, s.position, w.name, w.position).order_by(w.position, s.position))
    return {"items": [{"id": r.code, "nombre": r.name, "flujo": r.flujo, "cantidad": r.n} for r in p.c.execute(q)]}


@rutas.get("/{codigo}/orders")
def ordenes(p: ConProyectos, fase: str | None = None, pagina: Annotated[int, Query(ge=1, le=10**6)] = 1, orden: str | None = None):
    o, s, a, pa = t.work_orders.c, t.workflow_states.c, t.assets.c, t.project_assets.c
    base = select(o.code, o.title, a.location_id, s.code.label("fase")).join(t.workflow_states, s.id == o.state_id).outerjoin(t.project_assets, pa.id == o.project_asset_id).outerjoin(t.assets, a.id == pa.asset_id).where(o.project_id == p.id)
    pedida = p.c.execute(base.where(o.code == orden)).one_or_none() if orden else None
    if pedida:
        fase = pedida.fase
    base = base.where(o.status != CANCELADA)
    if fase:
        base = base.where(s.code == fase)
    contar = lambda q: p.c.scalar(select(func.count()).select_from(q.subquery()))
    total = contar(base)
    paginas = max(1, -(-total // POR_PAGINA))
    if pedida:
        pagina = contar(base.where(o.code < orden)) // POR_PAGINA + 1
    pagina, u = min(pagina, paginas), Ubicaciones(p)
    filas = p.c.execute(base.order_by(o.code).limit(POR_PAGINA).offset((pagina - 1) * POR_PAGINA)).all()
    lugar = lambda r: u.nombre(u.sitio(u.cadena(r.location_id))) if r.location_id else r.title
    return {"total": total, "pagina": pagina, "paginas": paginas, "fase": fase, "items": [{"id": r.code, "lugar": lugar(r)} for r in filas]}


def _fases_de(p: Proyecto, estado_id, cerrada: bool):
    s = t.workflow_states.c
    actual = p.c.execute(select(s.workflow_id, s.name, s.position).where(s.id == estado_id)).one()
    pasos = p.c.execute(select(s.name, s.position).where(s.workflow_id == actual.workflow_id).order_by(s.position)).all()
    n = next(i for i, x in enumerate(pasos) if x.position == actual.position)
    return {"actual": actual.name, "numero": n + 1, "pasos": [{"nombre": x.name, "estado": "hecho" if i < n or cerrada else "actual" if i == n else "pendiente"} for i, x in enumerate(pasos)]}


def _datos_activo(p: Proyecto, a):
    """Valores que una plantilla puede mostrar. La plantilla elige cuáles y con qué etiqueta."""
    u = Ubicaciones(p)
    cadena, modelo, ev, w = u.cadena(a.location_id), t.asset_models.c, t.assessments.c, t.warranties.c
    m = p.c.execute(select(modelo.name, t.asset_types.c.name.label("tipo")).join(t.asset_types, t.asset_types.c.id == modelo.asset_type_id).where(modelo.id == a.asset_model_id)).one()
    g = p.c.execute(select(t.warranties).where(w.asset_id == a.id).order_by(w.ends_on.desc().nulls_last()).limit(1)).one_or_none()
    vig = vigencia(g.ends_on if g else None, p.corte, p.config.dias_por_vencer)
    datos = {
        "model.name": m.name, "type.name": m.tipo, "serial": a.serial, "installed_on": fecha(a.installed_on), "site.name": u.nombre(u.sitio(cadena)), "warranty.status": vig, "target_on": fecha(a.target_on),
        "assessment.reason": p.c.scalar(select(ev.reason).where(ev.asset_id == a.id).order_by(ev.assessed_on.desc().nulls_last(), ev.created_at.desc(), ev.code.desc()).limit(1)),
        "project.currency": p.fila.currency_label, **{f"attributes.{k}": v for k, v in a.attributes.items()},
    }
    # Tres datos distintos: la vigencia no implica cobertura ni autorización.
    garantia = {"vigencia": vig, "vence": fecha(g.ends_on) if g and g.ends_on else None, "cobertura": g.coverage if g else None, "autorizacion": g.authorization if g else None}
    return datos, garantia, cadena, u


def _campos(p: Proyecto, entidad, datos):
    f = t.field_definitions.c
    propio = {"date": lambda v: fecha(date.fromisoformat(v)), "boolean": lambda v: "Sí" if v else "No"}
    mostrar = lambda r, v: propio[r.data_type](v) if v is not None and r.data_type in propio and r.source.startswith("attributes.") else v
    filas = p.c.execute(select(f.label, f.source, f.data_type).where(f.template_version_id == p.fila.template_version_id, f.entity == entidad).order_by(f.position))
    return [{"etiqueta": r.label, "valor": mostrar(r, datos.get(r.source))} for r in filas]


@rutas.get("/{codigo}/orders/{orden}")
def ver_orden(p: ConProyectos, orden: str):
    o = p.c.execute(select(t.work_orders).where(t.work_orders.c.project_id == p.id, t.work_orders.c.code == orden)).one_or_none()
    if o is None:
        raise HTTPException(404, "No encontrado.")
    pa = p.c.execute(select(t.project_assets).where(t.project_assets.c.id == o.project_asset_id)).one_or_none() if o.project_asset_id else None
    datos, lugar, activo = {"project.currency": p.fila.currency_label, **{f"attributes.{k}": v for k, v in o.attributes.items()}}, o.title, None
    estado = p.estado_orden(p.c.execute(select(t.workflow_states.c.position, t.workflows.c.asset_status).join(t.workflows, t.workflows.c.id == t.workflow_states.c.workflow_id).where(t.workflow_states.c.id == o.state_id)).one(), o.closed_on is not None)
    if pa:
        a = p.c.execute(alcance(p).where(t.project_assets.c.id == pa.id)).one()
        datos, _, cadena, u = _datos_activo(p, a)
        lugar, activo, estado = u.lugar(cadena), a.code, pa.status
    s, v, h = t.assignments.c, t.people.c, t.state_events.c
    visita = p.c.execute(select(s.starts_at, s.ends_at, s.timezone, v.code).join(t.people, v.id == s.person_id).where(s.work_order_id == o.id, s.status != CANCELADA).order_by(s.starts_at.desc()).limit(1)).one_or_none()
    if visita:
        ini, fin = (x.astimezone(ZoneInfo(visita.timezone)) for x in (visita.starts_at, visita.ends_at))  # Hora local del sitio.
        datos |= {"visit.date": fecha(ini.date()), "visit.hours": f"{ini:%H:%M} a {fin:%H:%M}", "visit.person": visita.code}
    else:
        datos |= {"visit.date": "Sin programar", "visit.hours": "Sin programar", "visit.person": "Sin asignar"}
    costo: Decimal | None = p.c.scalar(select(func.sum(t.cost_entries.c.estimated)).where(t.cost_entries.c.work_order_id == o.id, t.cost_entries.c.void_reason.is_(None)))
    datos["cost.estimated"] = numero(costo)
    eventos = p.c.execute(select(t.workflow_states.c.name, h.status, h.occurred_on, h.reason, func.coalesce(t.users.c.name, h.actor_role).label("por")).join(t.workflow_states, t.workflow_states.c.id == h.state_id)
                          .outerjoin(t.users, t.users.c.id == h.actor_id).where(h.work_order_id == o.id).order_by(h.occurred_on, h.created_at, h.code))
    return {"id": o.code, "lugar": lugar, "estado": p.estado(CANCELADA if o.status == CANCELADA else estado), "prioridad": pa.priority if pa else o.priority or "", "fases": _fases_de(p, o.state_id, o.closed_on is not None and o.status != CANCELADA), "activo": activo,
            "campos": _campos(p, "order", datos), "historial": [{"fase": e.name, "estado": e.status.lower(), "fecha": fecha(e.occurred_on), "por": e.por, "motivo": e.reason} for e in eventos]}


@rutas.get("/{codigo}/assets/{activo}")
def ver_activo(p: ConActivos, activo: str):
    a = p.c.execute(alcance(p).where(t.assets.c.code == activo)).one_or_none()
    if a is None:
        raise HTTPException(404, "No encontrado.")
    datos, garantia, _, _ = _datos_activo(p, a)
    return {"id": a.code, "tipo": datos["type.name"], "estado": p.estado(a.status), "fases": _fases_de(p, a.state_id, a.status in p.config.terminados), "orden": a.orden, "objetivo": datos["target_on"],
            "campos": _campos(p, "asset", datos), "garantia": garantia}


def filtrar(p: Proyecto, u: Ubicaciones, estado: str, q: str):
    """Activos del proyecto que cumplen los filtros, cada uno con su cadena de ubicaciones."""
    texto, filas = q.strip().lower(), []
    for a in p.c.execute(alcance(p)).all():
        if estado and a.status != estado:
            continue
        cadena = u.cadena(a.location_id)
        sitio = u.sitio(cadena)
        if not texto or any(texto in (x or "").lower() for x in (a.code, a.serial, u.nombre(sitio), sitio.code, a.orden)):
            filas.append((a, cadena))
    return filas


@rutas.get("/{codigo}/locations")
def explorar(p: ConActivos, nodo: str = "", estado: str = "", q: Annotated[str, Query(max_length=120)] = ""):
    """Columnas encadenadas. Dentro del nodo pedido se abre el primer hijo de cada nivel, así la ficha siempre está completa."""
    u = Ubicaciones(p)
    encontrados = filtrar(p, u, estado, q)
    # El último nivel es el propio activo, con el nombre del lugar que ocupa; si lo comparten varios, también su clave.
    ocupantes = Counter(a.location_id for a, _ in encontrados)
    hoja = lambda a, x: x.label if ocupantes[a.location_id] == 1 else f"{x.label}, {a.code}"
    filas = [(a, [(x.code, x.label) for x in cadena[:-1]] + [(a.code, hoja(a, cadena[-1]))]) for a, cadena in encontrados]
    meta = next((f for f in filas if any(i == nodo for i, _ in f[1])), filas[0] if filas else None)
    columnas = []
    for n, nivel in enumerate(p.config.niveles if meta else []):
        items = {}
        for a, ruta in filas:
            if n >= len(ruta) or (n and ruta[n - 1][0] != meta[1][n - 1][0]):
                continue
            i, nombre = ruta[n]
            if i in items:
                items[i]["cantidad"] += 1
            else:
                items[i] = {"id": i, "nombre": nombre, "cantidad": 1, **({"estado": p.estado(a.status)} if i == a.code else {}), "seleccionado": i == meta[1][n][0]}
        columnas.append({"nombre": nivel.nombre, "items": list(items.values())})
    return {"total": len(filas), "estados": [e.nombre for e in p.config.estados], "columnas": columnas, "ruta": [{"id": i, "nombre": n} for i, n in meta[1]] if meta else [], "activo": meta[0].code if meta else None}
