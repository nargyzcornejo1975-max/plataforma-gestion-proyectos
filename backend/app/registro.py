"""Alta de proyectos y de activos con su ubicación."""
import uuid
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field, StringConstraints, ValidationError, model_validator
from sqlalchemy import func, insert, select, update

from . import tables as t
from .constructor import crear, leer_campos
from .errores import ErrorDatos
from .plantillas import Config, Corto, Estricto, Nombre, basica, validar_atributos
from .proyectos import ConActivos, Proyecto, Ubicaciones, alcance, fecha, filtrar
from .sesion import ConSesion, registrar

rutas = APIRouter(prefix="/projects")
POR_LISTA = 20
Clave = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9-]{0,29}$")]
Serie = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Atributos = Annotated[dict[str, Any], Field(max_length=200)]


# Proyectos -------------------------------------------------------------------------------------------------
class DesdePlantilla(Estricto):
    codigo: str
    version: int = Field(ge=1, le=10**6)


class DesdeCero(Estricto):
    sector: Nombre
    unidad: Corto
    niveles: list[Corto] = Field(default=[], max_length=6)


class NuevoProyecto(Estricto):
    nombre: Nombre
    clave: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9-]{1,19}$")]
    inicio: date
    fin: date
    moneda: Corto
    modulos: list[str] = Field(min_length=1)
    plantilla: DesdePlantilla | None = None
    cero: DesdeCero | None = None
    atributos: Atributos = {}

    @model_validator(mode="after")
    def revisar(self):
        if (self.plantilla is None) == (self.cero is None):
            raise ValueError("Elige una plantilla o empieza desde cero.")
        if self.fin < self.inicio:
            raise ValueError("La fecha de fin es anterior a la de inicio.")
        return self


def _version_elegida(datos: NuevoProyecto, s):
    if datos.cero:
        # También un proyecto desde cero tiene plantilla: así sus campos y fases se guardan igual que los demás.
        try:
            d = basica(datos.nombre, datos.cero.sector, datos.cero.unidad, datos.modulos, datos.cero.niveles)
        except ValidationError as e:
            raise ErrorDatos({"modulos": " ".join(str(x["ctx"]["error"]) if x["type"] == "value_error" else "Revisa los módulos y niveles." for x in e.errors())}) from None
        return crear(s, f"proyecto-{datos.clave.lower()}", d, publicada=True), d.config.modulos
    v = t.template_versions.c
    fila = s.c.execute(select(v.id, v.config).join(t.templates, t.templates.c.id == v.template_id).where(
        t.templates.c.organization_id == s.organizacion_id, t.templates.c.code == datos.plantilla.codigo, v.version == datos.plantilla.version, v.status == "published")).one_or_none()
    if fila is None:
        raise ErrorDatos({"plantilla": "Esa versión de la plantilla no está publicada."})
    return fila.id, Config.model_validate(fila.config).modulos


@rutas.post("", status_code=201)
def crear_proyecto(datos: NuevoProyecto, s: ConSesion):
    s.exigir("projects.write")
    version_id, disponibles = _version_elegida(datos, s)
    if not set(datos.modulos) <= set(disponibles):
        raise ErrorDatos({"modulos": "La plantilla no incluye alguno de los módulos elegidos."})
    atributos, errores = validar_atributos(leer_campos(s.c, version_id, "project"), datos.atributos)
    if errores:
        raise ErrorDatos({f"atributos.{k}": v for k, v in errores.items()})
    proyecto = s.c.execute(insert(t.projects).values(
        organization_id=s.organizacion_id, template_version_id=version_id, code=datos.clave, name=datos.nombre, starts_on=datos.inicio, ends_on=datos.fin,
        currency_label=datos.moneda, modules=[m for m in disponibles if m in datos.modulos], attributes=atributos)).inserted_primary_key[0]
    s.c.execute(insert(t.project_members).values(organization_id=s.organizacion_id, project_id=proyecto, user_id=s.usuario_id))
    registrar(s, "proyecto_creado", proyecto=datos.clave)
    return {"id": datos.clave}


# Activos ---------------------------------------------------------------------------------------------------
class DatosActivo(Estricto):
    serie: Serie
    fabricante: Nombre
    modelo: Nombre
    ubicacion: list[Nombre]
    instalado: date | None = None
    objetivo: date | None = None
    prioridad: Literal["Alta", "Media", "Baja"] = "Media"
    atributos: Atributos = {}


class NuevoActivo(DatosActivo):
    clave: Clave | None = None
    flujo: Nombre


def _bajar(p: Proyecto, nombres: list[str], crear_faltantes: bool):
    """Recorre el árbol por nombres, un nivel cada vez. Devuelve el id del último lugar, o None si no existe."""
    l, padre, org = t.locations.c, None, p.s.organizacion_id
    for nivel, nombre in zip(p.config.niveles, nombres):
        actual = p.c.scalar(select(l.id).where(
            l.organization_id == org, l.level == nivel.clave, l.parent_id.is_not_distinct_from(padre),
            (func.lower(l.label) == func.lower(nombre)) | (func.lower(l.name) == func.lower(nombre))).order_by(l.code).limit(1))
        if actual is None:
            if not crear_faltantes:
                return None
            actual = p.c.execute(insert(t.locations).values(
                organization_id=org, parent_id=padre, level=nivel.clave, code=f"U-{uuid.uuid4().hex[:12].upper()}", name=nombre, label=nombre)).inserted_primary_key[0]
        padre = actual
    return padre


