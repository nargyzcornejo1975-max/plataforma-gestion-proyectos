"""Alta de organizaciones y usuarios."""
import uuid

from sqlalchemy import Connection, insert, select

from .seguridad import cifrar
from .tables import memberships, organizations, roles, users

RECURSOS = ["orders.close", "schedule.write", "people.write", "stock.reserve", "stock.write", "costs.write", "risks.write"]
FLUJO = ["orders.write", "assessments.write", "assessments.approve", "interventions.authorize"]
ROLES = {
    "Administración": ["projects.read", "projects.read_all", "imports.run", "projects.write", "assets.write", "templates.write", "users.manage", *FLUJO, *RECURSOS],
    "Coordinación": ["projects.read", "projects.read_all", "projects.write", "assets.write", *FLUJO, *RECURSOS],
    "Operación": ["projects.read", "projects.read_all", "orders.write", "assessments.write", "stock.reserve", "risks.write"],  # Hace el trabajo; otra persona lo aprueba y autoriza.
    "Consulta": ["projects.read"],  # Solo ve los proyectos donde es miembro.
}


def asegurar_organizacion(c: Connection, nombre: str) -> uuid.UUID:
    if previa := c.scalar(select(organizations.c.id).where(organizations.c.name == nombre)):
        return previa
    nueva = c.execute(insert(organizations).values(name=nombre)).inserted_primary_key[0]
    c.execute(insert(roles), [{"organization_id": nueva, "name": n, "permissions": p} for n, p in ROLES.items()])
    return nueva


def crear_usuario(c: Connection, organizacion_id, correo: str, nombre: str, clave: str, rol: str) -> uuid.UUID:
    correo = correo.strip().lower()
    rol_id = c.scalar(select(roles.c.id).where(roles.c.organization_id == organizacion_id, roles.c.name == rol))
    if not rol_id:
        raise ValueError(f"El rol {rol} no existe.")
    if c.scalar(select(users.c.id).where(users.c.email == correo)):
        raise ValueError("Ese correo ya tiene una cuenta.")
    usuario = c.execute(insert(users).values(email=correo, name=nombre, password_hash=cifrar(clave))).inserted_primary_key[0]
    c.execute(insert(memberships).values(organization_id=organizacion_id, user_id=usuario, role_id=rol_id))
    return usuario
