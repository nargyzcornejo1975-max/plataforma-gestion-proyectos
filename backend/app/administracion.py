"""Cuentas de la organización y registro de actividad.

`users`, `memberships` y `roles` no tienen seguridad por fila, porque se leen antes de saber la organización:
aquí cada consulta filtra por la de la sesión.
"""
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import StringConstraints
from sqlalchemy import delete, func, insert, select, update

from . import tables as t
from .cuentas import crear_usuario
from .errores import ErrorDatos
from .plantillas import Estricto
from .seguridad import huella, nueva_ficha
from .sesion import ConSesion, Sesion, registrar

rutas = APIRouter(prefix="/admin", tags=["administración"])
VIGENCIA, POR_PAGINA = timedelta(hours=48), 50
m, r, u, pm, al = t.memberships.c, t.roles.c, t.users.c, t.project_members.c, t.audit_log.c
ACENTOS = {"evaluacion": "evaluación", "intervencion": "intervención", "asignacion": "asignación", "sesion": "sesión", "codigo": "código", "contrasena": "contraseña", "despues": "después", "titulo": "título", "mitigacion": "mitigación"}


class DatosCuenta(Estricto):
    rol: Annotated[str, StringConstraints(max_length=80)]
    proyectos: list[Annotated[str, StringConstraints(max_length=60)]] = []


class NuevaCuenta(DatosCuenta):
    correo: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
    nombre: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]


class EdicionCuenta(DatosCuenta):
    activa: bool


def _bloquear(s: Sesion) -> None:
    """Un cambio de cuentas a la vez por organización, y solo si quien lo pide sigue pudiendo.

    Sin esto, dos administradores que se quitan el rol al mismo tiempo dejarían la organización sin ninguno.
    """
    s.c.execute(select(t.organizations.c.id).where(t.organizations.c.id == s.organizacion_id).with_for_update())
    permisos = s.c.scalar(select(r.permissions).join(t.memberships, m.role_id == r.id).where(m.organization_id == s.organizacion_id, m.user_id == s.usuario_id, m.active))
    if "users.manage" not in (permisos or []):
        raise HTTPException(403, "Tu rol no permite hacer esto.")


def _rol(s: Sesion, nombre: str):
    rol = s.c.execute(select(t.roles).where(r.organization_id == s.organizacion_id, r.name == nombre)).one_or_none()
    if rol is None:
        raise ErrorDatos({"rol": "Elige un rol de la lista."})
    return rol


def _proyectos(s: Sesion, usuario: UUID, rol, claves: list[str]) -> None:
    """La lista solo cuenta para los roles que no ven todos los proyectos. En los demás se conserva la que hubiera."""
    if "projects.read_all" in rol.permissions:
        return
    ids = s.c.scalars(select(t.projects.c.id).where(t.projects.c.code.in_(claves))).all()
    if len(ids) != len(set(claves)):
        raise ErrorDatos({"proyectos": "Uno de los proyectos no existe."})
    s.c.execute(delete(t.project_members).where(pm.user_id == usuario))
    if ids:
        s.c.execute(insert(t.project_members), [{"organization_id": s.organizacion_id, "project_id": i, "user_id": usuario} for i in ids])


def _codigo(s: Sesion, usuario: UUID) -> dict:
    """Código de un solo uso para que la persona escriba su contraseña. Solo se devuelve aquí; la base guarda su huella."""
    ficha, vence = nueva_ficha(), datetime.now(UTC) + VIGENCIA
    s.c.execute(delete(t.access_codes).where(t.access_codes.c.user_id == usuario))
    s.c.execute(insert(t.access_codes).values(token_hash=huella(ficha), user_id=usuario, organization_id=s.organizacion_id, expires_at=vence))
    return {"id": str(usuario), "codigo": ficha, "vence": vence.isoformat()}


def _cuenta(s: Sesion, usuario: UUID):
    x = s.c.execute(select(u.id, u.name, u.email, m.active, r.name.label("rol")).join(t.memberships, m.user_id == u.id).join(t.roles, r.id == m.role_id)
                    .where(m.organization_id == s.organizacion_id, u.id == usuario)).one_or_none()
    if x is None:
        raise HTTPException(404, "No encontrado.")
    return x


def _iso(fecha) -> str | None:
    return fecha.isoformat() if fecha else None


@rutas.get("/users")
def cuentas(s: ConSesion):
    s.exigir("users.manage")
    ac = t.access_codes.c
    entrada = dict(s.c.execute(select(al.user_id, func.max(al.created_at)).where(al.action == "inicio_sesion").group_by(al.user_id)).all())
    codigo = dict(s.c.execute(select(ac.user_id, ac.expires_at).where(ac.organization_id == s.organizacion_id, ac.expires_at > func.now())).all())
    suyos: dict[UUID, list[str]] = {}
    for usuario, clave in s.c.execute(select(pm.user_id, t.projects.c.code).join(t.projects, t.projects.c.id == pm.project_id).order_by(t.projects.c.name)):
        suyos.setdefault(usuario, []).append(clave)
    filas = s.c.execute(select(u.id, u.name, u.email, u.active.label("cuenta"), m.active, r.name.label("rol")).join(t.memberships, m.user_id == u.id).join(t.roles, r.id == m.role_id)
                        .where(m.organization_id == s.organizacion_id).order_by(func.lower(u.name), u.email))
    return {
        "items": [{"id": str(x.id), "nombre": x.name, "correo": x.email, "rol": x.rol, "activa": x.active and x.cuenta, "propia": x.id == s.usuario_id, "proyectos": suyos.get(x.id, []),
                   "ultimoAcceso": _iso(entrada.get(x.id)), "codigoVence": _iso(codigo.get(x.id))} for x in filas],
        "roles": [{"nombre": x.name, "todos": "projects.read_all" in x.permissions} for x in s.c.execute(select(t.roles).where(r.organization_id == s.organizacion_id).order_by(r.name))],
        "proyectos": [{"id": x.code, "nombre": x.name} for x in s.c.execute(select(t.projects.c.code, t.projects.c.name).order_by(t.projects.c.name))],
    }