def _modelo(p: Proyecto, fabricante: str, nombre: str):
    org, ty, m, tipo_nombre = p.s.organizacion_id, t.asset_types.c, t.asset_models.c, p.config.tipo_activo
    tipo = p.c.scalar(select(ty.id).where(ty.organization_id == org, func.lower(ty.name) == func.lower(tipo_nombre)).limit(1))
    if tipo is None:
        tipo = p.c.execute(insert(t.asset_types).values(organization_id=org, code=f"T-{uuid.uuid4().hex[:8].upper()}", name=tipo_nombre)).inserted_primary_key[0]
    previo = p.c.scalar(select(m.id).where(m.asset_type_id == tipo, func.lower(m.manufacturer) == func.lower(fabricante), func.lower(m.name) == func.lower(nombre)).limit(1))
    return previo or p.c.execute(insert(t.asset_models).values(
        organization_id=org, asset_type_id=tipo, code=f"M-{uuid.uuid4().hex[:8].upper()}", manufacturer=fabricante, name=nombre)).inserted_primary_key[0]


def valores_activo(p: Proyecto, datos, lugar=None) -> dict:
    """Columnas de un activo ya validadas. Con `lugar`, ocupa ese sitio; sin él, se busca o se crea con `datos.ubicacion`."""
    campos, niveles = leer_campos(p.c, p.fila.template_version_id, "asset"), p.config.niveles
    atributos, errores = validar_atributos(campos, datos.atributos)
    errores = {f"atributos.{k}": v for k, v in errores.items()}
    for c in campos:
        if c.obligatorio and c.fuente == "installed_on" and not datos.instalado:
            errores["instalado"] = f"Falta {c.etiqueta}."
        if c.obligatorio and c.fuente == "target_on" and lugar is None and not datos.objetivo:
            errores["objetivo"] = f"Falta {c.etiqueta}."
    if lugar is None and len(datos.ubicacion) != len(niveles):
        errores["ubicacion"] = f"Completa la ubicación: {', '.join(n.nombre for n in niveles)}."
    if errores:
        raise ErrorDatos(errores)
    # Un alta a la vez por organización mientras se crean lugares y modelos: evita duplicarlos si llegan dos iguales.
    p.c.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(str(p.s.organizacion_id), 0))))
    return {"serial": datos.serie, "installed_on": datos.instalado, "asset_model_id": _modelo(p, datos.fabricante, datos.modelo),
            "location_id": lugar or _bajar(p, datos.ubicacion, True), "attributes": atributos}


@rutas.post("/{codigo}/assets", status_code=201)
def registrar_activo(datos: NuevoActivo, p: ConActivos):
    p.s.exigir("assets.write")
    s, w = t.workflow_states.c, t.workflows.c
    inicial = p.c.execute(select(s.id, s.position, w.asset_status).join(t.workflows, w.id == s.workflow_id).where(w.template_version_id == p.fila.template_version_id, w.name == datos.flujo).order_by(s.position).limit(1)).one_or_none()
    if inicial is None:
        raise ErrorDatos({"flujo": "Ese flujo no existe en el proyecto."})
    org, clave = p.s.organizacion_id, datos.clave or f"ACT-{uuid.uuid4().hex[:8].upper()}"
    activo = p.c.execute(insert(t.assets).values(organization_id=org, code=clave, **valores_activo(p, datos))).inserted_primary_key[0]
    p.c.execute(insert(t.project_assets).values(
        organization_id=org, project_id=p.id, asset_id=activo, state_id=inicial.id, code=f"{p.fila.code}/{clave}", status=p.estado_en(inicial), priority=datos.prioridad, target_on=datos.objetivo))
    registrar(p.s, "activo_registrado", proyecto=p.fila.code, activo=clave, datos=datos.model_dump(mode="json"))
    return {"id": clave}


def _buscar(p: Proyecto, clave: str):
    a = p.c.execute(alcance(p).where(t.assets.c.code == clave)).one_or_none()
    if a is None:
        raise HTTPException(404, "No encontrado.")
    return a


def _editables(p: Proyecto, a) -> dict:
    propios = [c.clave for c in leer_campos(p.c, p.fila.template_version_id, "asset") if c.propio]
    m = p.c.execute(select(t.asset_models).where(t.asset_models.c.id == a.asset_model_id)).one()
    iso = lambda d: d.isoformat() if d else None
    return {"serie": a.serial, "fabricante": m.manufacturer, "modelo": m.name, "ubicacion": [x.label for x in Ubicaciones(p).cadena(a.location_id)],
            "prioridad": a.priority, "instalado": iso(a.installed_on), "objetivo": iso(a.target_on), "atributos": {k: a.attributes.get(k) for k in propios}}


