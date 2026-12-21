"""Constructor de plantillas. Se edita un borrador; al publicarlo queda fijo y los proyectos pueden usarlo."""
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy import Connection, delete, func, insert, select, update

from . import tables as t
from .plantillas import Campo, Definicion, Estricto, FaseFlujo, Flujo, Nombre, basica, clave_de
from .sesion import ConSesion, Sesion, registrar

rutas = APIRouter(prefix="/templates")
tv = t.template_versions.c


def leer_campos(c: Connection, version_id, entidad: str | None = None) -> list[Campo]:
    f = t.field_definitions.c
    q = select(t.field_definitions).where(f.template_version_id == version_id).order_by(f.entity, f.position)
    return [Campo(entidad=r.entity, clave=r.key, etiqueta=r.label, fuente=r.source, tipo=r.data_type, obligatorio=r.required, opciones=r.options)
            for r in c.execute(q.where(f.entity == entidad) if entidad else q)]


def leer_flujos(c: Connection, version_id) -> list[Flujo]:
    w, s, x = t.workflows.c, t.workflow_states.c, t.workflow_transitions.c
    filas = c.execute(select(w.name.label("flujo"), w.asset_status, w.replaces_asset, s.id, s.code, s.name, s.requires_authorization).join(t.workflow_states, s.workflow_id == w.id)
                      .where(w.template_version_id == version_id).order_by(w.position, s.position)).all()
    codigo, salidas, flujos = {r.id: r.code for r in filas}, {}, {}
    for a, b in c.execute(select(x.from_state_id, x.to_state_id).where(x.from_state_id.in_(codigo))):
        salidas.setdefault(a, set()).add(b)
    for r in filas:
        siguientes = [codigo[i] for i in codigo if i in salidas.get(r.id, ())]
        flujos.setdefault((r.flujo, r.asset_status, r.replaces_asset), []).append(FaseFlujo(codigo=r.code, nombre=r.name, siguientes=siguientes, requiere_autorizacion=r.requires_authorization))
    return [Flujo(nombre=n, estado=e, sustituye=x, fases=fs) for (n, e, x), fs in flujos.items()]


def guardar(c: Connection, org, version_id, d: Definicion) -> None:
    """Reemplaza el contenido de un borrador. Ningún proyecto puede depender todavía de sus fases."""
    w, s, x, f = t.workflows, t.workflow_states, t.workflow_transitions, t.field_definitions
    flujos = select(w.c.id).where(w.c.template_version_id == version_id)
    c.execute(delete(x).where(x.c.from_state_id.in_(select(s.c.id).where(s.c.workflow_id.in_(flujos)))))
    c.execute(delete(s).where(s.c.workflow_id.in_(flujos)))
    c.execute(delete(w).where(w.c.template_version_id == version_id))
    c.execute(delete(f).where(f.c.template_version_id == version_id))
    c.execute(update(t.template_versions).where(tv.id == version_id).values(config=d.config.model_dump(mode="json")))
    if d.campos:
        c.execute(insert(f), [
            {"organization_id": org, "template_version_id": version_id, "entity": k.entidad, "key": k.clave, "label": k.etiqueta, "source": k.fuente,
             "data_type": k.tipo, "required": k.obligatorio, "options": k.opciones, "position": i} for i, k in enumerate(d.campos, 1)])
    for i, flujo in enumerate(d.flujos, 1):
        flujo_id = c.execute(insert(w).values(organization_id=org, template_version_id=version_id, name=flujo.nombre, asset_status=flujo.estado, replaces_asset=flujo.sustituye, position=i)).inserted_primary_key[0]
        ids = {}
        for n, e in enumerate(flujo.fases, 1):
            # El avance se reparte por igual entre las fases del flujo.
            ids[e.codigo] = c.execute(insert(s).values(organization_id=org, workflow_id=flujo_id, code=e.codigo, name=e.nombre, position=n, progress_on_close=n / len(flujo.fases), requires_authorization=e.requiere_autorizacion)).inserted_primary_key[0]
        pasos = [{"organization_id": org, "from_state_id": ids[e.codigo], "to_state_id": ids[b]} for e in flujo.fases for b in e.siguientes]
        if pasos:
            c.execute(insert(x), pasos)


def crear(s: Sesion, codigo: str, d: Definicion, publicada: bool = False):
    """Devuelve el id de la versión 1."""
    org = s.organizacion_id
    plantilla = s.c.execute(insert(t.templates).values(organization_id=org, code=codigo, name=d.nombre)).inserted_primary_key[0]
    version = s.c.execute(insert(t.template_versions).values(organization_id=org, template_id=plantilla, version=1, status="published" if publicada else "draft", config={})).inserted_primary_key[0]
    guardar(s.c, org, version, d)
    return version


