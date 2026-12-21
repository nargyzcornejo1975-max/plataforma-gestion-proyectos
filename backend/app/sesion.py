"""Inicio de sesión y permisos. La sesión viaja en una cookie que JavaScript no puede leer."""
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import Connection, delete, func, insert, or_, select, update

from .config import HORAS_SESION
from .db import fijar_organizacion, transaccion
from .errores import ErrorDatos
from .seguridad import cifrar, coincide, huella, nueva_ficha
from .tables import access_codes, audit_log, login_failures, memberships, organizations, roles, sessions, users

COOKIE = "po_session"
INTENTOS, INTENTOS_EQUIPO, VENTANA = 5, 30, timedelta(minutes=15)
rutas = APIRouter(prefix="/session")


@dataclass
class Sesion:
    c: Connection
    usuario_id: UUID
    organizacion_id: UUID
    permisos: frozenset[str]
    usuario: str
    organizacion: str
    rol: str

    def exigir(self, *permisos: str) -> None:
        """Basta con tener uno de los permisos indicados."""
        if self.permisos.isdisjoint(permisos):
            raise HTTPException(403, "Tu rol no permite hacer esto.")


def registrar(s: Sesion, accion: str, **detalle) -> None:
    """Deja constancia de quién hizo qué, en la misma transacción que el cambio."""
    s.c.execute(insert(audit_log).values(organization_id=s.organizacion_id, user_id=s.usuario_id, action=accion, detail=detalle))


def sesion_actual(request: Request):
    """Abre una transacción limitada a la organización de la sesión y la cierra al terminar la petición."""
    ficha = request.cookies.get(COOKIE)
    if not ficha:
        raise HTTPException(401, "Inicia sesión para continuar.")
    with transaccion() as c:
        # Rol y membresía se leen en cada petición: quitar un acceso surte efecto de inmediato.
        r = c.execute(
            select(users.c.id, users.c.name, sessions.c.organization_id, organizations.c.name.label("org"), roles.c.permissions, roles.c.name.label("rol"))
            .select_from(sessions).join(users, users.c.id == sessions.c.user_id).join(organizations, organizations.c.id == sessions.c.organization_id)
            .join(memberships, (memberships.c.user_id == users.c.id) & (memberships.c.organization_id == sessions.c.organization_id))
            .join(roles, roles.c.id == memberships.c.role_id)
            .where(sessions.c.token_hash == huella(ficha), sessions.c.expires_at > func.now(), users.c.active, memberships.c.active)
        ).one_or_none()
        if r is None:
            raise HTTPException(401, "Tu sesión terminó. Vuelve a iniciar sesión.")
        fijar_organizacion(c, r.organization_id)
        yield Sesion(c, r.id, r.organization_id, frozenset(r.permissions), r.name, r.org, r.rol)


# scope="function": confirma la transacción antes de responder. Un «creado» siempre significa guardado.
ConSesion = Annotated[Sesion, Depends(sesion_actual, scope="function")]


class Credenciales(BaseModel):
    correo: str = Field(min_length=3, max_length=254)
    clave: str = Field(min_length=1, max_length=256)


def _vista(usuario, organizacion, permisos):
    return {"usuario": usuario, "organizacion": organizacion, "permisos": sorted(permisos)}


@rutas.get("")
def ver(s: ConSesion):
    return _vista(s.usuario, s.organizacion, s.permisos)


@rutas.post("")
def iniciar(datos: Credenciales, request: Request, response: Response):
    correo, equipo, ahora = datos.correo.strip().lower(), request.client.host if request.client else "?", datetime.now(UTC)
    with transaccion() as c:
        del_correo, del_equipo = c.execute(
            select(func.count().filter(login_failures.c.email == correo), func.count().filter(login_failures.c.client == equipo))
            .where(login_failures.c.created_at > ahora - VENTANA, or_(login_failures.c.email == correo, login_failures.c.client == equipo))
        ).one()
        if del_correo >= INTENTOS or del_equipo >= INTENTOS_EQUIPO:
            raise HTTPException(429, "Demasiados intentos. Espera 15 minutos.")
        u = c.execute(select(users).where(users.c.email == correo, users.c.active)).one_or_none()
        m = c.execute(
            select(organizations.c.id, organizations.c.name, roles.c.permissions).join(memberships, memberships.c.organization_id == organizations.c.id).join(roles, roles.c.id == memberships.c.role_id)
            .where(memberships.c.user_id == u.id, memberships.c.active).order_by(organizations.c.name).limit(1)
        ).one_or_none() if u else None
        valida = coincide(u.password_hash if u else None, datos.clave) and m is not None
        if valida:
            ficha = nueva_ficha()
            c.execute(delete(sessions).where(sessions.c.expires_at < ahora))
            c.execute(delete(login_failures).where(or_(login_failures.c.email == correo, login_failures.c.created_at < ahora - VENTANA)))
            c.execute(insert(sessions).values(token_hash=huella(ficha), user_id=u.id, organization_id=m.id, expires_at=ahora + timedelta(hours=HORAS_SESION)))
            fijar_organizacion(c, m.id)
            c.execute(insert(audit_log).values(organization_id=m.id, user_id=u.id, action="inicio_sesion", detail={}))
        else:
            c.execute(insert(login_failures).values(email=correo, client=equipo))
    # Fuera de la transacción: así el intento fallido queda guardado aunque se responda con error.
    if not valida:
        raise HTTPException(401, "El correo o la contraseña no coinciden.")
    response.set_cookie(COOKIE, ficha, max_age=HORAS_SESION * 3600, httponly=True, secure=True, samesite="strict", path="/api")
    return _vista(u.name, m.name, m.permissions)


class NuevaClave(BaseModel):
    codigo: str = Field(min_length=20, max_length=100)
    clave: str = Field(min_length=1, max_length=256)


@rutas.post("/password", status_code=204)
def fijar_clave(datos: NuevaClave):
    """Con el código que entrega quien administra. Sirve para la primera contraseña y para recuperar el acceso."""
    with transaccion() as c:
        # Borrar y leer a la vez: si el código llega dos veces, solo una lo encuentra.
        x = c.execute(delete(access_codes).where(access_codes.c.token_hash == huella(datos.codigo), access_codes.c.expires_at > func.now())
                      .returning(access_codes.c.user_id, access_codes.c.organization_id)).one_or_none()
        correo = x and c.scalar(select(users.c.email).join(memberships, memberships.c.user_id == users.c.id)
                                .where(users.c.id == x.user_id, users.c.active, memberships.c.organization_id == x.organization_id, memberships.c.active))
        if not correo:
            raise HTTPException(410, "Este enlace ya se usó o venció. Pide otro a quien administra.")
        try:
            nueva = cifrar(datos.clave)
        except ValueError as e:
            raise ErrorDatos({"clave": str(e)}) from None  # Se deshace todo: el código sigue sirviendo.
        c.execute(update(users).where(users.c.id == x.user_id).values(password_hash=nueva))
        c.execute(delete(sessions).where(sessions.c.user_id == x.user_id))
        c.execute(delete(login_failures).where(login_failures.c.email == correo))
        fijar_organizacion(c, x.organization_id)
        c.execute(insert(audit_log).values(organization_id=x.organization_id, user_id=x.user_id, action="contrasena_cambiada", detail={}))


@rutas.delete("", status_code=204)
def cerrar(request: Request, response: Response):
    if ficha := request.cookies.get(COOKIE):
        with transaccion() as c:
            c.execute(delete(sessions).where(sessions.c.token_hash == huella(ficha)))
    response.delete_cookie(COOKIE, path="/api", httponly=True, secure=True, samesite="strict")