@rutas.put("/{codigo}/assets/{activo}")
def editar_activo(activo: str, datos: DatosActivo, p: ConActivos):
    p.s.exigir("assets.write")
    # Mismo orden que la sustitución: primero el activo en el proyecto, después el candado de la organización.
    pa = t.project_assets.c
    p.c.execute(select(pa.id).where(pa.project_id == p.id, pa.asset_id.in_(select(t.assets.c.id).where(t.assets.c.organization_id == p.s.organizacion_id, t.assets.c.code == activo))).with_for_update())
    a = _buscar(p, activo)
    antes, valores = _editables(p, a), valores_activo(p, datos)
    valores["attributes"] = {**a.attributes, **valores["attributes"]}  # Conserva datos que otra plantilla guardó en el mismo activo.
    p.c.execute(update(t.assets).where(t.assets.c.id == a.id).values(**valores))
    p.c.execute(update(t.project_assets).where(t.project_assets.c.project_id == p.id, t.project_assets.c.asset_id == a.id).values(priority=datos.prioridad, target_on=datos.objetivo))
    registrar(p.s, "activo_editado", proyecto=p.fila.code, activo=activo, antes=antes, despues=datos.model_dump(mode="json"))
    return {"id": activo}


@rutas.get("/{codigo}/asset-form")
def formulario(p: ConActivos, activo: str | None = None):
    """Todo lo que la interfaz necesita para dibujar el formulario, según la plantilla del proyecto."""
    p.s.exigir("assets.write", "orders.write")
    campos, m, w = leer_campos(p.c, p.fila.template_version_id, "asset"), t.asset_models.c, t.workflows.c
    modelos = p.c.execute(select(m.manufacturer, m.name).join(t.asset_types, t.asset_types.c.id == m.asset_type_id)
                          .where(m.organization_id == p.s.organizacion_id, func.lower(t.asset_types.c.name) == func.lower(p.config.tipo_activo)).order_by(m.name))
    return {
        "tipo": p.config.tipo_activo, "niveles": [n.nombre for n in p.config.niveles], "modelos": [{"fabricante": r.manufacturer, "nombre": r.name} for r in modelos],
        "flujos": p.c.scalars(select(w.name).where(w.template_version_id == p.fila.template_version_id).order_by(w.position)).all(),
        "campos": [c.model_dump() for c in campos if c.propio],
        "obligatorios": [k for k, f in (("instalado", "installed_on"), ("objetivo", "target_on")) if any(c.fuente == f and c.obligatorio for c in campos)],
        "valores": _editables(p, _buscar(p, activo)) if activo else None,
    }


@rutas.get("/{codigo}/places")
def lugares(p: ConActivos, ruta: Annotated[list[str] | None, Query(max_length=6)] = None):
    """Nombres de los lugares que ya existen debajo de la ruta indicada."""
    p.s.exigir("assets.write")
    l, ruta, padre = t.locations.c, ruta or [], None
    if len(ruta) >= len(p.config.niveles):
        return {"items": []}
    if ruta and (padre := _bajar(p, ruta, False)) is None:
        return {"items": []}
    q = select(l.label).where(l.organization_id == p.s.organizacion_id, l.level == p.config.niveles[len(ruta)].clave, l.parent_id.is_not_distinct_from(padre)).order_by(l.label).limit(500)
    return {"items": p.c.scalars(q).all()}


ORDENES = {"clave": lambda x: x["id"], "serie": lambda x: x["serie"], "modelo": lambda x: x["modelo"], "lugar": lambda x: x["lugar"], "estado": lambda x: x["estado"]["nombre"]}


Orden = Literal["clave", "serie", "modelo", "lugar", "estado"]


def ordenados(p: Proyecto, estado: str, q: str, orden: str, desc: bool) -> list[tuple]:
    """Activos filtrados y ordenados: lo que muestra la lista y lo que se exporta salen de aquí."""
    u = Ubicaciones(p)
    filas = [({"id": a.code, "serie": a.serial, "modelo": a.modelo, "lugar": ", ".join(dict.fromkeys([u.nombre(u.sitio(cadena)), cadena[-1].label])),
               "estado": p.estado(a.status), "objetivo": fecha(a.target_on)}, a, cadena) for a, cadena in filtrar(p, u, estado, q)]
    filas.sort(key=lambda x: x[0]["id"])  # Con valores iguales, la secuencia entre páginas es siempre la misma.
    filas.sort(key=lambda x: ORDENES[orden](x[0]), reverse=desc)
    return filas


@rutas.get("/{codigo}/assets")
def lista(p: ConActivos, estado: str = "", q: Annotated[str, Query(max_length=120)] = "", desc: bool = False, orden: Orden = "clave", pagina: Annotated[int, Query(ge=1, le=10**6)] = 1):
    filas = [x for x, _, _ in ordenados(p, estado, q, orden, desc)]
    paginas = max(1, -(-len(filas) // POR_LISTA))
    pagina = min(pagina, paginas)
    return {"total": len(filas), "pagina": pagina, "paginas": paginas, "estados": [e.nombre for e in p.config.estados], "items": filas[(pagina - 1) * POR_LISTA:pagina * POR_LISTA]}