def _plantilla(codigo: str, s: ConSesion):
    s.exigir("templates.write")
    # El bloqueo evita que alguien publique el borrador mientras otra persona lo guarda.
    fila = s.c.execute(select(t.templates).where(t.templates.c.organization_id == s.organizacion_id, t.templates.c.code == codigo).with_for_update()).one_or_none()
    if fila is None:
        raise HTTPException(404, "No encontrado.")
    return fila


ConPlantilla = Annotated[Any, Depends(_plantilla)]


def _version(s: Sesion, plantilla, filtro):
    return s.c.execute(select(t.template_versions).where(tv.template_id == plantilla.id, filtro).order_by(tv.version.desc()).limit(1)).one_or_none()


def _borrador(s: Sesion, plantilla):
    fila = _version(s, plantilla, tv.status == "draft")
    if fila is None:
        raise HTTPException(409, "Esta plantilla no tiene un borrador. Una versión publicada no se puede editar.")
    return fila


def _definicion(s: Sesion, plantilla, v) -> Definicion:
    return Definicion(nombre=plantilla.name, config=v.config, campos=leer_campos(s.c, v.id), flujos=leer_flujos(s.c, v.id))


@rutas.get("")
def listar(s: ConSesion):
    s.exigir("templates.write", "projects.write")
    usos = dict(s.c.execute(select(t.projects.c.template_version_id, func.count()).group_by(t.projects.c.template_version_id)).all())
    filas = s.c.execute(select(t.templates.c.code, t.templates.c.name, t.template_versions).join(t.template_versions, tv.template_id == t.templates.c.id)
                        .where(t.templates.c.organization_id == s.organizacion_id).order_by(t.templates.c.name, tv.version.desc())).all()
    items = {}
    for r in filas:
        x = items.setdefault(r.code, {"codigo": r.code, "nombre": r.name, "borrador": None, "proyectos": 0, "versiones": []})
        x["proyectos"] += usos.get(r.id, 0)
        if r.status == "draft":
            x["borrador"] = r.version
        else:
            propios = [k.model_dump() for k in leer_campos(s.c, r.id, "project") if k.propio]
            x["versiones"].append({"version": r.version, "sector": r.config["sector"], "modulos": r.config["modulos"], "campos": propios})
    return {"items": list(items.values())}


class Nueva(Estricto):
    nombre: Nombre


@rutas.post("", status_code=201)
def nueva(datos: Nueva, s: ConSesion):
    s.exigir("templates.write")
    codigo = clave_de(datos.nombre, 60).replace("_", "-") or "plantilla"
    crear(s, codigo, basica(datos.nombre, "General", "activos", ["proyectos", "activos", "administracion"], ["Sitio"]))
    registrar(s, "plantilla_creada", plantilla=codigo)
    return {"codigo": codigo, "version": 1}


@rutas.get("/{codigo}/versions/{version}")
def ver(version: Annotated[int, Path(ge=1, le=10**6)], plantilla: ConPlantilla, s: ConSesion):
    v = _version(s, plantilla, tv.version == version)
    if v is None:
        raise HTTPException(404, "No encontrado.")
    return {"codigo": plantilla.code, "version": v.version, "publicada": v.status == "published", "definicion": _definicion(s, plantilla, v).model_dump(mode="json")}


@rutas.post("/{codigo}/draft", status_code=201)
def abrir_borrador(plantilla: ConPlantilla, s: ConSesion):
    """Copia la última versión publicada. La original no cambia."""
    ultima = _version(s, plantilla, tv.status == "published")
    if ultima is None:
        raise HTTPException(409, "Esta plantilla ya tiene un borrador.")
    nueva_id = s.c.execute(insert(t.template_versions).values(organization_id=s.organizacion_id, template_id=plantilla.id, version=ultima.version + 1, status="draft", config={})).inserted_primary_key[0]
    guardar(s.c, s.organizacion_id, nueva_id, _definicion(s, plantilla, ultima))
    registrar(s, "plantilla_borrador", plantilla=plantilla.code, version=ultima.version + 1)
    return {"codigo": plantilla.code, "version": ultima.version + 1}


@rutas.put("/{codigo}/draft")
def guardar_borrador(datos: Definicion, plantilla: ConPlantilla, s: ConSesion):
    v = _borrador(s, plantilla)
    s.c.execute(update(t.templates).where(t.templates.c.id == plantilla.id).values(name=datos.nombre))
    guardar(s.c, s.organizacion_id, v.id, datos)
    registrar(s, "plantilla_guardada", plantilla=plantilla.code, version=v.version)
    return {"codigo": plantilla.code, "version": v.version}


@rutas.post("/{codigo}/publish")
def publicar(plantilla: ConPlantilla, s: ConSesion):
    v = _borrador(s, plantilla)
    s.c.execute(update(t.template_versions).where(tv.id == v.id).values(status="published"))
    registrar(s, "plantilla_publicada", plantilla=plantilla.code, version=v.version)
    return {"codigo": plantilla.code, "version": v.version}