@rutas.post("/users", status_code=201)
def crear(datos: NuevaCuenta, s: ConSesion):
    s.exigir("users.manage")
    _bloquear(s)
    rol = _rol(s, datos.rol)
    if s.c.scalar(select(u.id).where(u.email == datos.correo)):
        raise ErrorDatos({"correo": "Ese correo ya tiene una cuenta."})
    # Nadie conoce esta primera contraseña: solo sirve la que la persona elija con su código.
    usuario = crear_usuario(s.c, s.organizacion_id, datos.correo, datos.nombre, nueva_ficha(), datos.rol)
    _proyectos(s, usuario, rol, datos.proyectos)
    registrar(s, "cuenta_creada", persona=datos.nombre, correo=datos.correo, rol=datos.rol, proyectos=datos.proyectos)
    return _codigo(s, usuario)


@rutas.put("/users/{usuario}")
def editar(usuario: UUID, datos: EdicionCuenta, s: ConSesion):
    s.exigir("users.manage")
    _bloquear(s)
    antes, rol = _cuenta(s, usuario), _rol(s, datos.rol)
    if usuario == s.usuario_id and (not datos.activa or datos.rol != antes.rol):
        raise HTTPException(409, "No puedes quitarte el acceso ni cambiar tu propio rol. Pídeselo a otra persona que administre.")
    s.c.execute(update(t.memberships).where(m.organization_id == s.organizacion_id, m.user_id == usuario).values(role_id=rol.id, active=datos.activa))
    _proyectos(s, usuario, rol, datos.proyectos)
    if not datos.activa:
        for tabla in (t.sessions, t.access_codes):
            s.c.execute(delete(tabla).where(tabla.c.user_id == usuario, tabla.c.organization_id == s.organizacion_id))
    registrar(s, "cuenta_editada", persona=antes.name, antes={"rol": antes.rol, "activa": antes.active}, despues=datos.model_dump())
    return {"id": str(usuario)}


@rutas.post("/users/{usuario}/code", status_code=201)
def generar_codigo(usuario: UUID, s: ConSesion):
    s.exigir("users.manage")
    _bloquear(s)
    x = _cuenta(s, usuario)
    if not x.active:
        raise HTTPException(409, "Esta cuenta está desactivada. Actívala primero.")
    # La contraseña es de la persona, no de la organización: cambiarla abriría también sus otras organizaciones.
    if s.c.scalar(select(func.count()).select_from(t.memberships).where(m.user_id == usuario)) > 1:
        raise HTTPException(409, "Esta persona pertenece a más de una organización. Su contraseña no se puede cambiar desde aquí.")
    registrar(s, "codigo_generado", persona=x.name)
    return _codigo(s, usuario)


def _texto(v) -> str:
    if isinstance(v, dict):
        return ", ".join(f"{k}: {_texto(x)}" for k, x in v.items())
    if isinstance(v, list):
        return ", ".join(map(_texto, v)) or "ninguno"
    return "Sí" if v is True else "No" if v is False else "sin dato" if v is None else str(v)


def _nombre(accion: str) -> str:
    return " ".join(ACENTOS.get(x, x) for x in accion.split("_")).capitalize()


@rutas.get("/audit")
def actividad(s: ConSesion, persona: UUID | None = None, accion: str | None = None, pagina: Annotated[int, Query(ge=1, le=100_000)] = 1):
    s.exigir("users.manage")
    filtro = [*([al.user_id == persona] if persona else []), *([al.action == accion] if accion else [])]
    total = s.c.scalar(select(func.count()).select_from(t.audit_log).where(*filtro))
    paginas = max(1, -(-total // POR_PAGINA))
    pagina = min(pagina, paginas)
    filas = s.c.execute(select(t.audit_log, u.name.label("persona")).outerjoin(t.users, u.id == al.user_id).where(*filtro)
                        .order_by(al.created_at.desc(), al.id).limit(POR_PAGINA).offset((pagina - 1) * POR_PAGINA))
    return {
        "total": total, "pagina": pagina, "paginas": paginas,
        "items": [{"id": str(x.id), "fecha": x.created_at.isoformat(), "persona": x.persona or "Sistema", "accion": _nombre(x.action),
                   "detalle": [{"etiqueta": _nombre(k), "valor": _texto(v)} for k, v in x.detail.items()]} for x in filas],
        "acciones": sorted(({"id": a, "nombre": _nombre(a)} for a in s.c.scalars(select(al.action).distinct())), key=lambda x: x["nombre"]),
        "personas": [{"id": str(i), "nombre": n} for i, n in s.c.execute(select(u.id, u.name).join(t.memberships, m.user_id == u.id).where(m.organization_id == s.organizacion_id).order_by(func.lower(u.name)))],
    }
