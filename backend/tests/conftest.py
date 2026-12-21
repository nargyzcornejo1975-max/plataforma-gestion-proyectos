"""Pruebas contra PostgreSQL real, en la base `project_operations_test`, que se vacía en cada ejecución."""
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(RAIZ))
from app.config import obligatorio  # noqa: E402

DUENO = obligatorio("TEST_MIGRATION_DATABASE_URL")
os.environ["DATABASE_URL"] = obligatorio("TEST_DATABASE_URL")  # Antes de crear el motor de la aplicación.
assert "_test" in os.environ["DATABASE_URL"] and "_test" in DUENO

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, insert, select, text  # noqa: E402

from adapters.projector_pilot import adaptador  # noqa: E402
from app import tables as t  # noqa: E402
from app.cuentas import asegurar_organizacion, crear_usuario  # noqa: E402
from app.db import fijar_organizacion, transaccion  # noqa: E402
from app.importador import Carga, Ref, aplicar, planificar  # noqa: E402
from app.main import app  # noqa: E402

CLAVE = "solo-para-pruebas-123"


def otro_sector() -> list[Carga]:
    """Un proyecto digital, sin activos ni rutas, creado solo con datos."""
    hoy = __import__("datetime").date(2027, 6, 30)
    config = {"sector": "Software", "unidad": "tareas", "tipo_activo": "Activo", "modulos": ["proyectos", "riesgos"], "estados": [{"nombre": "Por hacer", "tono": "pendiente"}, {"nombre": "Listo", "tono": "hecho", "terminado": True}],
              "estado_programado": "Planeada", "dias_por_vencer": 0, "existencia_minima": 0}
    v, p = Ref("version", "1"), Ref("proyecto", "1")
    return [
        Carga("plantilla", t.templates, [("1", {"code": "sw", "name": "Software"})]),
        Carga("version", t.template_versions, [("1", {"template_id": Ref("plantilla", "1"), "version": 1, "status": "published", "config": config})], True),
        Carga("flujo", t.workflows, [("1", {"template_version_id": v, "name": "Desarrollo", "position": 1})], True),
        Carga("fase", t.workflow_states, [("1", {"workflow_id": Ref("flujo", "1"), "code": "QA", "name": "Pruebas", "position": 1, "progress_on_close": 1})], True),
        Carga("proyecto", t.projects, [(c, {"code": c_, "name": n, "starts_on": hoy, "ends_on": hoy, "cutoff_on": hoy, "currency_label": "MXN", "template_version_id": v, "modules": config["modulos"]}) for c, c_, n in [("1", "SW-1", "Portal"), ("2", "SW-2", "Reservado")]]),
        Carga("orden", t.work_orders, [("1", {"code": "SW-OT-1", "title": "Publicar", "project_id": p, "workflow_id": Ref("flujo", "1"), "state_id": Ref("fase", "1"), "status": "Pendiente", "opened_on": hoy})]),
        Carga("riesgo", t.risks, [("1", {"code": "R1", "project_id": p, "title": "x", "probability": "Baja", "impact": "Bajo", "mitigation": "x", "owner_role": "x", "status": "Abierto"})]),
    ]


@pytest.fixture(scope="session")
def libro():
    return adaptador.leer(obligatorio("LIBRO_XLSX"))


@pytest.fixture(scope="session")
def orgs(libro):
    cfg = Config(RAIZ / "alembic.ini")
    cfg.attributes["url"] = DUENO
    # Se vacía antes de deshacer las migraciones: con datos nuevos, volver a un esquema anterior puede ser imposible.
    with (dueno := create_engine(DUENO)).begin() as c:
        if tablas := c.scalars(text("SELECT quote_ident(tablename) FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'")).all():
            c.execute(text(f"TRUNCATE {', '.join(tablas)} CASCADE"))
    dueno.dispose()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    with transaccion() as c:
        a, b = asegurar_organizacion(c, "Org A"), asegurar_organizacion(c, "Org B")
        crear_usuario(c, a, "a@example.test", "Ana", CLAVE, "Administración")
        crear_usuario(c, b, "b@example.test", "Beto", CLAVE, "Administración")
        consulta = crear_usuario(c, b, "consulta@example.test", "Caro", CLAVE, "Consulta")
        sin_permiso = crear_usuario(c, b, "nadie@example.test", "Dani", CLAVE, "Consulta")
        vacio = c.execute(insert(t.roles).values(organization_id=b, name="Sin permisos", permissions=[])).inserted_primary_key[0]
        c.execute(t.memberships.update().where(t.memberships.c.user_id == sin_permiso).values(role_id=vacio))
        for org, origen, cargas in [(a, adaptador.ORIGEN, adaptador.traducir(libro)[0]), (b, "sw", otro_sector())]:
            fijar_organizacion(c, org)
            plan = planificar(c, org, origen, cargas)
            assert plan.errores == []
            aplicar(c, org, origen, "0" * 64, plan)
        sw1 = c.scalar(select(t.projects.c.id).where(t.projects.c.code == "SW-1"))
        c.execute(insert(t.project_members).values(organization_id=b, project_id=sw1, user_id=consulta))
    return {"a": a, "b": b}


def entrar(correo):
    cliente = TestClient(app, base_url="https://testserver", raise_server_exceptions=False)
    r = cliente.post("/api/v1/session", json={"correo": correo, "clave": CLAVE})
    assert r.status_code == 200, r.text
    return cliente


@pytest.fixture(scope="session")
def ana(orgs):
    return entrar("a@example.test")


@pytest.fixture(scope="session")
def beto(orgs):
    return entrar("b@example.test")


@pytest.fixture
def anonimo(orgs):
    return TestClient(app, base_url="https://testserver", raise_server_exceptions=False)
